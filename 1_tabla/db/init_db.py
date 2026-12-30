"""Crea la base de datos SQLite del espacio 1_tabla a partir de db/schema.sql, con la referencia de pregrado.

Uso:
    python 1_tabla/db/init_db.py            # crea 1_tabla/db/convocatorias.sqlite si no existe
    python 1_tabla/db/init_db.py --ruta X   # crea la base en otra ruta

El script es idempotente: usa CREATE ... IF NOT EXISTS, así que no borra datos.
"""

import argparse
import pathlib

from cargar_tabla import conectar

RAIZ = pathlib.Path(__file__).resolve().parent
RUTA_POR_DEFECTO = RAIZ / "convocatorias.sqlite"


def crear_base(ruta: pathlib.Path) -> None:
    ruta.parent.mkdir(parents=True, exist_ok=True)
    conectar(ruta).close()
    print(f"Base lista: {ruta}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--ruta", type=pathlib.Path, default=RUTA_POR_DEFECTO)
    args = parser.parse_args()
    crear_base(args.ruta)


if __name__ == "__main__":
    main()
