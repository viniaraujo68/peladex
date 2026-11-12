import sqlalchemy as sa
import sqlmodel
from alembic import op

revision = 'e7a2c4f8b1d3'
down_revision = 'b4e8f2a6c9d1'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'player_photo',
        sa.Column('player_id', sa.Integer(), nullable=False),
        sa.Column('content', sa.LargeBinary(), nullable=False),
        sa.Column('content_type', sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['player_id'], ['player.id'], ),
        sa.PrimaryKeyConstraint('player_id'),
    )


def downgrade() -> None:
    op.drop_table('player_photo')
