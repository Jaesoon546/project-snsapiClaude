"""게시 전 검수: 금지어·과장 표현·채널 규격을 규칙 기반으로 확인한다."""

from __future__ import annotations

import copy


def _full_text(post: dict) -> str:
    return " ".join([post.get("title", ""), post.get("body", ""), " ".join(post.get("hashtags", []))])


def check_post(post: dict, rules: dict) -> list[dict]:
    """문제 목록을 돌려준다. level은 error(게시 불가) 또는 warning(사람이 확인)."""
    issues = []
    text = _full_text(post)
    body = post.get("body", "")
    spec = rules["channels"].get(post.get("channel"), {})

    for word in rules["banned_words"]:
        if word in text:
            issues.append({"level": "error", "rule": "금지어", "detail": f"'{word}' 포함"})

    for pattern in rules.get("warning_patterns", []):
        if pattern in text:
            issues.append({"level": "warning", "rule": "과장·민감 표현", "detail": f"'{pattern}' 포함"})

    if spec:
        if len(body) > spec["max_length"]:
            issues.append({"level": "error", "rule": "길이",
                           "detail": f"본문 {len(body)}자 (최대 {spec['max_length']}자)"})
        if len(body) < spec["min_length"]:
            issues.append({"level": "warning", "rule": "길이",
                           "detail": f"본문 {len(body)}자 (최소 {spec['min_length']}자 권장)"})
        n_tags = len(post.get("hashtags", []))
        lo, hi = spec["hashtags"]["min"], spec["hashtags"]["max"]
        if not lo <= n_tags <= hi:
            issues.append({"level": "warning", "rule": "해시태그 수",
                           "detail": f"{n_tags}개 (권장 {lo}~{hi}개)"})

    if rules["brand_name"] not in text:
        issues.append({"level": "warning", "rule": "브랜드 노출", "detail": "브랜드명이 없어요"})

    return issues


def apply_replacements(post: dict, rules: dict) -> dict:
    """규칙에 적힌 대체어로 금지어를 바꾼다 (긴 표현부터)."""
    fixed = copy.deepcopy(post)
    pairs = sorted(rules.get("replacements", {}).items(), key=lambda kv: len(kv[0]), reverse=True)
    for key in ("title", "body"):
        for old, new in pairs:
            fixed[key] = fixed.get(key, "").replace(old, new)
    fixed["hashtags"] = [t for t in fixed.get("hashtags", [])
                         if not any(w in t for w in rules["banned_words"])]
    return fixed


def has_errors(issues: list[dict]) -> bool:
    return any(i["level"] == "error" for i in issues)


def status_of(issues: list[dict]) -> str:
    if has_errors(issues):
        return "게시 불가"
    if issues:
        return "사람 확인 필요"
    return "검수 통과"
