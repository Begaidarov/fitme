"""shoes and virtual try-on

Adds buyer_inputs.foot_length / foot_width and the try_ons table. If the active
fit_analysis prompt still has the seed wording, a new prompt version is created
and activated that renders the foot measurements, names the shoe zones, adds
step 8 (shoes: foot length against insole length) and step 9 (size_looks for
the try-on picture). An edited prompt is left alone.

Revision ID: 0011
Revises: 0010
Create Date: 2026-12-15
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0011"
down_revision: str | None = "0010"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

ZONES_ANCHOR = "для верха — плечи, грудь, талия, рукав, длина)"
ZONES_NEW = "для верха — плечи, грудь, талия, рукав, длина; для обуви — стопа и полнота)"
NECK_ANCHOR = 'обхват шеи {{ buyer.neck or "—" }}\n'
FOOT_LINE = (
    'Стопа: длина {{ buyer.foot_length or "—" }} см, '
    'ширина {{ buyer.foot_width or "—" }} см\n'
)
STEP_ANCHOR = "Это мнения, а не замеры, и они не важнее сетки продавца.\n"
STEPS_NEW = (
    "8. Обувь подбирай по длине стопы, а не по номеру размера: сравни её с длиной стельки "
    "из сетки продавца. Стелька должна быть длиннее стопы на 0,5–1 см, у зимней и спортивной "
    "обуви — на 1–1,5 см. Если в сетке только номера, переведи их в длину стельки по таблице "
    "бренда или стандарту и помни, что RU, EU, US и UK различаются; снизь уверенность. "
    "Учитывай ширину стопы и полноту модели: широкой стопе нужен запас или модель с "
    "увеличенной полнотой, на узкой стопе обувь может болтаться. Если длины стопы нет, "
    "попроси её измерить, а не угадывай по обычному размеру.\n"
    "9. Заполни size_looks для виртуальной примерки: рекомендованный размер, альтернативный "
    "и обычный размер покупателя, если он есть у товара и отличается. summary — одно "
    "предложение по-русски, как сядет этот размер. look — по-английски, для модели, которая "
    "дорисует вещь на фото покупателя: где заканчивается каждый край относительно тела "
    "(trouser hem ends about 5 cm above the ankle bone, ankles exposed; sleeves cover half of "
    "the palm; hem at mid-thigh) и где вещь свободна или натянута (fabric pulls across the "
    "chest with horizontal strain wrinkles; extra fabric gathers at the waist; shoulder seams "
    "drop 4 cm below the shoulder). Не приукрашивай: если вещь велика, мала или коротка, это "
    "должно быть видно.\n"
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
    op.add_column("buyer_inputs", sa.Column("foot_length", sa.Float(), nullable=True))
    op.add_column("buyer_inputs", sa.Column("foot_width", sa.Float(), nullable=True))
    op.create_table(
        "try_ons",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("analysis_id", sa.Uuid(), sa.ForeignKey("analyses.id"), nullable=False),
        sa.Column("size", sa.String(64), nullable=False),
        sa.Column("photo_id", sa.Uuid(), nullable=False),
        sa.Column("result_id", sa.Uuid(), nullable=True),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("fit_summary", sa.Text(), nullable=True),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("model", sa.String(64), nullable=False),
        sa.Column("latency_ms", sa.Integer(), nullable=True),
        sa.Column("consent_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_try_ons_analysis_id", "try_ons", ["analysis_id"])
    op.create_index("ix_try_ons_status", "try_ons", ["status"])
    op.create_index("ix_try_ons_created_at", "try_ons", ["created_at"])

    conn = op.get_bind()
    active = conn.execute(
        sa.select(prompts.c.id, prompts.c.key, prompts.c.system_prompt, prompts.c.user_template)
        .where(prompts.c.key == "fit_analysis", prompts.c.is_active.is_(True))
    ).first()
    if (
        active is None
        or ZONES_ANCHOR not in active.system_prompt
        or STEP_ANCHOR not in active.system_prompt
        or NECK_ANCHOR not in active.user_template
        or "buyer.foot_length" in active.user_template
    ):
        return
    last = conn.execute(
        sa.select(sa.func.max(prompts.c.version)).where(prompts.c.key == active.key)
    ).scalar_one()
    system_prompt = active.system_prompt.replace(ZONES_ANCHOR, ZONES_NEW, 1).replace(
        STEP_ANCHOR, STEP_ANCHOR + STEPS_NEW, 1
    )
    user_template = active.user_template.replace(NECK_ANCHOR, NECK_ANCHOR + FOOT_LINE, 1)
    conn.execute(prompts.update().where(prompts.c.id == active.id).values(is_active=False))
    conn.execute(
        prompts.insert().values(
            key=active.key,
            version=last + 1,
            system_prompt=system_prompt,
            user_template=user_template,
            is_active=True,
            comment="Обувь и описание посадки для примерки (миграция 0011)",
            created_by="migration",
            created_at=sa.func.now(),
        )
    )


def downgrade() -> None:
    op.drop_table("try_ons")
    op.drop_column("buyer_inputs", "foot_width")
    op.drop_column("buyer_inputs", "foot_length")
