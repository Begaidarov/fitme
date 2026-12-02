"""Prompt templates and check settings stored in the database."""

import re
from pathlib import Path
from typing import Any

from jinja2 import TemplateSyntaxError, Undefined
from jinja2.sandbox import SandboxedEnvironment
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import CheckSettings, PromptTemplate

PROMPT_KEY = "fit_analysis"
SEED_FILE = Path(__file__).resolve().parents[2] / "prompts" / "seed" / "fit_analysis.md"

# Templates are edited in the admin panel → render them in a sandbox.
_env = SandboxedEnvironment(autoescape=False, undefined=Undefined, keep_trailing_newline=False)


class PromptTemplateError(ValueError):
    pass


def validate_template(source: str) -> None:
    try:
        _env.parse(source)
    except TemplateSyntaxError as exc:
        raise PromptTemplateError(f"Ошибка в шаблоне, строка {exc.lineno}: {exc.message}") from exc


def render_user_template(source: str, product: dict[str, Any], buyer: dict[str, Any]) -> str:
    try:
        return _env.from_string(source).render(product=product, buyer=buyer).strip()
    except TemplateSyntaxError as exc:
        raise PromptTemplateError(str(exc)) from exc


def parse_seed(text: str) -> tuple[str, str]:
    """Extract system_prompt and user_template from prompts/seed/fit_analysis.md."""

    def block(heading: str, lang: str) -> str:
        pattern = rf"## {heading}.*?```{lang}\n(.*?)\n```"
        match = re.search(pattern, text, flags=re.S)
        if not match:
            raise ValueError(f"section {heading!r} not found in seed prompt")
        return match.group(1).strip()

    return block("system_prompt", "text"), block("user_template", "jinja")


def load_seed() -> tuple[str, str]:
    return parse_seed(SEED_FILE.read_text(encoding="utf-8"))


async def get_active_prompt(session: AsyncSession, key: str = PROMPT_KEY) -> PromptTemplate:
    prompt = await session.scalar(
        select(PromptTemplate).where(PromptTemplate.key == key, PromptTemplate.is_active)
    )
    if prompt is None:
        raise LookupError("No active prompt — run scripts/seed.py")
    return prompt


async def get_check_settings(session: AsyncSession) -> CheckSettings:
    settings = await session.get(CheckSettings, 1)
    if settings is None:
        settings = CheckSettings(id=1)
        session.add(settings)
        await session.commit()
        await session.refresh(settings)
    return settings
