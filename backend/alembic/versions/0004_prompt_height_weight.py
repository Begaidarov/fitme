"""prompt: always use height and weight

Data-only migration. If the active fit_analysis system prompt still has the
seed wording of step 3 (height and weight only when measurements are missing),
a new prompt version asking to always use them is created and activated.
An edited prompt is left alone.

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-07
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

OLD_STEP = (
    "3. Сравни с замерами покупателя и его предпочтением посадки. "
    "Если замеров нет — оцени по росту, весу и обычному размеру и снизь уверенность."
)
NEW_STEP = (
    "3. Сравни с замерами покупателя и его предпочтением посадки. "
    "Рост и вес учитывай всегда, даже когда замеры есть: рост — для длины изделия, "
    "длины рукава и того, где окажется талия и низ вещи; рост вместе с весом — для общего "
    "телосложения и выбора между соседними размерами. "
    "Если замеров нет — оцени по росту, весу и обычному размеру и снизь уверенность."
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
    if active is None or OLD_STEP not in active.system_prompt:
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
            comment="Рост и вес учитываются всегда, а не только без замеров (миграция 0004)",
            created_by="migration",
            created_at=sa.func.now(),
        )
    )


def downgrade() -> None:
    pass  # data only: earlier prompt versions stay in history and can be re-activated
