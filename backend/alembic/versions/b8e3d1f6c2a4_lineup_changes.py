import sqlalchemy as sa
import sqlmodel
from alembic import op

revision = 'b8e3d1f6c2a4'
down_revision = 'a6f1c3d8e2b5'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'lineup_change',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('match_id', sa.Integer(), nullable=False),
        sa.Column('team_id', sa.Integer(), nullable=False),
        sa.Column('player_id', sa.Integer(), nullable=False),
        sa.Column('kind', sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.ForeignKeyConstraint(['match_id'], ['match.id'], ),
        sa.ForeignKeyConstraint(['player_id'], ['player.id'], ),
        sa.ForeignKeyConstraint(['team_id'], ['team.id'], ),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('match_id', 'player_id', name='uq_lineup_change_match_player'),
    )
    op.create_index(op.f('ix_lineup_change_match_id'), 'lineup_change', ['match_id'], unique=False)
    op.create_index(op.f('ix_lineup_change_player_id'), 'lineup_change', ['player_id'],
                    unique=False)
    op.create_index(op.f('ix_lineup_change_team_id'), 'lineup_change', ['team_id'], unique=False)


def downgrade() -> None:
    op.drop_index(op.f('ix_lineup_change_team_id'), table_name='lineup_change')
    op.drop_index(op.f('ix_lineup_change_player_id'), table_name='lineup_change')
    op.drop_index(op.f('ix_lineup_change_match_id'), table_name='lineup_change')
    op.drop_table('lineup_change')
