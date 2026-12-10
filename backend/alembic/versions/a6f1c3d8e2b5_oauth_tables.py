import sqlalchemy as sa
import sqlmodel
from alembic import op

revision = 'a6f1c3d8e2b5'
down_revision = 'f3a9d6c2e8b4'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'oauth_client',
        sa.Column('client_id', sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column('info', sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('last_used_at', sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint('client_id'),
    )
    op.create_table(
        'oauth_authorization',
        sa.Column('request_hash', sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column('client_id', sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column('params', sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column('code_hash', sqlmodel.sql.sqltypes.AutoString(), nullable=True),
        sa.Column('user_id', sa.Integer(), nullable=True),
        sa.Column('expires_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['client_id'], ['oauth_client.client_id'], ),
        sa.ForeignKeyConstraint(['user_id'], ['user.id'], ),
        sa.PrimaryKeyConstraint('request_hash'),
        sa.UniqueConstraint('code_hash'),
    )
    op.create_index(op.f('ix_oauth_authorization_client_id'), 'oauth_authorization',
                    ['client_id'], unique=False)
    op.create_table(
        'oauth_grant',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('client_id', sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column('scopes', sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['client_id'], ['oauth_client.client_id'], ),
        sa.ForeignKeyConstraint(['user_id'], ['user.id'], ),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_oauth_grant_client_id'), 'oauth_grant', ['client_id'], unique=False)
    op.create_index(op.f('ix_oauth_grant_user_id'), 'oauth_grant', ['user_id'], unique=False)
    op.create_table(
        'oauth_token',
        sa.Column('token_hash', sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column('grant_id', sa.Integer(), nullable=False),
        sa.Column('kind', sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column('expires_at', sa.DateTime(), nullable=False),
        sa.Column('rotated_at', sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(['grant_id'], ['oauth_grant.id'], ),
        sa.PrimaryKeyConstraint('token_hash'),
    )
    op.create_index(op.f('ix_oauth_token_grant_id'), 'oauth_token', ['grant_id'], unique=False)


def downgrade() -> None:
    op.drop_index(op.f('ix_oauth_token_grant_id'), table_name='oauth_token')
    op.drop_table('oauth_token')
    op.drop_index(op.f('ix_oauth_grant_user_id'), table_name='oauth_grant')
    op.drop_index(op.f('ix_oauth_grant_client_id'), table_name='oauth_grant')
    op.drop_table('oauth_grant')
    op.drop_index(op.f('ix_oauth_authorization_client_id'), table_name='oauth_authorization')
    op.drop_table('oauth_authorization')
    op.drop_table('oauth_client')
