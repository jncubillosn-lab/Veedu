# Extractor de información de tabla

## Entrada

Hojas "Convocatorias Abiertas" y "Convocatorias Cerradas" de la tabla general.

## Salida

Base de datos SQLite de este espacio, con la información extraída de la tabla y su copia original: `db/convocatorias.sqlite`. Se sube al repositorio para que la usen los demás procesos.

## Contenido

- `db/schema.sql`: esquema de la base.
- `db/init_db.py`: crea la base vacía a partir del esquema.
- `db/referencia_pregrado.csv`: carreras de pregrado de todas las sedes, con facultad, fuente oficial y fecha de consulta.
- `db/cargar_tabla.py`: carga la tabla general en lotes de 25, con copia de cada celda y enlace.
- `db/ingerir_perfiles.py`: ingiere los perfiles que Haiku extrae de cada lote (`lotes_json/`) e infiere la facultad de cada carrera de pregrado con la referencia.
- `db/validar.py`: controles de estructura, opcionalmente contra el JSON de origen.
- `db/integridad.py`: pruebas de integridad y de texto literal.
- `db/comparar.py`: avisa si algo ya cargado desapareció o cambió frente a lo aprobado.
- `db/punto_de_control.txt`: commit aprobado por Javier. Solo cambia con su autorización.
- `db/reconstruir.py`: reconstruye en una copia temporal; solo reemplaza con `--reemplazar`.
- `hooks/pre-commit`: bloquea el commit si un control falla. Activar en cada copia: `git config core.hooksPath 1_tabla/hooks`.
- `docs/proceso_replicable.md`: proceso completo y solución de problemas.
- `docs/especificacion.md`: reglas de normalización, respaldo, jerarquía y lotes.
- `docs/instrucciones_extraccion.md`: formato de salida de Haiku y orden de trabajo por lote.
- `lotes_json/`: salida de Haiku por lote, un archivo JSON por lote.

## Flujo por lote

```bash
python 1_tabla/db/cargar_tabla.py 1_tabla/data/*.json      # carga el siguiente lote (queda abierto)
# Haiku escribe 1_tabla/lotes_json/lote_NNN.json
python 1_tabla/db/ingerir_perfiles.py                      # ingiere perfiles y cierra el lote
python 1_tabla/db/validar.py --fuente 1_tabla/data/*.json  # controles antes de seguir
```

La fuente es el JSON de la API de Google Sheets (conserva los enlaces). Ver `docs/instrucciones_extraccion.md`.

## Reglas

Las de `CLAUDE.md`, y las de `docs/especificacion.md`.
