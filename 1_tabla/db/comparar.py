#!/usr/bin/env python3
"""Compara la base con lo aprobado: lo ya cargado no puede desaparecer ni cambiar.

La referencia es el punto de control aprobado por Javier (punto_de_control.txt) más lo que se añadió
después, tal como quedó la primera vez. Agregar convocatorias nuevas sí pasa.
No compara identificadores internos ni las horas de apertura y cierre de los lotes.

Uso:
    python3 1_tabla/db/comparar.py                        # contra lo aprobado
    python3 1_tabla/db/comparar.py --desde <commit>       # contra un commit
    python3 1_tabla/db/comparar.py --anterior otra.sqlite # contra un archivo

PERMITIR_CAMBIOS=1 lista las diferencias sin fallar. Solo con autorización de Javier.
Sale con 1 si hay diferencias y con 2 si no pudo comparar.
"""

from __future__ import annotations

import argparse
import os
import pathlib
import sqlite3
import subprocess
import sys
import tempfile

RAIZ = pathlib.Path(__file__).resolve().parent
RUTA_DB_DEFECTO = RAIZ / "convocatorias.sqlite"
RUTA_EN_GIT = "1_tabla/db/convocatorias.sqlite"
PUNTO_DE_CONTROL = RAIZ / "punto_de_control.txt"
GIT = ["git", "-C", str(RAIZ.parent.parent)]


def huella(ruta: pathlib.Path) -> tuple[dict[str, dict], set[str]]:
    """Contenido de cada convocatoria por nombres y textos, sin identificadores internos."""
    con = sqlite3.connect(f"file:{ruta}?mode=ro", uri=True)

    def q(sql: str, *args) -> list[tuple]:
        return con.execute(sql, args).fetchall()

    def orden(filas) -> list:
        return sorted(filas, key=repr)

    def copias(tabla: str, registro) -> list:
        return orden(q("SELECT tabla_destino, campo, texto_original, hoja_origen, fila_origen FROM respaldo "
                       "WHERE tabla_destino = ? AND registro_id = ?", tabla, str(registro)))

    propias = [c[1] for c in q("PRAGMA table_info(convocatorias)")
               if c[1] not in ("sede_id", "facultad_gasto_id", "lote_id")]
    nombres = propias + ["sede", "facultad_gasto", "lote", "estado_lote"]
    salida = {}
    for fila in q(f"SELECT {', '.join('c.' + c for c in propias)}, s.nombre, f.nombre, l.numero_lote, l.estado "
                  "FROM convocatorias c LEFT JOIN sedes s ON s.id = c.sede_id "
                  "LEFT JOIN facultades f ON f.id = c.facultad_gasto_id LEFT JOIN lotes l ON l.id = c.lote_id"):
        basicos = dict(zip(nombres, fila))
        numero = basicos["numero"]
        perfiles = []
        for pid, n_orden, abierto in q("SELECT id, orden, abierto_a_todos FROM perfiles "
                                       "WHERE convocatoria_numero = ? ORDER BY orden", numero):
            datos = [(tipo, valor, copias("perfil_datos_adicionales", did)) for did, tipo, valor in
                     q("SELECT id, tipo, valor FROM perfil_datos_adicionales WHERE perfil_id = ?", pid)]
            perfiles.append({
                "orden": n_orden,
                "abierto": abierto,
                "sedes": orden(q("SELECT s.nombre FROM perfil_sedes r JOIN sedes s ON s.id = r.sede_id "
                                 "WHERE r.perfil_id = ?", pid)),
                "facultades": orden(q("SELECT f.nombre, s.nombre FROM perfil_facultades r "
                                      "JOIN facultades f ON f.id = r.facultad_id "
                                      "LEFT JOIN sedes s ON s.id = f.sede_id WHERE r.perfil_id = ?", pid)),
                "carreras": orden(q("SELECT c.nombre, c.nivel, s.nombre, f.nombre FROM perfil_carreras r "
                                    "JOIN carreras c ON c.id = r.carrera_id LEFT JOIN sedes s ON s.id = c.sede_id "
                                    "LEFT JOIN facultades f ON f.id = c.facultad_id WHERE r.perfil_id = ?", pid)),
                "datos": orden(datos),
                "copias": copias("perfiles", pid) + copias("perfil_facultades", pid) + copias("perfil_carreras", pid),
            })
        salida[numero] = {
            "datos básicos": basicos,
            "etiquetas": orden(q("SELECT etiqueta, detalle FROM etiquetas WHERE convocatoria_numero = ?", numero)),
            "adendas": orden(q("SELECT texto, hoja_origen, fila_origen FROM adendas "
                               "WHERE convocatoria_numero = ?", numero)),
            "anomalías": orden(q("SELECT tipo, descripcion, hoja_origen, fila_origen FROM anomalias "
                                 "WHERE convocatoria_numero = ?", numero)),
            "copias originales": copias("convocatorias", numero),
            "perfiles": perfiles,
        }
    generales = {repr(f) for f in q("SELECT tipo, descripcion, hoja_origen, fila_origen FROM anomalias "
                                    "WHERE convocatoria_numero = ''")}
    con.close()
    return salida, generales


def contrastar(antes: dict[str, dict], generales_antes: set[str], actual: pathlib.Path) -> tuple[list[str], int]:
    """(diferencias, convocatorias revisadas) de la base actual frente a una referencia."""
    ahora, generales_ahora = huella(actual)
    salida, revisadas = [], 0
    for numero, a in sorted(antes.items()):
        if a["datos básicos"]["estado_lote"] != "cerrado":
            continue
        revisadas += 1
        n = ahora.get(numero)
        if n is None:
            salida.append(f"{numero}: desapareció")
            continue
        for parte in a:
            if a[parte] == n[parte]:
                continue
            if parte == "datos básicos":
                for campo, valor in a[parte].items():
                    if n[parte].get(campo) != valor:
                        salida.append(f"{numero}: cambió {campo}: {valor!r} -> {n[parte].get(campo)!r}")
            else:
                salida.append(f"{numero}: cambió {parte}")
    salida += [f"anomalía general desapareció: {g}" for g in sorted(generales_antes - generales_ahora)]
    return salida, revisadas


def diferencias(anterior: pathlib.Path, actual: pathlib.Path) -> tuple[list[str], int]:
    return contrastar(*huella(anterior), actual)


def referencia_aprobada(carpeta: pathlib.Path) -> tuple[dict[str, dict], set[str], str, int]:
    """Cada convocatoria como quedó la primera vez que se guardó en un lote cerrado, desde el punto de control.

    Así un commit dañado no se vuelve la referencia de los siguientes.
    """
    aprobado = PUNTO_DE_CONTROL.read_text(encoding="utf-8").split()[0] if PUNTO_DE_CONTROL.exists() else ""
    if not aprobado or subprocess.run(GIT + ["merge-base", "--is-ancestor", aprobado, "HEAD"],
                                      capture_output=True).returncode:
        print(f"No se pudo comparar: el punto de control '{aprobado}' no está en la historia de esta rama.")
        sys.exit(2)
    commits = subprocess.run(GIT + ["rev-list", "--reverse", "--topo-order", "--full-history",
                                    f"{aprobado}..HEAD", "--", f":/{RUTA_EN_GIT}"],
                             capture_output=True, check=True, text=True).stdout.split()
    referencia, generales, versiones = {}, set(), 0
    for commit in [aprobado, *commits]:
        copia = carpeta / f"{commit}.sqlite"
        if not version_de_git(commit, copia):
            continue
        convocatorias, propias = huella(copia)
        copia.unlink()
        versiones += 1
        generales |= propias
        for numero, datos in convocatorias.items():
            if datos["datos básicos"]["estado_lote"] == "cerrado":
                referencia.setdefault(numero, datos)
    if not referencia:
        print("No se pudo comparar: el punto de control no tiene convocatorias.")
        sys.exit(2)
    return referencia, generales, aprobado, versiones


def version_de_git(ref: str, destino: pathlib.Path) -> bool:
    """Copia la base de ese commit. False si el commit no tenía base. Sale con 2 si el commit no existe."""
    git = GIT
    if subprocess.run(git + ["rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}"], capture_output=True).returncode:
        print(f"No se pudo comparar: no existe el commit '{ref}'.")
        sys.exit(2)
    if not subprocess.run(git + ["ls-tree", "--name-only", ref, "--", RUTA_EN_GIT],
                          capture_output=True, check=True).stdout.strip():
        return False
    destino.write_bytes(subprocess.run(git + ["show", f"{ref}:{RUTA_EN_GIT}"],
                                       capture_output=True, check=True).stdout)
    return True


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--desde")
    parser.add_argument("--anterior", type=pathlib.Path)
    parser.add_argument("--ruta-db", type=pathlib.Path, default=RUTA_DB_DEFECTO)
    args = parser.parse_args()

    if not args.ruta_db.exists():
        print(f"No existe la base: {args.ruta_db}")
        sys.exit(1)
    with tempfile.TemporaryDirectory() as carpeta:
        if args.anterior or args.desde:
            anterior = args.anterior
            if anterior is None:
                anterior = pathlib.Path(carpeta) / "anterior.sqlite"
                if not version_de_git(args.desde, anterior):
                    print(f"'{args.desde}' no tenía base: nada que comparar.")
                    return
            elif not anterior.exists():
                print(f"No se pudo comparar: no existe {anterior}")
                sys.exit(2)
            cambios, revisadas = diferencias(anterior, args.ruta_db)
        else:
            referencia, generales, aprobado, versiones = referencia_aprobada(pathlib.Path(carpeta))
            print(f"Punto de control aprobado: {aprobado[:7]}. Versiones de la base revisadas: {versiones}.")
            cambios, revisadas = contrastar(referencia, generales, args.ruta_db)

    if not cambios:
        print(f"Sin cambios en lo ya cargado ({revisadas} convocatorias revisadas).")
        return
    print(f"{len(cambios)} diferencias en lo ya cargado ({revisadas} convocatorias revisadas):")
    for linea in cambios[:100]:
        print(f"  {linea}")
    if len(cambios) > 100:
        print(f"  ... y {len(cambios) - 100} más")
    if os.environ.get("PERMITIR_CAMBIOS") == "1":
        print("PERMITIR_CAMBIOS=1: se informan y no se bloquea.")
        return
    sys.exit(1)


if __name__ == "__main__":
    main()
