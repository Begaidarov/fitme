"""prompt: insufficient_data only when there is nothing to compare

Data-only migration. Claude answered "insufficient_data" for a skirt whose seller
table was read but whose largest size was too small for the buyer. If the active
fit_analysis system prompt still has the seed wording of step 5 (after 0005), a
new prompt version is created and activated with step 6: not_recommended when
even the edge size does not fit, extrapolate sizes beyond the table, and check
both readings (garment / body) before marking a zone unknown. An edited prompt
is left alone.

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-09
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0007"
down_revision: str | None = "0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

ANCHOR = "Не путай замеры изделия с мерками покупателя.\n"
STEP_6 = (
    "6. Вердикт insufficient_data ставь, только когда сравнивать не с чем: у товара нет "
    "ни размерной сетки, ни замеров, и по росту, весу и обычному размеру вывод сделать "
    "нельзя. Если сетка есть и покупателю мал (или велик) даже крайний размер из неё — "
    "это not_recommended, а не нехватка данных: прямо скажи, что в размерах из сетки вещь "
    "не подойдёт. Если среди доступных размеров есть размеры больше или меньше, чем в "
    "сетке, оцени их замеры по шагу сетки, назови подходящий размер, объясни, что это "
    "оценка, и снизь уверенность. Если неясно, замеры это изделия или тела, проверь оба "
    "варианта: когда вывод в обоих одинаков, ставь статус зоны по нему, а не «нет данных».\n"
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
        or ANCHOR not in active.system_prompt
        or "insufficient_data ставь" in active.system_prompt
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
            system_prompt=active.system_prompt.replace(ANCHOR, ANCHOR + STEP_6, 1),
            user_template=active.user_template,
            is_active=True,
            comment="«Мало данных» только когда не с чем сравнить (миграция 0007)",
            created_by="migration",
            created_at=sa.func.now(),
        )
    )


def downgrade() -> None:
    pass  # data only: earlier prompt versions stay in history and can be re-activated
