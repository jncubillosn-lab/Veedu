-- Esquema de la base de datos del espacio 1_tabla (extracción de la tabla general).
-- Regla de precedencia: las columnas normalizadas son la fuente principal.
-- La tabla `respaldo` guarda las copias originales y no se usa para consultas.
-- Reglas fijadas: ver ../docs/especificacion.md

PRAGMA foreign_keys = ON;

-- Jerarquía: sede contiene facultades; facultad contiene carreras.
CREATE TABLE IF NOT EXISTS sedes (
    id      INTEGER PRIMARY KEY,
    nombre  TEXT NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS facultades (
    id         INTEGER PRIMARY KEY,
    nombre     TEXT NOT NULL,
    sede_id    INTEGER REFERENCES sedes(id),         -- NULL: escrita en la tabla pero no reconocida en la sede
    UNIQUE (nombre, sede_id)
);

-- Las de pregrado salen de referencia_pregrado.csv, con su sede y su facultad.
-- Una carrera que no está en la referencia (o de posgrado) queda sin sede y sin facultad.
CREATE TABLE IF NOT EXISTS carreras (
    id           INTEGER PRIMARY KEY,
    nombre       TEXT NOT NULL,
    nivel        TEXT NOT NULL CHECK (nivel IN ('Pregrado', 'Posgrado', 'Sin definir')),
    sede_id      INTEGER REFERENCES sedes(id),
    facultad_id  INTEGER REFERENCES facultades(id),  -- NULL si la sede no tiene facultades o no hay dato
    UNIQUE (nombre, nivel, sede_id)
);

-- Sede por defecto de todos los registros: Bogotá.
INSERT OR IGNORE INTO sedes (nombre) VALUES ('Bogotá');

-- Lotes de hasta 25 convocatorias. Quedan 'abierto' al cargar y 'cerrado' cuando todas tienen sus perfiles, completos o etiquetados.
CREATE TABLE IF NOT EXISTS lotes (
    id                    INTEGER PRIMARY KEY,
    numero_lote           INTEGER NOT NULL UNIQUE,
    cantidad_registros    INTEGER NOT NULL,
    estado                TEXT NOT NULL CHECK (estado IN ('abierto', 'cerrado')),
    creado_en             TEXT NOT NULL,           -- ISO 8601 con zona America/Bogota
    cerrado_en            TEXT
);

-- Una fila por número de convocatoria (ID).
CREATE TABLE IF NOT EXISTS convocatorias (
    numero                    TEXT PRIMARY KEY,        -- p. ej. 2026-C2451; si está mal escrito, tal como aparece
    anio                      INTEGER,                 -- derivado del número; vacío si el número no es válido
    consecutivo               INTEGER,                 -- derivado del número; vacío si el número no es válido
    tipo                      TEXT,                    -- Pregrado / Posgrado
    estado                    TEXT,                    -- Abierta / Cerrada
    correo_responsable        TEXT,
    fecha_publicacion         TEXT,                    -- ISO 8601: YYYY-MM-DD
    fecha_cierre              TEXT,                    -- ISO 8601: YYYY-MM-DDTHH:MM, zona America/Bogota
    sede_id                   INTEGER NOT NULL REFERENCES sedes(id),   -- Bogotá por defecto
    facultad_gasto_id         INTEGER REFERENCES facultades(id),       -- facultad que ordena el gasto
    nivel_gasto               TEXT,                    -- quien ordena el gasto cuando no es una facultad
    pdf_convocatoria_nombre   TEXT,                    -- texto visible de la celda enlazada
    pdf_convocatoria_enlace   TEXT,
    resultados_nombre         TEXT,
    resultados_enlace         TEXT,
    hoja_origen               TEXT NOT NULL,
    fila_origen               INTEGER NOT NULL,        -- fila en la hoja al momento de la carga
    lote_id                   INTEGER NOT NULL REFERENCES lotes(id)
);

CREATE INDEX IF NOT EXISTS idx_convocatorias_orden ON convocatorias (anio DESC, consecutivo DESC);

-- Etiquetas. Ninguna convocatoria se rechaza: se carga lo disponible y se dice qué falta.
--   informacion_incompleta:   a la tabla le falta un dato básico, o el número está mal escrito.
--   transcripcion_incompleta: el dato está escrito en la tabla, pero la lectura no lo recogió.
CREATE TABLE IF NOT EXISTS etiquetas (
    id                    INTEGER PRIMARY KEY,
    convocatoria_numero   TEXT NOT NULL REFERENCES convocatorias(numero) ON DELETE CASCADE,
    etiqueta              TEXT NOT NULL CHECK (etiqueta IN ('informacion_incompleta', 'transcripcion_incompleta')),
    detalle               TEXT NOT NULL,
    UNIQUE (convocatoria_numero, etiqueta, detalle)
);

-- Perfiles buscados. Una convocatoria puede tener varios perfiles (Perfil 1º, 2º, ...).
CREATE TABLE IF NOT EXISTS perfiles (
    id                    INTEGER PRIMARY KEY,
    convocatoria_numero   TEXT NOT NULL REFERENCES convocatorias(numero) ON DELETE CASCADE,
    orden                 INTEGER NOT NULL DEFAULT 1,
    abierto_a_todos       INTEGER NOT NULL DEFAULT 0 CHECK (abierto_a_todos IN (0, 1)),  -- no exige una carrera
    UNIQUE (convocatoria_numero, orden)
);

-- Sedes del perfil: Bogotá, salvo que el texto diga otra u otras.
CREATE TABLE IF NOT EXISTS perfil_sedes (
    perfil_id  INTEGER NOT NULL REFERENCES perfiles(id) ON DELETE CASCADE,
    sede_id    INTEGER NOT NULL REFERENCES sedes(id),
    PRIMARY KEY (perfil_id, sede_id)
);

-- Facultades que el texto nombra. La inferida de una carrera está en carreras.facultad_id.
CREATE TABLE IF NOT EXISTS perfil_facultades (
    perfil_id    INTEGER NOT NULL REFERENCES perfiles(id) ON DELETE CASCADE,
    facultad_id  INTEGER NOT NULL REFERENCES facultades(id),
    PRIMARY KEY (perfil_id, facultad_id)
);

CREATE TABLE IF NOT EXISTS perfil_carreras (
    perfil_id   INTEGER NOT NULL REFERENCES perfiles(id) ON DELETE CASCADE,
    carrera_id  INTEGER NOT NULL REFERENCES carreras(id),
    PRIMARY KEY (perfil_id, carrera_id)
);

-- Datos adicionales de cada perfil.
CREATE TABLE IF NOT EXISTS perfil_datos_adicionales (
    id          INTEGER PRIMARY KEY,
    perfil_id   INTEGER NOT NULL REFERENCES perfiles(id) ON DELETE CASCADE,
    tipo        TEXT NOT NULL CHECK (tipo IN ('avance', 'cupos', 'habilidad', 'otro')),
    valor       TEXT NOT NULL
);

-- Adendas: texto tal como está escrito.
CREATE TABLE IF NOT EXISTS adendas (
    id                    INTEGER PRIMARY KEY,
    convocatoria_numero   TEXT NOT NULL REFERENCES convocatorias(numero) ON DELETE CASCADE,
    texto                 TEXT NOT NULL,
    hoja_origen           TEXT NOT NULL,
    fila_origen           INTEGER NOT NULL
);

-- Anomalías. Sin llave foránea: también registra filas que no son una convocatoria.
CREATE TABLE IF NOT EXISTS anomalias (
    id                    INTEGER PRIMARY KEY,
    convocatoria_numero   TEXT NOT NULL DEFAULT '',
    tipo                  TEXT NOT NULL,
    descripcion           TEXT NOT NULL,
    hoja_origen           TEXT,
    fila_origen           INTEGER,
    UNIQUE (convocatoria_numero, tipo, descripcion)    -- cargar lote por lote no repite anomalías
);

-- Copias originales de cada celda y de cada enlace. Solo para auditoría.
CREATE TABLE IF NOT EXISTS respaldo (
    id              INTEGER PRIMARY KEY,
    tabla_destino   TEXT NOT NULL,
    registro_id     TEXT NOT NULL,
    campo           TEXT NOT NULL,
    texto_original  TEXT,
    hoja_origen     TEXT NOT NULL,
    fila_origen     INTEGER NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_respaldo_registro ON respaldo (tabla_destino, registro_id);
