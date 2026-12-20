# 한백 릴스 자동화 시스템: 대표님 설정 안내

운영 계정: **@100_1812** (Instagram 사용자 ID 17841471931289341)

## 완성되면 이렇게 돌아갑니다
1. **기획:** Claude가 매일 아침 기획서를 `specs/queue`에 넣습니다. 여러 개를 미리 넣어 둘 수도 있습니다.
2. **제작 (매일 09:10):** GitHub Actions가 나레이션(Google AI 음성), 배경음악, 효과음, 자막, 썸네일을 넣어 릴스를 자동으로 만듭니다.
3. **승인 요청:** 휴대폰 GitHub 앱으로 "[승인 대기]" 알림이 옵니다. 영상을 보고 `/승인`이라고 댓글을 달면 끝입니다.
4. **자동 게시:** 시스템이 계정 이름과 ID를 대조하고, 같은 게시물이 이미 있는지 확인하고, 영상 공개 주소가 열리는지 확인한 뒤 @100_1812에 릴스를 올리고 게시물 링크를 댓글로 남깁니다.
5. **댓글·DM (2시간마다):** 새 댓글과 DM을 분류하고 답변 초안을 만듭니다. `/답변승인`으로 보냅니다. 환불·철회·분쟁·개인정보 건은 보내지 않고 "직원 인계"로 표시합니다.
6. **토큰 갱신:** 인스타 토큰을 매월 1일과 15일에 자동으로 갱신합니다.

모든 실행은 GitHub 서버에서 24시간 돌아갑니다. 휴대폰이나 컴퓨터가 꺼져 있어도 됩니다. 휴대폰으로 파일을 고르거나 다운로드할 필요가 없습니다.

---

## 1단계. GitHub (무료, 약 10분)
1. https://github.com/signup 에서 가입합니다. 휴대폰에 GitHub 앱도 설치하고 알림을 켭니다.
2. https://github.com/new 에서 저장소를 만듭니다.
   - 이름: `hanbaek-autoreels`
   - **Public** 선택 (공개 저장소라야 Actions와 Pages가 무료입니다. 비밀값은 공개되지 않습니다.)
3. 받은 `hanbaek-autoreels.zip`의 압축을 풀고, 저장소 화면에서 **Add file → Upload files**로 폴더 안의 내용 전체를 끌어다 놓습니다. `.github` 폴더도 포함해야 합니다.
   - Claude에 GitHub를 연결해 주시면(claude.ai 웹 → 설정 → 커넥터 → GitHub) 업로드와 이후 기획서 추가를 제가 직접 합니다.
4. **Settings → Pages:** Source를 `Deploy from a branch`, Branch를 `main`, 폴더를 `/docs`로 정하고 저장합니다.
5. **Settings → Actions → General → Workflow permissions:** `Read and write permissions`를 선택하고 저장합니다.
6. **Settings → Secrets and variables → Actions**
   - **Variables** 탭에 추가
     - `PAGES_BASE` = `https://<GitHub아이디>.github.io/hanbaek-autoreels`
     - `IG_USER_ID` = `17841471931289341`
     - `AUTO_REPLY` = `0` (위치·영업시간·일반 인사 댓글까지 자동 답변하려면 `1`)
     - `TTS_VOICE` = 비워 두면 기본 여성 음성 `ko-KR-Chirp3-HD-Aoede`
   - **Secrets** 탭에 추가 (2·3단계에서 받은 값)
     - `IG_ACCESS_TOKEN`
     - `GOOGLE_TTS_API_KEY`
     - `GH_ADMIN_PAT`: 토큰 자동 갱신용입니다. https://github.com/settings/personal-access-tokens/new 에서 이 저장소만 선택하고, Repository permissions의 **Secrets: Read and write**를 줍니다.

## 2단계. Meta 인스타그램 API (무료, 약 15분)
1. https://developers.facebook.com/apps 에서 **앱 만들기**를 누르고, 사용 사례로 **"Instagram에서 메시지 및 콘텐츠 관리"**를 선택합니다.
2. 왼쪽 메뉴 **Instagram → API setup with Instagram login**으로 갑니다.
3. **Generate access tokens**에서 **Add account**를 누르고 @100_1812로 로그인해 권한을 허용합니다.
   - 필요한 권한: `instagram_business_basic`, `instagram_business_content_publish`, `instagram_business_manage_comments`, `instagram_business_manage_messages`
4. 생성된 토큰을 복사해 GitHub Secret `IG_ACCESS_TOKEN`에 넣습니다. 이 토큰은 60일 동안 유효하고 이후 자동으로 갱신됩니다.
5. 앱은 **개발 모드 그대로** 둡니다. 본인 계정에 게시하는 용도라 앱 검수가 필요 없습니다.

## 3단계. Google AI 나레이션 (사실상 무료, 결제수단 등록 필요, 약 10분)
1. https://console.cloud.google.com/projectcreate 에서 프로젝트를 만듭니다(이름: hanbaek-tts).
2. https://console.cloud.google.com/apis/library/texttospeech.googleapis.com 에서 **사용**을 누릅니다.
3. 결제 계정(카드)을 연결합니다. Google 정책상 무료 사용량 안에서도 등록이 필요합니다.
4. https://console.cloud.google.com/apis/credentials 에서 **사용자 인증 정보 만들기 → API 키**를 만듭니다. 키 제한은 **Cloud Text-to-Speech API**만 허용으로 설정합니다.
5. 키를 GitHub Secret `GOOGLE_TTS_API_KEY`에 넣습니다.
6. 안전장치: https://console.cloud.google.com/billing/budgets 에서 예산 알림을 1,000원으로 설정합니다.

**예상 비용:** Chirp 3 HD 음성은 매달 100만 자까지 무료이고, 그 뒤로는 100만 자당 미화 30달러입니다. 릴스 하나의 나레이션이 약 200자라서 매일 올려도 한 달에 약 6,000자입니다. 따라서 **실제 청구액은 0원**입니다.

## 4단계. 확인
GitHub 저장소 **Actions → 릴스 자동 제작 → Run workflow**를 누르면 대기열의 첫 릴스(아이폰 충전 80%)가 나레이션과 함께 만들어지고 승인 이슈가 열립니다. `/승인` 댓글을 달면 @100_1812에 게시됩니다.

---

## 비용 합계
| 항목 | 비용 |
|---|---|
| GitHub Actions·Pages (공개 저장소) | 0원 |
| Meta Instagram API | 0원 |
| Google TTS (월 100만 자 무료) | 0원 예상 |
| 배경음악·효과음 (시스템이 직접 생성, 저작권 문제 없음) | 0원 |

## 안전장치 (코드에 내장)
- **계정 대조:** 게시 전에 토큰의 계정이 `100_1812`와 ID `17841471931289341`인지 확인합니다. 다르면 중단합니다.
- **중복 방지:** 같은 첫 문장의 게시물이 최근 10개에 있으면 게시하지 않습니다.
- **게시 한도:** 인스타 게시 한도를 확인하고, 하루 승인 대기는 1건만 유지합니다.
- **승인자 제한:** `/승인`과 `/답변승인`은 저장소 주인의 댓글에만 반응합니다.
- **답변 제한:** 가격·지원금 금액은 답변하지 않습니다. 환불·철회·분쟁·개인정보 건은 직원 인계로 넘깁니다.
- **재시도 제한:** 일시 오류만 최대 3회 재시도합니다. 권한·활동 제한 오류는 즉시 멈추고 보고합니다.

## 하지 않는 것
자동 팔로우, 자동 좋아요, 대량 DM은 하지 않습니다. 인스타그램 공식 API에도 이런 기능은 없고, 운영 지침으로도 금지되어 있습니다. 팔로워 성장은 콘텐츠, 댓글·DM 응대, 성과 분석으로 합니다.
