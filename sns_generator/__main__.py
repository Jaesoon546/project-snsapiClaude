"""CLI: python -m sns_generator --file samples/product_sample.html --mock"""

from __future__ import annotations

import argparse
import sys

from .generator import DEFAULT_MODEL, ClaudeWriter, MockWriter
from .pipeline import DEFAULT_RULES, load_rules, run


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m sns_generator", description="상품 페이지 → 채널별 SNS 게시글 생성기")
    src = parser.add_mutually_exclusive_group(required=True)
    src.add_argument("--url", help="상품 상세 페이지 주소")
    src.add_argument("--file", help="저장해 둔 상품 페이지 HTML 파일")
    parser.add_argument("--channels", default="instagram,blog,threads",
                        help="쉼표로 구분 (instagram, blog, threads)")
    parser.add_argument("--rules", default=str(DEFAULT_RULES), help="브랜드 규칙 JSON 경로")
    parser.add_argument("--out", default="output", help="결과 저장 폴더")
    parser.add_argument("--model", default=DEFAULT_MODEL, help="Claude 모델 ID")
    parser.add_argument("--tone-review", action="store_true", help="Claude에게 톤 검토도 맡기기")
    parser.add_argument("--mock", action="store_true", help="API 호출 없이 드라이런")
    args = parser.parse_args(argv)

    rules = load_rules(args.rules)
    channels = [c.strip() for c in args.channels.split(",") if c.strip()]
    writer = MockWriter() if args.mock else ClaudeWriter(model=args.model)

    try:
        run(args.url or args.file, writer, rules, channels,
            tone_review=args.tone_review, out_dir=args.out,
            mode="mock" if args.mock else f"claude ({args.model})")
    except Exception as exc:  # 사용자에게 원인을 짧게 보여 준다
        import anthropic

        no_credentials = isinstance(exc, TypeError) and "authentication" in str(exc)
        if no_credentials or isinstance(exc, anthropic.AuthenticationError):
            msg = "Claude API 인증 실패: ANTHROPIC_API_KEY를 설정하거나 `ant auth login`을 실행해 주세요."
        elif isinstance(exc, anthropic.RateLimitError):
            msg = "요청 한도를 넘었어요. 잠시 뒤 다시 실행해 주세요."
        elif isinstance(exc, anthropic.APIStatusError):
            msg = f"Claude API 오류 ({exc.status_code}): {exc.message}"
        elif isinstance(exc, anthropic.APIConnectionError):
            msg = "Claude API에 연결하지 못했어요. 네트워크를 확인해 주세요."
        else:
            msg = f"{type(exc).__name__}: {exc}"
        print(f"오류: {msg}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
