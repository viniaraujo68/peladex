import sqlalchemy as sa
from alembic import op

revision = 'c693df0be5ec'
down_revision = 'd2d606481f57'
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table('group') as batch_op:
        batch_op.add_column(sa.Column('owner_id', sa.Integer(), nullable=True))
    op.execute(
        'UPDATE "group" SET owner_id = '
        '(SELECT MIN(user_id) FROM "groupowner" WHERE "groupowner".group_id = "group".id)'
    )
    with op.batch_alter_table('group') as batch_op:
        batch_op.alter_column('owner_id', existing_type=sa.Integer(), nullable=False)
        batch_op.create_index(batch_op.f('ix_group_owner_id'), ['owner_id'], unique=False)
        batch_op.create_foreign_key('fk_group_owner_id_user', 'user', ['owner_id'], ['id'])
    op.drop_table('groupowner')


def downgrade() -> None:
    op.create_table(
        'groupowner',
        sa.Column('group_id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['group_id'], ['group.id'], ),
        sa.ForeignKeyConstraint(['user_id'], ['user.id'], ),
        sa.PrimaryKeyConstraint('group_id', 'user_id'),
    )
    op.execute(
        'INSERT INTO "groupowner" (group_id, user_id, created_at) '
        'SELECT id, owner_id, created_at FROM "group"'
    )
    with op.batch_alter_table('group') as batch_op:
        batch_op.drop_constraint('fk_group_owner_id_user', type_='foreignkey')
        batch_op.drop_index(batch_op.f('ix_group_owner_id'))
        batch_op.drop_column('owner_id')
