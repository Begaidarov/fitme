"""buyer gender

Adds buyer_inputs.gender (female / male), picked together with the body type.
If the active fit_analysis prompt still has the seed body type line, a new
prompt version that also renders the gender is created and activated; an edited
prompt is left alone. (The new body type "trapezoid" needs no schema change:
body_type is a plain string column.)

Revision ID: 0009
Revises: 0008
Create Date: 2026-12-15
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0009"
down_revision: str | None = "0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

ANCHOR = 'Тип фигуры (со слов покупателя): {{ buyer.body_type or "—" }}\n'
NEW_LINE = 'Пол: {{ buyer.gender or "—" }}\n'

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
    op.add_column("buyer_inputs", sa.Column("gender", sa.String(8), nullable=True))

    conn = op.get_bind()
    active = conn.execute(
        sa.select(prompts.c.id, prompts.c.key, prompts.c.system_prompt, prompts.c.user_template)
        .where(prompts.c.key == "fit_analysis", prompts.c.is_active.is_(True))
    ).first()
    if (
        active is None
        or ANCHOR not in active.user_template
        or "buyer.gender" in active.user_template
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
            user_template=active.user_template.replace(ANCHOR, NEW_LINE + ANCHOR, 1),
            is_active=True,
            comment="Добавлен пол покупателя (миграция 0009)",
            created_by="migration",
            created_at=sa.func.now(),
        )
    )


def downgrade() -> None:
    op.drop_column("buyer_inputs", "gender")
