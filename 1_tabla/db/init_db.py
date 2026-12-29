"""Crea la base de datos SQLite del espacio 1_tabla a partir de db/schema.sql.

Uso:
    python 1_tabla/db/init_db.py            # crea 1_tabla/db/convocatorias.sqlite si no existe
    python 1_tabla/db/init_db.py --ruta X   # crea la base en otra ruta

El script es idempotente: usa CREATE ... IF NOT EXISTS, así que no borra datos.
"""

import argparse
import pathlib
import sqlite3

RAIZ = pathlib.Path(__file__).resolve().parent
ESQUEMA = RAIZ / "schema.sql"
RUTA_POR_DEFECTO = RAIZ / "convocatorias.sqlite"


def crear_base(ruta: pathlib.Path) -> None:
    ruta.parent.mkdir(parents=True, exist_ok=True)
    esquema = ESQUEMA.read_text(encoding="utf-8")
    with sqlite3.connect(ruta) as con:
        con.executescript(esquema)
    print(f"Base lista: {ruta}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--ruta", type=pathlib.Path, default=RUTA_POR_DEFECTO)
    args = parser.parse_args()
    crear_base(args.ruta)


if __name__ == "__main__":
    main()
