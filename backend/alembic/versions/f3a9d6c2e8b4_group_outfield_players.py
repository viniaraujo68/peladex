import sqlalchemy as sa
from alembic import op

revision = 'f3a9d6c2e8b4'
down_revision = 'e7a2c4f8b1d3'
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table('group') as batch_op:
        batch_op.add_column(sa.Column('outfield_players', sa.Integer(), nullable=False,
                                      server_default='7'))


def downgrade() -> None:
    with op.batch_alter_table('group') as batch_op:
        batch_op.drop_column('outfield_players')
