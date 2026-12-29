# Extractor de información de tabla

## Entrada

Hojas "Convocatorias Abiertas" y "Convocatorias Cerradas" de la tabla general.

## Salida

Base de datos SQLite de este espacio, con la información extraída de la tabla y su copia original.

## Contenido

- `db/schema.sql`: esquema de la base.
- `db/init_db.py`: crea la base vacía a partir del esquema.
- `docs/especificacion.md`: reglas de normalización, respaldo, jerarquía y lotes.

## Uso

```bash
python 1_tabla/db/init_db.py
```

Crea `1_tabla/db/convocatorias.sqlite`. El script no borra datos si la base ya existe.

## Reglas

Las de `CLAUDE.md`, y las de `docs/especificacion.md`.
