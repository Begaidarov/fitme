"""Sizes and photos that Amazon and AliExpress show on the page but not in JSON-LD."""

import html
import re
from typing import Any
from urllib.parse import urlsplit

from app.schemas.product_import import Image, ImportedProduct, SizeOption

SIZE_WORD = re.compile(r"\b(?:size|размер)", re.I)


def _plain(fragment: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", fragment))).strip()


def _add(out: ImportedProduct, label: str, state: Any) -> None:
    if label and all(s.label != label for s in out.sizes):
        out.sizes.append(SizeOption(label=label, availability=state))


def _amazon(page: str, out: ImportedProduct) -> None:
    if m := re.search(r'<span id="productTitle"[^>]*>(.*?)</span>', page, re.S):
        out.product.title = _plain(m.group(1))[:200] or out.product.title
    if m := re.search(r'"sortedDimValuesForAllDims":\{.*?"size_name":\[(.*?)\]', page, re.S):
        for state, label in re.findall(
            r'"dimensionValueState":"(\w+)","dimensionValueDisplayText":"([^"]+)"', m.group(1)
        ):
            _add(out, html.unescape(label),
                 "in_stock" if state in ("AVAILABLE", "SELECTED") else "unknown")
    if m := re.search(r"'colorImages':\s*\{\s*'initial':(.*?)\]'\)", page, re.S):
        for photo in m.group(1).split('"hiRes":')[1:]:
            if src := re.match(r'"([^"]+)"', photo) or re.search(r'"large":"([^"]+)"', photo):
                out.images.append(Image(url=src.group(1)))


def _aliexpress(page: str, out: ImportedProduct) -> None:
    # aliexpress.com: a title, then a row of options.
    for m in re.finditer(
        r'class="sku-item--title[^"]*">(.*?)data-sku-row="\d+">(.*?)(?=class="sku-item--title|$)',
        page, re.S,
    ):
        if SIZE_WORD.search(_plain(m.group(1) + ">")):
            for cls, label in re.findall(
                r'data-sku-col="[^"]*" class="([^"]*)" title="([^"]+)"', m.group(2)
            ):
                _add(out, html.unescape(label), "out_of_stock" if "soldOut" in cls else "in_stock")
    # aliexpress.ru: "Размер:" and a list of buttons.
    for m in re.finditer(r'propName__[^>]*>([^<]+):</span>.*?<ul\b[^>]*>(.*?)</ul>', page, re.S):
        if SIZE_WORD.search(m.group(1)):
            for label in re.findall(r'optionText__[^>]*>(.*?)</span>', m.group(2), re.S):
                _add(out, _plain(label), "unknown")
    if m := re.search(r'"gallery":\[(\{"imageUrl".*?)\]', page, re.S):
        for src in re.findall(r'"imageUrl":"(https:[^"]+)"', m.group(1)):
            out.images.append(Image(url=src))


def apply(page: str, url: str, out: ImportedProduct) -> None:
    host = urlsplit(url).hostname or ""
    if re.search(r"(?:^|\.)amazon\.[a-z.]{2,6}$", host):
        _amazon(page, out)
    elif re.search(r"(?:^|\.)aliexpress\.(?:com|ru|us)$", host):
        _aliexpress(page, out)
