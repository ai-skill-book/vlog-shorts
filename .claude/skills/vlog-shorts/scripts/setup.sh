#!/usr/bin/env bash
# Everything vlog-shorts needs (CPU, free). No option: the pip packages; Supertonic 3 (~250 MB) and Whisper small (~460 MB) download on first use.
#   --all     what a real film and the editor page need: --voices + --ace, every model fetched now, side by side. About 14 GB,
#             70 s on a new cloud machine: run it at the start of a session (references/START.md), not as the environment's setup script
#   --check   only say which hosts this network lets through; installs nothing
#   --voices  the designed voices (engine "qwen3", lib/presets.json): Qwen3-TTS (Apache-2.0) in its own venv
#             ~/.cache/vlog-shorts/qwen-venv (Python 3.12, torch 2.8 CPU; it pins its own transformers) — ~1.5 GB of
#             packages, and on first use 1.7B VoiceDesign + 0.6B Base (~6.7 GB) into the Hugging Face cache; ~4 GB RAM.
#             qwen-tts is pinned (0.1.1, the version the presets were designed with: a seeded take can change with it)
#   --ace     ACE-Step 1.5, whole tunes with a melody (ace_music.py): acestep.cpp built for the CPU (needs git, cmake, a C++
#             compiler, libopenblas-dev — added by apt when this runs as root) + 5.6 GB of models in ~/.cache/vlog-shorts/acestep
#   --music   Magenta RT 2 (music_gen.py / engine "mrt2"): ~1.2 GB download + ~1 GB rewritten graphs on first run
#   --ears    voice_profile.py / voice_design.py measuring: Demucs (voices out of music), SpeechBrain ECAPA (who speaks),
#             librosa (pitch / pace) — torch CPU in the main Python
# Everything it says is also kept in ~/.cache/vlog-shorts/setup.log (a run in the background, or before a session, is seen by nobody).
set -eo pipefail
LOG="$HOME/.cache/vlog-shorts/setup.log"
if [ "$1" != --check ] && mkdir -p "${LOG%/*}" 2>/dev/null; then
  exec > >(tee -a "$LOG") 2>&1
  echo "== $(date -u +%FT%TZ)  setup.sh $*  in $PWD  proxy ${HTTPS_PROXY:-${https_proxy:-none}}  ca ${SSL_CERT_FILE:-${CURL_CA_BUNDLE:-system}}" | sed -E 's#://[^@/ ]*@#://#g'
fi

apt_add() { # package… — only where that is possible without asking anyone
  command -v apt-get >/dev/null && [ "$(id -u)" = 0 ] || return 1
  export DEBIAN_FRONTEND=noninteractive
  apt-get install -y -qq "$@" >/dev/null 2>&1 || { apt-get update -qq >/dev/null 2>&1; apt-get install -y -qq "$@" >/dev/null 2>&1; }
}

# A network that blocks a host fails deep inside a download with a message about something else: ask first, name the host.
reach() { # name-to-allow url need
  local why; why=$(curl -sSL -o /dev/null -m 25 -r 0-0 "$2" 2>&1) && return 0
  echo "BLOCKED  $1  ($3) — $why"; return 1
}
hosts() {
  local bad=0
  command -v curl >/dev/null || return 0
  reach "huggingface.co and *.hf.co" https://huggingface.co/Systran/faster-whisper-small/resolve/main/model.bin "every voice, speech recognition and the music model" || bad=1
  if [ $bad = 0 ]; then reach "*.hf.co" https://cas-server.xethub.hf.co/ "large model files" || bad=1; fi
  if [ "$1" != base ]; then
    { reach "*.pytorch.org" https://download.pytorch.org/whl/cpu/torch/ "the designed voices" \
      && reach "*.pytorch.org" https://download-r2.pytorch.org/ "the designed voices"; } || bad=1
  fi
  return $bad
}
blocked() {
  echo "This network does not let the models through. In a cloud session: the environment's settings → Network access → Limited →"
  echo "Allowed domains, one per line:  huggingface.co  *.hf.co  *.pytorch.org   (clips from Google Drive: drive.google.com  drive.usercontent.google.com)"
  echo "then a new session. Step by step, in Korean: .claude/skills/vlog-shorts/references/START.md"
}

base() {
  python3 -m pip install -q supertonic faster-whisper soundfile numpy scipy pillow fonttools opencv-python-headless onnxruntime huggingface_hub
  command -v ffmpeg >/dev/null || apt_add ffmpeg || { echo "ffmpeg is required (apt-get install -y ffmpeg / brew install ffmpeg)"; exit 1; }
}

base_models() {
  python3 - <<'PY'
from supertonic import TTS
from faster_whisper import download_model
TTS(model="supertonic-3"); download_model("small")
PY
  echo "Supertonic 3 and Whisper small: here"
}

voices() {
  local V="${VLOG_QWEN_VENV:-$HOME/.cache/vlog-shorts/qwen-venv}" PY
  # a python in the folder is not enough: an install that was cut off leaves one with nothing in it
  if ! "$V/bin/python" -c "import importlib.util as u, sys; sys.exit(any(u.find_spec(m) is None for m in ('torch', 'torchaudio', 'qwen_tts', 'soundfile')))" 2>/dev/null; then
    if [ -n "$(ls -A "$V" 2>/dev/null)" ] && [ "$V" != "$HOME/.cache/vlog-shorts/qwen-venv" ] && [ ! -e "$V/.vlog-shorts" ]; then
      echo "VLOG_QWEN_VENV=$V is not an environment this script made, and it lacks torch, torchaudio, qwen_tts or soundfile. It was left as it is."
      echo "Point VLOG_QWEN_VENV at a new folder, or unset it to use ~/.cache/vlog-shorts/qwen-venv"; return 1
    fi
    rm -rf "$V"
    if command -v uv >/dev/null; then
      uv venv -q -p 3.12 "$V"; touch "$V/.vlog-shorts"
      VIRTUAL_ENV="$V" uv pip install -q --torch-backend cpu "torch==2.8.*" "torchaudio==2.8.*" "qwen-tts==0.1.1" soundfile || { rm -rf "$V"; return 1; }
    else
      PY=$(command -v python3.12 || true)
      [ -n "$PY" ] || { echo "--voices needs uv (https://docs.astral.sh/uv/) or python3.12"; return 1; }
      "$PY" -m venv "$V"; touch "$V/.vlog-shorts"
      { "$V/bin/pip" install -q --index-url https://download.pytorch.org/whl/cpu "torch==2.8.*" "torchaudio==2.8.*" \
        && "$V/bin/pip" install -q "qwen-tts==0.1.1" soundfile; } || { rm -rf "$V"; return 1; }
    fi
  fi
  python3 -m pip install -q librosa  # measures a new take: another CPU can make another voice of the same seed (tts.check_ref)
  echo "designed voices: $V"
}

voice_models() {
  python3 - <<'PY'
from huggingface_hub import snapshot_download as d
for r in ("Qwen/Qwen3-TTS-12Hz-1.7B-VoiceDesign", "Qwen/Qwen3-TTS-12Hz-0.6B-Base"): d(r)
PY
  echo "designed voices: models here"
}

ace_build() {
  local A="$1"
  [ -x "$A/acestep.cpp/build/ace-synth" ] && [ -x "$A/acestep.cpp/build/ace-lm" ] && return 0
  if command -v dpkg >/dev/null && ! dpkg -s libopenblas-dev >/dev/null 2>&1; then apt_add libopenblas-dev || true; fi
  [ -d "$A/acestep.cpp" ] || git clone -q https://github.com/ServeurpersoCom/acestep.cpp "$A/acestep.cpp"
  (cd "$A/acestep.cpp" && git checkout -q dea01b490beb0a58dfd6d4b8d37bfb8392236176 && git submodule update -q --init --recursive --depth 1 \
    && bash buildcpu.sh >"$A/build.log" 2>&1) || { tail -n 12 "$A/build.log" 2>/dev/null; echo "acestep.cpp did not build — 'BLAS not found' means: apt-get install -y libopenblas-dev"; return 1; }
}

ace_models() {
  python3 - "$1" <<'PY'
import sys
from huggingface_hub import hf_hub_download as d
for f in ('vae-BF16.gguf', 'Qwen3-Embedding-0.6B-Q8_0.gguf', 'acestep-v15-turbo-Q8_0.gguf', 'acestep-5Hz-lm-1.7B-Q8_0.gguf'): d('Serveurperso/ACE-Step-1.5-GGUF', f, local_dir=sys.argv[1])
PY
}

A="${ACESTEP_HOME:-$HOME/.cache/vlog-shorts/acestep}"

if [ "$1" = --check ]; then
  if hosts all; then echo "network: every host is reachable"; else blocked; exit 1; fi
  exit 0
fi

if [ "$1" = --ace-build ]; then ace_build "$A"; exit; fi  # ace_music.py, on another CPU: what is on the disk is enough, no network

case " $* " in
  *" --all "*|*" --voices "*) hosts all || { blocked; exit 1; } ;;
  *" --ace "*) hosts base || { blocked; exit 1; } ;;  # no PyTorch in it
  *) hosts base || { blocked; echo "(going on with the pip packages: no voice, no speech recognition until then)"; } ;;
esac
base

for arg in "$@"; do
  case "$arg" in
    --all)
      mkdir -p "$A"; L="$(mktemp -d)"; names=(); pids=()
      go() { names+=("$1"); ("${@:2}") >"$L/$1.log" 2>&1 & pids+=($!); }
      go speech base_models; go voices voices; go voice-models voice_models; go music-build ace_build "$A"; go music-models ace_models "$A"
      bad=0
      for i in "${!pids[@]}"; do
        if wait "${pids[$i]}"; then echo "ok      ${names[$i]}"; else bad=1; echo "FAILED  ${names[$i]}"; tail -n 8 "$L/${names[$i]}.log"; fi
      done
      rm -rf "$L"
      [ $bad = 0 ] || { echo "vlog-shorts: not everything is here — run it again, what worked is kept"; exit 1; } ;;
    --music) python3 -m pip install -q sentencepiece huggingface_hub onnx ;;
    --voices) voices ;;
    --ace) mkdir -p "$A"; ace_build "$A"; ace_models "$A"; echo "ACE-Step: $A" ;;
    --ears) python3 -m pip install -q --extra-index-url https://download.pytorch.org/whl/cpu torch torchaudio demucs speechbrain librosa ;;
    *) echo "unknown option $arg"; exit 1 ;;
  esac
done
echo "vlog-shorts: ready"
