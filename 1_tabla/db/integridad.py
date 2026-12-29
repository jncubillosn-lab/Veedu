#!/usr/bin/env python3
"""Pruebas de integridad de la base del espacio 1_tabla.

Uso:
    python3 1_tabla/db/integridad.py [--ruta-db X] [--carpeta-lotes X]

No necesita los JSON de la fuente (data/), así que corre también en GitHub Actions.
Sale con código 1 si alguna prueba falla. Las pruebas que solo informan no hacen fallar.
"""

from __future__ import annotations

import argparse
import json
import pathlib
import re
import sqlite3
import sys

RAIZ = pathlib.Path(__file__).resolve().parent
RUTA_DB_DEFECTO = RAIZ / "convocatorias.sqlite"
CARPETA_LOTES_DEFECTO = RAIZ.parent / "lotes_json"

RE_NUMERO = re.compile(r"^\d{4}-C\d+$")
RE_FECHA = re.compile(r"^\d{4}-\d{2}-\d{2}$")
RE_FECHA_CIERRE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$")


def clave(texto: str) -> str:
    """Minúsculas, sin tildes y sin espacios sobrantes."""
    import unicodedata
    base = unicodedata.normalize("NFD", texto)
    return " ".join("".join(c for c in base if unicodedata.category(c) != "Mn").lower().split())


class Informe:
    def __init__(self) -> None:
        self.fallos: list[str] = []
        self.avisos: list[str] = []
        self.oks: list[str] = []

    def ok(self, nombre: str) -> None:
        self.oks.append(nombre)

    def fallo(self, nombre: str, detalle: str) -> None:
        self.fallos.append(f"{nombre}: {detalle}")

    def aviso(self, nombre: str, detalle: str) -> None:
        self.avisos.append(f"{nombre}: {detalle}")


def revisar(con: sqlite3.Connection, carpeta_lotes: pathlib.Path) -> Informe:
    r = Informe()
    q = lambda sql, *args: con.execute(sql, args).fetchall()

    # 1. Integridad física y de claves foráneas.
    integ = q("PRAGMA integrity_check")[0][0]
    (r.ok if integ == "ok" else lambda n: r.fallo(n, integ))("integrity_check")
    fk = q("PRAGMA foreign_key_check")
    (r.ok if not fk else lambda n: r.fallo(n, f"{len(fk)} referencias rotas"))("foreign_key_check")

    # 2. Lotes: todos cerrados, numeración continua y conteos coherentes.
    lotes = q("SELECT id, numero_lote, cantidad_registros, estado FROM lotes ORDER BY numero_lote")
    abiertos = [n for _, n, _, e in lotes if e != "cerrado"]
    (r.ok if not abiertos else lambda n: r.fallo(n, f"lotes sin cerrar: {abiertos}"))("lotes_cerrados")
    numeros = [n for _, n, _, _ in lotes]
    continuos = numeros == list(range(1, len(numeros) + 1))
    (r.ok if continuos else lambda n: r.fallo(n, f"numeración no continua: {numeros}"))("lotes_numeracion")
    for lote_id, numero, cantidad, _ in lotes:
        real = q("SELECT COUNT(*) FROM convocatorias WHERE lote_id = ?", lote_id)[0][0]
        if real != cantidad:
            r.fallo("lotes_conteo", f"lote {numero}: declara {cantidad}, tiene {real}")
    r.ok("lotes_conteo")

    # 3. Convocatorias: número válido, fechas en formato ISO, respaldo y perfiles.
    convs = q("SELECT numero, anio, consecutivo, fecha_publicacion, fecha_cierre, tipo, estado FROM convocatorias")
    malos_numero = [c[0] for c in convs if not RE_NUMERO.match(c[0])]
    if malos_numero:
        r.aviso("numero_formato", f"{len(malos_numero)} números no siguen YYYY-Cnnnn (se guardan tal cual)")
    else:
        r.ok("numero_formato")

    malas_fechas = [c[0] for c in convs
                    if (c[3] and not RE_FECHA.match(c[3])) or (c[4] and not RE_FECHA_CIERRE.match(c[4]))]
    (r.ok if not malas_fechas else lambda n: r.fallo(n, f"fechas fuera de ISO: {malas_fechas[:5]}"))("fechas_iso")

    tipos_malos = [c[0] for c in convs if c[5] not in ("Pregrado", "Posgrado", None)]
    estados_malos = [c[0] for c in convs if c[6] not in ("Abierta", "Cerrada", None)]
    (r.ok if not tipos_malos and not estados_malos
     else lambda n: r.fallo(n, f"tipo o estado no permitido: {(tipos_malos + estados_malos)[:5]}"))("tipo_estado")

    sin_respaldo = q("""SELECT c.numero FROM convocatorias c WHERE NOT EXISTS (
        SELECT 1 FROM respaldo b WHERE b.tabla_destino='convocatorias' AND b.registro_id=c.numero
        AND b.campo='programa_curricular')""")
    (r.ok if not sin_respaldo else lambda n: r.fallo(n, f"sin copia de programa curricular: {len(sin_respaldo)}"))("respaldo_programa")

    sin_perfil = q("""SELECT c.numero FROM convocatorias c WHERE NOT EXISTS (
        SELECT 1 FROM perfiles p WHERE p.convocatoria_numero = c.numero)""")
    if sin_perfil:
        sin_etiqueta = q("""SELECT c.numero FROM convocatorias c WHERE NOT EXISTS (
            SELECT 1 FROM perfiles p WHERE p.convocatoria_numero = c.numero)
            AND NOT EXISTS (SELECT 1 FROM etiquetas e WHERE e.convocatoria_numero = c.numero)""")
        (r.ok if not sin_etiqueta else lambda n: r.fallo(n, f"sin perfil ni etiqueta: {len(sin_etiqueta)}"))("sin_perfil")
        r.aviso("sin_perfil", f"{len(sin_perfil)} convocatorias sin perfil (con etiqueta)")
    else:
        r.ok("sin_perfil")

    # 4. Perfiles: copia de respaldo, datos adicionales válidos y carreras duplicadas.
    perfiles_sin_copia = q("""SELECT COUNT(*) FROM perfiles p WHERE NOT EXISTS (
        SELECT 1 FROM respaldo b WHERE b.tabla_destino='perfiles' AND b.registro_id=CAST(p.id AS TEXT)
        AND b.campo='texto_original')""")[0][0]
    (r.ok if perfiles_sin_copia == 0 else lambda n: r.fallo(n, f"{perfiles_sin_copia} perfiles sin copia"))("perfiles_respaldo")

    tipos_dato = q("SELECT COUNT(*) FROM perfil_datos_adicionales WHERE tipo NOT IN ('avance','cupos','habilidad','otro')")[0][0]
    (r.ok if tipos_dato == 0 else lambda n: r.fallo(n, f"{tipos_dato} datos con tipo no permitido"))("datos_tipo")

    carreras_posgrado = q("SELECT id, nombre FROM carreras WHERE nivel = 'Posgrado' AND sede_id IS NULL")
    vistos: dict[str, int] = {}
    for cid, nombre in carreras_posgrado:
        vistos.setdefault(clave(nombre), cid)
    repetidas = len(carreras_posgrado) - len(vistos)
    (r.ok if repetidas == 0 else lambda n: r.fallo(n, f"{repetidas} carreras de posgrado repetidas"))("posgrado_sin_duplicados")

    # 5. Etiquetas: se informan, no fallan.
    conteo = dict(q("SELECT etiqueta, COUNT(DISTINCT convocatoria_numero) FROM etiquetas GROUP BY etiqueta"))
    r.aviso("etiquetas", f"transcripcion_incompleta: {conteo.get('transcripcion_incompleta', 0)}, "
                         f"informacion_incompleta: {conteo.get('informacion_incompleta', 0)}")

    # 6. Coherencia con los JSON de lote, si están disponibles: cada convocatoria del lote existe en la base.
    if carpeta_lotes.is_dir():
        existentes = {c[0] for c in convs}
        faltan = []
        for archivo in sorted(carpeta_lotes.glob("lote_*.json")):
            datos = json.loads(archivo.read_text(encoding="utf-8"))
            for cv in datos.get("convocatorias", []):
                if cv["numero"] not in existentes:
                    faltan.append(cv["numero"])
        if faltan:
            r.aviso("lotes_json", f"{len(faltan)} convocatorias de lotes_json no están en la base todavía")
        else:
            r.ok("lotes_json")
    return r


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--ruta-db", type=pathlib.Path, default=RUTA_DB_DEFECTO)
    parser.add_argument("--carpeta-lotes", type=pathlib.Path, default=CARPETA_LOTES_DEFECTO)
    args = parser.parse_args()

    if not args.ruta_db.exists():
        print(f"No existe la base: {args.ruta_db}")
        sys.exit(1)
    con = sqlite3.connect(f"file:{args.ruta_db}?mode=ro", uri=True)
    try:
        r = revisar(con, args.carpeta_lotes)
    finally:
        con.close()

    for nombre in r.oks:
        print(f"OK     {nombre}")
    for aviso in r.avisos:
        print(f"AVISO  {aviso}")
    for fallo in r.fallos:
        print(f"FALLO  {fallo}")
    if r.fallos:
        print(f"\n{len(r.fallos)} pruebas fallaron.")
        sys.exit(1)
    print("\nPruebas de integridad sin fallos.")


if __name__ == "__main__":
    main()
