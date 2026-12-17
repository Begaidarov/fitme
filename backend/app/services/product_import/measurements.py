"""Size tables, materials and model fit, read from text the source already has.

Nothing is computed into the output: cells are copied as they are. The only
decisions are labels — is a table about the garment (measured flat on the item)
or about the buyer's body, its unit, and which rows are size rows.
"""

import re
from statistics import median

from app.schemas.product_import import Fit, Material, SizeTable

# --- what is a size label ---------------------------------------------------------

SIZE_LABEL_RE = re.compile(
    r"^(?:\d?X{0,4}[SML]|XXS|XS|X{1,4}L|\d{1,2}XL|[2-6]X|"
    r"one ?size|free ?size|均码|"
    r"(?:EU|UK|US|RU|FR|IT|DE|INT)\s?\d{1,2}(?:[.,]5)?|"
    r"\d{2,3}(?:[.,]5)?(?:\s?[-/]\s?\d{2,3})?|"  # 44, 46-48, 38.5, 170/88
    r"\d?X{0,4}[SML]\s?(?:码|tall|petite|short|long))$",
    re.I,
)
SIZE_WORD_RE = re.compile(r"size|размер|尺码|码数|尺寸|talla|taille|größe|beden|taglia", re.I)
NUMBER_RE = re.compile(r"\d+(?:[.,]\d+)?")


def is_size_label(cell: str) -> bool:
    return bool(SIZE_LABEL_RE.match(cell.strip()))


def _has_number(cell: str) -> bool:
    return bool(NUMBER_RE.search(cell))


def looks_like_size_table(headers: list[str], rows: list[list[str]]) -> bool:
    """At least two rows of numbers, labelled by sizes (in a column or in the header)."""
    data = [r for r in rows if len(r) >= 2 and sum(_has_number(c) for c in r[1:]) >= 1]
    if len(data) < 2:
        return False
    first_col = sum(is_size_label(r[0]) for r in data)
    header_sizes = sum(is_size_label(h) for h in headers[1:])
    named = any(SIZE_WORD_RE.search(c) for c in [*headers, *(r[0] for r in rows)])
    return first_col >= 2 or header_sizes >= 2 or (named and first_col >= 1)


# --- garment vs body --------------------------------------------------------------

GARMENT_HINTS: tuple[tuple[re.Pattern[str], str], ...] = tuple(
    (re.compile(p, re.I), why)
    for p, why in (
        (r"полуобхват", "«полуобхват» — замер изделия, разложенного плоско"),
        (r"ширин[аы]", "«ширина» — замер изделия"),
        (r"по изделию|изделия|замеры (?:вещи|товара)", "сказано, что это замеры изделия"),
        (r"длина (?:по спинке|изделия|рукава|брючин)", "длина изделия, а не тела"),
        (r"garment|product measure|item measure|actual measure",
         "сказано, что это замеры изделия (garment / product measurements)"),
        (r"\bflat\b|laid flat|across|pit to pit|\bhalf\b",
         "замер поперёк изделия (flat / across / pit to pit)"),
        (r"衣长|平铺|成品|袖长|裤长|下摆|裙长",
         "китайские обозначения замеров изделия (衣长/平铺/袖长…)"),
    )
)
BODY_HINTS: tuple[tuple[re.Pattern[str], str], ...] = tuple(
    (re.compile(p, re.I), why)
    for p, why in (
        (r"параметры (?:тела|фигуры)|ваш[аиеы]? (?:мерк|параметр|обхват)|мерки тела",
         "сказано, что это параметры тела"),
        (r"(?<![а-я])рост(?![а-я])|(?<![а-я])вес(?![а-я])",
         "есть рост/вес покупателя — это подбор по фигуре"),
        (r"body measure|to fit|fits? (?:chest|bust|waist)|your (?:chest|bust|waist|hips?)",
         "сказано, что это мерки тела (body measurements / to fit)"),
        (r"\bheight\b|\bweight\b", "есть рост/вес покупателя (height / weight)"),
        (r"身高|体重|适合|建议", "есть 身高/体重 (рост/вес покупателя) — подбор по фигуре"),
    )
)
CHEST_RE = re.compile(r"груд|chest|bust|胸", re.I)
RANGE_RE = re.compile(r"^\s*\d{2,3}(?:[.,]\d)?\s?[-–~—]\s?\d{2,3}(?:[.,]\d)?\s*$")


def _numbers(cell: str) -> list[float]:
    return [float(x.replace(",", ".")) for x in NUMBER_RE.findall(cell)]


def classify_table(
    headers: list[str], rows: list[list[str]], context: str = ""
) -> tuple[str, list[str]]:
    """('garment' | 'body' | 'unknown', reasons)."""
    text = " ".join([context, *headers, *(r[0] for r in rows if r)])
    garment = [why for rx, why in GARMENT_HINTS if rx.search(text)]
    body = [why for rx, why in BODY_HINTS if rx.search(text)]

    cells = [c for r in rows for c in r[1:] if _has_number(c)]
    if cells and sum(bool(RANGE_RE.match(c)) for c in cells) * 2 >= len(cells):
        body.append("значения даны диапазонами (90-95) — так пишут мерки тела")

    # A chest column of 35-75 cm on an adult size table is a half girth: the garment laid flat.
    if headers:
        for i, h in enumerate(headers):
            if CHEST_RE.search(h) and not re.search(r"inch|дюйм|\bin\b", h, re.I):
                vals = [n for r in rows if i < len(r) for n in _numbers(r[i])[:1]]
                if len(vals) >= 2 and 35 <= median(vals) <= 75:
                    garment.append("обхват груди 35–75 см — это полуобхват изделия")
                break

    if len(garment) > len(body):
        return "garment", garment
    if len(body) > len(garment):
        return "body", body
    return "unknown", garment + body or ["в источнике не сказано, чьи это замеры"]


def table_unit(headers: list[str], context: str = "") -> str | None:
    text = " ".join([*headers, context])
    cm = re.search(r"\bcm\b|см\b|厘米|公分", text, re.I)
    inch = re.search(r"\binch(?:es)?\b|\bin\.|дюйм|\(in\)", text, re.I)
    if cm and not inch:
        return "cm"
    if inch and not cm:
        return "in"
    return None


def make_table(
    headers: list[str], rows: list[list[str]], *, source: str, context: str = "",
    title: str | None = None,
) -> SizeTable | None:
    headers = [_cell(h) for h in headers]
    rows = [[_cell(c) for c in r] for r in rows if any(_cell(c) for c in r)]
    if not looks_like_size_table(headers, rows):
        return None
    kind, why = classify_table(headers, rows, context)
    return SizeTable(
        measurement_type=kind,  # type: ignore[arg-type]
        unit=table_unit(headers, context),  # type: ignore[arg-type]
        source=source,  # type: ignore[arg-type]
        title=title,
        headers=headers,
        rows=rows[:60],
        evidence=why,
    )


def _cell(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()[:80]


# --- OCR boxes -> table rows ------------------------------------------------------


def rows_from_boxes(boxes: list[tuple[str, float, float, float, float]]) -> list[list[str]]:
    """Group OCR text boxes (text, x0, y0, x1, y1) into rows by their vertical centre."""
    items = [(t.strip(), x0, (y0 + y1) / 2, y1 - y0) for t, x0, y0, x1, y1 in boxes if t.strip()]
    if not items:
        return []
    tol = median(h for *_, h in items) * 0.6
    items.sort(key=lambda it: it[2])
    rows: list[list[tuple[str, float, float, float]]] = []
    for it in items:
        if rows and abs(it[2] - rows[-1][-1][2]) <= tol:
            rows[-1].append(it)
        else:
            rows.append([it])
    return [[t for t, *_ in sorted(r, key=lambda it: it[1])] for r in rows]


def table_from_rows(rows: list[list[str]], source: str) -> SizeTable | None:
    """First row as headers when it is mostly words; the rest as data rows."""
    if len(rows) < 3:
        return None
    head = rows[0]
    wordy = sum(_has_number(c) for c in head) * 2 < len(head)
    if wordy or any(SIZE_WORD_RE.search(c) for c in head):
        return make_table(head, rows[1:], source=source)
    return make_table([], rows, source=source)


# --- materials and fit ------------------------------------------------------------

MATERIAL_PCT_RE = re.compile(
    r"(?:(\d{1,3}(?:[.,]\d)?)\s?%\s*([A-Za-zА-Яа-яЁё一-鿿][\w一-鿿\s-]{1,30}?)"
    r"|([A-Za-zА-Яа-яЁё一-鿿][\w一-鿿\s-]{1,30}?)\s*(\d{1,3}(?:[.,]\d)?)\s?%)"
    r"(?=[,;.)/\n|]|\s*$|\s+\d|\s+[A-Za-zА-Яа-яЁё]+\s*:)",
)


def parse_materials(text: str | None) -> list[Material]:
    """'95% cotton, 5% elastane' / 'хлопок 95%; эластан 5%' → materials with percents."""
    if not text:
        return []
    out: list[Material] = []
    for m in MATERIAL_PCT_RE.finditer(text):
        pct, name = (m.group(1), m.group(2)) if m.group(1) else (m.group(4), m.group(3))
        name = re.sub(r"^(?:and|и|,)\s+", "", name.strip(" -:"), flags=re.I)
        name = re.sub(r"^.*:\s*", "", name)  # "Lining: 100% Polyester" → Polyester
        name = re.sub(r"\s+(?:and|with|и|с)$", "", name, flags=re.I).strip()
        if not name or not 0 < float(pct.replace(",", ".")) <= 100:
            continue
        mat = Material(name=name, percent=float(pct.replace(",", ".")))
        if mat not in out:
            out.append(mat)
    return out


MODEL_HEIGHT_RE = re.compile(
    r"(?:model(?:'s)? height|model is|рост модели(?: на фото)?|модель ростом|модели|模特身高|模特)"
    r"[^\n]{0,40}?(?<!\d)(1[4-9]\d|2[0-1]\d)\s?(?:cm|см|厘米)",
    re.I,
)
MODEL_SIZE_RE = re.compile(
    r"(?:model (?:is )?wearing(?: a)?(?: size)?|(?<=\s)wears (?:a )?size|"
    r"модель (?:носит|в) размер[еа]?|"
    r"размер на (?:модели|фото)|на модели размер|模特(?:穿|试穿)(?:的是)?)"
    r"\s*:?\s*([A-Z0-9]{1,4}(?:/[A-Z0-9]{1,4})?)\b",
    re.I,
)
FIT_TYPE_RE = re.compile(
    r"\b(oversized?|relaxed fit|regular fit|slim fit|skinny fit|loose fit|boxy fit|tailored fit|"
    r"straight fit|cropped fit)\b|"
    r"(оверсайз|свободн\w+ (?:крой|посадк\w+|силуэт)|полуприталенн\w+|приталенн\w+|"
    r"облегающ\w+|прям\w+ (?:крой|силуэт)|宽松|修身|直筒)",
    re.I,
)


def extract_fit(text: str) -> Fit:
    fit = Fit()
    if m := MODEL_HEIGHT_RE.search(text):
        fit.model_height_cm = float(m.group(1))
        fit.notes.append(_snippet(text, m))
    if m := MODEL_SIZE_RE.search(text):
        fit.model_size = m.group(1).upper()
        note = _snippet(text, m)
        if note not in fit.notes:
            fit.notes.append(note)
    if m := FIT_TYPE_RE.search(text):
        fit.fit_type = (m.group(1) or m.group(2)).lower()
    return fit


def _snippet(text: str, m: re.Match[str]) -> str:
    start = text.rfind("\n", 0, m.start()) + 1
    end = text.find("\n", m.end())
    return text[start: end if end != -1 else len(text)].strip()[:200]
