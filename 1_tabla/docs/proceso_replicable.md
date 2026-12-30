# Proceso replicable de 1_tabla

Este documento reúne las herramientas, parámetros y reglas necesarios para repetir el proceso con la misma calidad, y para resolver los problemas que aparezcan. Las reglas base están en `CLAUDE.md`, `README.md`, `docs/especificacion.md` y `docs/instrucciones_extraccion.md`. Aquí se recogen las decisiones y soluciones vigentes.

## 1. Herramientas

- **Fuente:** API de Google Sheets (`get_spreadsheet`) con enlaces. El CSV no sirve porque pierde los enlaces. Campos y tramos en `docs/instrucciones_extraccion.md`, sección 0.
- **Extractor de PDF:** pdfplumber (única herramienta de PDF; no interviene en esta fase).
- **Modelo:** Haiku (único modelo que interviene).
- **Base:** SQLite `db/convocatorias.sqlite`, esquema en `db/schema.sql`, creación con `db/init_db.py`.
- **Carga y cierre de lotes:** `db/cargar_tabla.py` y `db/ingerir_perfiles.py`.
- **Controles:** `db/validar.py`, `db/integridad.py` y `db/comparar.py` (qué revisa cada uno, en la sección 10). Ninguno necesita los JSON de `data/`.
- **Reconstrucción:** `db/reconstruir.py` (sección 7).
- **Bloqueo antes de guardar:** `hooks/pre-commit` (sección 9).
- **Automatización:** `.github/workflows/integridad.yml` corre los tres controles en cada cambio de `1_tabla/`.
- **Referencia de carreras de pregrado:** `db/referencia_pregrado.csv`, con facultad, fuente oficial y fecha de consulta. La facultad de cada carrera de pregrado se infiere desde aquí.

## 2. Parámetros

- Lote de 25 convocatorias. Cada lote se cierra y se añade a la base antes de seguir.
- Orden: de la convocatoria más reciente a la más antigua.
- Sede por defecto: Bogotá, salvo que la celda diga otra sede.
- Identificador: el número de convocatoria, tal como aparece en la base.
- Regla de fechas: se mantiene una tolerancia de un año.
- Listas de palabras que no cuentan como faltantes: `RELLENO` y `PALABRAS_VACIAS` en `db/ingerir_perfiles.py`.
- Patrón de posgrado: se reconoce al inicio de la carrera (`maestria`, `magister`, `doctorado`, `especializacion`, `especialidad`).
- Ningún dato se evalúa ni se juzga. Se registra lo escrito.

## 3. Orden de trabajo por lote

1. `python3 1_tabla/db/cargar_tabla.py 1_tabla/data/*.json`: carga el siguiente lote y lo deja abierto.
2. Se escribe `1_tabla/lotes_json/lote_NNN.json` con el formato de `docs/instrucciones_extraccion.md`. Se toma el texto de cada convocatoria de `respaldo`, campo `programa_curricular`.
3. `python3 1_tabla/db/ingerir_perfiles.py`: ingiere los perfiles y cierra el lote si está completo.
4. `python3 1_tabla/db/validar.py --fuente 1_tabla/data/*.json`: debe responder "Controles sin errores.".
5. `python3 1_tabla/db/integridad.py`: debe responder "Pruebas de integridad sin fallos.".
6. Commit del lote (el bloqueo de la sección 9 repite los controles) y push.
7. Solo entonces se carga el siguiente lote.

**Si `validar.py` falla en un lote:** se detiene el lote y se revisa convocatoria por convocatoria para marcar las que fallan. Se termina ese lote y después se vuelve a la carga por lotes.

**Nota:** `ingerir_perfiles.py` lee todos los JSON de `lotes_json/`. Mientras haya lotes sin cargar, imprime "no corresponde a ninguna convocatoria cargada" para cada uno. Ese mensaje es normal. Lo que importa es que el lote que se cierra quede sin errores y que `validar.py` pase.

## 4. Reglas de extracción

- **Texto literal.** `texto_original` y cada `valor` deben aparecer en la celda. Para `texto_original`, `ingerir_perfiles.py` normaliza espacios, pero no tildes ni mayúsculas. Cuando haya tildes descompuestas (NFD) o texto en mayúsculas, se copia el texto exacto desde `respaldo`. `validar.py` no revisa textos literales: eso lo hacen `ingerir_perfiles.py` al cargar e `integridad.py` después.
- **Lo que se escribe en la celda se conserva.** La ortografía de carreras y facultades se mantiene como aparece en la fuente ("Ingeniería Eletrónica", "Artes Platicas"). No se corrige.
- **Requisitos.** Lo que la celda exige (porcentaje de avance, asignaturas aprobadas, horario de disponibilidad, experiencia específica) va en `datos_adicionales`, con tipo `avance`, `habilidad` u `otro`.
- **Notas del proceso de selección.** Frases como "esta información será constatada con..." no se registran. Son procedimiento y están fuera del alcance.
- **Cualquier programa.** Si la celda dice "cualquier programa", no se afirma una carrera concreta. El texto va en `abierto_a_todos`. Los límites de sede o facultad van en sus campos.
- **Carreras de pregrado.** Nombre completo. Si una enumeración comparte la primera palabra, se repite en cada elemento: "ingeniería agrícola, civil, química" da tres carreras.
- **Posgrado.**
  - Programa específico ("Maestría en Medio Ambiente y Desarrollo"): nombre completo en `carreras`. Se guarda con nivel Posgrado y se reutiliza por nombre.
  - Solo "posgrado", "maestría", "doctorado" o "matriculado", sin programa: `carreras` queda vacío. El nivel lo da la columna de tipo.
  - Sin ningún nivel indicado: nivel "Sin definir" y `informacion_incompleta`.
- **Palabras de nivel.** "posgrado", "pregrado", "maestría", "doctorado", "matriculado" y similares están en `RELLENO`, porque el nivel general lo da la columna de tipo.
- **Sin inferencia.** Si el texto no dice sede, facultad o dato, el campo queda vacío. La facultad solo se infiere para carreras de pregrado, con la referencia.
- **Dependencias sin facultad.** Si una dependencia ordena el gasto sin facultad, el nivel queda como nivel. No se infiere facultad.
- **Control de palabras.** Una palabra registrada en carreras, facultades o sedes cuenta como recogida en todas sus apariciones de la celda.

## 5. Etiquetas

- `transcripcion_incompleta`: hay palabras de la celda que no quedaron en ningún campo. Se revisa el trozo que indica `ingerir_perfiles.py`.
- `informacion_incompleta`: falta un dato obligatorio (nivel, por ejemplo).

Una etiqueta no siempre es un error. Si el trozo es solo numeración, se acepta.

## 6. Solución de problemas

| Síntoma | Causa habitual | Solución |
|---|---|---|
| `ingerir`: "texto_original que no aparece en la tabla" | Tildes NFD, mayúsculas o espacios distintos | Copiar el texto exacto desde `respaldo` (campo `programa_curricular`) |
| `ingerir`: "carrera sin respaldo en el texto" | El nombre no está en el `texto_original` del perfil | Usar las palabras de la celda |
| `ingerir`: "valor sin respaldo en el texto" | El `texto_original` del dato no contiene el `valor` completo | Ampliar `texto_original` hasta que incluya el `valor` |
| `integridad.py`: `lotes_completos` | Falta un lote en la base o su JSON | No seguir; recuperar la versión anterior desde git |
| `integridad.py`: `columnas_vs_original`, `texto_literal` o `recalculo` | La base no corresponde a lo escrito en la tabla o a `lotes_json/` | No seguir; revisar las convocatorias que nombra |
| `comparar.py`: "cambió" o "desapareció" | Algo ya cargado es distinto a lo aprobado | Si no fue pedido, recuperar la base desde git. Si fue pedido, sección 9 |
| `transcripcion_incompleta` solo con "1.", "2 (DOS" | Numeración de perfiles | Es aceptable |
| `transcripcion_incompleta` con un requisito | Requisito sin campo | Agregarlo a `datos_adicionales` |
| `transcripcion_incompleta` con palabra repetida en una carrera | Una carrera con la palabra repetida | Revisar que todas las apariciones estén en carreras, facultades o sedes |
| `lotes_json` de un lote perdido | Archivo borrado | Regenerar desde `respaldo` con el mismo formato |

**Regla general:** antes de cambiar código o reconstruir la base, consultar y obtener autorización. Reconstruir la base borra el estado no confirmado.

## 6b. Cuando salta una alarma

Una alarma es información, no un obstáculo. El procedimiento es:

1. **No ignorar ni forzar.** Nada de `--no-verify`, ni `PERMITIR_CAMBIOS=1`, ni borrar una prueba sin autorización de Javier.
2. **Identificar la causa.** Qué prueba falló, qué convocatoria y qué campo. La prueba indica dónde mirar.
3. **Corregir solo lo afectado.** Se cambia la regla o el dato puntual, con el cambio más pequeño posible. No se reprocesan lotes ni se reconstruye la base.
4. **Repetir todos los controles** y confirmar que la alarma desaparece sin crear otra.
5. **Si la corrección cambia datos ya aprobados,** se informa a Javier antes de guardar, con la lista de diferencias de `comparar.py`.
6. **Cuidado de la información:** cada dato sale de lo escrito en la tabla. Si la corrección no se puede respaldar con el texto de la celda, no se corrige: se deja la etiqueta.

## 7. Reconstrucción de la base

Sirve para aplicar cambios de reglas a lotes ya cargados. No se borra la base a mano.

```bash
python3 1_tabla/db/reconstruir.py 1_tabla/data/*.json               # solo informa las diferencias
python3 1_tabla/db/reconstruir.py 1_tabla/data/*.json --reemplazar  # requiere autorización expresa
```

Construye la base en una copia temporal y la compara con la actual. Solo la reemplaza si la copia tiene todos los lotes cerrados y pasa las pruebas de integridad. Necesita los JSON de `data/`.

## 8. Estado para consultar

Los conteos cambian con cada lote. Para verlos:

```bash
python3 -c "import sqlite3; c=sqlite3.connect('1_tabla/db/convocatorias.sqlite'); print(c.execute('select count(*) from convocatorias').fetchone(), c.execute(\"select estado, count(*) from lotes group by estado\").fetchall())"
```

Al cierre del último punto de control (lote 35) había 875 convocatorias cargadas, 35 lotes cerrados y ninguno abierto. La fuente tiene 7.648.

## 9. Control de versiones

- Autor de los commits: `Claude <claude@anthropic.com>`.
- La base y los JSON de lote se añaden con `git add -f`, porque el `.gitignore` los excluye.
- Un lote por commit, seguido de `git push origin main`.
- `data/` no se sube al repositorio.
- En cada copia nueva del repositorio se activa el bloqueo: `git config core.hooksPath 1_tabla/hooks`. Antes de guardar corre los tres controles sobre la base que se va a guardar, y si alguno falla no hay commit.
- El bloqueo revisa el contenido exacto del commit (base, `lotes_json/` y programas), no el de la carpeta.
- **Punto de control:** `db/punto_de_control.txt` tiene el commit que Javier aprobó. Solo cambia con su autorización.
- Si Javier pide cambiar algo ya cargado: se revisa la lista de diferencias de `comparar.py` y, con su autorización, se guarda con `PERMITIR_CAMBIOS=1 git commit ...`. Después se escribe el identificador completo de ese commit en `punto_de_control.txt` y se guarda igual. GitHub aparece en rojo hasta ese segundo commit.

## 10. Qué comprueban los controles

- `validar.py`: la estructura (conteos por lote, copias de respaldo, estado y tipo, perfiles, sedes y fechas). Con `--fuente` compara además enlaces y copias con la tabla original.
- `integridad.py`: integridad física y de claves foráneas, lotes cerrados, consecutivos y completos frente a `lotes_json/`, fechas, tipos, estados, respaldo, posgrado repetido, columnas iguales a su copia original y texto literal. Los enlaces de carreras y facultades de cada perfil deben ser exactamente los que la carga produce con lo escrito. Informa las etiquetas, pero no falla por ellas.
- `integridad.py` además repite la carga completa desde `respaldo` y `lotes_json/`, y exige el mismo resultado (prueba `recalculo`): detecta datos vaciados, etiquetas, anomalías o adendas borradas, y archivos de lote que no corresponden a la base.
- `comparar.py`: que lo ya cargado no haya desaparecido ni cambiado frente al punto de control aprobado y, para lo añadido después, frente a como se guardó la primera vez. Los lotes nuevos se admiten.

**Límites:**

- Ninguno comprueba que no falte información en la lectura. Para eso sirven las etiquetas.
- Un commit dañado que se salte el bloqueo llega a `main`, pero GitHub sigue en rojo hasta que se repare.
- Si se altera un dato y también su copia en `respaldo`, solo lo detecta `comparar.py`.
- Hay 13 convocatorias de 2024 aún sin cargar con fechas escritas como "24/01/2024." o "06-02-24". `integridad.py` dará falsa alarma en ellas: resolverlo antes de cargar esos lotes.
- Los controles protegen contra errores, no contra alguien con permiso de escritura que decida cambiarlos.

## 11. Decisiones abiertas

- Filtro de numeración de perfiles en el control de palabras.
- Tratamiento de palabras descriptivas ("académico", "pertenecientes").
- Cobertura de las adendas (textos como "Está información será constatada...").
- Facultad de Farmacia Palmira en la referencia.
- Notación "pregrado y posgrado" para el nivel.
- Fase de PDF (convocatoria y resultados): fuera de esta fase.

## 12. Base de datos: estructura e integración

Fuente de verdad: `db/schema.sql`. Las columnas normalizadas son la fuente principal. La tabla `respaldo` guarda las copias originales y solo sirve para auditoría; no se usa en consultas. Las claves foráneas están activas (`PRAGMA foreign_keys = ON`).

### 12.1 Tablas

| Tabla | Qué guarda | Clave y reglas |
|---|---|---|
| `sedes` | Nombres de sede. Trae "Bogotá" por defecto. | `nombre` único. |
| `facultades` | Facultades por sede. | Única por (`nombre`, `sede_id`). `sede_id` NULL si la sede no se reconoce. |
| `carreras` | Carreras de la referencia de pregrado (con sede y facultad) y las de posgrado o no reconocidas. | Pregrado: con sede y facultad de la referencia. Posgrado o no reconocida: `sede_id` NULL, sin facultad. |
| `lotes` | Control de lotes: número, cantidad, estado (`abierto`/`cerrado`), fechas de creación y cierre. | `numero_lote` único. |
| `convocatorias` | Una fila por número de convocatoria. Tipo, estado, fechas, responsable, sede, facultad que ordena el gasto o nivel de gasto, enlaces con texto visible y URL. | `numero` es la clave. `anio` y `consecutivo` se derivan del número. `lote_id` apunta al lote de carga. |
| `perfiles` | Perfiles buscados (Perfil 1º, 2º...). | Única por (`convocatoria_numero`, `orden`). `abierto_a_todos` indica que no exige una carrera. |
| `perfil_sedes` | Sedes del perfil. Por defecto Bogotá, salvo que el texto diga otra. | Clave compuesta (`perfil_id`, `sede_id`). |
| `perfil_facultades` | Facultades que el texto nombra. | Clave compuesta. |
| `perfil_carreras` | Carreras del perfil. | Clave compuesta. |
| `perfil_datos_adicionales` | Avance, cupos, habilidad u otro dato. | `tipo` solo puede ser `avance`, `cupos`, `habilidad` u `otro`. |
| `adendas` | Textos de la celda que mencionan "adenda", tal como están escritos. | Se guardan al cargar la convocatoria. |
| `etiquetas` | `informacion_incompleta` (falta un dato básico o el número está mal escrito) y `transcripcion_incompleta` (el dato está en la tabla, pero la lectura no lo recogió). | Única por (`convocatoria_numero`, `etiqueta`, `detalle`). |
| `anomalias` | Hallazgos de carga, incluidas filas que no son convocatoria. | Sin clave foránea. Única por (`convocatoria_numero`, `tipo`, `descripcion`), para que cargar lote por lote no repita anomalías. |
| `respaldo` | Copia original de cada celda y enlace (`tabla_destino`, `registro_id`, `campo`, `texto_original`, hoja y fila). | Solo auditoría. |

Relaciones: `lotes` 1–N `convocatorias`; `convocatorias` 1–N `perfiles`; `perfiles` 1–N con `perfil_sedes`, `perfil_facultades`, `perfil_carreras` y `perfil_datos_adicionales`; `convocatorias` 1–N con `adendas` y `etiquetas`. Al borrar una convocatoria se borran en cascada sus perfiles, etiquetas y adendas.

### 12.2 Integración: de la fuente a la base

**Paso A. `cargar_tabla.py` (normaliza y carga la convocatoria).**

- Lee los JSON de la API de Google Sheets y arma un registro por fila.
- Normaliza: fechas a ISO 8601 (`normalizar_fecha`), estado (`normalizar_estado`), tipo (`normalizar_tipo`), facultad a nombre único (`facultad_canonica`).
- Clasifica la dependencia que ordena el gasto (`clasificar_gasto`): si es una facultad conocida va a `facultad_gasto_id`; si no, queda como `nivel_gasto`, tal como está escrita.
- Combina duplicados por número (`combinar`): la fila de Cerradas es la principal; si no, la primera de la hoja. Si un número aparece en las dos hojas, se registra como anomalía.
- Inserta en `convocatorias`, copia cada celda y enlace en `respaldo`, guarda las adendas, registra anomalías y etiquetas.
- Abre el lote con estado `abierto`.

**Paso B. Haiku escribe `lotes_json/lote_NNN.json`.** Ver `docs/instrucciones_extraccion.md`. Haiku no toca la base.

**Paso C. `ingerir_perfiles.py` (integra perfiles y cierra lotes).**

- Lee todos los JSON de `lotes_json/`.
- `depurar` deja en cada perfil solo lo que el texto respalda. No rechaza convocatorias: lo que no respalda se descarta y queda anotado.
- Facultades (`ids_facultad`): se busca la facultad en cada sede del perfil. Si no se reconoce, se guarda como está escrita, sin sede.
- Carreras (`ids_carrera`): si el nivel es pregrado, se busca en la referencia por sede. Si no está, se guarda como está escrita, sin sede ni facultad. Si es posgrado, se guarda como posgrado sin sede, y se reutiliza por nombre.
- Inserta en `perfiles`, `perfil_sedes`, `perfil_facultades`, `perfil_carreras` y `perfil_datos_adicionales`. Copia cada texto de perfil y dato en `respaldo`.
- Calcula lo que la celda tiene y los perfiles no recogen (`sin_recoger`) y lo anota como `transcripcion_incompleta`.
- `cerrar_lotes` cierra un lote cuando todas sus convocatorias tienen perfiles, completos o etiquetados.

**Paso D. Controles.** `validar.py`, `integridad.py` y `comparar.py` revisan la base (sección 10).

### 12.3 Consistencia

- Un perfil nunca existe sin su convocatoria: `convocatoria_numero` es clave foránea.
- `orden` es único dentro de una convocatoria, así que dos perfiles no pueden tener el mismo número.
- **Cuidado con la unicidad de carreras de posgrado.** `carreras` tiene `UNIQUE (nombre, nivel, sede_id)`, pero en SQLite dos valores NULL no se consideran iguales. La protección contra duplicados de posgrado está en el código (`ids_carrera` busca antes de insertar). Si se cambia ese código, hay que revisar esta parte.
- Las etiquetas y anomalías tienen clave única, así que volver a cargar el mismo lote no las duplica.

### 12.4 Consultas útiles

```sql
-- Convocatorias de un lote
SELECT c.numero, c.tipo, c.estado FROM convocatorias c JOIN lotes l ON c.lote_id = l.id WHERE l.numero_lote = 35;

-- Perfiles de una convocatoria con sus carreras
SELECT p.orden, ca.nombre, ca.nivel FROM perfiles p
JOIN perfil_carreras pc ON pc.perfil_id = p.id JOIN carreras ca ON ca.id = pc.carrera_id
WHERE p.convocatoria_numero = '2026-C1646' ORDER BY p.orden;

-- Texto original de la celda de programa curricular
SELECT texto_original FROM respaldo WHERE tabla_destino = 'convocatorias' AND registro_id = '2026-C1646' AND campo = 'programa_curricular';

-- Etiquetas de todas las convocatorias
SELECT convocatoria_numero, etiqueta, detalle FROM etiquetas ORDER BY convocatoria_numero;
```
