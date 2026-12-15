"""buyer body type

Adds buyer_inputs.body_type (hourglass / rectangle / pear / inverted_triangle /
apple), picked by the buyer in the form. If the active fit_analysis prompt still
has the seed measurements line, a new prompt version that also renders the body
type is created and activated; an edited prompt is left alone.

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-15
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0008"
down_revision: str | None = "0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

ANCHOR = 'длина рукава {{ buyer.sleeve_length or "—" }}\n'
NEW_LINE = 'Тип фигуры (со слов покупателя): {{ buyer.body_type or "—" }}\n'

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
    op.add_column("buyer_inputs", sa.Column("body_type", sa.String(24), nullable=True))

    conn = op.get_bind()
    active = conn.execute(
        sa.select(prompts.c.id, prompts.c.key, prompts.c.system_prompt, prompts.c.user_template)
        .where(prompts.c.key == "fit_analysis", prompts.c.is_active.is_(True))
    ).first()
    if (
        active is None
        or ANCHOR not in active.user_template
        or "buyer.body_type" in active.user_template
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
            user_template=active.user_template.replace(ANCHOR, ANCHOR + NEW_LINE, 1),
            is_active=True,
            comment="Добавлен тип фигуры покупателя (миграция 0008)",
            created_by="migration",
            created_at=sa.func.now(),
        )
    )


def downgrade() -> None:
    op.drop_column("buyer_inputs", "body_type")
