# 내 Claude로 시작하기

클립과 주제 한 줄을 주면 Claude가 쇼츠를 만들고, 고칠 수 있는 편집 화면을 **내 계정에** 만들어 줍니다. 영상도 편집 화면도 내 것이고,
이 레포를 만든 사람에게는 보이지 않습니다. 쓰는 만큼 내 Claude 사용량에서 나갑니다.

**필요한 것:** Claude Pro 이상 요금제(앱에 Code 탭이 있어야 합니다), GitHub 계정(무료). 이 레포는 비공개라 레포 주인의 초대도 받아야 합니다.

## 1. 처음 한 번만: 환경 만들기

목소리와 음악 모델은 huggingface.co 와 pytorch.org 에서 받는데, 기본 환경은 이 두 곳을 막습니다.

1. GitHub에 로그인해 https://github.com/ai-skill-book/vlog-shorts/invitations 에서 초대를 **수락**합니다(메일로도 옵니다).
   그다음 https://claude.ai/code 를 열고, 안내대로 **초대받은 그 GitHub 계정**을 연결합니다.
2. 메시지 칸 아래 첫 번째 버튼 → **New environment**. 이름은 `쇼츠`.
3. **Network access** → **Limited** → **Allowed domains**에 아래를 한 줄에 하나씩 붙여 넣습니다. **Allow package managers**는 켜 둡니다.
   ```text
   huggingface.co
   *.hf.co
   *.pytorch.org
   drive.google.com
   drive.usercontent.google.com
   ```
   (아래 두 줄은 영상을 구글 드라이브로 줄 때만 필요합니다.)
4. **Add environment**. **Setup script** 칸은 비워 둡니다. 필요한 프로그램은 Claude가 시작할 때 알아서 설치합니다(1~2분).

## 2. 만들 때마다

1. 이 링크를 엽니다. 레포와 부탁할 말이 채워져 있습니다:
   https://claude.ai/code/new?repo=ai-skill-book/vlog-shorts&q=vlog-shorts%20%EC%8A%A4%ED%82%AC%EB%A1%9C%20%EB%82%B4%20%EC%98%81%EC%83%81%EC%9D%84%20%EC%87%BC%EC%B8%A0%EB%A1%9C%20%EB%A7%8C%EB%93%A4%EC%96%B4%EC%A4%98.%20%EB%8B%A4%20%EB%90%98%EB%A9%B4%20%EB%82%B4%20%EC%98%81%EC%83%81%EC%9D%84%20%EB%84%A3%EC%9D%80%20%ED%8E%B8%EC%A7%91%20%ED%99%94%EB%A9%B4%EC%9D%84%20%EB%82%B4%20%EB%B9%84%EA%B3%B5%EA%B0%9C%20%EC%95%84%ED%8B%B0%ED%8C%A9%ED%8A%B8%EB%A1%9C%20%EB%A7%8C%EB%93%A4%EC%96%B4%EC%A4%98.%20%EC%A3%BC%EC%A0%9C%3A%20
2. 환경이 `쇼츠`인지 보고, 끝에 주제를 한 줄 적습니다. 예: `비 오는 날 동네 빵집 도장 깨기`
3. 영상을 붙입니다. 몇 개면 그대로 첨부하고, 많거나 크면 구글 드라이브 폴더에 올려 **링크가 있는 모든 사용자**로 바꾼 뒤 링크를 적습니다.
   영상이 다 되면 Claude가 알려 주니 폴더를 다시 비공개로 돌리세요.
4. 보냅니다. 영상과 편집 화면이 나올 때까지 시간이 걸리니 다른 일을 하고 오셔도 됩니다.

## 3. 고칠 때

편집 화면에서 고르거나 말로 적고 **적용하기 → Claude에게 보내기**. 반응이 없으면 그 대화에 `적용해줘`라고 쓰면 됩니다.

## 안 될 때

| 이렇게 나오면 | 이렇게 |
|---|---|
| Claude가 `BLOCKED huggingface.co`라고 함 | 1-3의 주소가 빠졌습니다. 환경 설정에 넣고 **새 세션**을 엽니다 |
| 레포 목록에 vlog-shorts가 없음 | 초대를 수락했는지, 초대받은 계정으로 연결했는지 봅니다. 그래도 없으면 **레포 주인**이 https://github.com/organizations/ai-skill-book/settings/installations 에서 Claude 앱이 이 레포를 볼 수 있게 되어 있는지 확인합니다 |
| 목소리가 딱딱하고 기계 같음 | 준비가 덜 끝난 것입니다. "`setup.sh --all` 다시 돌려줘"라고 씁니다 |
| 편집 화면 링크가 안 나옴 | "편집 화면을 아티팩트로 만들어줘"라고 씁니다 |

---

## For the Claude that gets this request

- Run `bash .claude/skills/vlog-shorts/scripts/setup.sh --all` first, in the background (about a minute; a few seconds when everything is there). If it says
  `BLOCKED`, stop and give the person step 1-3 above in their language: without those hosts there is no voice, no speech recognition and no music.
- Work in `work/<name>/` (git-ignored). **A person's film is not a change to this repository:** no commit, no branch, no push, no pull request, whatever
  the repository's own rules say about finishing work with one. Their clips, words and film go nowhere but their own private artifact.
- Then `SKILL.md`'s workflow, and `references/EDITOR.md` for the page. The prefilled request already asks for their footage on their private page; if the
  person wrote their own words without that, ask before uploading.
- Music and voices each use every core: never at the same time.
