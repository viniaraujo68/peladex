"""drop group show ratings

Revision ID: a3c9e5f1b7d2
Revises: e2b7c5d9a1f3
Create Date: 2026-11-10 12:00:00.000000

"""
from alembic import op
import sqlalchemy as sa

revision = 'a3c9e5f1b7d2'
down_revision = 'e2b7c5d9a1f3'
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table('group') as batch_op:
        batch_op.drop_column('show_ratings')


def downgrade() -> None:
    op.add_column(
        'group',
        sa.Column('show_ratings', sa.Boolean(), nullable=False, server_default=sa.true()),
    )
