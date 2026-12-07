"""buyer sleeve length

Adds buyer_inputs.sleeve_length. Like 0002: if the active fit_analysis prompt
still has the measurements line with shoulders, a new prompt version that also
renders sleeve length is created and activated; an edited prompt is left alone.

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-07
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

OLD_PART = ', ширина плеч {{ buyer.shoulders or "—" }}'
NEW_PART = OLD_PART + ', длина рукава {{ buyer.sleeve_length or "—" }}'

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
    op.add_column("buyer_inputs", sa.Column("sleeve_length", sa.Integer(), nullable=True))

    conn = op.get_bind()
    active = conn.execute(
        sa.select(prompts.c.id, prompts.c.key, prompts.c.system_prompt, prompts.c.user_template)
        .where(prompts.c.key == "fit_analysis", prompts.c.is_active.is_(True))
    ).first()
    if (
        active is None
        or OLD_PART not in active.user_template
        or "buyer.sleeve_length" in active.user_template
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
            user_template=active.user_template.replace(OLD_PART, NEW_PART, 1),
            is_active=True,
            comment="Добавлена длина рукава покупателя (миграция 0003)",
            created_by="migration",
            created_at=sa.func.now(),
        )
    )


def downgrade() -> None:
    op.drop_column("buyer_inputs", "sleeve_length")
