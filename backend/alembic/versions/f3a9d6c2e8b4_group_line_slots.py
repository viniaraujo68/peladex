import sqlalchemy as sa
from alembic import op

revision = 'f3a9d6c2e8b4'
down_revision = 'e7a2c4f8b1d3'
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table('group') as batch_op:
        batch_op.add_column(sa.Column('defense_slots', sa.Integer(), nullable=False,
                                      server_default='3'))
        batch_op.add_column(sa.Column('midfield_slots', sa.Integer(), nullable=False,
                                      server_default='3'))
        batch_op.add_column(sa.Column('attack_slots', sa.Integer(), nullable=False,
                                      server_default='1'))


def downgrade() -> None:
    with op.batch_alter_table('group') as batch_op:
        batch_op.drop_column('attack_slots')
        batch_op.drop_column('midfield_slots')
        batch_op.drop_column('defense_slots')
