"""Idempotent seed: active prompt v1, default check settings, admin user.

Usage: uv run python scripts/seed.py
"""

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import select  # noqa: E402

from app.core.config import get_settings  # noqa: E402
from app.core.db import make_sessionmaker  # noqa: E402
from app.core.security import hash_password  # noqa: E402
from app.models import AdminUser, PromptTemplate  # noqa: E402
from app.services.prompts import PROMPT_KEY, get_check_settings, load_seed  # noqa: E402


async def seed() -> None:
    settings = get_settings()
    maker = make_sessionmaker(settings.database_url)
    async with maker() as session:
        exists = await session.scalar(
            select(PromptTemplate).where(PromptTemplate.key == PROMPT_KEY)
        )
        if exists is None:
            system_prompt, user_template = load_seed()
            session.add(
                PromptTemplate(
                    key=PROMPT_KEY,
                    version=1,
                    system_prompt=system_prompt,
                    user_template=user_template,
                    is_active=True,
                    comment="Стартовая версия (seed)",
                    created_by="seed",
                )
            )
            print("prompt fit_analysis v1 created")

        await get_check_settings(session)  # creates defaults if missing

        email = settings.admin_email.strip().lower()
        password = settings.admin_password.get_secret_value()
        if email and password:
            admin = await session.scalar(select(AdminUser).where(AdminUser.email == email))
            if admin is None:
                session.add(AdminUser(email=email, password_hash=hash_password(password)))
                print(f"admin {email} created")
        else:
            print("ADMIN_EMAIL / ADMIN_PASSWORD not set — admin user skipped")
        await session.commit()
    await maker.kw["bind"].dispose()


if __name__ == "__main__":
    asyncio.run(seed())
