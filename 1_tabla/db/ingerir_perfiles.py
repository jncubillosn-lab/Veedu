#!/usr/bin/env python3
"""Ingiere los perfiles extraídos por Haiku desde 1_tabla/lotes_json/*.json.

Formato esperado de cada archivo (ver ../docs/instrucciones_extraccion.md):

{
  "convocatorias": [
    {
      "numero": "2026-C2417",
      "perfiles": [
        {
          "orden": 1,
          "texto_original": "Perfil 1º: 9 (NUEVE) estudiantes de ...",
          "sede": null,
          "facultad": null,
          "carreras": ["Matemáticas", "Física"],
          "datos_adicionales": [
            {"tipo": "cupos", "valor": "9", "texto_original": "9 (NUEVE) estudiantes"}
          ]
        }
      ]
    }
  ]
}

Antes de guardar, cada `texto_original` debe aparecer en la copia original del
programa curricular de esa convocatoria. Si no aparece, la convocatoria completa
se rechaza y se informa. Así no entra texto que no esté en la tabla.

Uso:
    python 1_tabla/db/ingerir_perfiles.py                    # procesa 1_tabla/lotes_json/*.json
    python 1_tabla/db/ingerir_perfiles.py --carpeta X --ruta-db Y

Es idempotente: una convocatoria que ya tiene perfiles se omite.
"""

from __future__ import annotations

import argparse
import json
import pathlib
import sqlite3
import sys

from cargar_tabla import SEDE_DEFECTO, limpiar, obtener_o_crear

RAIZ = pathlib.Path(__file__).resolve().parent
RUTA_DB_DEFECTO = RAIZ / "convocatorias.sqlite"
CARPETA_DEFECTO = RAIZ.parent / "lotes_json"


def texto_programa(con: sqlite3.Connection, numero: str) -> str | None:
    filas = con.execute(
        "SELECT texto_original FROM respaldo "
        "WHERE tabla_destino = 'convocatorias' AND registro_id = ? AND campo = 'programa_curricular'",
        (numero,)).fetchall()
    if not filas:
        return None
    return " ".join(limpiar(f[0]) for f in filas)


def validar_convocatoria(con: sqlite3.Connection, conv: dict) -> list[str]:
    errores = []
    numero = conv.get("numero")
    existe = con.execute("SELECT 1 FROM convocatorias WHERE numero = ?", (numero,)).fetchone()
    if not existe:
        return [f"{numero}: la convocatoria no está en la base"]

    programa = texto_programa(con, numero) or ""
    perfiles = conv.get("perfiles")
    if not isinstance(perfiles, list) or not perfiles:
        return [f"{numero}: sin perfiles"]

    for p in perfiles:
        orden = p.get("orden")
        if not isinstance(orden, int):
            errores.append(f"{numero}: 'orden' debe ser entero")
            continue
        fragmento = limpiar(p.get("texto_original"))
        if not fragmento:
            errores.append(f"{numero} perfil {orden}: falta texto_original")
        elif fragmento not in programa:
            errores.append(f"{numero} perfil {orden}: el texto_original no aparece en la tabla")
        for d in p.get("datos_adicionales", []) or []:
            frag = limpiar(d.get("texto_original"))
            if frag and frag not in programa:
                errores.append(f"{numero} perfil {orden}: dato adicional no aparece en la tabla: '{frag}'")
            if not limpiar(d.get("tipo")) or not limpiar(d.get("valor")):
                errores.append(f"{numero} perfil {orden}: dato adicional sin tipo o valor")
    return errores


def ingerir_convocatoria(con: sqlite3.Connection, conv: dict) -> None:
    numero = conv["numero"]
    sede_defecto = obtener_o_crear(con, "sedes", SEDE_DEFECTO)

    for p in conv["perfiles"]:
        sede_id = obtener_o_crear(con, "sedes", p["sede"]) if p.get("sede") else None
        facultad_id = None
        if p.get("facultad"):
            facultad_id = obtener_o_crear(con, "facultades", p["facultad"], "sede_id", sede_id or sede_defecto)

        cur = con.execute(
            "INSERT INTO perfiles (convocatoria_numero, orden, sede_id, facultad_id) VALUES (?, ?, ?, ?)",
            (numero, p["orden"], sede_id, facultad_id))
        perfil_id = cur.lastrowid

        con.execute(
            """INSERT INTO respaldo (tabla_destino, registro_id, campo, texto_original, hoja_origen, fila_origen)
               SELECT 'perfiles', ?, 'texto_original', ?, hoja_origen, fila_origen
               FROM convocatorias WHERE numero = ?""",
            (str(perfil_id), p["texto_original"], numero))

        for nombre in p.get("carreras", []) or []:
            nombre = limpiar(nombre)
            if not nombre:
                continue
            fila = con.execute("SELECT id FROM carreras WHERE nombre = ?", (nombre,)).fetchone()
            carrera_id = fila[0] if fila else con.execute(
                "INSERT INTO carreras (nombre, facultad_id) VALUES (?, NULL)", (nombre,)).lastrowid
            con.execute("INSERT OR IGNORE INTO perfil_carreras (perfil_id, carrera_id) VALUES (?, ?)",
                        (perfil_id, carrera_id))

        for d in p.get("datos_adicionales", []) or []:
            cur = con.execute(
                "INSERT INTO perfil_datos_adicionales (perfil_id, tipo, valor) VALUES (?, ?, ?)",
                (perfil_id, limpiar(d["tipo"]), limpiar(d["valor"])))
            con.execute(
                """INSERT INTO respaldo (tabla_destino, registro_id, campo, texto_original, hoja_origen, fila_origen)
                   SELECT 'perfil_datos_adicionales', ?, ?, ?, hoja_origen, fila_origen
                   FROM convocatorias WHERE numero = ?""",
                (str(cur.lastrowid), limpiar(d["tipo"]), d.get("texto_original"), numero))


def ingerir(carpeta: pathlib.Path, ruta_db: pathlib.Path) -> None:
    archivos = sorted(carpeta.glob("*.json"))
    if not archivos:
        print(f"No hay archivos JSON en {carpeta}.")
        return

    con = sqlite3.connect(ruta_db)
    con.execute("PRAGMA foreign_keys = ON")
    ingeridas = omitidas = rechazadas = 0

    for archivo in archivos:
        datos = json.loads(archivo.read_text(encoding="utf-8"))
        for conv in datos.get("convocatorias", []):
            numero = conv.get("numero")
            ya = con.execute("SELECT 1 FROM perfiles WHERE convocatoria_numero = ? LIMIT 1", (numero,)).fetchone()
            if ya:
                omitidas += 1
                continue
            errores = validar_convocatoria(con, conv)
            if errores:
                rechazadas += 1
                for e in errores:
                    print(f"RECHAZADA {archivo.name}: {e}")
                continue
            with con:
                ingerir_convocatoria(con, conv)
            ingeridas += 1
        print(f"Procesado {archivo.name}")

    con.close()
    print(f"Ingeridas: {ingeridas}. Ya existentes (omitidas): {omitidas}. Rechazadas: {rechazadas}.")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--carpeta", type=pathlib.Path, default=CARPETA_DEFECTO)
    parser.add_argument("--ruta-db", type=pathlib.Path, default=RUTA_DB_DEFECTO)
    args = parser.parse_args()
    if not args.ruta_db.exists():
        sys.exit(f"No existe la base {args.ruta_db}. Ejecuta primero cargar_tabla.py.")
    ingerir(args.carpeta, args.ruta_db)


if __name__ == "__main__":
    main()
