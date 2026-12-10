-- Esquema de la tienda. Idempotente: se aplica en cada arranque.
-- La columna de embeddings de `fragmentos` la crea el indexado, porque su dimensión
-- depende del modelo configurado.

CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS pg_trgm;
CREATE EXTENSION IF NOT EXISTS unaccent;

-- Configuración de texto en castellano que ignora las tildes. Al ser una configuración
-- fija, to_tsvector('castellano', ...) es inmutable y se puede usar en columnas generadas.
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_ts_config WHERE cfgname = 'castellano') THEN
        CREATE TEXT SEARCH CONFIGURATION castellano (COPY = spanish);
        ALTER TEXT SEARCH CONFIGURATION castellano
            ALTER MAPPING FOR hword, hword_part, word WITH unaccent, spanish_stem;
    END IF;
END
$$;

CREATE TABLE IF NOT EXISTS productos (
    id               serial PRIMARY KEY,
    sku              text NOT NULL UNIQUE,
    nombre           text NOT NULL,
    marca            text NOT NULL,
    modelo           text NOT NULL,
    categoria        text NOT NULL,
    tipo             text NOT NULL,
    precio           integer NOT NULL CHECK (precio > 0),
    stock            integer NOT NULL CHECK (stock >= 0),
    ancho_cm         numeric,
    alto_cm          numeric,
    profundidad_cm   numeric,
    peso_kg          numeric,
    capacidad        numeric,
    unidad_capacidad text,
    pulgadas         numeric,
    potencia_w       integer,
    clase_energetica text,
    etiquetas        text[] NOT NULL DEFAULT '{}',
    compatible_con   text[] NOT NULL DEFAULT '{}',
    atributos        jsonb NOT NULL DEFAULT '{}',
    descripcion      text NOT NULL DEFAULT '',
    -- tipo, características y medidas en palabras (busqueda.texto.caracteristicas)
    caracteristicas  text NOT NULL DEFAULT '',
    -- hash del texto con el que se calculó el embedding (la columna la crea el indexado)
    hash_embedding   text,
    -- marca, modelo y nombre en minúsculas, sin tildes ni guiones, para los errores de tipeo
    clave_tipeo      text NOT NULL,
    nombre_busqueda  tsvector GENERATED ALWAYS AS (
        setweight(to_tsvector('castellano', nombre || ' ' || marca || ' ' || modelo), 'A')
        || setweight(to_tsvector('castellano', caracteristicas), 'B')
        || setweight(to_tsvector('castellano', descripcion), 'C')
    ) STORED,
    actualizado_en   timestamptz NOT NULL DEFAULT now()
);
-- Migración de bases creadas antes de la columna `caracteristicas`.
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM information_schema.columns
        WHERE table_name = 'productos' AND column_name = 'caracteristicas'
    ) THEN
        ALTER TABLE productos ADD COLUMN caracteristicas text NOT NULL DEFAULT '';
        ALTER TABLE productos DROP COLUMN nombre_busqueda;
        ALTER TABLE productos ADD COLUMN nombre_busqueda tsvector GENERATED ALWAYS AS (
            setweight(to_tsvector('castellano', nombre || ' ' || marca || ' ' || modelo), 'A')
            || setweight(to_tsvector('castellano', caracteristicas), 'B')
            || setweight(to_tsvector('castellano', descripcion), 'C')
        ) STORED;
        UPDATE productos SET hash_embedding = NULL;
    END IF;
END
$$;

CREATE INDEX IF NOT EXISTS productos_categoria ON productos (categoria);
CREATE INDEX IF NOT EXISTS productos_precio ON productos (precio);
CREATE INDEX IF NOT EXISTS productos_nombre_busqueda ON productos USING gin (nombre_busqueda);
CREATE INDEX IF NOT EXISTS productos_clave_tipeo ON productos USING gin (clave_tipeo gin_trgm_ops);

CREATE TABLE IF NOT EXISTS fragmentos (
    id              serial PRIMARY KEY,
    producto_id     integer REFERENCES productos (id) ON DELETE CASCADE,
    politica        text,
    documento       text NOT NULL,
    seccion         text NOT NULL,
    parte           integer NOT NULL DEFAULT 1,
    texto           text NOT NULL,
    hash_texto      text NOT NULL,
    texto_busqueda  tsvector GENERATED ALWAYS AS (to_tsvector('castellano', texto)) STORED,
    UNIQUE (documento, seccion, parte),
    CHECK ((producto_id IS NULL) <> (politica IS NULL))
);
CREATE INDEX IF NOT EXISTS fragmentos_texto_busqueda ON fragmentos USING gin (texto_busqueda);
CREATE INDEX IF NOT EXISTS fragmentos_producto ON fragmentos (producto_id);

-- Una sola fila: el modelo con el que están calculados los embeddings.
CREATE TABLE IF NOT EXISTS indice (
    unico             boolean PRIMARY KEY DEFAULT true CHECK (unico),
    modelo_embeddings text NOT NULL,
    dimension         integer NOT NULL,
    creado_en         timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS clientes (
    id         serial PRIMARY KEY,
    usuario    text NOT NULL UNIQUE,
    nombre     text NOT NULL,
    clave_hash text NOT NULL
);

CREATE TABLE IF NOT EXISTS pedidos (
    id            serial PRIMARY KEY,
    numero        text NOT NULL UNIQUE,
    cliente_id    integer NOT NULL REFERENCES clientes (id),
    estado        text NOT NULL CHECK (estado IN ('preparando', 'en_camino', 'entregado')),
    fecha_compra  date NOT NULL,
    fecha_entrega date,
    CHECK ((estado = 'entregado') = (fecha_entrega IS NOT NULL)),
    CHECK (fecha_entrega IS NULL OR fecha_entrega >= fecha_compra)
);

CREATE TABLE IF NOT EXISTS items_pedido (
    id              serial PRIMARY KEY,
    pedido_id       integer NOT NULL REFERENCES pedidos (id) ON DELETE CASCADE,
    producto_id     integer NOT NULL REFERENCES productos (id),
    cantidad        integer NOT NULL CHECK (cantidad > 0),
    precio_unitario integer NOT NULL CHECK (precio_unitario > 0)
);

CREATE TABLE IF NOT EXISTS carritos (
    cliente_id       integer NOT NULL REFERENCES clientes (id),
    producto_id      integer NOT NULL REFERENCES productos (id),
    cantidad         integer NOT NULL CHECK (cantidad > 0),
    precio_al_agregar integer NOT NULL CHECK (precio_al_agregar > 0),
    PRIMARY KEY (cliente_id, producto_id)
);

CREATE TABLE IF NOT EXISTS solicitudes_devolucion (
    id              serial PRIMARY KEY,
    cliente_id      integer NOT NULL REFERENCES clientes (id),
    -- un ítem solo se puede devolver una vez
    item_pedido_id  integer NOT NULL UNIQUE REFERENCES items_pedido (id),
    monto           integer NOT NULL CHECK (monto > 0),
    estado          text NOT NULL DEFAULT 'pendiente'
                    CHECK (estado IN ('pendiente', 'aprobada', 'rechazada')),
    motivo_rechazo  text,
    hilo_aprobacion text NOT NULL,
    creada_en       timestamptz NOT NULL DEFAULT now(),
    resuelta_en     timestamptz,
    CHECK (estado <> 'rechazada' OR coalesce(btrim(motivo_rechazo), '') <> ''),
    CHECK ((estado = 'pendiente') = (resuelta_en IS NULL))
);

CREATE TABLE IF NOT EXISTS avisos (
    id           serial PRIMARY KEY,
    cliente_id   integer NOT NULL REFERENCES clientes (id),
    solicitud_id integer REFERENCES solicitudes_devolucion (id),
    texto        text NOT NULL,
    creado_en    timestamptz NOT NULL DEFAULT now(),
    leido_en     timestamptz
);
-- Un aviso es de una solicitud de devolución o de un pedido. Las bases creadas antes de los
-- avisos de pedidos se ponen al día aquí, sin perder datos.
ALTER TABLE avisos ALTER COLUMN solicitud_id DROP NOT NULL;
ALTER TABLE avisos ADD COLUMN IF NOT EXISTS pedido_id integer REFERENCES pedidos (id);
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'avisos_de_una_cosa') THEN
        ALTER TABLE avisos ADD CONSTRAINT avisos_de_una_cosa
            CHECK (num_nonnulls(solicitud_id, pedido_id) = 1);
    END IF;
END
$$;
CREATE INDEX IF NOT EXISTS avisos_sin_leer ON avisos (cliente_id) WHERE leido_en IS NULL;
