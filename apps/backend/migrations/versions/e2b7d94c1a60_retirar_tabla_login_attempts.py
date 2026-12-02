"""retirar la tabla login_attempts

El SSE deja de recibir usuario y contrasena: el inicio de sesion pasa a CAS
de la UNC, y con el el bloqueo por intentos fallidos (RF03) (ver
docs/decisions/0003-autenticacion-con-cas.md, tarea 1.4). La tabla nunca se
uso: el login era un stub, asi que no se pierden datos.

El downgrade la recrea vacia, con el mismo esquema e indice que tenia en
7004761949fd.

Revision ID: e2b7d94c1a60
Revises: c4e8a1f05b37
Create Date: 2026-12-02 12:00:00.000000

"""
import sqlalchemy as sa
from alembic import op

revision = 'e2b7d94c1a60'
down_revision = 'c4e8a1f05b37'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_index(op.f('ix_login_attempts_username'), table_name='login_attempts')
    op.drop_table('login_attempts')


def downgrade() -> None:
    op.create_table('login_attempts',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('username', sa.String(), nullable=False),
    sa.Column('ip_address', sa.String(), nullable=False),
    sa.Column('successful', sa.Boolean(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_login_attempts_username'), 'login_attempts', ['username'], unique=False)
