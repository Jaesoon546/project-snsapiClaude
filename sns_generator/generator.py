"""상품 정보로 채널별 SNS 글을 만드는 모듈.

- ClaudeWriter: Claude API(anthropic SDK)로 실제 글을 생성
- MockWriter : API 키 없이 흐름을 확인하는 드라이런용 (템플릿 기반)
"""

from __future__ import annotations

import json

from .scraper import ProductInfo

DEFAULT_MODEL = "claude-opus-5-6"

# 모델이 돌려줄 JSON 형식 (structured outputs)
POSTS_SCHEMA = {
    "type": "object",
    "properties": {
        "posts": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "channel": {"type": "string"},
                    "title": {"type": "string"},
                    "body": {"type": "string"},
                    "hashtags": {"type": "array", "items": {"type": "string"}},
                },
                "required": ["channel", "title", "body", "hashtags"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["posts"],
    "additionalProperties": False,
}

REVIEW_SCHEMA = {
    "type": "object",
    "properties": {
        "tone_score": {"type": "integer"},
        "comments": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["tone_score", "comments"],
    "additionalProperties": False,
}

SYSTEM_PROMPT = """당신은 이커머스 브랜드의 SNS 마케팅 담당자입니다.
상품 정보를 바탕으로 채널마다 알맞은 게시글 초안을 한국어로 씁니다.

지켜야 할 것:
- 상품 정보에 있는 사실만 씁니다. 없는 스펙, 수상, 순위, 후기는 지어내지 않습니다.
- 브랜드 톤과 금지어 목록을 따릅니다.
- 해시태그는 '#' 없이 단어만 hashtags 배열에 넣고, 본문에는 넣지 않습니다.
"""


def build_prompt(product: ProductInfo, rules: dict, channels: list[str]) -> str:
    channel_lines = []
    for ch in channels:
        spec = rules["channels"][ch]
        tags = spec["hashtags"]
        channel_lines.append(
            f"- {ch} ({spec['label']}): {spec['style']}. "
            f"본문 {spec['min_length']}~{spec['max_length']}자, 해시태그 {tags['min']}~{tags['max']}개"
        )
    return f"""<product>
{json.dumps(product.to_dict(), ensure_ascii=False, indent=2)}
</product>

<brand>
브랜드명: {rules['brand_name']}
톤: {' / '.join(rules['brand_tone'])}
금지어: {', '.join(rules['banned_words'])}
</brand>

아래 채널별로 게시글을 하나씩 써 주세요. channel 값은 영문 키를 그대로 씁니다.
{chr(10).join(channel_lines)}
"""


def format_price(price: str) -> str:
    """'129000 KRW' → '129,000원'. 숫자로 못 읽으면 그대로 둔다."""
    parts = price.split()
    if parts and parts[0].replace(".", "", 1).isdigit():
        amount = f"{float(parts[0]):,.0f}"
        return f"{amount}원" if len(parts) == 1 or parts[1] == "KRW" else f"{amount} {parts[1]}"
    return price


def _last_text(response) -> str:
    return next(b.text for b in reversed(response.content) if b.type == "text")


class ClaudeWriter:
    """Claude API로 글을 쓰고, 원하면 톤 검토도 맡긴다."""

    def __init__(self, model: str = DEFAULT_MODEL):
        import anthropic  # mock 모드에서는 SDK가 없어도 돌아가도록 여기서 import

        # 자격 증명은 환경에서 읽는다 (ANTHROPIC_API_KEY 또는 `ant auth login`)
        self.client = anthropic.Anthropic()
        self.model = model

    def _call(self, system: str, prompt: str, schema: dict) -> dict:
        response = self.client.beta.messages.create(
            model=self.model,
            max_tokens=16000,
            system=system,
            messages=[{"role": "user", "content": prompt}],
            output_config={"effort": "medium", "format": {"type": "json_schema", "schema": schema}},
            # 안전 분류기가 거절하면 서버가 다른 모델로 자동 재시도
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
        )
        if response.stop_reason != "end_turn":
            # refusal, max_tokens, schema_enforcement_failed 등은 결과를 쓰지 않는다
            raise RuntimeError(f"모델 응답을 쓸 수 없어요 (stop_reason={response.stop_reason})")
        return json.loads(_last_text(response))

    def write_posts(self, product: ProductInfo, rules: dict, channels: list[str]) -> list[dict]:
        data = self._call(SYSTEM_PROMPT, build_prompt(product, rules, channels), POSTS_SCHEMA)
        return data["posts"]

    def revise_post(self, post: dict, issues: list[dict], rules: dict) -> dict:
        prompt = (
            "아래 게시글에서 검수 규칙에 걸린 부분만 고쳐 주세요. 나머지는 그대로 둡니다.\n\n"
            f"<post>\n{json.dumps(post, ensure_ascii=False, indent=2)}\n</post>\n\n"
            f"<issues>\n{json.dumps(issues, ensure_ascii=False, indent=2)}\n</issues>\n\n"
            f"금지어: {', '.join(rules['banned_words'])}"
        )
        data = self._call(SYSTEM_PROMPT, prompt, POSTS_SCHEMA["properties"]["posts"]["items"])
        return data

    def review_tone(self, post: dict, rules: dict) -> dict:
        prompt = (
            f"브랜드 톤: {' / '.join(rules['brand_tone'])}\n\n"
            f"<post>\n{json.dumps(post, ensure_ascii=False, indent=2)}\n</post>\n\n"
            "이 글이 브랜드 톤에 얼마나 맞는지 1~5점으로 매기고, "
            "고칠 점이 있으면 짧게 적어 주세요. 없으면 comments는 빈 배열로 둡니다."
        )
        return self._call("당신은 브랜드 콘텐츠 검수자입니다.", prompt, REVIEW_SCHEMA)


class MockWriter:
    """API를 부르지 않고 템플릿으로 글을 만든다 (드라이런·테스트용).

    검수 단계가 실제로 걸러내는지 보여 주려고, 인스타그램 글에는
    금지어 '최고'를 일부러 한 번 넣는다.
    """

    def write_posts(self, product: ProductInfo, rules: dict, channels: list[str]) -> list[dict]:
        brand = rules["brand_name"]
        feats = product.features or [product.description]
        posts = []
        for ch in channels:
            if ch == "instagram":
                body = (
                    f"주방 한쪽, 정리가 필요했다면 🧺\n\n"
                    f"{brand} {product.name}\n"
                    + "\n".join(f"✔ {f}" for f in feats[:3])
                    + "\n\n업계 최고 수준의 마감으로 오래 두고 쓰기 좋아요 ✨\n"
                    f"자세한 정보는 프로필 링크에서 확인해 주세요."
                )
                tags = [brand, "스테인리스선반", "모듈선반", "주방정리", "수납", "인테리어"]
                title = product.name
            elif ch == "blog":
                headings = ["소재와 관리", "조립과 구성", "튼튼함", "마감과 크기"]
                sections = "\n\n".join(
                    f"## {i}. {h}\n{f}. 실제로 써 보면 이 부분이 매일의 정리를 편하게 해 줘요."
                    for i, (h, f) in enumerate(zip(headings, feats[:4]), 1)
                )
                body = (
                    f"오늘은 {brand}의 {product.name}을 소개해 드릴게요. "
                    f"{product.description} 가격은 {format_price(product.price)}이에요.\n\n"
                    f"{sections}\n\n"
                    f"## 마무리\n주방, 욕실, 베란다처럼 물기와 짐이 많은 곳을 정리하고 싶다면 "
                    f"{product.name}을 한 번 살펴보세요. 단을 나눠 쓰면 이사 뒤에도 그대로 활용할 수 있어요."
                )
                tags = [brand, product.name.replace(" ", ""), "스테인리스선반", "수납정리"]
                title = f"[{brand}] {product.name} 사용 장면별 정리"
            else:  # threads
                body = (
                    f"{product.name}, 단을 더하고 빼면서 쓸 수 있는 게 제일 마음에 들어요. "
                    f"{feats[0]}. 여러분은 이 선반을 어디에 두고 싶으세요?"
                )
                tags = [brand]
                title = ""
            posts.append({"channel": ch, "title": title, "body": body, "hashtags": tags})
        return posts

    def revise_post(self, post: dict, issues: list[dict], rules: dict) -> dict:
        from .reviewer import apply_replacements

        return apply_replacements(post, rules)

    def review_tone(self, post: dict, rules: dict) -> dict:
        return {"tone_score": 4, "comments": ["(mock) 실제 모드에서는 Claude가 톤을 검토해요."]}
