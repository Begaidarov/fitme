"""buyer shoulder width

Adds buyer_inputs.shoulders. If the active fit_analysis prompt still has the
seed line with measurements, a new prompt version that also renders shoulders
is created and activated (prompts are never edited in place). A prompt that was
already changed in the admin panel is left alone.

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-07
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

OLD_LINE = (
    'Обхваты: грудь {{ buyer.chest or "—" }}, талия {{ buyer.waist or "—" }}, '
    'бёдра {{ buyer.hips or "—" }}'
)
NEW_LINE = OLD_LINE + ', ширина плеч {{ buyer.shoulders or "—" }}'

prompts = sa.table(
    "prompt_templates",
    sa.column("id", sa.Integer),
    sa.column("key", sa.String),
    sa.column("version", sa.Integer),
    sa.column("system_prompt", sa.Text),
    sa.column("user_template", sa.Text),
    sa.column("is_active", sa.Boolean),
    sa.column("comment", sa.String),
    sa.column("created_by", sa.String),
    sa.column("created_at", sa.DateTime(timezone=True)),
)


def upgrade() -> None:
    op.add_column("buyer_inputs", sa.Column("shoulders", sa.Integer(), nullable=True))

    conn = op.get_bind()
    active = conn.execute(
        sa.select(prompts.c.id, prompts.c.key, prompts.c.system_prompt, prompts.c.user_template)
        .where(prompts.c.key == "fit_analysis", prompts.c.is_active.is_(True))
    ).first()
    if active is None or OLD_LINE not in active.user_template or "buyer.shoulders" in (
        active.user_template
    ):
        return
    last = conn.execute(
        sa.select(sa.func.max(prompts.c.version)).where(prompts.c.key == active.key)
    ).scalar_one()
    conn.execute(prompts.update().where(prompts.c.id == active.id).values(is_active=False))
    conn.execute(
        prompts.insert().values(
            key=active.key,
            version=last + 1,
            system_prompt=active.system_prompt,
            user_template=active.user_template.replace(OLD_LINE, NEW_LINE),
            is_active=True,
            comment="Добавлена ширина плеч покупателя (миграция 0002)",
            created_by="migration",
            created_at=sa.func.now(),
        )
    )


def downgrade() -> None:
    op.drop_column("buyer_inputs", "shoulders")
