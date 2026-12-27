# 상품 페이지 → SNS 게시글 생성기 (Claude API 데모)

쇼핑몰 상품 페이지 주소를 넣으면 상품명과 특징을 읽어 오고, Claude API로 **인스타그램 · 네이버 블로그 · 스레드**용 게시글 초안을 채널별 톤으로 씁니다. 그다음 **브랜드 규칙 검수**(금지어, 과장 표현, 길이, 해시태그 수)를 거쳐, 사람이 게시 전에 확인할 수 있는 검토 시트로 저장합니다.

> 샘플 상품(`samples/product_sample.html`)의 브랜드 "모듈랩"과 스펙은 데모용으로 지어낸 가상 데이터입니다.

## 주요 기능

| 단계 | 하는 일 | 파일 |
|---|---|---|
| 1. 크롤링 | URL(requests) 또는 저장한 HTML을 읽고, JSON-LD · og 메타 · 특징 목록에서 상품 정보 추출 | `sns_generator/scraper.py` |
| 2. 생성 | Claude API에 상품 정보 + 브랜드 톤 + 채널 규격을 주고, 구조화 출력(JSON 스키마)으로 채널별 글을 받음 | `sns_generator/generator.py` |
| 3. 검수 | 금지어·길이 초과는 `게시 불가`, 과장·민감 표현과 권장 범위 밖은 `사람 확인 필요`로 표시 | `sns_generator/reviewer.py` |
| 4. 자동 수정 | `게시 불가`인 글은 한 번만 고쳐 쓰게 한 뒤 다시 검사 (실제 모드: Claude가 수정, mock: 대체어 치환) | `sns_generator/pipeline.py` |
| 5. 톤 검토(선택) | `--tone-review`를 주면 Claude가 브랜드 톤 점수(1~5)와 고칠 점을 남김 | `sns_generator/generator.py` |
| 6. 저장 | `result.json`(다음 단계 자동화용)과 `review_sheet.md`(사람 검토용, 게시 승인 체크박스) | `sns_generator/storage.py` |

브랜드명, 톤, 금지어, 대체어, 채널별 길이·해시태그 규칙은 코드가 아니라 `config/brand_rules.json`에 있어서, 브랜드가 바뀌어도 이 파일만 고치면 됩니다.

## 구조

```
kiroun-sns-demo/
├── config/brand_rules.json     # 브랜드 톤·금지어·채널 규격
├── samples/product_sample.html # 테스트용 가상 상품 페이지
├── examples/                   # mock 실행 결과 예시
├── sns_generator/
│   ├── __main__.py             # CLI
│   ├── pipeline.py             # 크롤링 → 생성 → 검수 → 저장
│   ├── scraper.py
│   ├── generator.py            # ClaudeWriter / MockWriter
│   ├── reviewer.py
│   └── storage.py
└── tests/test_pipeline.py      # API 호출 없이 도는 테스트 8개
```

## 실행 방법

Python 3.10 이상에서 동작합니다 (3.13에서 확인).

```bash
pip install -r requirements.txt

# 1) API 키 없이 흐름 확인 (mock 드라이런)
python -m sns_generator --file samples/product_sample.html --mock

# 2) 실제 Claude API로 생성
ant auth login   # or set ANTHROPIC_API_KEY, ant CLI: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart
python -m sns_generator --url https://쇼핑몰주소/상품페이지 --tone-review

# 채널 고르기, 결과 폴더 바꾸기
python -m sns_generator --file samples/product_sample.html --channels instagram,threads --out output

# 테스트
python -m unittest discover tests -v
```

- API 키는 환경변수(`ANTHROPIC_API_KEY`)나 `ant auth login` 프로필에서 읽고, 코드와 저장소에는 넣지 않습니다. `.env`와 `output/`은 `.gitignore`에 들어 있어요.
- 기본 모델은 `claude-opus-5-6`이고 `--model`로 바꿀 수 있습니다. 이 모델은 30일 데이터 보존이 필요한 모델입니다.
- 안전 분류기가 요청을 거절하면 서버가 다른 모델로 자동 재시도하도록 `fallbacks="default"`를 켜 두었습니다. 그래도 `stop_reason`이 `end_turn`이 아니면 결과를 쓰지 않고 오류로 멈춥니다.

## 실행 결과 예시 (mock)

```
[1/4] 상품 정보 읽는 중: samples/product_sample.html
      → 스테인리스 모듈 선반 3단 / 특징 5개
[2/4] 채널별 글 생성 중: instagram, blog, threads
[3/4] 브랜드 규칙 검수 중
      → 인스타그램: 검수 통과 (자동 수정 1회)
      → 네이버 블로그: 사람 확인 필요
      → 스레드: 검수 통과
[4/4] 결과 저장 중
      → output/20261227-083611_스테인리스-모듈-선반-3단
```

mock 모드의 인스타그램 글에는 검수가 실제로 걸러내는지 보여 주려고 금지어 "최고"를 일부러 넣었습니다. 검수에서 `게시 불가`로 잡힌 뒤 "업계 최고 수준의 마감" → "꼼꼼한 마감"으로 고쳐져 통과합니다. 블로그 글은 권장 최소 길이(600자)보다 짧아 `사람 확인 필요`로 남습니다. 전체 결과는 [`examples/mock_review_sheet.md`](examples/mock_review_sheet.md)에 있어요.

## 공고 업무와의 연결

| 공고에서 말하는 일 | 이 데모에서 해 본 것 |
|---|---|
| Claude API로 SNS 마케팅 AI 에이전트 설계·구현 | anthropic Python SDK, 구조화 출력(JSON 스키마), 생성 → 검수 → 재작성 루프 |
| 채널별 콘텐츠 기획 → 초안 생성 | 인스타그램·네이버 블로그·스레드별 말투·길이·해시태그 규칙을 설정 파일로 관리 |
| 브랜드 톤·검수 규칙·게시 전 확인 같은 안전장치 | 금지어·과장 표현 규칙 검사, 1회 자동 수정, LLM 톤 검토, 사람 승인 체크박스가 있는 검토 시트 |
| REST API·웹 크롤링 기본 이해 | requests + BeautifulSoup으로 JSON-LD·메타 태그·특징 목록 추출 |
| 실제 동작하는 프로그램과 결과물 | CLI, mock 드라이런, API 없이 도는 단위 테스트 |

## 다음에 붙여 볼 것

- **Playwright 렌더링:** 네이버 스마트스토어처럼 자바스크립트로 그리는 페이지는 requests로 내용이 안 보일 수 있어, `--render` 옵션으로 Playwright를 붙이면 됩니다.
- **예약 게시:** `result.json`에서 `검수 통과` + 사람 승인된 글만 각 채널 API로 예약 게시.
- **성과 수집:** 게시 후 좋아요·댓글·클릭 수를 모아 다음 글 생성 프롬프트에 반영.
- **유튜브 쇼츠·X 채널 추가:** `brand_rules.json`의 `channels`에 규격만 추가하면 생성·검수가 같이 동작합니다.
