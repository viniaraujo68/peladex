"""matchday tracking level

Revision ID: d9b4e7a1c3f6
Revises: c5f2a8d4e1b7
"""
import sqlalchemy as sa
from alembic import op

revision = 'd9b4e7a1c3f6'
down_revision = 'c5f2a8d4e1b7'
branch_labels = None
depends_on = None

LEVEL_FROM_FLAGS = """
    CASE
        WHEN NOT track_scorers THEN 'score'
        WHEN track_assists THEN 'assists'
        ELSE 'scorers'
    END
"""


def upgrade() -> None:
    with op.batch_alter_table('group', schema=None) as batch_op:
        batch_op.add_column(
            sa.Column(
                'default_tracking_level',
                sa.String(),
                nullable=False,
                server_default='scorers',
            ),
        )
    with op.batch_alter_table('matchday', schema=None) as batch_op:
        batch_op.add_column(
            sa.Column(
                'tracking_level',
                sa.String(),
                nullable=False,
                server_default='scorers',
            ),
        )
    op.execute(f'UPDATE "group" SET default_tracking_level = {LEVEL_FROM_FLAGS}')
    op.execute(
        'UPDATE matchday SET tracking_level = ('
        'SELECT default_tracking_level FROM "group" WHERE "group".id = matchday.group_id)',
    )
    with op.batch_alter_table('group', schema=None) as batch_op:
        batch_op.drop_column('track_assists')
        batch_op.drop_column('track_scorers')


def downgrade() -> None:
    with op.batch_alter_table('group', schema=None) as batch_op:
        batch_op.add_column(
            sa.Column(
                'track_scorers',
                sa.Boolean(),
                nullable=False,
                server_default=sa.true(),
            ),
        )
        batch_op.add_column(
            sa.Column(
                'track_assists',
                sa.Boolean(),
                nullable=False,
                server_default=sa.false(),
            ),
        )
    op.execute(
        'UPDATE "group" SET '
        "track_scorers = (default_tracking_level <> 'score'), "
        "track_assists = (default_tracking_level = 'assists')",
    )
    with op.batch_alter_table('matchday', schema=None) as batch_op:
        batch_op.drop_column('tracking_level')
    with op.batch_alter_table('group', schema=None) as batch_op:
        batch_op.drop_column('default_tracking_level')
