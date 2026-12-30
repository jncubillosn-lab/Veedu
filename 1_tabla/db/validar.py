#!/usr/bin/env python3
"""Controles de calidad de la base del espacio 1_tabla.

Uso:
    python 1_tabla/db/validar.py [--ruta-db X] [--fuente FUENTE.json ...]

Con --fuente compara lo cargado (enlaces y copias de cada celda) contra la tabla.
Sale con código 1 si encuentra errores.
"""

from __future__ import annotations

import argparse
import pathlib
import sqlite3
import sys
from datetime import datetime

from cargar_tabla import preparar

RAIZ = pathlib.Path(__file__).resolve().parent
RUTA_DB_DEFECTO = RAIZ / "convocatorias.sqlite"


def revisar(con: sqlite3.Connection) -> list[str]:
    errores: list[str] = []

    def por_cada(consulta: str, mensaje: str) -> None:
        errores.extend(f"{fila[0]}: {mensaje}" for fila in con.execute(consulta))

    por_cada("SELECT l.numero_lote FROM lotes l WHERE l.cantidad_registros <> "
             "(SELECT COUNT(*) FROM convocatorias c WHERE c.lote_id = l.id)", "el lote no cuadra en cantidad")
    por_cada("SELECT numero_lote FROM lotes WHERE cantidad_registros > 25", "lote de más de 25")
    por_cada("SELECT numero FROM convocatorias c WHERE NOT EXISTS (SELECT 1 FROM respaldo r WHERE "
             "r.tabla_destino = 'convocatorias' AND r.registro_id = c.numero AND r.campo = 'programa_curricular')",
             "sin copia del programa curricular")
    por_cada("SELECT numero FROM convocatorias WHERE estado NOT IN ('Abierta', 'Cerrada')", "estado no permitido")
    por_cada("SELECT numero FROM convocatorias WHERE tipo NOT IN ('Pregrado', 'Posgrado')", "tipo no permitido")
    por_cada("SELECT c.numero FROM convocatorias c JOIN lotes l ON l.id = c.lote_id WHERE l.estado = 'cerrado' "
             "AND NOT EXISTS (SELECT 1 FROM perfiles p WHERE p.convocatoria_numero = c.numero) "
             "AND EXISTS (SELECT 1 FROM respaldo r WHERE r.tabla_destino = 'convocatorias' AND "
             "r.registro_id = c.numero AND r.campo = 'programa_curricular' AND TRIM(r.texto_original) <> '')",
             "en lote cerrado y sin perfiles")
    por_cada("SELECT id FROM perfiles p WHERE NOT EXISTS (SELECT 1 FROM respaldo r WHERE "
             "r.tabla_destino = 'perfiles' AND r.registro_id = CAST(p.id AS TEXT))", "perfil sin copia original")
    por_cada("SELECT numero FROM convocatorias c WHERE (anio IS NULL OR tipo IS NULL OR estado IS NULL "
             "OR correo_responsable IS NULL OR fecha_publicacion IS NULL OR fecha_cierre IS NULL "
             "OR (facultad_gasto_id IS NULL AND nivel_gasto IS NULL)) "
             "AND NOT EXISTS (SELECT 1 FROM etiquetas e WHERE e.convocatoria_numero = c.numero)",
             "le falta información básica y no tiene etiqueta")
    por_cada("SELECT id FROM perfiles p WHERE NOT EXISTS (SELECT 1 FROM perfil_sedes s WHERE s.perfil_id = p.id)",
             "perfil sin sede")
    por_cada("SELECT c.id FROM carreras c JOIN facultades f ON f.id = c.facultad_id "
             "WHERE c.sede_id IS NOT f.sede_id", "carrera y facultad de sedes distintas")

    for numero, publicacion, cierre in con.execute(
            "SELECT numero, fecha_publicacion, fecha_cierre FROM convocatorias"):
        for valor in (publicacion, cierre):
            if valor:
                try:
                    datetime.fromisoformat(valor)
                except ValueError:
                    errores.append(f"{numero}: fecha inválida '{valor}'")
    return errores


def revisar_contra_fuente(con: sqlite3.Connection, rutas: list[pathlib.Path]) -> list[str]:
    finales, _ = preparar(rutas)
    esperadas = {r.numero: r for r in finales}
    errores = []
    for numero, pdf, resultados in con.execute(
            "SELECT numero, pdf_convocatoria_enlace, resultados_enlace FROM convocatorias").fetchall():
        r = esperadas.get(numero)
        if r is None:
            errores.append(f"{numero}: está en la base y no en la fuente")
            continue
        if pdf != r.datos.get("pdf_convocatoria_enlace"):
            errores.append(f"{numero}: el enlace de la convocatoria no coincide con la fuente")
        if resultados != r.datos.get("resultados_enlace"):
            errores.append(f"{numero}: el enlace de resultados no coincide con la fuente")
        guardado = sorted(con.execute(
            "SELECT campo, texto_original, hoja_origen FROM respaldo "
            "WHERE tabla_destino = 'convocatorias' AND registro_id = ?", (numero,)).fetchall())
        if guardado != sorted((campo, texto, hoja) for campo, texto, hoja, _ in r.copias()):
            errores.append(f"{numero}: las copias originales no coinciden con la fuente")
    return errores


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--ruta-db", type=pathlib.Path, default=RUTA_DB_DEFECTO)
    parser.add_argument("--fuente", type=pathlib.Path, nargs="+", default=None)
    args = parser.parse_args()
    if not args.ruta_db.exists():
        sys.exit(f"No existe la base {args.ruta_db}.")

    con = sqlite3.connect(args.ruta_db)
    errores = revisar(con)
    if args.fuente:
        errores += revisar_contra_fuente(con, args.fuente)
    abiertos = [n for (n,) in con.execute("SELECT numero_lote FROM lotes WHERE estado = 'abierto'")]
    con.close()

    for e in errores:
        print(f"ERROR: {e}")
    if abiertos:
        print(f"Pendiente: lotes abiertos {abiertos}.")
    if errores:
        sys.exit(1)
    print("Controles sin errores.")


if __name__ == "__main__":
    main()
