import sqlalchemy as sa
import sqlmodel
from alembic import op

revision = 'b4e8f2a6c9d1'
down_revision = 'c693df0be5ec'
branch_labels = None
depends_on = None

POSITIONS = [
    ('goalkeeper', 'goalkeeper'),
    ('left_back', 'defense'),
    ('center_back', 'defense'),
    ('right_back', 'defense'),
    ('left_midfielder', 'midfield'),
    ('midfielder', 'midfield'),
    ('right_midfielder', 'midfield'),
    ('defensive_midfielder', 'midfield'),
    ('left_winger', 'attack'),
    ('forward', 'attack'),
    ('right_winger', 'attack'),
]


def upgrade() -> None:
    position = op.create_table(
        'position',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('code', sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column('line', sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column('sort_index', sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('code'),
    )
    op.bulk_insert(
        position,
        [
            {'code': code, 'line': line, 'sort_index': index}
            for index, (code, line) in enumerate(POSITIONS)
        ],
    )
    op.create_table(
        'player_position',
        sa.Column('player_id', sa.Integer(), nullable=False),
        sa.Column('position_id', sa.Integer(), nullable=False),
        sa.Column('rank', sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(['player_id'], ['player.id'], ),
        sa.ForeignKeyConstraint(['position_id'], ['position.id'], ),
        sa.PrimaryKeyConstraint('player_id', 'position_id'),
        sa.UniqueConstraint('player_id', 'rank', name='uq_player_position_rank'),
    )
    with op.batch_alter_table('player') as batch_op:
        batch_op.add_column(sa.Column('birth_date', sa.Date(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table('player') as batch_op:
        batch_op.drop_column('birth_date')
    op.drop_table('player_position')
    op.drop_table('position')
