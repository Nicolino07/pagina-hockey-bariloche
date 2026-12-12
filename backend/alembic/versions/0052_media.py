"""Fotos de noticias subidas al servidor (tabla media) y borrado definitivo de noticias

Hasta ahora la foto de una noticia era un enlace pegado en `noticias.imagen_url`
(en la práctica, la foto de la nota en el sitio del diario). Desde esta
migración el editor sube la foto, el servidor la optimiza (3 versiones WebP) y
la guarda en disco; esta tabla registra cada foto. Es el mismo sistema que la
página de AAH (su migración 0041).

Reglas, todas sostenidas por la base:
  - **Cada foto pertenece a una sola noticia.** Si se quiere la misma foto en
    dos noticias, se sube dos veces: son dos filas y dos juegos de archivos.
  - **Hasta 4 fotos por noticia**, en orden 1..4; la 1 es la principal.
    `UNIQUE (id_noticia, orden)` es diferible para poder reordenar en una sola
    transacción sin chocar consigo misma a mitad de camino.
  - Una foto recién subida todavía no tiene noticia (`id_noticia` y `orden`
    NULL): se vincula al guardar la noticia.
  - `borrado_en` = **marcada para borrar**. Deja de mostrarse y de contar para
    la cuota en ese momento; la limpieza nocturna borra los archivos del disco
    y después la fila. Una foto marcada no pertenece a ninguna noticia.
  - **Borrar la noticia marca sus fotos** (`trg_noticia_marca_media`, antes del
    DELETE). Está en la base y no en el servicio para que ningún camino que
    borre noticias deje fotos colgadas; la FK sin acción en cascada queda de
    resguardo: si el trigger faltara, el borrado de la noticia fallaría en vez
    de dejar fotos apuntando a una noticia inexistente.

**Borrado de noticias: pasa a ser definitivo** (como en AAH). Con fotos, el
borrado lógico obligaba a decidir qué pasa con las fotos de una noticia borrada
que se "restaura", y la app nunca tuvo forma de restaurarlas. Las noticias que
ya estaban borradas se eliminan acá y se quita la columna `noticias.borrado_en`.
El downgrade vuelve a crear la columna, pero esas noticias no vuelven.

La cuota no necesita columna de sitio: cada página tiene su propia base, así que
la suma de `bytes_total` de las fotos vigentes es lo que usa esta página.

`noticias.imagen_url` se conserva para las noticias que todavía tienen la foto
enlazada desde otro sitio: se siguen mostrando hasta que se les suban fotos.

Revision ID: 0052
Revises: 0051
Create Date: 2026-12-12
"""
from alembic import op

revision = '0052'
down_revision = '0051'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # --- Borrado definitivo de noticias ---
    op.execute("DELETE FROM noticias WHERE borrado_en IS NOT NULL")
    op.execute("ALTER TABLE noticias DROP COLUMN borrado_en")

    # --- Fotos ---
    op.execute("""
        CREATE TABLE media (
            id_media     UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            id_noticia   INT REFERENCES noticias(id_noticia),
            orden        SMALLINT,
            ancho        INT NOT NULL,
            alto         INT NOT NULL,
            bytes_total  BIGINT NOT NULL,
            variantes    JSONB NOT NULL,
            creado_por   INT REFERENCES usuario(id_usuario) ON DELETE SET NULL,
            creado_en    TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
            borrado_en   TIMESTAMP,

            CONSTRAINT chk_media_dimensiones CHECK (ancho > 0 AND alto > 0),
            CONSTRAINT chk_media_bytes CHECK (bytes_total > 0),
            CONSTRAINT chk_media_variantes CHECK (
                jsonb_typeof(variantes) = 'array' AND jsonb_array_length(variantes) > 0
            ),
            CONSTRAINT chk_media_orden CHECK (orden BETWEEN 1 AND 4),
            CONSTRAINT chk_media_orden_con_noticia CHECK ((id_noticia IS NULL) = (orden IS NULL)),
            CONSTRAINT chk_media_borrada_sin_noticia CHECK (borrado_en IS NULL OR id_noticia IS NULL),
            CONSTRAINT uq_media_noticia_orden UNIQUE (id_noticia, orden) DEFERRABLE INITIALLY DEFERRED
        )
    """)

    # La limpieza nocturna busca dos cosas: las marcadas para borrar y las
    # subidas que nunca se vincularon a una noticia.
    op.execute("CREATE INDEX idx_media_marcada ON media (borrado_en) WHERE borrado_en IS NOT NULL")
    op.execute(
        "CREATE INDEX idx_media_sin_noticia ON media (creado_en) "
        "WHERE id_noticia IS NULL AND borrado_en IS NULL"
    )

    op.execute("""
        CREATE OR REPLACE FUNCTION fn_noticia_marca_media()
        RETURNS TRIGGER AS $$
        BEGIN
            UPDATE media
               SET borrado_en = COALESCE(borrado_en, CURRENT_TIMESTAMP),
                   id_noticia = NULL,
                   orden      = NULL
             WHERE id_noticia = OLD.id_noticia;
            RETURN OLD;
        END;
        $$ LANGUAGE plpgsql
    """)
    op.execute("""
        CREATE TRIGGER trg_noticia_marca_media
        BEFORE DELETE ON noticias
        FOR EACH ROW
        EXECUTE FUNCTION fn_noticia_marca_media()
    """)

    op.execute("""
        CREATE TRIGGER trg_audit_media
        AFTER INSERT OR UPDATE OR DELETE
        ON media
        FOR EACH ROW
        EXECUTE FUNCTION fn_auditoria_generica()
    """)


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS trg_noticia_marca_media ON noticias")
    op.execute("DROP FUNCTION IF EXISTS fn_noticia_marca_media()")
    op.execute("DROP TABLE IF EXISTS media")
    op.execute("ALTER TABLE noticias ADD COLUMN borrado_en TIMESTAMP DEFAULT NULL")
