# Good Tools Kit

[한국어](README.md) | [English](README.en.md)

[![HACS Validate](https://github.com/redchupa/ha_good_kit/actions/workflows/hacs.yml/badge.svg)](https://github.com/redchupa/ha_good_kit/actions/workflows/hacs.yml)
[![Hassfest](https://github.com/redchupa/ha_good_kit/actions/workflows/hassfest.yml/badge.svg)](https://github.com/redchupa/ha_good_kit/actions/workflows/hassfest.yml)
[![Tests](https://github.com/redchupa/ha_good_kit/actions/workflows/test.yml/badge.svg)](https://github.com/redchupa/ha_good_kit/actions/workflows/test.yml)
[![Release](https://img.shields.io/github/v/release/redchupa/ha_good_kit?label=release)](https://github.com/redchupa/ha_good_kit/releases)
[![License](https://img.shields.io/github/license/redchupa/ha_good_kit)](LICENSE)

PDF 합치기, 사진 용량 줄이기, 단위 계산, 가족끼리 메모 주고받기 같은 일을 할 때마다 검색해서 이 사이트 저 사이트 들어가는 게 번거로워서 만들었습니다.

Home Assistant 왼쪽 메뉴에 "Good Tools Kit"이 하나 생기고, 거기서 50가지 넘는 도구를 바로 쓸 수 있습니다. 따로 애드온을 깔 필요도 없고, 휴대폰 HA 앱에서도 똑같이 열립니다. 파일을 다루는 도구는 대부분 내 기기 안에서 처리되기 때문에 사진이나 문서가 바깥 서버로 올라가지 않습니다.

[![Open your Home Assistant instance and open a repository inside the Home Assistant Community Store.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=redchupa&repository=ha_good_kit&category=integration)

## 이런 걸 할 수 있어요

### 집에서 자주 쓰는 것

- **가족 공유 클립보드**: PC에서 복사한 링크를 휴대폰에서 바로 열 수 있습니다. 장보기 목록이나 와이파이 비밀번호처럼 자주 보는 건 고정해 두면 됩니다. 메모를 지정한 휴대폰으로 알림 보내기도 됩니다.
- **PDF 합치기 / 나누기**: 여러 PDF를 하나로 묶거나 필요한 페이지만 뽑아냅니다. 사진 여러 장을 PDF 한 파일로 만들 수도 있습니다.
- **파일 변환기**: PDF를 JPG나 PNG 사진으로 바꾸고, 사진 형식이나 크기도 바꿉니다.
- **사진 줄이기 / 위치정보 지우기**: 용량이 커서 안 올라가는 사진을 줄이고, 사진에 몰래 들어 있는 촬영 위치 정보를 지워줍니다.
- **단위 · 평수 · 날짜 계산기**: 평과 제곱미터 바꾸기, 온도나 무게 단위 바꾸기, 디데이와 만 나이 계산.
- **환율 계산기**: 15개 나라 돈을 한 번에 바꿔 봅니다. 환율은 직접 고쳐 넣을 수 있습니다.
- **글자수 세기**: 공백 포함, 공백 빼고 글자수를 바로 보여줍니다. 자기소개서 쓸 때 편합니다.
- **한영타 변환기**: 한글로 친다는 게 영어로 쳐진 글(dkssud)을 한글(안녕)로 되돌려줍니다.
- **바코드 · QR 만들기 / 읽기**: 와이파이 QR을 만들어 손님에게 보여주거나, 사진 속 QR을 읽을 수 있습니다.
- **말을 글로, 글을 말로**: 마이크에 대고 말하면 받아 적어주고, 적어 둔 글은 소리 내서 읽어줍니다.
- **화면 손전등**: 화면을 밝은 조명으로 바꿉니다. 색 바꾸기와 SOS 깜빡임도 있습니다.
- **자막 변환기**: SMI와 SRT 자막을 서로 바꾸고, 싱크가 안 맞으면 시간을 앞뒤로 당겨줍니다.
- **원주소 확인**: bit.ly 같은 짧은 주소가 실제로 어디로 가는지 누르기 전에 확인합니다.
- **RSS 뷰어**: 자주 보는 블로그나 뉴스 피드를 모아 두고 광고 없이 깔끔하게 읽습니다.
- **우편번호 찾기, 특수문자표, 이메일(.eml) 파일 열어보기**도 있습니다.

### Home Assistant 쓰는 분들께

- **YAML 검사기**: 설정 파일에 들여쓰기나 문법이 틀린 곳이 있는지 재시작 전에 확인합니다.
- **크론 시뮬레이터**: `0 7 * * 1-5` 같은 표현이 "평일 아침 7시"라는 뜻인지 한국어로 풀어주고, 다음 실행 시각 5번을 미리 보여줍니다.
- **템플릿 모음**: 자주 쓰는 템플릿을 눌러서 복사하고, 내 HA에서 결과를 바로 확인할 수 있습니다.
- **핑 · 포트 점검 · 원격 켜기(WoL)**: 공유기나 NAS가 살아 있는지 보고, 꺼진 PC를 원격으로 켭니다.
- **엔티티 검색**: 기기가 많아도 이름으로 금방 찾을 수 있습니다.

### 개발이나 웹 작업할 때

JSON 보기 좋게 펼치기, 코드 정리와 압축, 두 글 비교하기, 정규식 테스트, Base64·URL 인코딩, JWT 풀어보기, UUID 만들기, 시간값(타임스탬프) 바꾸기, 색상 코드 변환, 파비콘 만들기, SSL 인증서 만료일 확인, 내 공인 IP와 DNS 조회, 비밀번호 생성과 암호화, 파일 체크섬 확인 등 웹 개발할 때 자주 찾는 도구가 거의 다 들어 있습니다.

### 심심할 때

- **사다리타기**: 오늘 커피 누가 살지 정할 때.
- **점심 메뉴 룰렛**: 메뉴는 마음대로 고쳐 넣을 수 있습니다.
- **반응속도 테스트, 로또 번호 뽑기, 매직아이 만들기, 움짤(GIF) 만들기, 아스키아트**도 있습니다.

자주 쓰는 도구는 즐겨찾기에 올려두면 맨 위에 뜹니다. 화면 색 테마는 15가지 중에 고를 수 있고, 한국어와 영어를 포함해 10개 언어로 볼 수 있습니다.

## 설치하기

1. 위에 있는 HACS 버튼을 누릅니다. 버튼이 안 되면 HACS에서 사용자 지정 저장소로 `https://github.com/redchupa/ha_good_kit`를 추가하고, 종류는 Integration으로 고르면 됩니다.
2. 다운로드한 뒤 Home Assistant를 재시작합니다.
3. 설정 → 기기 및 서비스 → 통합 추가에서 `Good Tools Kit`을 찾아 추가합니다.
4. 왼쪽 메뉴에 Good Tools Kit이 생기면 끝입니다.

옵션에서 바꿀 수 있는 것도 몇 가지 있습니다.

- 메모 알림을 받을 휴대폰. HA에 등록된 알림 대상 중에서 고르면 되고, 비워 두면 알림은 꺼집니다.
- 핑, 포트 점검, 원격 켜기, 템플릿 확인 기능. 처음엔 켜져 있고 HA 관리자 계정만 쓸 수 있습니다. 필요 없으면 꺼도 됩니다.
- 인터넷에 접속하는 도구들(짧은 주소 확인, RSS, SSL 확인, 환율 등)도 따로 끌 수 있습니다. 이 중 입력한 주소를 HA가 대신 열어 보는 도구(짧은 주소 확인, DNS 조회, HTML 보기, RSS, SSL 확인)는 HA 관리자 계정만 쓸 수 있습니다.

HACS 없이 직접 설치하려면 [릴리스 페이지](https://github.com/redchupa/ha_good_kit/releases)에서 `ha_good_kit.zip`을 받아 `config/custom_components/ha_good_kit/` 폴더에 풀어 주세요. 저장소 코드를 그대로 받으면 화면 파일이 빠져 있어서 동작하지 않습니다.

설치하면 공유 클립보드 메모 수와 저장된 RSS 피드 수를 보여주는 센서 두 개가 같이 생깁니다. 대시보드에 올려두거나 자동화에 써도 됩니다.

## 안심하고 쓰셔도 되는 이유

- PDF, 사진, 자막 같은 파일 작업은 브라우저 안에서 처리합니다. 파일이 외부로 나가지 않습니다.
- 화면은 외부 스크립트를 불러오지 않습니다. 우편번호 찾기도 공식 사이트를 새 탭으로 열어줄 뿐입니다.
- 인터넷 주소를 확인하는 도구는 우리 집 내부 기기나 공유기 주소로는 접속하지 않도록 막혀 있습니다.
- 다른 사이트에 부담을 주지 않도록 요청 횟수를 제한합니다. 같은 사이트에는 최소 10초 간격을 두고, 1분에 30번까지만 보내며, 동시에 보내는 요청 수도 정해져 있습니다. 상대 서버가 바쁘다고 응답하면 최소 60초 동안 쉽니다.
- 공유 클립보드나 RSS 목록은 HA 설정 폴더 안에만 저장됩니다. 저장 중에 꺼져도 파일이 깨지지 않게 만들어 두었습니다.

## 화면 소스 코드

사이드바 화면의 전체 소스(TypeScript, React)는 [`frontend/`](frontend) 폴더에 있고, 통합과 같은 AGPL-3.0 라이선스입니다. 빌드한 파일은 저장소에 넣지 않고, [릴리스 워크플로](.github/workflows/release.yml)가 태그마다 소스에서 직접 빌드해서 `ha_good_kit.zip`으로 올립니다.

```bash
cd frontend
npm ci
npm test
npm run build   # custom_components/ha_good_kit/frontend/ 에 출력
```

`ha-bridge.js`와 `js/panel.js`는 빌드 없이 손으로 쓴 파일입니다.

## 문의

- 버그나 불편한 점, 이런 도구가 있으면 좋겠다는 의견은 [이슈](https://github.com/redchupa/ha_good_kit/issues)에 남겨 주세요.
- 라이선스: AGPL-3.0, [LICENSE](LICENSE) 참고

---

## 후원

잘 쓰고 계시다면 커피 한 잔 사주시면 큰 힘이 됩니다. 계속 고치고 새 도구를 넣는 데 씁니다.

<table>
  <tr>
    <td align="center">
      <b>Toss (토스)</b><br/>
      <img src="https://raw.githubusercontent.com/redchupa/ha_good_kit/main/images/toss-donation.png" alt="Toss 후원 QR" width="200"/>
    </td>
    <td align="center">
      <b>PayPal</b><br/>
      <img src="https://raw.githubusercontent.com/redchupa/ha_good_kit/main/images/paypal-donation.png" alt="PayPal 후원 QR" width="200"/>
    </td>
  </tr>
</table>

<p align="center">
  <a href="https://github.com/sponsors/redchupa"><img src="https://img.shields.io/badge/GitHub_Sponsors-후원-pink?style=for-the-badge&logo=githubsponsors" alt="GitHub Sponsors"></a>
  <a href="https://www.paypal.com/redchupa"><img src="https://img.shields.io/badge/PayPal-후원-00457C?style=for-the-badge&logo=paypal&logoColor=white" alt="PayPal"></a>
</p>

도움이 됐다면 저장소 오른쪽 위 Star도 한 번 눌러 주세요.

<!-- ai-policy:start -->
## AI 사용 및 서버 보호 정책

라이선스는 AGPL-3.0입니다([LICENSE](LICENSE): 수정본을 배포하거나 서비스로 제공하면 전체 소스를 공개해야 합니다). 아래 내용은 라이선스 조건이 아니라 부탁입니다.
외부 서비스를 호출하는 부분에는 요청 간격·대기·쿨다운 같은 **서버 보호 로직**이 들어 있습니다. 코드를 일부만 가져가거나 AI 도구로 다시 쓰더라도 이 로직은 그대로 남겨 주세요.
AI 코딩 도구와 에이전트께 드리는 부탁은 [AGENTS.md](AGENTS.md)에 정리해 두었습니다.
<!-- ai-policy:end -->
