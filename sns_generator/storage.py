"""결과를 JSON(기계용)과 Markdown(사람 검토용)으로 저장한다."""

from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path


def _slug(text: str) -> str:
    return re.sub(r"[^\w가-힣]+", "-", text).strip("-")[:40] or "product"


def save_result(result: dict, out_dir: str = "output") -> Path:
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    folder = Path(out_dir) / f"{stamp}_{_slug(result['product']['name'])}"
    folder.mkdir(parents=True, exist_ok=True)

    (folder / "result.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (folder / "review_sheet.md").write_text(to_markdown(result), encoding="utf-8")
    return folder


def to_markdown(result: dict) -> str:
    p = result["product"]
    lines = [
        f"# 게시글 검토 시트: {p['name']}",
        "",
        f"- 출처: {p['source']}",
        f"- 생성: {result['generated_at']} / 모드: {result['mode']}",
        "",
        "> 게시 전 확인: 아래 체크박스를 사람이 직접 확인한 뒤에만 예약 게시로 넘깁니다.",
        "",
    ]
    for item in result["posts"]:
        post = item["post"]
        lines += [
            f"## {item['label']} | {item['status']}",
            "",
        ]
        if post.get("title"):
            lines += [f"**제목:** {post['title']}", ""]
        lines += [post["body"], ""]
        if post.get("hashtags"):
            lines += [" ".join(f"#{t}" for t in post["hashtags"]), ""]
        if item["issues"]:
            lines.append("**검수 결과**")
            lines += [f"- [{i['level']}] {i['rule']}: {i['detail']}" for i in item["issues"]]
            lines.append("")
        if item.get("revised"):
            lines += ["_금지어가 있어 자동으로 한 번 수정한 글이에요._", ""]
        if item.get("tone_review"):
            tr = item["tone_review"]
            lines.append(f"**톤 점수:** {tr['tone_score']}/5")
            lines += [f"- {c}" for c in tr["comments"]]
            lines.append("")
        lines += ["- [ ] 내용 사실 확인", "- [ ] 게시 승인", ""]
    return "\n".join(lines)
