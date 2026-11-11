import sqlalchemy as sa
from alembic import op

revision = 'd2d606481f57'
down_revision = 'a3c9e5f1b7d2'
branch_labels = None
depends_on = None

DELETED_MATCHDAYS = 'SELECT id FROM "matchday" WHERE deleted_at IS NOT NULL'
DELETED_MATCHES = f'SELECT id FROM "match" WHERE matchday_id IN ({DELETED_MATCHDAYS})'
DELETED_TEAMS = f'SELECT id FROM "team" WHERE matchday_id IN ({DELETED_MATCHDAYS})'


def upgrade() -> None:
    op.execute(f'DELETE FROM "goal" WHERE match_id IN ({DELETED_MATCHES})')
    op.execute(f'DELETE FROM "match" WHERE matchday_id IN ({DELETED_MATCHDAYS})')
    op.execute(f'DELETE FROM "teammember" WHERE team_id IN ({DELETED_TEAMS})')
    op.execute(f'DELETE FROM "team" WHERE matchday_id IN ({DELETED_MATCHDAYS})')
    op.execute('DELETE FROM "matchday" WHERE deleted_at IS NOT NULL')
    op.drop_column('matchday', 'deleted_at')


def downgrade() -> None:
    op.add_column('matchday', sa.Column('deleted_at', sa.DateTime(), nullable=True))
