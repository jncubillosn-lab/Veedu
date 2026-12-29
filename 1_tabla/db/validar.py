#!/usr/bin/env python3
"""Controles de calidad de la base del espacio 1_tabla.

Revisa:
- que todos los lotes estén cerrados y sumen el total de convocatorias;
- que cada convocatoria tenga copia original de número y de programa curricular;
- que no haya fechas normalizadas sin copia original;
- que todas las sedes sean Bogotá por defecto (o tengan sede explícita);
- que cada perfil tenga su fragmento original registrado;
- opcional: que el total coincida con los números únicos del CSV de origen.

Uso:
    python 1_tabla/db/validar.py
    python 1_tabla/db/validar.py --ruta-db X --csv RUTA_CSV

Sale con código 1 si encuentra errores.
"""

from __future__ import annotations

import argparse
import pathlib
import sqlite3
import sys

from cargar_tabla import RE_NUMERO, combinar, construir_registro, filas_de_hoja, leer_hojas, HOJA_ABIERTAS, HOJA_CERRADAS, Anomalia

RAIZ = pathlib.Path(__file__).resolve().parent
RUTA_DB_DEFECTO = RAIZ / "convocatorias.sqlite"


def revisar(con: sqlite3.Connection) -> list[str]:
    errores: list[str] = []

    total = con.execute("SELECT COUNT(*) FROM convocatorias").fetchone()[0]
    lotes = con.execute("SELECT COUNT(*), SUM(cantidad_registros), "
                        "SUM(CASE WHEN estado='cerrado' THEN 1 ELSE 0 END) FROM lotes").fetchone()
    n_lotes, suma, cerrados = lotes[0] or 0, lotes[1] or 0, lotes[2] or 0
    if n_lotes == 0:
        errores.append("No hay lotes registrados.")
    if cerrados != n_lotes:
        errores.append(f"Hay lotes sin cerrar: {n_lotes - cerrados} de {n_lotes}.")
    if suma != total:
        errores.append(f"La suma de lotes ({suma}) no coincide con las convocatorias ({total}).")

    sin_numero = con.execute(
        "SELECT c.numero FROM convocatorias c WHERE NOT EXISTS (SELECT 1 FROM respaldo r "
        "WHERE r.tabla_destino='convocatorias' AND r.registro_id=c.numero AND r.campo='numero')").fetchall()
    for (n,) in sin_numero:
        errores.append(f"{n}: sin copia original del número.")

    sin_programa = con.execute(
        "SELECT c.numero FROM convocatorias c WHERE NOT EXISTS (SELECT 1 FROM respaldo r "
        "WHERE r.tabla_destino='convocatorias' AND r.registro_id=c.numero AND r.campo='programa_curricular')").fetchall()
    for (n,) in sin_programa:
        errores.append(f"{n}: sin copia original del programa curricular.")

    fechas_sin_copia = con.execute(
        """SELECT c.numero FROM convocatorias c
           WHERE (c.fecha_cierre IS NOT NULL AND NOT EXISTS (SELECT 1 FROM respaldo r
                  WHERE r.tabla_destino='convocatorias' AND r.registro_id=c.numero AND r.campo='fecha_cierre'))""").fetchall()
    for (n,) in fechas_sin_copia:
        errores.append(f"{n}: fecha de cierre sin copia original.")

    sedes_no_bogota = con.execute(
        "SELECT c.numero FROM convocatorias c JOIN sedes s ON s.id = c.sede_id WHERE s.nombre <> 'Bogotá'").fetchall()
    for (n,) in sedes_no_bogota:
        errores.append(f"{n}: sede distinta de Bogotá. Revisar que el texto lo indique.")

    perfiles_sin_copia = con.execute(
        """SELECT p.id FROM perfiles p WHERE NOT EXISTS (SELECT 1 FROM respaldo r
           WHERE r.tabla_destino='perfiles' AND r.registro_id = CAST(p.id AS TEXT))""").fetchall()
    for (i,) in perfiles_sin_copia:
        errores.append(f"Perfil {i}: sin copia original.")

    return errores


def revisar_contra_csv(con: sqlite3.Connection, ruta_csv: pathlib.Path) -> list[str]:
    hojas = leer_hojas(ruta_csv)
    sin_registro: list[Anomalia] = []
    registros = []
    for hoja in (HOJA_ABIERTAS, HOJA_CERRADAS):
        if hoja not in hojas:
            continue
        for fila_num, fila in filas_de_hoja(hojas[hoja]):
            r = construir_registro(hoja, fila_num, fila, sin_registro)
            if r is not None:
                registros.append(r)
    esperados = {r.numero for r in combinar(registros)}
    en_base = {n for (n,) in con.execute("SELECT numero FROM convocatorias")}

    errores = []
    if len(esperados) != len(en_base):
        errores.append(f"El CSV tiene {len(esperados)} convocatorias únicas y la base {len(en_base)}.")
    for n in sorted(esperados - en_base):
        errores.append(f"{n}: está en el CSV y no en la base.")
    for n in sorted(en_base - esperados):
        errores.append(f"{n}: está en la base y no en el CSV.")
    return errores


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--ruta-db", type=pathlib.Path, default=RUTA_DB_DEFECTO)
    parser.add_argument("--csv", type=pathlib.Path, default=None)
    args = parser.parse_args()

    con = sqlite3.connect(args.ruta_db)
    errores = revisar(con)
    if args.csv:
        errores += revisar_contra_csv(con, args.csv)
    con.close()

    if errores:
        for e in errores:
            print(f"ERROR: {e}")
        print(f"{len(errores)} controles fallidos.")
        sys.exit(1)
    print("Todos los controles pasaron.")


if __name__ == "__main__":
    main()
