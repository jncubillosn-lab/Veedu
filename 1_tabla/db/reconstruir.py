#!/usr/bin/env python3
"""Reconstruye la base en una copia temporal y la compara con la actual. La actual no se toca mientras trabaja.

Uso:
    python3 1_tabla/db/reconstruir.py 1_tabla/data/*.json                # solo informa
    python3 1_tabla/db/reconstruir.py 1_tabla/data/*.json --reemplazar   # requiere autorización de Javier

Solo reemplaza si la copia queda completa (todos los lotes, cerrados) y pasa las pruebas de integridad.
"""

from __future__ import annotations

import argparse
import contextlib
import io
import os
import pathlib
import sqlite3
import sys
import tempfile

from cargar_tabla import cargar
from comparar import diferencias
from ingerir_perfiles import ingerir
from integridad import revisar

RAIZ = pathlib.Path(__file__).resolve().parent
RUTA_DB_DEFECTO = RAIZ / "convocatorias.sqlite"
CARPETA_LOTES = RAIZ.parent / "lotes_json"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("fuentes", type=pathlib.Path, nargs="+", help="JSON de la API de Google Sheets")
    parser.add_argument("--ruta-db", type=pathlib.Path, default=RUTA_DB_DEFECTO)
    parser.add_argument("--reemplazar", action="store_true")
    args = parser.parse_args()

    lotes = sorted(int(a.stem.split("_")[1]) for a in CARPETA_LOTES.glob("lote_*.json"))
    if not lotes or lotes != list(range(1, len(lotes) + 1)):
        sys.exit(f"Faltan archivos de lote o no son consecutivos: {lotes}. No se reconstruye.")

    with tempfile.TemporaryDirectory(dir=args.ruta_db.parent) as carpeta:
        nueva = pathlib.Path(carpeta) / "nueva.sqlite"
        for _ in lotes:
            with contextlib.redirect_stdout(io.StringIO()):
                cargar(args.fuentes, nueva, 1)
                ingerir(CARPETA_LOTES, nueva)

        con = sqlite3.connect(f"file:{nueva}?mode=ro", uri=True)
        cerrados = con.execute("SELECT COUNT(*) FROM lotes WHERE estado = 'cerrado'").fetchone()[0]
        informe = revisar(con, CARPETA_LOTES)
        con.close()
        print(f"Copia temporal: {cerrados} de {len(lotes)} lotes cerrados.")
        for fallo in informe.fallos:
            print(f"FALLO  {fallo}")

        if args.ruta_db.exists():
            cambios, revisadas = diferencias(args.ruta_db, nueva)
            print(f"Diferencias con la base actual: {len(cambios)} ({revisadas} convocatorias revisadas).")
            for linea in cambios[:50]:
                print(f"  {linea}")

        if cerrados != len(lotes) or informe.fallos:
            sys.exit("La copia no quedó completa o no pasa las pruebas. La base actual no se tocó.")
        if not args.reemplazar:
            print("La base actual no se tocó. Para reemplazarla: --reemplazar, con autorización de Javier.")
            return
        os.replace(nueva, args.ruta_db)
        print("Base reemplazada.")


if __name__ == "__main__":
    main()
