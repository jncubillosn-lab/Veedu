/* SUPUESTOS DECLARADOS
   1. Las casillas se transcriben como se ven: ☒ o ☐. El signo ⛝ de la capa de texto equivale a ☒.
   2. archivo = número de convocatoria + '_' + identificador de Drive (hay números repetidos).
   3. Una celda de cabecera vacía continúa la cabecera anterior (caso de "Perfil requerido").
   4. Los saltos de línea se guardan como se leen. Al COMPARAR se ignoran solo saltos, tabulaciones y espacios repetidos.
   5. Las cabeceras se guardan y se comparan en una sola línea.
   6. Del pie de página se valida "Código ... Versión"; la numeración de página no, porque varía.
   7. El logo es imagen: se guarda en textos_fijos, pero no se usa para validar.
   8. Un documento se cierra solo con tres lecturas de métodos distintos por cuadro.
   9. Una cabecera se identifica por dos vías: su posición en el formato y su texto. Una vía basta para
      seguir leyendo. Si el texto difiere y ningún otro método lo confirma, la incidencia queda abierta.
      Una incidencia abierta no impide cerrar: es la nota de lo que falta aclarar, y se resuelve después.
  10. Un documento cerrado no se reabre ni recibe registros en transcripcion, lecturas o validaciones.
      Los errores que se hallen después van a correcciones.
  11. Con 25 documentos detenidos no se empieza ninguno nuevo hasta resolver alguno (tope ajustable).
  12. Textos conocidos: 18 de calibración y 19 de verificación; el cierre exige solo los de verificación.
  13. Un texto armado con partes de varias lecturas vale si cada palabra, junto a una vecina, la leyeron igual
      al menos dos métodos distintos. Que sean de distinto origen lo exige el programa al resolver las diferencias.
*/
PRAGMA foreign_keys = ON;          -- activar en cada conexión
PRAGMA recursive_triggers = ON;    -- activar en cada conexión

CREATE TABLE cabeceras (
    numero_cabecera INTEGER PRIMARY KEY,
    cabecera        TEXT    NOT NULL,
    tipo_cuadros    TEXT    NOT NULL CHECK (tipo_cuadros IN ('fijo','opciones','variable')),
    cuadros_base    INTEGER,          -- NULL = variable, sin tope
    texto_impreso   TEXT
);

CREATE TABLE opciones (
    numero_cabecera INTEGER NOT NULL REFERENCES cabeceras,
    numero_cuadro   INTEGER NOT NULL,
    opcion          TEXT    NOT NULL,
    PRIMARY KEY (numero_cabecera, numero_cuadro)
);

CREATE TABLE textos_fijos (
    elemento TEXT PRIMARY KEY,
    texto    TEXT NOT NULL
);

-- ===== DATOS =====
CREATE TABLE lotes (
    numero_lote INTEGER PRIMARY KEY,
    estado      TEXT NOT NULL DEFAULT 'abierto' CHECK (estado IN ('abierto','cerrado'))
);

CREATE TABLE documentos (
    archivo     TEXT PRIMARY KEY,
    numero_lote INTEGER REFERENCES lotes,   -- lo asigna la base
    estado      TEXT NOT NULL DEFAULT 'pendiente'
                CHECK (estado IN ('pendiente','en_proceso','detenido','cerrado'))
);

CREATE TABLE transcripcion (
    archivo         TEXT    NOT NULL REFERENCES documentos,
    numero_cabecera INTEGER NOT NULL REFERENCES cabeceras,
    cabecera        TEXT    NOT NULL,
    numero_cuadro   INTEGER NOT NULL CHECK (numero_cuadro >= 1),   -- sin máximo
    opcion          TEXT,
    contenido       TEXT    NOT NULL DEFAULT '',
    estado_lectura  TEXT    NOT NULL DEFAULT 'pendiente'
                    CHECK (estado_lectura IN ('pendiente','leido','en_blanco','no_leido')),
    PRIMARY KEY (archivo, numero_cabecera, numero_cuadro),
    CHECK ((estado_lectura = 'leido') = (contenido <> ''))
);

-- ===== CONTROL DEL PROCESO =====
-- Todo lo que lee cada método entra aquí primero, incluso cabeceras desconocidas
CREATE TABLE lecturas (
    archivo        TEXT    NOT NULL REFERENCES documentos,
    metodo         TEXT    NOT NULL,
    numero_cabecera_posicion INTEGER NOT NULL DEFAULT 0 CHECK (numero_cabecera_posicion >= 0),  -- 0 = no ubicada
    cabecera_leida TEXT    NOT NULL,
    numero_cuadro  INTEGER NOT NULL CHECK (numero_cuadro >= 1),
    texto          TEXT    NOT NULL DEFAULT '',
    estado_lectura TEXT    NOT NULL CHECK (estado_lectura IN ('leido','en_blanco','no_leido')),
    PRIMARY KEY (archivo, metodo, numero_cabecera_posicion, cabecera_leida, numero_cuadro),
    CHECK ((estado_lectura = 'leido') = (texto <> ''))
);
CREATE UNIQUE INDEX una_lectura_por_posicion ON lecturas (archivo, metodo, numero_cabecera_posicion, numero_cuadro)
    WHERE numero_cabecera_posicion > 0;

-- numero_cabecera: por posición y, si no la hay, por texto. 0 = desconocida
CREATE VIEW lecturas_identificadas AS
    SELECT l.*,
           COALESCE((SELECT numero_cabecera FROM cabeceras WHERE numero_cabecera = l.numero_cabecera_posicion),
                    (SELECT numero_cabecera FROM cabeceras WHERE trim(replace(replace(replace(replace(replace(replace(replace(cabecera,'⛝','☒'),char(13),' '),char(10),' '),char(9),' '),' ',char(1)||char(2)),char(2)||char(1),''),char(1)||char(2),' ')) = trim(replace(replace(replace(replace(replace(replace(replace(l.cabecera_leida,'⛝','☒'),char(13),' '),char(10),' '),char(9),' '),' ',char(1)||char(2)),char(2)||char(1),''),char(1)||char(2),' '))),
                    0) AS numero_cabecera
    FROM lecturas l;

-- Correcciones: el original de transcripcion se conserva
CREATE TABLE correcciones (
    id                  INTEGER PRIMARY KEY,
    archivo             TEXT    NOT NULL,
    numero_cabecera     INTEGER NOT NULL,
    numero_cuadro       INTEGER NOT NULL,
    contenido_corregido TEXT    NOT NULL,
    motivo              TEXT    NOT NULL CHECK (motivo <> ''),
    FOREIGN KEY (archivo, numero_cabecera, numero_cuadro)
        REFERENCES transcripcion (archivo, numero_cabecera, numero_cuadro)
);

-- Lo que cada método leyó en el lugar de cada texto conocido
CREATE TABLE validaciones (
    archivo     TEXT NOT NULL REFERENCES documentos,
    metodo      TEXT NOT NULL,
    referencia  TEXT NOT NULL,
    texto_leido TEXT NOT NULL,      -- vacío = no lo encontró
    PRIMARY KEY (archivo, metodo, referencia)
);

CREATE TABLE incidencias (
    id              INTEGER PRIMARY KEY,
    archivo         TEXT NOT NULL REFERENCES documentos,
    tipo            TEXT NOT NULL CHECK (tipo IN ('cabecera_desconocida','cuadro_de_mas','no_leido',
                                                  'lecturas_distintas','texto_conocido_difiere',
                                                  'cabecera_texto_difiere','cabecera_contradictoria',
                                                  'cabecera_sin_posicion')),
    cabecera        TEXT,
    numero_cuadro   INTEGER,
    metodo          TEXT,
    detalle         TEXT NOT NULL,
    resuelta        INTEGER NOT NULL DEFAULT 0 CHECK (resuelta IN (0,1)),
    resolucion      TEXT NOT NULL DEFAULT '',   -- qué se decidió: retroalimenta el proceso
    CHECK (resuelta = 0 OR resolucion <> '')
);

-- grupo 'calibracion': ajusta la lectura. grupo 'verificacion': comprueba; nunca se entrega al lector
CREATE VIEW textos_conocidos (referencia, texto, grupo) AS
    SELECT 'Cabecera ' || numero_cabecera, cabecera,
           CASE WHEN numero_cabecera % 2 = 1 THEN 'calibracion' ELSE 'verificacion' END FROM cabeceras
    UNION ALL SELECT 'Opción ' || numero_cabecera || '.' || numero_cuadro, opcion,
           CASE WHEN numero_cabecera IN (5, 11) THEN 'calibracion' ELSE 'verificacion' END FROM opciones
    UNION ALL SELECT 'Texto impreso ' || numero_cabecera, texto_impreso, 'calibracion'
           FROM cabeceras WHERE texto_impreso IS NOT NULL
    UNION ALL SELECT elemento, texto,
           CASE WHEN elemento = 'Encabezado' THEN 'calibracion' ELSE 'verificacion' END
           FROM textos_fijos WHERE elemento <> 'Logo (es imagen)';

CREATE VIEW resultado_validaciones AS
    SELECT v.archivo, v.metodo, v.referencia,
           CASE WHEN v.texto_leido = '' THEN 'ausente'
                WHEN trim(replace(replace(replace(replace(replace(replace(replace(v.texto_leido,'⛝','☒'),char(13),' '),char(10),' '),char(9),' '),' ',char(1)||char(2)),char(2)||char(1),''),char(1)||char(2),' ')) = trim(replace(replace(replace(replace(replace(replace(replace(k.texto,'⛝','☒'),char(13),' '),char(10),' '),char(9),' '),' ',char(1)||char(2)),char(2)||char(1),''),char(1)||char(2),' ')) THEN 'coincide'
                ELSE 'difiere' END AS resultado,
           v.texto_leido, k.texto AS texto_esperado
    FROM validaciones v LEFT JOIN textos_conocidos k USING (referencia);

-- ===== REGLAS AUTOMÁTICAS =====
CREATE TRIGGER no_sobrescribir BEFORE UPDATE ON transcripcion
WHEN OLD.estado_lectura NOT IN ('pendiente','no_leido')
BEGIN SELECT RAISE(ABORT, 'el cuadro ya fue transcrito'); END;

CREATE TRIGGER no_borrar_transcripcion BEFORE DELETE ON transcripcion
BEGIN SELECT RAISE(ABORT, 'no se borra'); END;
CREATE TRIGGER no_cambiar_lectura BEFORE UPDATE ON lecturas
BEGIN SELECT RAISE(ABORT, 'una lectura no se modifica'); END;
CREATE TRIGGER no_borrar_lectura BEFORE DELETE ON lecturas
BEGIN SELECT RAISE(ABORT, 'no se borra'); END;
CREATE TRIGGER no_borrar_incidencia BEFORE DELETE ON incidencias
BEGIN SELECT RAISE(ABORT, 'no se borra'); END;

CREATE TRIGGER marca_en_proceso BEFORE INSERT ON lecturas
BEGIN UPDATE documentos SET estado = 'en_proceso' WHERE archivo = NEW.archivo AND estado = 'pendiente'; END;

-- Ni la posición ni el texto identifican: se guarda y se detiene el documento
CREATE TRIGGER cabecera_desconocida AFTER INSERT ON lecturas
WHEN (SELECT numero_cabecera FROM cabeceras WHERE numero_cabecera = NEW.numero_cabecera_posicion) IS NULL AND (SELECT numero_cabecera FROM cabeceras WHERE trim(replace(replace(replace(replace(replace(replace(replace(cabecera,'⛝','☒'),char(13),' '),char(10),' '),char(9),' '),' ',char(1)||char(2)),char(2)||char(1),''),char(1)||char(2),' ')) = trim(replace(replace(replace(replace(replace(replace(replace(NEW.cabecera_leida,'⛝','☒'),char(13),' '),char(10),' '),char(9),' '),' ',char(1)||char(2)),char(2)||char(1),''),char(1)||char(2),' '))) IS NULL
BEGIN
    INSERT INTO incidencias (archivo, tipo, cabecera, numero_cuadro, metodo, detalle)
    VALUES (NEW.archivo, 'cabecera_desconocida', NEW.cabecera_leida, NEW.numero_cuadro, NEW.metodo, NEW.texto);
    UPDATE documentos SET estado = 'detenido' WHERE archivo = NEW.archivo;
END;

-- Posición y texto señalan cabeceras distintas: se detiene el documento
CREATE TRIGGER cabecera_contradictoria AFTER INSERT ON lecturas
WHEN (SELECT numero_cabecera FROM cabeceras WHERE numero_cabecera = NEW.numero_cabecera_posicion) <> (SELECT numero_cabecera FROM cabeceras WHERE trim(replace(replace(replace(replace(replace(replace(replace(cabecera,'⛝','☒'),char(13),' '),char(10),' '),char(9),' '),' ',char(1)||char(2)),char(2)||char(1),''),char(1)||char(2),' ')) = trim(replace(replace(replace(replace(replace(replace(replace(NEW.cabecera_leida,'⛝','☒'),char(13),' '),char(10),' '),char(9),' '),' ',char(1)||char(2)),char(2)||char(1),''),char(1)||char(2),' ')))
BEGIN
    INSERT INTO incidencias (archivo, tipo, cabecera, numero_cuadro, metodo, detalle)
    VALUES (NEW.archivo, 'cabecera_contradictoria', NEW.cabecera_leida, NEW.numero_cuadro, NEW.metodo,
            'posición ' || NEW.numero_cabecera_posicion || ': ' || NEW.texto);
    UPDATE documentos SET estado = 'detenido' WHERE archivo = NEW.archivo;
END;

-- Solo el texto identifica: queda registrado, no frena
CREATE TRIGGER cabecera_sin_posicion AFTER INSERT ON lecturas
WHEN (SELECT numero_cabecera FROM cabeceras WHERE numero_cabecera = NEW.numero_cabecera_posicion) IS NULL AND (SELECT numero_cabecera FROM cabeceras WHERE trim(replace(replace(replace(replace(replace(replace(replace(cabecera,'⛝','☒'),char(13),' '),char(10),' '),char(9),' '),' ',char(1)||char(2)),char(2)||char(1),''),char(1)||char(2),' ')) = trim(replace(replace(replace(replace(replace(replace(replace(NEW.cabecera_leida,'⛝','☒'),char(13),' '),char(10),' '),char(9),' '),' ',char(1)||char(2)),char(2)||char(1),''),char(1)||char(2),' '))) IS NOT NULL
BEGIN
    INSERT INTO incidencias (archivo, tipo, cabecera, numero_cuadro, metodo, detalle, resuelta, resolucion)
    VALUES (NEW.archivo, 'cabecera_sin_posicion', NEW.cabecera_leida, NEW.numero_cuadro, NEW.metodo, NEW.texto,
            1, 'identificada por el texto exacto');
END;

-- Solo la posición identifica: se resuelve sola si otro método leyó bien esa cabecera
CREATE TRIGGER cabecera_texto_difiere AFTER INSERT ON lecturas
WHEN (SELECT numero_cabecera FROM cabeceras WHERE numero_cabecera = NEW.numero_cabecera_posicion) IS NOT NULL AND (SELECT numero_cabecera FROM cabeceras WHERE trim(replace(replace(replace(replace(replace(replace(replace(cabecera,'⛝','☒'),char(13),' '),char(10),' '),char(9),' '),' ',char(1)||char(2)),char(2)||char(1),''),char(1)||char(2),' ')) = trim(replace(replace(replace(replace(replace(replace(replace(NEW.cabecera_leida,'⛝','☒'),char(13),' '),char(10),' '),char(9),' '),' ',char(1)||char(2)),char(2)||char(1),''),char(1)||char(2),' '))) IS NULL
BEGIN
    INSERT INTO incidencias (archivo, tipo, cabecera, numero_cuadro, metodo, detalle)
    VALUES (NEW.archivo, 'cabecera_texto_difiere', (SELECT cabecera FROM cabeceras WHERE numero_cabecera = (SELECT numero_cabecera FROM cabeceras WHERE numero_cabecera = NEW.numero_cabecera_posicion)), NEW.numero_cuadro, NEW.metodo, NEW.cabecera_leida);
END;

CREATE TRIGGER confirma_cabecera AFTER INSERT ON incidencias
WHEN NEW.tipo = 'cabecera_texto_difiere' AND EXISTS (SELECT 1 FROM lecturas l, cabeceras c
     WHERE c.cabecera = NEW.cabecera AND l.archivo = NEW.archivo AND l.metodo <> NEW.metodo
     AND trim(replace(replace(replace(replace(replace(replace(replace(l.cabecera_leida,'⛝','☒'),char(13),' '),char(10),' '),char(9),' '),' ',char(1)||char(2)),char(2)||char(1),''),char(1)||char(2),' ')) = trim(replace(replace(replace(replace(replace(replace(replace(c.cabecera,'⛝','☒'),char(13),' '),char(10),' '),char(9),' '),' ',char(1)||char(2)),char(2)||char(1),''),char(1)||char(2),' ')))
BEGIN
    UPDATE incidencias SET resuelta = 1, resolucion = 'cabecera confirmada por otro método' WHERE id = NEW.id;
END;

CREATE TRIGGER confirma_cabecera_posterior AFTER INSERT ON lecturas
WHEN (SELECT numero_cabecera FROM cabeceras WHERE trim(replace(replace(replace(replace(replace(replace(replace(cabecera,'⛝','☒'),char(13),' '),char(10),' '),char(9),' '),' ',char(1)||char(2)),char(2)||char(1),''),char(1)||char(2),' ')) = trim(replace(replace(replace(replace(replace(replace(replace(NEW.cabecera_leida,'⛝','☒'),char(13),' '),char(10),' '),char(9),' '),' ',char(1)||char(2)),char(2)||char(1),''),char(1)||char(2),' '))) IS NOT NULL
BEGIN
    UPDATE incidencias SET resuelta = 1, resolucion = 'cabecera confirmada por el método ' || NEW.metodo
    WHERE archivo = NEW.archivo AND tipo = 'cabecera_texto_difiere' AND resuelta = 0 AND metodo <> NEW.metodo
      AND cabecera = (SELECT cabecera FROM cabeceras WHERE numero_cabecera = (SELECT numero_cabecera FROM cabeceras WHERE trim(replace(replace(replace(replace(replace(replace(replace(cabecera,'⛝','☒'),char(13),' '),char(10),' '),char(9),' '),' ',char(1)||char(2)),char(2)||char(1),''),char(1)||char(2),' ')) = trim(replace(replace(replace(replace(replace(replace(replace(NEW.cabecera_leida,'⛝','☒'),char(13),' '),char(10),' '),char(9),' '),' ',char(1)||char(2)),char(2)||char(1),''),char(1)||char(2),' '))));
END;

CREATE TRIGGER lecturas_distintas AFTER INSERT ON lecturas
WHEN EXISTS (SELECT 1 FROM lecturas_identificadas l WHERE l.archivo = NEW.archivo AND l.numero_cabecera > 0
             AND l.numero_cabecera = (SELECT numero_cabecera FROM lecturas_identificadas WHERE archivo = NEW.archivo AND metodo = NEW.metodo
         AND numero_cabecera_posicion = NEW.numero_cabecera_posicion AND cabecera_leida = NEW.cabecera_leida
         AND numero_cuadro = NEW.numero_cuadro)
             AND l.numero_cuadro = NEW.numero_cuadro AND l.metodo <> NEW.metodo
             AND (l.estado_lectura <> NEW.estado_lectura OR trim(replace(replace(replace(replace(replace(replace(replace(l.texto,'⛝','☒'),char(13),' '),char(10),' '),char(9),' '),' ',char(1)||char(2)),char(2)||char(1),''),char(1)||char(2),' ')) <> trim(replace(replace(replace(replace(replace(replace(replace(NEW.texto,'⛝','☒'),char(13),' '),char(10),' '),char(9),' '),' ',char(1)||char(2)),char(2)||char(1),''),char(1)||char(2),' '))))
BEGIN
    INSERT INTO incidencias (archivo, tipo, cabecera, numero_cuadro, metodo, detalle)
    VALUES (NEW.archivo, 'lecturas_distintas',
            (SELECT cabecera FROM cabeceras WHERE numero_cabecera = (SELECT numero_cabecera FROM lecturas_identificadas WHERE archivo = NEW.archivo AND metodo = NEW.metodo
         AND numero_cabecera_posicion = NEW.numero_cabecera_posicion AND cabecera_leida = NEW.cabecera_leida
         AND numero_cuadro = NEW.numero_cuadro)),
            NEW.numero_cuadro, NEW.metodo, NEW.texto);
END;

CREATE TRIGGER texto_conocido_difiere AFTER INSERT ON validaciones
WHEN COALESCE((SELECT grupo FROM textos_conocidos WHERE referencia = NEW.referencia), 'verificacion') = 'verificacion'
     AND NOT EXISTS (SELECT 1 FROM textos_conocidos k WHERE k.referencia = NEW.referencia
                 AND trim(replace(replace(replace(replace(replace(replace(replace(k.texto,'⛝','☒'),char(13),' '),char(10),' '),char(9),' '),' ',char(1)||char(2)),char(2)||char(1),''),char(1)||char(2),' ')) = trim(replace(replace(replace(replace(replace(replace(replace(NEW.texto_leido,'⛝','☒'),char(13),' '),char(10),' '),char(9),' '),' ',char(1)||char(2)),char(2)||char(1),''),char(1)||char(2),' ')))
BEGIN
    INSERT INTO incidencias (archivo, tipo, metodo, detalle)
    VALUES (NEW.archivo, 'texto_conocido_difiere', NEW.metodo, NEW.referencia || ': ' || NEW.texto_leido);
END;

CREATE TRIGGER no_leido_insert AFTER INSERT ON transcripcion
WHEN NEW.estado_lectura = 'no_leido'
BEGIN
    INSERT INTO incidencias (archivo, tipo, cabecera, numero_cuadro, detalle)
    VALUES (NEW.archivo, 'no_leido', NEW.cabecera, NEW.numero_cuadro, 'cuadro no leído');
END;

CREATE TRIGGER no_leido_update AFTER UPDATE ON transcripcion
WHEN NEW.estado_lectura = 'no_leido'
BEGIN
    INSERT INTO incidencias (archivo, tipo, cabecera, numero_cuadro, detalle)
    VALUES (NEW.archivo, 'no_leido', NEW.cabecera, NEW.numero_cuadro, 'cuadro no leído');
END;

CREATE TRIGGER cuadro_de_mas AFTER INSERT ON transcripcion
WHEN NEW.numero_cuadro > (SELECT cuadros_base FROM cabeceras WHERE numero_cabecera = NEW.numero_cabecera)
BEGIN
    INSERT INTO incidencias (archivo, tipo, cabecera, numero_cuadro, detalle)
    VALUES (NEW.archivo, 'cuadro_de_mas', NEW.cabecera, NEW.numero_cuadro, NEW.contenido);
END;

-- ===== CIERRE DE UN DOCUMENTO =====
CREATE TRIGGER no_nace_cerrado BEFORE INSERT ON documentos WHEN NEW.estado = 'cerrado'
BEGIN SELECT RAISE(ABORT, 'no se crea cerrado'); END;

CREATE TRIGGER cierre_cabeceras BEFORE UPDATE OF estado ON documentos
WHEN NEW.estado = 'cerrado' AND ((SELECT COUNT(DISTINCT numero_cabecera) FROM transcripcion WHERE archivo = NEW.archivo) < (SELECT COUNT(*) FROM cabeceras))
BEGIN SELECT RAISE(ABORT, 'faltan cabeceras'); END;

CREATE TRIGGER cierre_pendientes BEFORE UPDATE OF estado ON documentos
WHEN NEW.estado = 'cerrado' AND (EXISTS (SELECT 1 FROM transcripcion WHERE archivo = NEW.archivo AND estado_lectura = 'pendiente'))
BEGIN SELECT RAISE(ABORT, 'hay cuadros pendientes'); END;

CREATE TRIGGER cierre_tres_lecturas BEFORE UPDATE OF estado ON documentos
WHEN NEW.estado = 'cerrado' AND (EXISTS (SELECT 1 FROM transcripcion t WHERE t.archivo = NEW.archivo AND
    (SELECT COUNT(DISTINCT metodo) FROM lecturas_identificadas l WHERE l.archivo = t.archivo AND l.numero_cabecera = t.numero_cabecera AND l.numero_cuadro = t.numero_cuadro) < 3))
BEGIN SELECT RAISE(ABORT, 'hay cuadros sin tres lecturas'); END;

CREATE TRIGGER cierre_lectura_sin_cuadro BEFORE UPDATE OF estado ON documentos
WHEN NEW.estado = 'cerrado' AND (EXISTS (SELECT 1 FROM lecturas_identificadas l WHERE l.archivo = NEW.archivo AND NOT EXISTS
    (SELECT 1 FROM transcripcion t WHERE t.archivo = l.archivo AND t.numero_cabecera = l.numero_cabecera AND t.numero_cuadro = l.numero_cuadro)
    AND NOT EXISTS (SELECT 1 FROM incidencias i WHERE i.archivo = l.archivo AND i.metodo = l.metodo AND i.numero_cuadro = l.numero_cuadro AND i.tipo = 'cabecera_desconocida')))
BEGIN SELECT RAISE(ABORT, 'hay lecturas que no pasaron a la transcripcion'); END;

-- Respaldado = igual a una lectura completa, o armado con partes: cada palabra, junto a su vecina
-- anterior o siguiente, tal como la leyeron al menos dos métodos distintos en ese mismo cuadro
CREATE TRIGGER cierre_texto_sin_respaldo BEFORE UPDATE OF estado ON documentos
WHEN NEW.estado = 'cerrado' AND (EXISTS (SELECT 1 FROM
    (SELECT archivo, numero_cabecera, numero_cuadro, trim(replace(replace(replace(replace(replace(replace(replace(contenido,'⛝','☒'),char(13),' '),char(10),' '),char(9),' '),' ',char(1)||char(2)),char(2)||char(1),''),char(1)||char(2),' ')) AS final,
            '[' || replace(json_quote(trim(replace(replace(replace(replace(replace(replace(replace(contenido,'⛝','☒'),char(13),' '),char(10),' '),char(9),' '),' ',char(1)||char(2)),char(2)||char(1),''),char(1)||char(2),' '))), ' ', '","') || ']' AS palabras
     FROM transcripcion x WHERE archivo = NEW.archivo AND estado_lectura = 'leido'
       AND NOT EXISTS (SELECT 1 FROM incidencias i WHERE i.archivo = x.archivo AND i.cabecera = x.cabecera AND i.numero_cuadro = x.numero_cuadro AND i.resuelta = 0)) t
    WHERE NOT EXISTS (SELECT 1 FROM lecturas_identificadas l WHERE l.archivo = t.archivo AND l.numero_cabecera = t.numero_cabecera AND l.numero_cuadro = t.numero_cuadro
                      AND trim(replace(replace(replace(replace(replace(replace(replace(l.texto,'⛝','☒'),char(13),' '),char(10),' '),char(9),' '),' ',char(1)||char(2)),char(2)||char(1),''),char(1)||char(2),' ')) = t.final)
      AND EXISTS (SELECT 1 FROM json_each(t.palabras) p WHERE
          (SELECT COUNT(DISTINCT l.metodo) FROM lecturas_identificadas l WHERE l.archivo = t.archivo AND l.numero_cabecera = t.numero_cabecera AND l.numero_cuadro = t.numero_cuadro
           AND (CASE WHEN p.key > 0 THEN instr(' ' || trim(replace(replace(replace(replace(replace(replace(replace(l.texto,'⛝','☒'),char(13),' '),char(10),' '),char(9),' '),' ',char(1)||char(2)),char(2)||char(1),''),char(1)||char(2),' ')) || ' ',
                     ' ' || json_extract(t.palabras, '$[' || (p.key - 1) || ']') || ' ' || p.value || ' ') ELSE 0 END > 0
                OR instr(' ' || trim(replace(replace(replace(replace(replace(replace(replace(l.texto,'⛝','☒'),char(13),' '),char(10),' '),char(9),' '),' ',char(1)||char(2)),char(2)||char(1),''),char(1)||char(2),' ')) || ' ',
                     ' ' || p.value || ' ' || json_extract(t.palabras, '$[' || (p.key + 1) || ']') || ' ') > 0)) < 2)))
BEGIN SELECT RAISE(ABORT, 'hay texto transcrito que ningun metodo leyo'); END;

CREATE TRIGGER cierre_validaciones BEFORE UPDATE OF estado ON documentos
WHEN NEW.estado = 'cerrado' AND (EXISTS (SELECT 1 FROM (SELECT DISTINCT metodo FROM lecturas WHERE archivo = NEW.archivo) m, textos_conocidos k
    WHERE k.grupo = 'verificacion' AND NOT EXISTS (SELECT 1 FROM validaciones v WHERE v.archivo = NEW.archivo AND v.metodo = m.metodo AND v.referencia = k.referencia)))
BEGIN SELECT RAISE(ABORT, 'faltan validaciones de textos conocidos'); END;

-- ===== DOCUMENTO CERRADO =====
CREATE TRIGGER cerrado_transcripcion_nueva BEFORE INSERT ON transcripcion
WHEN (SELECT estado FROM documentos WHERE archivo = NEW.archivo) = 'cerrado'
BEGIN SELECT RAISE(ABORT, 'documento cerrado'); END;
CREATE TRIGGER cerrado_transcripcion_cambio BEFORE UPDATE ON transcripcion
WHEN (SELECT estado FROM documentos WHERE archivo = OLD.archivo) = 'cerrado'
BEGIN SELECT RAISE(ABORT, 'documento cerrado'); END;
CREATE TRIGGER cerrado_lecturas BEFORE INSERT ON lecturas
WHEN (SELECT estado FROM documentos WHERE archivo = NEW.archivo) = 'cerrado'
BEGIN SELECT RAISE(ABORT, 'documento cerrado'); END;
CREATE TRIGGER cerrado_validaciones_nuevas BEFORE INSERT ON validaciones
WHEN (SELECT estado FROM documentos WHERE archivo = NEW.archivo) = 'cerrado'
BEGIN SELECT RAISE(ABORT, 'documento cerrado'); END;
CREATE TRIGGER cerrado_validaciones_cambio BEFORE UPDATE ON validaciones
WHEN (SELECT estado FROM documentos WHERE archivo = OLD.archivo) = 'cerrado'
BEGIN SELECT RAISE(ABORT, 'documento cerrado'); END;
CREATE TRIGGER cerrado_validaciones_borrado BEFORE DELETE ON validaciones
WHEN (SELECT estado FROM documentos WHERE archivo = OLD.archivo) = 'cerrado'
BEGIN SELECT RAISE(ABORT, 'documento cerrado'); END;
CREATE TRIGGER no_se_reabre BEFORE UPDATE OF estado ON documentos
WHEN OLD.estado = 'cerrado' AND NEW.estado <> 'cerrado'
BEGIN SELECT RAISE(ABORT, 'un documento cerrado no se reabre'); END;

CREATE TRIGGER no_cambiar_correccion BEFORE UPDATE ON correcciones
BEGIN SELECT RAISE(ABORT, 'una correccion no se modifica; se registra otra'); END;
CREATE TRIGGER no_borrar_correccion BEFORE DELETE ON correcciones
BEGIN SELECT RAISE(ABORT, 'no se borra'); END;

-- ===== LOTES DE 25 =====
-- Registrar el documento 26 no se rechaza: entra al lote siguiente
CREATE TRIGGER asigna_lote AFTER INSERT ON documentos
BEGIN
    INSERT INTO lotes (numero_lote)
    SELECT n FROM (SELECT COALESCE(MAX(numero_lote), 0) + 1 AS n FROM lotes)
    WHERE NOT EXISTS (SELECT 1 FROM lotes l WHERE l.estado = 'abierto'
                      AND (SELECT COUNT(*) FROM documentos d WHERE d.numero_lote = l.numero_lote) < 25);
    UPDATE documentos SET numero_lote =
        (SELECT MIN(l.numero_lote) FROM lotes l WHERE l.estado = 'abierto'
         AND (SELECT COUNT(*) FROM documentos d WHERE d.numero_lote = l.numero_lote) < 25)
    WHERE archivo = NEW.archivo;
END;

-- El lote se cierra solo cuando sus 25 documentos están cerrados o detenidos
CREATE TRIGGER cierre_automatico_lote AFTER UPDATE OF estado ON documentos
BEGIN
    UPDATE lotes SET estado = 'cerrado'
    WHERE numero_lote = NEW.numero_lote AND estado = 'abierto'
      AND (SELECT COUNT(*) FROM documentos WHERE numero_lote = NEW.numero_lote) = 25
      AND NOT EXISTS (SELECT 1 FROM documentos WHERE numero_lote = NEW.numero_lote
                      AND estado IN ('pendiente','en_proceso'));
END;

-- El último lote (menos de 25) se cierra a mano, con la misma condición
CREATE TRIGGER cierre_de_lote BEFORE UPDATE OF estado ON lotes
WHEN NEW.estado = 'cerrado' AND EXISTS (SELECT 1 FROM documentos WHERE numero_lote = NEW.numero_lote
                                        AND estado IN ('pendiente','en_proceso'))
BEGIN SELECT RAISE(ABORT, 'el lote tiene documentos sin terminar'); END;

CREATE TRIGGER lote_en_orden BEFORE UPDATE OF estado ON documentos
WHEN OLD.estado = 'pendiente' AND NEW.estado = 'en_proceso'
     AND EXISTS (SELECT 1 FROM lotes WHERE estado = 'abierto' AND numero_lote < NEW.numero_lote)
BEGIN SELECT RAISE(ABORT, 'el lote anterior sigue abierto'); END;

CREATE TRIGGER tope_de_detenidos BEFORE UPDATE OF estado ON documentos
WHEN OLD.estado = 'pendiente' AND NEW.estado = 'en_proceso'
     AND (SELECT COUNT(*) FROM documentos WHERE estado = 'detenido') >= 25
BEGIN SELECT RAISE(ABORT, 'hay 25 documentos detenidos: resolver antes de empezar otro'); END;

-- ===== FORMATO BASE =====
INSERT INTO cabeceras (numero_cabecera, cabecera, tipo_cuadros, cuadros_base) VALUES
( 1, 'Número de la Convocatoria',                             'fijo',     1),
( 2, 'Fecha de publicación de la convocatoria',               'fijo',     3),
( 3, 'Nombre Facultad, dependencia o proyecto que convoca',   'fijo',     1),
( 4, 'Nombre de la convocatoria',                             'fijo',     1),
( 5, 'Tipo de estudiante',                                    'opciones', 2),
( 6, 'Tipo de actividades a desarrollar en la convocatoria',  'opciones', 5),
( 7, 'No. de estudiantes a vincular',                         'fijo',     1),
( 8, 'Requisitos generales (Art. 2 Acuerdo CSU 024 de 2022)', 'fijo',     1),
( 9, 'Perfil requerido',                                      'variable', NULL),
(10, 'Actividades a desarrollar',                             'variable', NULL),
(11, 'Modalidad de las actividades',                          'opciones', 3),
(12, 'Disponibilidad de tiempo requerida',                    'variable', NULL),
(13, 'Estímulo económico mensual',                            'variable', NULL),
(14, 'Duración de la vinculación',                            'variable', NULL),
(15, 'Forma de Selección',                                    'variable', NULL),
(16, 'Términos para la presentación de documentos',           'variable', NULL),
(17, 'Fecha de cierre de la convocatoria',                    'variable', NULL),
(18, 'Documentación requerida',                               'variable', NULL),
(19, 'Documentos opcionales (no pueden ser modificatorios)',  'variable', NULL),
(20, 'Responsable de la convocatoria',                        'variable', NULL),
(21, 'Criterios de evaluación',                               'variable', NULL),
(22, 'Fecha límite de Publicación de Resultados',             'fijo',     1);

INSERT INTO opciones (numero_cabecera, numero_cuadro, opcion) VALUES
( 5, 1, 'Pregrado'),
( 5, 2, 'Posgrado'),
( 6, 1, 'Docencia (Apoyo Académico)'),
( 6, 2, 'Apoyo a proyectos investigación o extensión'),
( 6, 3, 'Gestión Administrativa'),
( 6, 4, 'Bienestar universitario'),
( 6, 5, 'Otro'),
(11, 1, 'Presencial'),
(11, 2, 'Virtual'),
(11, 3, 'Mixta');

UPDATE cabeceras SET texto_impreso = 'a. Tener la calidad de estudiante de pregrado o postgrado de la Universidad Nacional de
Colombia.
b. Si las actividades a desarrollar están relacionadas con docencia, el estudiante deberá tener
un Promedio Aritmético Ponderado Acumulado P.A.P.A. igual o superior a 3.5. para
estudiantes de pregrado, e igual o superior a 4.0 para estudiantes de posgrado
c. Si las actividades a desarrollar están relacionadas con investigación, extensión, bienestar
universitario o de gestión administrativa el estudiante deberá tener un Promedio Aritmético
Ponderado Acumulado P.A.P.A. igual o superior a 3.0. para estudiantes de pregrado, e igual o
superior a 4.0 para estudiantes de posgrado
d. No ostentar la calidad de monitor académico o becario, salvo para aquellos estudiantes que
obtuvieron la beca de posgrado por la distinción de Grado de Honor de la Universidad
Nacional de Colombia.
e. No tener calidad de funcionario público (administrativo o docente de planta) de la
Universidad Nacional de Colombia.
f. Durante el periodo lectivo el Estudiante Auxiliar debe mantener la calidad de estudiante e
inscrita al menos la carga mínima exigida por el Estatuto Estudiantil.
g. No haber tenido sanciones disciplinarias.
PARÁGRAFO 1. La figura de Estudiante Auxiliar podrá ser compatible con las modalidades de
apoyo a estudiantes en las cuales no se reciba una retribución económica por la realización de
actividades y que el desempeño como Estudiante Auxiliar no interfiera con el normal
desarrollo de su actividad académica.
PARÁGRAFO 2. Para los estudiantes de posgrado que se encuentren matriculados en el primer
periodo académico de un programa de posgrado cumplir una de las siguientes condiciones, de
acuerdo con el tipo de admisión, así:
1. Admisión regular. Se privilegia a los que hayan obtenido los mayores puntajes de admisión.
2. Haber sido admitido por admisión automática, según el literal c del artículo 57 del Acuerdo
008 de 2008 del Consejo Superior Universitario - Estatuto Estudiantil en sus disposiciones
académicas.
3. Admisión mediante tránsito entre programas de posgrado, tener un promedio académico
igual o superior a 4.0 en el programa de posgrado desde el cual se aprobó el tránsito.'
WHERE numero_cabecera = 8;

INSERT INTO textos_fijos (elemento, texto) VALUES
('Logo (es imagen)', 'UNIVERSIDAD
NACIONAL
DE COLOMBIA'),
('Encabezado', 'Macroproceso: Formación
Proceso: Gestión Administrativa de Apoyo a la Formación
Formato convocatoria estudiantes auxiliares'),
('Pie de página', 'Código: U.FT.05.007.013 Versión: 2.0'),
('Datos personales, párrafo 1', 'Los estudiantes que se postulen para la presente convocatoria aceptan que sus datos personales (nombre completo y/o documento de
identificación, BPM o puntaje de admisión y P.A.P.A) sean publicados al momento de dar a conocer los resultados del proceso de selección por
los canales de divulgación que la Universidad disponga para tal fin.'),
('Datos personales, párrafo 2', 'En el marco normativo de la Ley 1581 de 2012, la Universidad Nacional de Colombia se permite informar que la información personal
recolectada mediante la presente Convocatoria de Estudiantes Auxiliares se rige bajo los principios rectores del Régimen de Protección de
Datos de la Universidad Nacional, Resolución de Rectoría No. 207 de 2021, en especial el de Legalidad y Veracidad o calidad, la cual puede ser
consultada en http://www.legal.unal.edu.co/rlunal/home/doc.jsp?d_i=97992. Sus datos se encuentran bajo medidas que garantizan la
seguridad, confidencialidad e integridad. Puede ejercer sus derechos como titular a conocer, actualizar, rectificar y revocar las autorizaciones
dadas a las finalidades aplicables a través de los canales dispuestos y disponibles en https://unal.edu.co/ o en el e-mail
protecdatos_na@unal.edu.co.');

/* SENTENCIAS DE CARGA

-- Registrar un PDF (en orden: del más reciente al más antiguo)
INSERT INTO documentos (archivo) VALUES (:archivo);

-- Abrir sus cuadros
WITH RECURSIVE espacios(numero_cabecera, numero_cuadro, cuadros_base) AS (
    SELECT numero_cabecera, 1, COALESCE(cuadros_base, 1) FROM cabeceras
    UNION ALL
    SELECT numero_cabecera, numero_cuadro + 1, cuadros_base FROM espacios WHERE numero_cuadro < cuadros_base
)
INSERT INTO transcripcion (archivo, numero_cabecera, cabecera, numero_cuadro, opcion)
SELECT :archivo, e.numero_cabecera, c.cabecera, e.numero_cuadro, o.opcion
FROM espacios e JOIN cabeceras c USING (numero_cabecera)
LEFT JOIN opciones o USING (numero_cabecera, numero_cuadro);

-- Al escribir un cuadro (también crea el cuadro 2, 3, ... en cabeceras variables)
INSERT INTO transcripcion (archivo, numero_cabecera, cabecera, numero_cuadro, contenido, estado_lectura)
VALUES (:archivo, :numero_cabecera, (SELECT cabecera FROM cabeceras WHERE numero_cabecera = :numero_cabecera),
        :numero_cuadro, :contenido, :estado)
ON CONFLICT (archivo, numero_cabecera, numero_cuadro)
DO UPDATE SET contenido = excluded.contenido, estado_lectura = excluded.estado_lectura;

-- Guardar lo que lee un método
INSERT INTO lecturas (archivo, metodo, numero_cabecera_posicion, cabecera_leida, numero_cuadro, texto, estado_lectura)
VALUES (:archivo, :metodo, :posicion, :cabecera_leida, :numero_cuadro, :texto, :estado);

-- Al terminar un documento: intentar cerrarlo; si una regla lo rechaza, marcarlo detenido
UPDATE documentos SET estado = 'cerrado'  WHERE archivo = :archivo;
UPDATE documentos SET estado = 'detenido' WHERE archivo = :archivo;   -- solo si el anterior falló

-- Cerrar el último lote
UPDATE lotes SET estado = 'cerrado' WHERE numero_lote = :numero_lote;
*/
