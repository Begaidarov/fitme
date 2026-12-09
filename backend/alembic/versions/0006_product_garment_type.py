"""product garment type

Adds products.garment_type (top / bottom / full), chosen in the form or
detected from the product link. If the active fit_analysis prompt still has
the seed wording, a new prompt version is created and activated that shows the
garment type and tells Claude to judge only the zones that matter for it; an
edited prompt is left alone.

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-09
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

OLD_LINE = 'Ссылка: {{ product.source_url or "не указана" }}\n'
NEW_LINE = OLD_LINE + 'Тип вещи: {{ product.garment_type or "не указан" }}\n'
OLD_STEP = "Если замеров нет — оцени по росту, весу и обычному размеру и снизь уверенность."
NEW_STEP = (
    OLD_STEP + " Учитывай тип вещи: оценивай только зоны, важные для неё (для низа — талия, "
    "бёдра, длина; для верха — плечи, грудь, талия, рукав, длина), и не проси мерки, "
    "которые для этого типа не нужны. Если тип не указан, определи его по данным товара."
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
    op.add_column("products", sa.Column("garment_type", sa.String(16), nullable=True))

    conn = op.get_bind()
    active = conn.execute(
        sa.select(prompts.c.id, prompts.c.key, prompts.c.system_prompt, prompts.c.user_template)
        .where(prompts.c.key == "fit_analysis", prompts.c.is_active.is_(True))
    ).first()
    if (
        active is None
        or OLD_LINE not in active.user_template
        or OLD_STEP not in active.system_prompt
        or "product.garment_type" in active.user_template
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
            user_template=active.user_template.replace(OLD_LINE, NEW_LINE, 1),
            is_active=True,
            comment="Тип вещи: оцениваются только нужные зоны (миграция 0006)",
            created_by="migration",
            created_at=sa.func.now(),
        )
    )


def downgrade() -> None:
    op.drop_column("products", "garment_type")
