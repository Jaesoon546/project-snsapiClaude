"""크롤링 → 생성 → 검수(→ 1회 자동 수정) → 저장 흐름을 묶는다."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from .reviewer import check_post, has_errors, status_of
from .scraper import scrape
from .storage import save_result

DEFAULT_RULES = Path(__file__).resolve().parent.parent / "config" / "brand_rules.json"


def load_rules(path: str | Path = DEFAULT_RULES) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def run(source: str, writer, rules: dict, channels: list[str],
        tone_review: bool = False, out_dir: str = "output", mode: str = "claude",
        log=print) -> tuple[dict, Path]:
    unknown = [c for c in channels if c not in rules["channels"]]
    if unknown:
        raise ValueError(f"알 수 없는 채널: {', '.join(unknown)}")

    log(f"[1/4] 상품 정보 읽는 중: {source}")
    product = scrape(source)
    log(f"      → {product.name} / 특징 {len(product.features)}개")

    log(f"[2/4] 채널별 글 생성 중: {', '.join(channels)}")
    posts = writer.write_posts(product, rules, channels)

    log("[3/4] 브랜드 규칙 검수 중")
    results = []
    for post in posts:
        issues = check_post(post, rules)
        revised = False
        if has_errors(issues):
            # 금지어·길이 초과가 있으면 한 번만 고쳐 보고 다시 검사
            post = writer.revise_post(post, [i for i in issues if i["level"] == "error"], rules)
            issues = check_post(post, rules)
            revised = True
        item = {
            "channel": post["channel"],
            "label": rules["channels"][post["channel"]]["label"],
            "post": post,
            "issues": issues,
            "revised": revised,
            "status": status_of(issues),
        }
        if tone_review:
            item["tone_review"] = writer.review_tone(post, rules)
        log(f"      → {item['label']}: {item['status']}"
            + (" (자동 수정 1회)" if revised else ""))
        results.append(item)

    result = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "mode": mode,
        "product": product.to_dict(),
        "posts": results,
    }
    log("[4/4] 결과 저장 중")
    folder = save_result(result, out_dir)
    log(f"      → {folder}")
    return result, folder
