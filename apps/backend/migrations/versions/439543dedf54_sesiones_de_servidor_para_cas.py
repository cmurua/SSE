"""sesiones de servidor para CAS

El login pasa a CAS de la UNC con una sesion del lado del servidor, como
express-session en los templates de la UNC (ver
docs/decisions/0003-autenticacion-con-cas.md, tarea 1.7). La tabla
user_sessions reemplaza a refresh_tokens, del esquema de JWT propio que se
descarto. refresh_tokens nunca se uso (el login era un stub), asi que no se
pierden datos.

user_sessions no guarda la cookie ni el service ticket en claro, solo su
sha256.

El downgrade recrea refresh_tokens vacia, con el mismo esquema e indices que
tenia en 7004761949fd.

Revision ID: 439543dedf54
Revises: e2b7d94c1a60
Create Date: 2026-12-02 18:00:00.000000

"""
import sqlalchemy as sa
from alembic import op

revision = '439543dedf54'
down_revision = 'e2b7d94c1a60'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_index(op.f('ix_refresh_tokens_token'), table_name='refresh_tokens')
    op.drop_index(op.f('ix_refresh_tokens_subject'), table_name='refresh_tokens')
    op.drop_table('refresh_tokens')

    op.create_table('user_sessions',
    sa.Column('id', sa.String(length=64), nullable=False),
    sa.Column('user_id', sa.String(), nullable=False),
    sa.Column('cas_user', sa.String(), nullable=False),
    sa.Column('names', sa.String(), nullable=True),
    sa.Column('last_names', sa.String(), nullable=True),
    sa.Column('service_ticket_hash', sa.String(length=64), nullable=False),
    sa.Column('ip_address', sa.String(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('last_seen_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_user_sessions_user_id'), 'user_sessions', ['user_id'], unique=False)
    op.create_index(op.f('ix_user_sessions_service_ticket_hash'), 'user_sessions', ['service_ticket_hash'], unique=True)
    op.create_index(op.f('ix_user_sessions_expires_at'), 'user_sessions', ['expires_at'], unique=False)


def downgrade() -> None:
    op.drop_index(op.f('ix_user_sessions_expires_at'), table_name='user_sessions')
    op.drop_index(op.f('ix_user_sessions_service_ticket_hash'), table_name='user_sessions')
    op.drop_index(op.f('ix_user_sessions_user_id'), table_name='user_sessions')
    op.drop_table('user_sessions')

    op.create_table('refresh_tokens',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('token', sa.String(), nullable=False),
    sa.Column('subject', sa.String(), nullable=False),
    sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('revoked', sa.Boolean(), nullable=False),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_refresh_tokens_subject'), 'refresh_tokens', ['subject'], unique=False)
    op.create_index(op.f('ix_refresh_tokens_token'), 'refresh_tokens', ['token'], unique=True)
