"""buyer fit extras: inseam, thigh, neck, reference garment; reviews in the prompt

Adds buyer_inputs.inseam, thigh, neck and reference_item. If the active
fit_analysis prompt still has the seed wording, a new prompt version is created
and activated that renders them and adds step 7: a garment that fits is the
main reference, buyer reviews from the product page are hints. An edited
prompt is left alone.

Revision ID: 0010
Revises: 0009
Create Date: 2026-12-15
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0010"
down_revision: str | None = "0009"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

MEASURES_ANCHOR = 'длина рукава {{ buyer.sleeve_length or "—" }}\n'
MEASURES_NEW = (
    'длина рукава {{ buyer.sleeve_length or "—" }}, '
    'длина ног по внутреннему шву {{ buyer.inseam or "—" }}, '
    'обхват бедра (одной ноги) {{ buyer.thigh or "—" }}, '
    'обхват шеи {{ buyer.neck or "—" }}\n'
)
USUAL_ANCHOR = 'Обычно носит: {{ buyer.usual_size or "—" }}\n'
REFERENCE_LINE = 'Вещь, которая хорошо сидит: {{ buyer.reference_item or "—" }}\n'
STEP_ANCHOR = "а не «нет данных».\n"
STEP_7 = (
    "7. Если покупатель описал вещь, которая хорошо на нём сидит, это главный ориентир: "
    "сравни её размер и замеры с сеткой товара — вещь с вещью сравнивать точнее, чем тело "
    "с вещью. Отзывы покупателей со страницы товара учитывай как подсказку: маломерит или "
    "большемерит вещь и какой размер подошёл людям похожей комплекции. Это мнения, а не "
    "замеры, и они не важнее сетки продавца.\n"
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
    op.add_column("buyer_inputs", sa.Column("inseam", sa.Integer(), nullable=True))
    op.add_column("buyer_inputs", sa.Column("thigh", sa.Integer(), nullable=True))
    op.add_column("buyer_inputs", sa.Column("neck", sa.Integer(), nullable=True))
    op.add_column("buyer_inputs", sa.Column("reference_item", sa.String(300), nullable=True))

    conn = op.get_bind()
    active = conn.execute(
        sa.select(prompts.c.id, prompts.c.key, prompts.c.system_prompt, prompts.c.user_template)
        .where(prompts.c.key == "fit_analysis", prompts.c.is_active.is_(True))
    ).first()
    if (
        active is None
        or MEASURES_ANCHOR not in active.user_template
        or USUAL_ANCHOR not in active.user_template
        or STEP_ANCHOR not in active.system_prompt
        or "buyer.inseam" in active.user_template
    ):
        return
    last = conn.execute(
        sa.select(sa.func.max(prompts.c.version)).where(prompts.c.key == active.key)
    ).scalar_one()
    user_template = active.user_template.replace(MEASURES_ANCHOR, MEASURES_NEW, 1).replace(
        USUAL_ANCHOR, USUAL_ANCHOR + REFERENCE_LINE, 1
    )
    conn.execute(prompts.update().where(prompts.c.id == active.id).values(is_active=False))
    conn.execute(
        prompts.insert().values(
            key=active.key,
            version=last + 1,
            system_prompt=active.system_prompt.replace(STEP_ANCHOR, STEP_ANCHOR + STEP_7, 1),
            user_template=user_template,
            is_active=True,
            comment="Шов, бедро, шея, вещь-ориентир, отзывы (миграция 0010)",
            created_by="migration",
            created_at=sa.func.now(),
        )
    )


def downgrade() -> None:
    for column in ("reference_item", "neck", "thigh", "inseam"):
        op.drop_column("buyer_inputs", column)
