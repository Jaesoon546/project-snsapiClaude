"""상품 페이지(URL 또는 로컬 HTML 파일)에서 상품 정보를 뽑아내는 모듈."""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path

import requests
from bs4 import BeautifulSoup

USER_AGENT = "Mozilla/5.0 (compatible; sns-post-generator-demo/1.0)"
MAX_TEXT_CHARS = 4000  # LLM에 넘길 본문 길이 상한


@dataclass
class ProductInfo:
    source: str
    name: str
    brand: str = ""
    price: str = ""
    description: str = ""
    features: list[str] = field(default_factory=list)
    page_text: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


def load_html(source: str, timeout: float = 10.0) -> str:
    """URL이면 HTTP로 받아 오고, 아니면 로컬 파일로 읽는다."""
    if source.startswith(("http://", "https://")):
        resp = requests.get(source, headers={"User-Agent": USER_AGENT}, timeout=timeout)
        resp.raise_for_status()
        resp.encoding = resp.apparent_encoding or resp.encoding
        return resp.text
    return Path(source).read_text(encoding="utf-8")


def _clean(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


def _meta(soup: BeautifulSoup, *keys: str) -> str:
    for key in keys:
        tag = soup.find("meta", attrs={"property": key}) or soup.find("meta", attrs={"name": key})
        if tag and tag.get("content"):
            return _clean(tag["content"])
    return ""


def _json_ld_product(soup: BeautifulSoup) -> dict:
    """schema.org Product JSON-LD가 있으면 찾아서 돌려준다."""
    for tag in soup.find_all("script", type="application/ld+json"):
        try:
            data = json.loads(tag.string or "")
        except json.JSONDecodeError:
            continue
        items = data if isinstance(data, list) else data.get("@graph", [data])
        for item in items:
            if isinstance(item, dict) and item.get("@type") == "Product":
                return item
    return {}


def _features(soup: BeautifulSoup) -> list[str]:
    """'특징' 영역의 목록을 우선 찾고, 없으면 본문 목록 항목을 쓴다."""
    candidates = soup.select(
        "[class*=feature] li, [id*=feature] li, [class*=point] li, [class*=spec] li"
    )
    if not candidates:
        main = soup.find("main") or soup.body or soup
        candidates = main.find_all("li")
    features = []
    for li in candidates:
        text = _clean(li.get_text(" "))
        if 4 <= len(text) <= 200 and text not in features:
            features.append(text)
    return features[:10]


def parse_product(html: str, source: str = "") -> ProductInfo:
    soup = BeautifulSoup(html, "html.parser")
    ld = _json_ld_product(soup)

    h1 = soup.find("h1")
    name = _clean(ld.get("name", "")) or _meta(soup, "og:title") or (
        _clean(h1.get_text()) if h1 else ""
    ) or _clean(soup.title.get_text() if soup.title else "")

    brand = ld.get("brand", "")
    if isinstance(brand, dict):
        brand = brand.get("name", "")

    price = ""
    offers = ld.get("offers")
    if isinstance(offers, list) and offers:
        offers = offers[0]
    if isinstance(offers, dict) and offers.get("price"):
        price = f"{offers['price']} {offers.get('priceCurrency', '')}".strip()
    if not price:
        price_tag = soup.select_one("[class*=price]")
        price = _clean(price_tag.get_text()) if price_tag else ""

    description = _meta(soup, "og:description", "description") or _clean(ld.get("description", ""))

    for tag in soup(["script", "style", "nav", "header", "footer", "noscript"]):
        tag.decompose()
    main = soup.find("main") or soup.body or soup
    page_text = _clean(main.get_text(" "))[:MAX_TEXT_CHARS]

    if not name:
        raise ValueError("상품명을 찾지 못했어요. 상품 상세 페이지 주소인지 확인해 주세요.")

    return ProductInfo(
        source=source,
        name=name,
        brand=_clean(brand),
        price=price,
        description=description,
        features=_features(soup),
        page_text=page_text,
    )


def scrape(source: str) -> ProductInfo:
    return parse_product(load_html(source), source=source)
