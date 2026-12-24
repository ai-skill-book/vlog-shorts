"""Shared helpers for the vlog-shorts scripts."""
import json, os, subprocess, threading

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
FONT_DIR = os.path.join(SKILL, "lib", "fonts")
VIDEO_EXT = {".mp4", ".mov", ".m4v", ".webm", ".mkv", ".avi"}
IMAGE_EXT = {".jpg", ".jpeg", ".png", ".webp", ".heic"}
SR = 44100
CACHE = os.environ.get("VLOG_SHORTS_CACHE", os.path.expanduser("~/.cache/vlog-shorts"))


def probe(src):
    """(width, height, duration, has_audio, fps) with the phone's rotation applied."""
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries",
                        "stream=codec_type,width,height,r_frame_rate:stream_side_data=rotation:format=duration",
                        "-of", "json", src], capture_output=True, text=True)
    j = json.loads(r.stdout)
    v = next(s for s in j["streams"] if s["codec_type"] == "video")
    w, h = v["width"], v["height"]
    rot = 0
    for sd in v.get("side_data_list", []) or []:
        rot = int(sd.get("rotation", 0) or 0)
    if abs(rot) == 90: w, h = h, w
    num, den = (v.get("r_frame_rate") or "30/1").split("/")
    fps = round(float(num) / float(den or 1), 3)
    has_audio = any(s["codec_type"] == "audio" for s in j["streams"])
    return w, h, float(j["format"].get("duration", 0)), has_audio, fps


_hdr = {}


def hdr(src):
    """"hlg" / "pq" for an HDR clip (iPhone, Galaxy "HDR10+" / HLG video), None for an ordinary one."""
    if src not in _hdr:
        r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=color_transfer", "-of", "csv=p=0", src],
                           capture_output=True, text=True).stdout.strip().split(",")[0]
        _hdr[src] = {"arib-std-b67": "hlg", "smpte2084": "pq"}.get(r)
    return _hdr[src]


def hdr_lut(kind):
    """A 33³ .cube from BT.2020 HLG / PQ to BT.709 SDR: to display light (white = 260 nits: BT.2408 says 203, which burnt flour and paper), a shoulder for what is
    brighter, BT.2020 → BT.709 primaries, display gamma. Read as plain SDR, an HDR clip looks grey and washed out."""
    path = os.path.join(CACHE, f"{kind}_to_sdr_v2.cube")
    if os.path.exists(path): return path
    import numpy as np
    n = 33; v = np.linspace(0, 1, n); b, g, r = np.meshgrid(v, v, v, indexing="ij"); x = np.stack([r, g, b], -1).reshape(-1, 3)
    if kind == "hlg":
        a, bb, c = 0.17883277, 0.28466892, 0.55991073
        e = np.where(x <= 0.5, x * x / 3, (np.exp((x - c) / a) + bb) / 12)
        y = e @ [0.2627, 0.6780, 0.0593]; lin = e * np.maximum(y, 1e-6)[:, None] ** 0.2 * 1000 / 260
    else:
        p = np.maximum(x, 0) ** (1 / 78.84375); lin = (np.maximum(p - 0.8359375, 0) / (18.8515625 - 18.6875 * p)) ** (1 / 0.1593017578125) * 10000 / 260
    m = np.array([[1.6605, -0.5876, -0.0728], [-0.1246, 1.1329, -0.0083], [-0.0182, -0.1006, 1.1187]]); lin = np.maximum(lin @ m.T, 0)
    pk = lin.max(1, keepdims=True); k = 0.66; t = np.where(pk > k, k + (1 - k) * (1 - np.exp(-(pk - k) / (1 - k) * 0.8)), pk)  # the shoulder keeps the hue
    out = np.clip(lin * t / np.maximum(pk, 1e-6), 0, 1) ** (1 / 2.2)
    os.makedirs(CACHE, exist_ok=True); tmp = f"{path}.{os.getpid()}.{threading.get_ident()}"
    with open(tmp, "w") as f: f.write(f"LUT_3D_SIZE {n}\n" + "\n".join("%.6f %.6f %.6f" % tuple(q) for q in out) + "\n")
    os.replace(tmp, path); return path


def sdr_vf(src):
    """Filters to put after a clip's scale=… so its pixels are ordinary SDR: "" for a clip that already is."""
    k = hdr(src)
    return f",scale=in_color_matrix=bt2020:out_range=pc,format=gbrp10le,lut3d=file='{hdr_lut(k)}':interp=tetrahedral" if k else ""


def resolve(base, p):
    p = os.path.expanduser(p)
    return p if os.path.isabs(p) else os.path.normpath(os.path.join(base, p))


_yunet = {}


def detect_faces(rgb, score=0.75):
    """Face boxes [x, y, w, h] in an RGB uint8 array (YuNet, lib/models, MIT)."""
    import cv2, numpy as np
    h, w = rgb.shape[:2]
    key = (w, h)
    if key not in _yunet:
        m = os.path.join(SKILL, "lib", "models", "face_detection_yunet_2023mar.onnx")
        _yunet[key] = cv2.FaceDetectorYN.create(m, "", (w, h), score, 0.3, 50)
    _, f = _yunet[key].detect(cv2.cvtColor(np.ascontiguousarray(rgb), cv2.COLOR_RGB2BGR))
    return [] if f is None else [[int(v) for v in r[:4]] for r in f]
