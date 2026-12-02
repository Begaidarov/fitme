"""One-off analysis without the web UI.

Usage:
    uv run python scripts/try_analysis.py --screen path/to/sizechart.jpg \
        --height 168 --weight 60 --chest 88 --waist 70 --hips 96 --fit "по фигуре"
"""

import argparse
import asyncio
import json
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.config import get_settings  # noqa: E402
from app.services.claude_client import AnthropicClaudeClient  # noqa: E402
from app.services.fit_analyzer import build_content, call_claude, template_context  # noqa: E402
from app.services.images import process_image  # noqa: E402
from app.services.prompts import load_seed, render_user_template  # noqa: E402


async def main(args: argparse.Namespace) -> None:
    settings = get_settings()
    system_prompt, user_template = load_seed()
    fake = SimpleNamespace(
        product=SimpleNamespace(source_url=args.url, size_text=args.sizes,
                                characteristics=args.characteristics, details=None,
                                screen_ids=args.screen),
        buyer_input=SimpleNamespace(height_cm=args.height, weight_kg=args.weight,
                                    chest=args.chest, waist=args.waist, hips=args.hips,
                                    usual_size=args.usual, fit_preference=args.fit,
                                    description=args.description, photo_ids=[]),
    )
    product_ctx, buyer_ctx = template_context(fake)
    text = render_user_template(user_template, product_ctx, buyer_ctx)
    images = []
    for n, path in enumerate(args.screen, start=1):
        img = process_image(Path(path).read_bytes())
        images.append((f"Скрин товара {n}", img.data, img.mime))
    claude = AnthropicClaudeClient(settings.anthropic_api_key.get_secret_value())
    outcome = await call_claude(
        claude, model=args.model, system=system_prompt,
        content=await build_content(images, text), temperature=0.2, max_tokens=2000,
    )
    if outcome.result:
        print(json.dumps(outcome.result.model_dump(mode="json"), ensure_ascii=False, indent=2))
    else:
        print("ERROR", outcome.error_code, outcome.error_detail)
    print(f"tokens {outcome.tokens_in}/{outcome.tokens_out}, {outcome.latency_ms} ms")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--screen", action="append", default=[])
    p.add_argument("--url")
    p.add_argument("--sizes")
    p.add_argument("--characteristics")
    p.add_argument("--height", type=int, required=True)
    p.add_argument("--weight", type=int, required=True)
    p.add_argument("--chest", type=int)
    p.add_argument("--waist", type=int)
    p.add_argument("--hips", type=int)
    p.add_argument("--usual")
    p.add_argument("--fit")
    p.add_argument("--description")
    p.add_argument("--model", default="claude-sonnet-5-5")
    asyncio.run(main(p.parse_args()))
