# 성야물어 (聖夜物語 ANEARTH FANTASY STORIES) 한글 패치

PC엔진 슈퍼 CD-ROM² 게임 『성야물어』(Hudson Soft, 1995, HCD5071) 일본판용 비공식 한글 패치다.
번역·도구 작업에는 Claude·Codex를 활용했다.

- 대상: 에뮬레이터(RetroArch — Beetle PCE / Beetle PCE FAST / Geargrafx 코어). **실기는 지원하지 않는다.**
- 이 저장소는 원본 게임 이미지(ISO/CUE)를 포함하지 않는다. 본인이 가진 원본에 xdelta 패치를 적용해 쓴다.

## 한글화 범위

- 모든 대사(프롤로그·필드·이벤트), 화자 이름, 메뉴·상점·아이템·마법 설명, 전투 메시지
- 이름 입력 화면(한글 음절 그리드), 세이브/로드 화면, 장 사이 내레이션 그림 글자, 엔딩 크레딧
- 글꼴: [갈무리(Galmuri)](https://github.com/quiple/galmuri) 11 — SIL OFL 1.1 (`font/Galmuri-LICENSE.txt`)
- 메뉴의 영어 라벨(STATUS·HIT POINT·MAGIC POWER·TIME 등, 원본부터 영어)도 한글로 바꿨다. HP·Exp 처럼 아주 작은 표기와
  그래픽(타이틀 로고, 지도 지명 라벨)은 원본 그대로 둔다.
- 주인공 이름: 흔한 이름 음절 78자(가 강 건 경 … 현 호 훈 희) + A–Z, 최대 8글자. 대사·내레이션의 `은(는)`·`이(가)`·
  `을(를)`·`과(와)`·`아(야)` 는 이름 끝 받침에 따라 자동으로 고른다.
- 세이브 호환: 2026-12-12 빌드부터 이름 글자 코드가 바뀌어, 그 전 빌드로 만든 세이브의 주인공 이름은 다른 글자로 보인다.

## 패치 적용

1. 원본 준비: `Seiya_Monogatari_-_Anearth_Fantasy_Stories_(NTSC-J)_[HCD5071].iso` (702,490,656 바이트, 단일 BIN + CUE)
2. xdelta 도구로 적용(예: [xdelta3](https://github.com/jmacd/xdelta) 또는 Delta Patcher):

   ```sh
   xdelta3 -d -s "원본.iso" patch/seiya_kor.xdelta seiya_kor.iso
   ```

3. `patch/seiya_kor.cue` 를 결과 `seiya_kor.iso` 와 같은 폴더에 둔다(원본 cue는 파일 이름이 달라 그대로는 못 쓴다).
4. RetroArch에서 `seiya_kor.cue` 를 연다. PC엔진 CD 바이오스(`syscard3.pce`)는 각 코어 안내대로 system 폴더에 둔다.

적용 결과 검증: `md5 seiya_kor.iso` 가 `patch/seiya_kor.md5` 와 같아야 한다(원본은 `patch/original.md5`).

## 직접 빌드

```sh
python3 -m venv .venv && .venv/bin/pip install numpy pillow
mkdir -p original && cp <원본.iso> original/seiya.iso && cp <원본.cue> original/seiya.cue   # cue 안 FILE 이름은 "seiya.iso" 로
sh tools/mkpatch.sh   # 빌드(output/seiya_kor.iso·.cue) + patch/seiya_kor.xdelta(+cue, md5). macOS 기준(cp -c)
# 이미지만 만들 때: .venv/bin/python tools/build.py
```

번역문은 `trans/ko/*.json`(대사 팩), `trans/str/ko/*.json`(메뉴·이름·세이브 화면·내레이션·크레딧), `trans/battle/ko.json`(전투 메시지)에 있다.
구조와 해킹 내용은 `docs/DESIGN.md` 참고.
