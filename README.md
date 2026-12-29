# Veedu

Base de datos de convocatorias de estudiantes auxiliares (Sede Bogotá).

## Contenido

- `db/schema.sql`: esquema de la base (SQLite).
- `db/init_db.py`: crea la base vacía a partir del esquema.
- `docs/especificacion_base_datos.md`: reglas de normalización, respaldo y jerarquía, y decisiones pendientes.

## Uso

```bash
python db/init_db.py
```

Crea `db/convocatorias.sqlite`. El script no borra datos si la base ya existe.
