# 한백 릴스 엔진 v1 (운영 계정 @100_1812)

정기 실행 세션은 이 아티팩트의 파일을 읽어 작업 폴더에 저장한 뒤 사용한다.
- engine.py : 렌더링 엔진 (Python + Pillow + OpenCV + ffmpeg)
- specs/*.json : 지금까지 만든 릴스 기획서 (콘텐츠 기록)
- content_log.json : 콘텐츠 기록 (제작일, 템플릿, 주제, 상태, 게시 링크, 성과)

## 사용법
python3 engine.py render spec.json out.mp4   → out.mp4 + out.srt(자막) + out_script.txt(녹음 대본), 규격 검사 결과 JSON 출력
python3 engine.py stills spec.json outdir 2.5 7.0 → 정지 화면 PNG (렌더 전 검수용)
기획서에 "audio": "narration.mp3" 를 넣으면 무음 대신 그 음성을 넣는다.

## 기획서 형식
{"template": "<템플릿 키>", "title": "...", "scenes": [ {"type": "<장면>", "dur": 초, ..., "say": "나레이션/자막 문장"} ]}

## 템플릿 10종 (키: 용도)
premium 프리미엄 제품 광고 / unpacked 신제품 공개 / camera 카메라 기능 / compare 아이폰 vs 갤럭시 /
design 색상·디자인 / checklist 구매 전 체크리스트 / bill 통신비·가족결합 / review 실제 고객 리뷰 /
store 매장 소개·방문 유도 / home 인터넷·TV 결합
같은 템플릿을 연속으로 쓰지 않는다.

## 장면 종류와 필드
- hook: line1, line2, sub, image(선택), icon("pin")
- steps: badge, title, body, path, point, note
- checklist: title, items[최대 4], note
- compare: title, left, right, rows[[항목, 왼쪽, 오른쪽]...최대 3], note
- quote: quote(실제 리뷰 원문만), source(출처·방문일), image(같은 리뷰의 실제 사진만)
- product: name, line, image(실제 제품·매장 사진, 천천히 확대/이동만, 변형 금지), zoom, pan
- stat: title, value(숫자), unit, decimals, body, note
- swatches: title, colors[{name, hex}] (공식 색상명만)
- reveal: count, title, body
- location: title, stops[출발, 도착], body, note (약도는 실제 지도가 아님을 note에 표기)
- cta: line1, line2, body, note — 매장명·위치·영업시간·상담번호 010-9861-8289 자동 표시

## 매장 정보 (engine.py STORE)
SK텔레콤 한백대리점 부산대점 · 부산 금정구 금정로 70 · 부산대 부산은행 사거리, 부산은행 대각선 맞은편 20m(두끼 아래층)
매일 10:00–20:00 · 홍보용 상담번호 010-9861-8289 · 매장 대표번호 051-517-0336
출처: https://tworldfriends.co.kr/D237650051/about (2026-12-20 확인)

## 안전영역
상단 200px 이상, 하단 1540px 이하, 좌우 90px 여백 안에만 글자를 둔다.

## 제약 (2026-12-20)
TTS 음성 합성 없음(네트워크 설치 불가) → 무음 + 녹음 대본 제공. 상업용 음원 라이브러리 없음 → 음악은 인스타 앱 음원 또는 대표 제공 음원.
