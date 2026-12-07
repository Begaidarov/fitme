"""prompt: say whose data is missing

Data-only migration. If the active fit_analysis system prompt still has the
seed wording of step 5, a new prompt version is created and activated that asks
to prefix every missing_data item with "У товара нет: …" (garment / seller data)
or "От вас: …" (buyer data). An edited prompt is left alone.

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-07
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

OLD_STEP = "5. Если данных не хватает для рекомендации, так и скажи и перечисли, что добавить."
NEW_STEP = (
    OLD_STEP + " В missing_data начинай каждый пункт с того, чьих данных не хватает: "
    "«У товара нет: …» — замеры изделия и сведения от продавца, "
    "«От вас: …» — мерки и сведения покупателя. "
    "Не путай замеры изделия с мерками покупателя."
)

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
    conn = op.get_bind()
    active = conn.execute(
        sa.select(prompts.c.id, prompts.c.key, prompts.c.system_prompt, prompts.c.user_template)
        .where(prompts.c.key == "fit_analysis", prompts.c.is_active.is_(True))
    ).first()
    if (
        active is None
        or OLD_STEP not in active.system_prompt
        or "У товара нет" in active.system_prompt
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
            system_prompt=active.system_prompt.replace(OLD_STEP, NEW_STEP, 1),
            user_template=active.user_template,
            is_active=True,
            comment="В «Чего не хватило» указано, чьих данных нет (миграция 0005)",
            created_by="migration",
            created_at=sa.func.now(),
        )
    )


def downgrade() -> None:
    pass  # data only: earlier prompt versions stay in history and can be re-activated
