import sqlalchemy as sa
from alembic import op

revision = 'c5f2a8d4e1b7'
down_revision = 'b8e3d1f6c2a4'
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table('teammember') as batch_op:
        batch_op.add_column(
            sa.Column('goalkeeper', sa.Boolean(), nullable=False, server_default=sa.false()),
        )


def downgrade() -> None:
    op.execute("UPDATE lineup_change SET kind = 'in' WHERE kind = 'goalkeeper'")
    with op.batch_alter_table('teammember') as batch_op:
        batch_op.drop_column('goalkeeper')
