# 성야물어 한글 패치

<p align="center"><img src="docs/screenshots/title.png" width="480" alt="성야물어 타이틀"></p>

PC엔진 슈퍼 CD-ROM² RPG 『성야물어(聖夜物語) ANEARTH FANTASY STORIES』(Hudson Soft, 1995, HCD5071) 일본판에 쓰는
**비공식 한글 패치**입니다. 대사부터 메뉴, 전투 메시지, 엔딩 크레딧까지 모두 한국어로 옮겼습니다.

**[⬇ 최신 패치 받기 (Releases)](https://github.com/hada0127/seiya-monogatari-kor/releases/latest)**

> 게임 이미지는 들어 있지 않습니다. 본인이 가진 일본판 원본에 패치를 적용해서 쓰세요.
> 팬 번역이며 원작 권리자와는 관계없습니다. 번역·도구 작업에는 Claude·Codex를 활용했습니다.

## 이런 화면으로 바뀝니다

| | |
|---|---|
| ![프롤로그 대사](docs/screenshots/dialogue_mashu.png) | ![프롤로그 대사](docs/screenshots/dialogue_linda.png) |
| 프롤로그 대사 | 원문 분위기를 살린 말투 |
| ![여관 대사](docs/screenshots/dialogue_inn.png) | ![프롤로그 대사](docs/screenshots/dialogue_yuki.png) |
| 필드 대사 | 화자 이름도 한글 |
| ![장 내레이션](docs/screenshots/chapter_narration.png) | ![장 내레이션 - 이름](docs/screenshots/chapter_narration_name.png) |
| 장이 끝날 때 나오는 그림 내레이션 | 내가 지은 이름(민준)이 들어간 내레이션 |

### 주인공 이름을 한글로

<img src="docs/screenshots/name_entry.png" width="480" alt="이름 입력 화면">

- 흔한 이름 음절 **78자** + 영문 A–Z 중에서 골라 **최대 8글자**까지 지을 수 있습니다.
  - 가 강 건 경 고 구 기 나 노 니 다 도 동 라 란 레 렌 로 루 르 리 린 마 미 민 베 별 빈 상 서 선 성 세 소 수 스 슬 승
    시 신 아 안 엘 연 영 예 오 올 우 원 유 윤 율 은 이 인 재 정 제 조 주 준 지 진 찬 채 카 크 키 태 트 하 한 해 현 호 훈 희
- 대사 속 `은/는`, `이/가`, `을/를`, `과/와`, `아/야` 는 이름 끝 글자의 받침에 맞춰 **자동으로** 바뀝니다.
  (예: 세리아**는** / 민준**은**, 세리아**를** / 민준**을**)
- 아무 글자나 조합하는 방식은 아닙니다. 게임 구조상 미리 그려 둔 음절만 쓸 수 있습니다.

### 메뉴

| | |
|---|---|
| ![상태](docs/screenshots/menu_status.png) | ![장비](docs/screenshots/menu_equip.png) |
| 상태 | 장비 |
| ![마법](docs/screenshots/menu_magic.png) | ![보물](docs/screenshots/menu_treasure.png) |
| 마법 | 보물 |
| ![불러오기](docs/screenshots/menu_load.png) | ![엔딩 크레딧](docs/screenshots/ending_credits.png) |
| 세이브/로드 | 엔딩 크레딧 |

## 한글화 범위

- 모든 대사(프롤로그·필드·이벤트)와 화자 이름
- 메뉴·상점·아이템·마법 이름과 설명, 전투 메시지
- 이름 입력 화면, 세이브/로드 화면, 장 사이 그림 내레이션, 엔딩 크레딧
- 원본부터 영어였던 메뉴 라벨(STATUS·MAGIC POWER·TIME 등)도 한글로 바꿨습니다.
- 그대로 둔 것: HP·Exp 같은 아주 작은 표기, 타이틀 로고, 지도의 지명 그림

## 패치하는 법

### 1. 준비물

- 일본판 원본 이미지: `Seiya_Monogatari_-_Anearth_Fantasy_Stories_(NTSC-J)_[HCD5071].iso`
  (BIN 한 개 + CUE 형식, 702,490,656 바이트, MD5 `221034ade11371eee05f775fecb46b9a`)
- [Releases](https://github.com/hada0127/seiya-monogatari-kor/releases/latest) 에서 받은 `.xdelta` 파일과 `seiya_kor.cue`

### 2. 패치 적용 (셋 중 편한 방법)

- **웹에서 (설치 없음)**: [Rom Patcher JS](https://www.marcrobledo.com/RomPatcher.js/) 에서 원본 iso 와 `.xdelta` 를 넣고
  **Apply patch**. 원본이 700MB 가까이 되어 브라우저에 따라 시간이 걸릴 수 있습니다.
- **윈도우 프로그램**: [Delta Patcher](https://github.com/marco-calautti/DeltaPatcher/releases)
- **명령줄**:

  ```sh
  xdelta3 -d -s "원본.iso" seiya_kor_2026-12-25-2.xdelta seiya_kor.iso
  ```

결과 파일 이름을 **`seiya_kor.iso`** 로 맞추고, 받은 `seiya_kor.cue` 를 같은 폴더에 둡니다.
(원본 cue 는 안에 적힌 파일 이름이 달라서 그대로는 못 씁니다.)

### 3. 실행

1. RetroArch 에 PC엔진 CD 코어(**Beetle PCE**, **Beetle PCE FAST**, **Geargrafx** 중 하나)를 설치합니다.
2. PC엔진 CD 바이오스(`syscard3.pce`)를 RetroArch 의 `system` 폴더에 넣습니다.
3. `seiya_kor.cue` 를 엽니다.

> **실기(실제 PC엔진)는 지원하지 않습니다.** 에뮬레이터 전용입니다.

### 잘 됐는지 확인하기

패치 결과 `seiya_kor.iso` 의 MD5 가 `3e72080bffd5bd4eb72a4bcab7006407` 이면 정상입니다.
다르면 원본 이미지가 다른 판(덤프)일 가능성이 큽니다.

## 2026-12-25 판에서 고친 것

- 초반 교회에 다녀온 뒤 여관 지하실에서 "성스러운 빛" 대화가 끝나면 화면 아래 보라색 선이 생기고 멈추던 문제
  (같은 원인으로 이벤트 뒤 장면이 바뀔 때 멈출 수 있던 다른 곳들도 함께)
- 상점 목록에서 이름·가격 줄이 어긋나던 문제
- 대사가 창을 넘쳐 화자 이름이 사라지거나, 빈 줄이 끼거나, 낱말이 줄 끝에서 잘리고 띄어쓰기가 빠지던 문제(대사 전체 재배치)
- 배경음악이 바뀐 뒤 일부 글자가 깨지던 문제
- (2차, 2026-12-25-2) 대사 끝에 다음 화자 이름이 붙어 나오던 문제, 선택지 두 개가 한 줄에 섞이던 메뉴 6곳

예전 판으로 만든 **상태 저장(스테이트)** 은 쓰지 말고, 게임을 새로 켜서 게임 안 세이브로 이어 하세요.

## 자주 묻는 것

- **예전 패치로 하던 세이브가 있어요.** 2026-12-12 빌드부터 이름 글자 코드가 바뀌어, 그 전 빌드의 세이브는
  주인공 이름이 다른 글자로 보입니다. 진행 내용은 그대로입니다.
- **이름에 원하는 글자가 없어요.** 미리 그려 둔 78음절만 쓸 수 있습니다. 메뉴·전투에 쓰는 작은 글꼴 칸이 거의 다 차서
  더 늘리기는 어렵습니다.
- **이름 뒤에 한 칸이 비어요.** 글자 수가 홀수인 이름 뒤에 한 칸이 생기는 것(예: `세리아 !`)은 원작 엔진도 똑같이
  그렇게 나옵니다.

## 글꼴

[갈무리(Galmuri)](https://github.com/quiple/galmuri) — SIL OFL 1.1 (`font/Galmuri-LICENSE.txt`)

---

## 개발자용: 직접 빌드

```sh
python3 -m venv .venv && .venv/bin/pip install numpy pillow
mkdir -p original && cp <원본.iso> original/seiya.iso && cp <원본.cue> original/seiya.cue   # cue 안 FILE 이름은 "seiya.iso" 로
sh tools/mkpatch.sh   # 빌드(output/seiya_kor.iso·.cue) + patch/seiya_kor.xdelta(+cue, md5)
# 이미지만 만들 때: .venv/bin/python tools/build.py
```

- 번역문: `trans/ko/*.json`(대사), `trans/str/ko/*.json`(메뉴·이름·세이브 화면·내레이션·크레딧), `trans/battle/ko.json`(전투 메시지)
- 이름 음절 목록: `tools/namegrid.py` 의 `GRID` 를 바꾸면 이름 입력 화면과 모든 이름 글꼴이 함께 바뀝니다.
  `trans/onebyte.txt` 는 이름 음절 30자가 맨 앞에 와야 합니다.
- 구조와 해킹 내용: `docs/DESIGN.md`
- 저장소의 `patch/seiya_kor.xdelta` 는 릴리스 파일과 같은 패치입니다(MD5 `patch/seiya_kor.md5`, 원본 `patch/original.md5`).
