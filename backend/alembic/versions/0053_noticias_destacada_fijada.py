"""Noticias destacadas y noticia fijada en portada

- `destacada`: la tarjeta se ve más grande (2 columnas) en el listado público.
- `fijada_en` / `fijada_hasta`: la noticia fijada va primera en la portada y en
  el listado. `fijada_en` = cuándo se fijó (NULL = no está fijada);
  `fijada_hasta` = último día que sigue fijada, en hora de Argentina (NULL =
  sin vencimiento). Al vencer no se toca la fila: deja de contar como fijada
  porque la consulta compara con el día de hoy.

**Una sola fijada a la vez**, sostenido por la base: índice único parcial sobre
las filas con `fijada_en`. Una fijada vencida sigue ocupando ese lugar hasta
que se fija otra; fijar una noticia desfija las demás en la misma transacción
(`noticias_services._fijar`).

Revision ID: 0053
Revises: 0052
Create Date: 2026-12-15
"""
from alembic import op

revision = '0053'
down_revision = '0052'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        ALTER TABLE noticias
            ADD COLUMN destacada    BOOLEAN NOT NULL DEFAULT false,
            ADD COLUMN fijada_en    TIMESTAMP,
            ADD COLUMN fijada_hasta DATE,
            ADD CONSTRAINT ck_noticias_vencimiento_de_fijada
                CHECK (fijada_hasta IS NULL OR fijada_en IS NOT NULL)
    """)
    op.execute("""
        CREATE UNIQUE INDEX uq_noticias_una_fijada
            ON noticias ((true)) WHERE fijada_en IS NOT NULL
    """)


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS uq_noticias_una_fijada")
    op.execute("""
        ALTER TABLE noticias
            DROP CONSTRAINT IF EXISTS ck_noticias_vencimiento_de_fijada,
            DROP COLUMN IF EXISTS fijada_hasta,
            DROP COLUMN IF EXISTS fijada_en,
            DROP COLUMN IF EXISTS destacada
    """)
