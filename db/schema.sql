-- Esquema base de datos: convocatorias de estudiantes auxiliares (Sede Bogotá)
-- Regla de precedencia: las columnas normalizadas son la fuente principal.
-- La tabla `respaldo` guarda las copias originales y nunca se usa para consultas.
-- Pendiente de decisión (ver docs/especificacion_base_datos.md):
--   * sede por defecto de los registros
--   * tratamiento de "Nivel central Sede Bogotá" y "Nivel Nacional"
--   * regla de deduplicación para convocatorias en ambas hojas

PRAGMA foreign_keys = ON;

-- Jerarquía: sede contiene facultades; facultad contiene carreras.
CREATE TABLE IF NOT EXISTS sedes (
    id      INTEGER PRIMARY KEY,
    nombre  TEXT NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS facultades (
    id         INTEGER PRIMARY KEY,
    nombre     TEXT NOT NULL,
    sede_id    INTEGER NOT NULL REFERENCES sedes(id),
    UNIQUE (nombre, sede_id)
);

CREATE TABLE IF NOT EXISTS carreras (
    id           INTEGER PRIMARY KEY,
    nombre       TEXT NOT NULL,
    facultad_id  INTEGER NOT NULL REFERENCES facultades(id),
    UNIQUE (nombre, facultad_id)
);

-- Una fila por número de convocatoria (ID).
CREATE TABLE IF NOT EXISTS convocatorias (
    numero                    TEXT PRIMARY KEY,        -- p. ej. 2026-C2451
    anio                      INTEGER NOT NULL,        -- derivado del número
    consecutivo               INTEGER NOT NULL,        -- derivado del número
    tipo                      TEXT,                    -- Pregrado / Posgrado (como aparece)
    estado                    TEXT,                    -- Abierta / Cerrada
    correo_responsable        TEXT,
    fecha_publicacion         TEXT,                    -- ISO 8601: YYYY-MM-DD
    fecha_cierre              TEXT,                    -- ISO 8601: YYYY-MM-DDTHH:MM, zona America/Bogota
    facultad_gasto_id         INTEGER REFERENCES facultades(id),  -- facultad que ordena el gasto; NULL si no es facultad
    facultad_gasto_nivel      TEXT,                    -- valor no facultad (p. ej. nivel central); pendiente de definir
    pdf_convocatoria_nombre   TEXT,                    -- nombre del archivo enlazado (sin abrirlo)
    pdf_convocatoria_enlace   TEXT,                    -- URL del archivo enlazado
    resultados_nombre         TEXT,
    resultados_enlace         TEXT,
    hoja_origen               TEXT NOT NULL,           -- 'Convocatorias Abiertas' / 'Convocatorias Cerradas'
    fila_origen               INTEGER NOT NULL         -- número de fila en la hoja
);

CREATE INDEX IF NOT EXISTS idx_convocatorias_orden ON convocatorias (anio DESC, consecutivo DESC);

-- Perfiles buscados. Una convocatoria puede tener varios perfiles (Perfil 1º, 2º, ...).
CREATE TABLE IF NOT EXISTS perfiles (
    id                    INTEGER PRIMARY KEY,
    convocatoria_numero   TEXT NOT NULL REFERENCES convocatorias(numero) ON DELETE CASCADE,
    orden                 INTEGER NOT NULL DEFAULT 1,   -- número de perfil dentro de la convocatoria
    sede_id               INTEGER REFERENCES sedes(id),
    facultad_id           INTEGER REFERENCES facultades(id),
    UNIQUE (convocatoria_numero, orden)
);

-- Carreras referidas por cada perfil (relación N:N).
CREATE TABLE IF NOT EXISTS perfil_carreras (
    perfil_id   INTEGER NOT NULL REFERENCES perfiles(id) ON DELETE CASCADE,
    carrera_id  INTEGER NOT NULL REFERENCES carreras(id),
    PRIMARY KEY (perfil_id, carrera_id)
);

-- Datos adicionales de cada perfil (avance, cupos, habilidades, otros).
CREATE TABLE IF NOT EXISTS perfil_datos_adicionales (
    id          INTEGER PRIMARY KEY,
    perfil_id   INTEGER NOT NULL REFERENCES perfiles(id) ON DELETE CASCADE,
    tipo        TEXT NOT NULL,                 -- avance / cupos / habilidad / otro / sugerencia
    valor       TEXT NOT NULL                  -- valor normalizado
);

-- Adendas: texto propio, sin normalizar. Se guarda como está escrito.
CREATE TABLE IF NOT EXISTS adendas (
    id                    INTEGER PRIMARY KEY,
    convocatoria_numero   TEXT NOT NULL REFERENCES convocatorias(numero) ON DELETE CASCADE,
    texto                 TEXT NOT NULL,
    hoja_origen           TEXT NOT NULL,
    fila_origen           INTEGER NOT NULL
);

-- Copias originales de la celda. Separadas de la capa principal.
-- Se consultan solo para auditoría y trazabilidad.
CREATE TABLE IF NOT EXISTS respaldo (
    id              INTEGER PRIMARY KEY,
    tabla_destino   TEXT NOT NULL,               -- p. ej. 'convocatorias', 'perfiles'
    registro_id     TEXT NOT NULL,               -- clave del registro en la tabla destino, como texto
    campo           TEXT NOT NULL,               -- p. ej. 'programa_curricular', 'nombre_convocatoria', 'fecha_cierre'
    texto_original  TEXT,                        -- copia literal de la celda
    hoja_origen     TEXT NOT NULL,
    fila_origen     INTEGER NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_respaldo_registro ON respaldo (tabla_destino, registro_id);
