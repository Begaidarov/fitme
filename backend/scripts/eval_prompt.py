"""Run the active (or given) prompt over every case in tests/fixtures/cases/.

Usage:
    uv run python scripts/eval_prompt.py                 # active prompt from the DB
    uv run python scripts/eval_prompt.py --case wb-dress-001
Prints a table and the share of matches (PRD target: ≥ 80 %).
Needs ANTHROPIC_API_KEY and a seeded database.
"""

import argparse
import asyncio
import json
import re
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.config import get_settings  # noqa: E402
from app.core.db import make_sessionmaker  # noqa: E402
from app.services.claude_client import AnthropicClaudeClient  # noqa: E402
from app.services.fit_analyzer import build_content, call_claude, template_context  # noqa: E402
from app.services.images import process_image  # noqa: E402
from app.services.prompts import (  # noqa: E402
    get_active_prompt,
    get_check_settings,
    render_user_template,
)

FIXTURES = Path(__file__).resolve().parents[1] / "tests" / "fixtures"


def normalize_size(size: str) -> str:
    """'M (46)' -> 'M', 'Один размер (единственный)' -> 'ОДИН РАЗМЕР'."""
    size = re.sub(r"\([^)]*\)", " ", size)
    return " ".join(size.replace("ё", "е").replace("Ё", "Е").upper().split())


def size_matches(got: str, acceptable: list[str]) -> bool:
    return normalize_size(got) in {normalize_size(s) for s in acceptable}


def load_cases(only: str | None) -> list[dict]:
    cases = []
    for path in sorted((FIXTURES / "cases").glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        if only and data.get("name") != only:
            continue
        cases.append(data)
    return cases


def images_for(paths: list[str], label: str) -> list[tuple[str, bytes, str]]:
    out = []
    for n, rel in enumerate(paths, start=1):
        path = FIXTURES / rel
        if not path.exists():
            print(f"  ! missing {rel}")
            continue
        img = process_image(path.read_bytes())
        out.append((f"{label} {n}", img.data, img.mime))
    return out


async def main(only: str | None) -> None:
    settings = get_settings()
    maker = make_sessionmaker(settings.database_url)
    async with maker() as session:
        prompt = await get_active_prompt(session)
        cfg = await get_check_settings(session)
    claude = AnthropicClaudeClient(settings.anthropic_api_key.get_secret_value())

    cases = load_cases(only)
    matched = total = 0
    print(f"prompt v{prompt.version}, model {cfg.model}, cases: {len(cases)}\n")
    for case in cases:
        p, b = case["product"], case["buyer"]
        fake = SimpleNamespace(
            product=SimpleNamespace(
                **{k: p.get(k) for k in ("source_url", "size_text", "characteristics", "details")},
                screen_ids=p.get("screens", []),
            ),
            buyer_input=SimpleNamespace(
                **{
                    k: b.get(k)
                    for k in (
                        "height_cm",
                        "weight_kg",
                        "chest",
                        "waist",
                        "hips",
                        "usual_size",
                        "fit_preference",
                        "description",
                    )
                },
                photo_ids=b.get("photos", []),
            ),
        )
        product_ctx, buyer_ctx = template_context(fake)
        text = render_user_template(prompt.user_template, product_ctx, buyer_ctx)
        images = images_for(p.get("screens", []), "Скрин товара")
        images += images_for(b.get("photos", []), "Фото покупателя")
        outcome = await call_claude(
            claude,
            model=cfg.model,
            system=prompt.system_prompt,
            content=await build_content(images, text),
            temperature=cfg.temperature,
            max_tokens=cfg.max_tokens,
        )
        expected = case.get("expected", {})
        acceptable = expected.get("acceptable", [expected.get("size", "")])
        got = (outcome.result.recommended_size or "—") if outcome.result else "ERROR"
        ok = size_matches(got, acceptable)
        total += 1
        matched += ok
        verdict = outcome.result.verdict if outcome.result else outcome.error_code
        print(
            f"{'✓' if ok else '✗'} {case['name']:<24} got {got:<10} "
            f"expected {expected.get('size')!s:<10} {verdict:<20} "
            f"{outcome.tokens_in}/{outcome.tokens_out} tok  {outcome.latency_ms} ms"
        )
    if total:
        print(f"\nmatched {matched}/{total} = {matched / total:.0%}")
    await maker.kw["bind"].dispose()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--case")
    asyncio.run(main(parser.parse_args().case))
