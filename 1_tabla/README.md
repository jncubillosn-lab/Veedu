# Extractor de información de tabla

## Entrada

Hojas "Convocatorias Abiertas" y "Convocatorias Cerradas" de la tabla general.

## Salida

Base de datos SQLite de este espacio, con la información extraída de la tabla y su copia original.

## Contenido

- `db/schema.sql`: esquema de la base.
- `db/init_db.py`: crea la base vacía a partir del esquema.
- `db/cargar_tabla.py`: carga la tabla general en lotes de 25, con copia original de cada campo.
- `db/ingerir_perfiles.py`: ingiere los perfiles que Haiku extrae de cada lote (`lotes_json/`).
- `db/validar.py`: controles de calidad, opcionalmente contra el CSV de origen.
- `docs/especificacion.md`: reglas de normalización, respaldo, jerarquía y lotes.
- `docs/instrucciones_extraccion.md`: formato de salida de Haiku y orden de trabajo por lote.
- `lotes_json/`: salida de Haiku por lote, un archivo JSON por lote.

## Flujo por lote

```bash
python 1_tabla/db/cargar_tabla.py RUTA_CSV --lote N      # carga el lote N y lo cierra
# Haiku escribe 1_tabla/lotes_json/lote_NNN.json (ver docs/instrucciones_extraccion.md)
python 1_tabla/db/ingerir_perfiles.py                    # ingiere perfiles, rechaza lo que no esté en la tabla
python 1_tabla/db/validar.py --csv RUTA_CSV              # controles antes de seguir
```

Sin `--lote`, `cargar_tabla.py` carga todos los lotes pendientes. Es reanudable.

## Uso

```bash
python 1_tabla/db/init_db.py
```

Crea `1_tabla/db/convocatorias.sqlite`. El script no borra datos si la base ya existe.

## Reglas

Las de `CLAUDE.md`, y las de `docs/especificacion.md`.
