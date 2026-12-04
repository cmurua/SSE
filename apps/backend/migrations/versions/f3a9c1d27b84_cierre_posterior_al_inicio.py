"""cierre de la operacion posterior al inicio

Hasta ahora `started_at` y `ended_at` se tomaban tal cual de la hora que
trae el mensaje SERMO (el reloj de la FPGA), sin controlar nada. Un OFF con
una hora anterior al ON cerraba la operacion con duracion negativa, y un ON
con una hora futura la hacia empezar despues de sus propias muestras, que
llevan la hora del servidor. En los dos casos la ventana [inicio, fin) de
los historicos dejaba muestras afuera: no se veian ni se exportaban.

El backend ya no acepta una hora futura ni cierra antes del inicio o de la
ultima muestra (ReactorStateService). Esta migracion:

1. Repara las operaciones cerradas que dejan muestras afuera: el inicio
   baja hasta la primera muestra y el cierre sube hasta despues de la
   ultima (y nunca queda antes del inicio). Las que estan bien no se tocan.
2. Agrega el CHECK `ended_at >= started_at`, para que la base lo garantice
   aunque escriba otro proceso (seed, scripts de mantenimiento).

La operacion abierta no se repara: la cierra ReactorStateService, que ya
no puede cerrarla antes de su inicio.

El downgrade solo quita el CHECK: los datos reparados quedan como estan.

Revision ID: f3a9c1d27b84
Revises: 439543dedf54
Create Date: 2026-12-04 12:00:00.000000

"""
import sqlalchemy as sa
from alembic import op

revision = 'f3a9c1d27b84'
down_revision = '439543dedf54'
branch_labels = None
depends_on = None

CONSTRAINT = 'ck_operations_cierre_posterior_al_inicio'


def upgrade() -> None:
    # El microsegundo de mas: la ventana es [inicio, fin), y una muestra
    # justo en el cierre quedaria afuera.
    op.execute(
        sa.text(
            """
            WITH bounds AS (
                SELECT operation_id,
                       min("timestamp") AS first_at,
                       max("timestamp") AS last_at
                FROM reactor_samples
                GROUP BY operation_id
            ),
            repaired AS (
                SELECT o.id,
                       LEAST(o.started_at, b.first_at) AS started_at,
                       GREATEST(
                           o.ended_at,
                           LEAST(o.started_at, b.first_at),
                           b.last_at + interval '1 microsecond'
                       ) AS ended_at
                FROM operations o
                LEFT JOIN bounds b ON b.operation_id = o.id
                WHERE o.ended_at IS NOT NULL
            )
            UPDATE operations o
            SET started_at = r.started_at, ended_at = r.ended_at
            FROM repaired r
            WHERE o.id = r.id
              AND (o.started_at <> r.started_at OR o.ended_at <> r.ended_at)
            """
        )
    )
    op.create_check_constraint(
        CONSTRAINT, 'operations', 'ended_at IS NULL OR ended_at >= started_at'
    )


def downgrade() -> None:
    op.drop_constraint(CONSTRAINT, 'operations', type_='check')
