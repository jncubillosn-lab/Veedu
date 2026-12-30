#!/usr/bin/env python3
"""Pruebas de integridad de la base del espacio 1_tabla.

Uso:
    python3 1_tabla/db/integridad.py [--ruta-db X] [--carpeta-lotes X]

No necesita los JSON de la fuente (data/), así que corre también en GitHub Actions.
Sale con código 1 si alguna prueba falla. Las pruebas que solo informan no hacen fallar.
"""

from __future__ import annotations

import argparse
import contextlib
import io
import json
import pathlib
import re
import sqlite3
import sys
import tempfile
from collections import defaultdict
from datetime import datetime, timedelta

from cargar_tabla import (COLUMNAS, Celda, Registro, clasificar_gasto, clave, combinar, conectar,
                          construir_registro, insertar, limpiar, normalizar_estado,
                          normalizar_fecha, normalizar_tipo)
from comparar import diferencias
from ingerir_perfiles import (celdas_programa, ids_carrera, ids_facultad, ingerir_convocatoria, palabras,
                              respaldada)

RAIZ = pathlib.Path(__file__).resolve().parent
RUTA_DB_DEFECTO = RAIZ / "convocatorias.sqlite"
CARPETA_LOTES_DEFECTO = RAIZ.parent / "lotes_json"

RE_NUMERO = re.compile(r"^\d{4}-C\d+$")
RE_FECHA = re.compile(r"^\d{4}-\d{2}-\d{2}$")
RE_FECHA_CIERRE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$")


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

    # 6. Cada lote de la base tiene su JSON y cada JSON su lote. No depende de la versión anterior:
    #    una base recortada o a medio reconstruir falla siempre.
    celdas: dict[str, list[str]] = defaultdict(list)
    originales: dict[str, dict[str, list[str]]] = defaultdict(lambda: defaultdict(list))
    for numero, campo, texto in q("SELECT registro_id, campo, texto_original FROM respaldo "
                                  "WHERE tabla_destino = 'convocatorias'"):
        originales[numero][campo].append(texto or "")
        if campo == "programa_curricular" and limpiar(texto):
            celdas[numero].append(limpiar(texto))

    en_json: dict[int, set[str]] = {}
    for archivo in sorted(carpeta_lotes.glob("lote_*.json")):
        datos = json.loads(archivo.read_text(encoding="utf-8"))
        en_json[int(archivo.stem.split("_")[1])] = {cv["numero"] for cv in datos.get("convocatorias", [])}
    en_base: dict[int, set[str]] = defaultdict(set)
    for numero, lote in q("SELECT c.numero, l.numero_lote FROM convocatorias c JOIN lotes l ON l.id = c.lote_id"):
        en_base[lote].add(numero)
    problemas = [f"lote {n} sin su archivo JSON" for n in sorted(set(numeros) - set(en_json))]
    problemas += [f"lote {n}: tiene JSON y no está en la base" for n in sorted(set(en_json) - set(numeros))]
    for n in sorted(set(numeros) & set(en_json)):
        faltan = en_json[n] - en_base[n]
        sobran = {x for x in en_base[n] - en_json[n] if celdas[x]}
        if faltan or sobran:
            problemas.append(f"lote {n}: {len(faltan)} del JSON no están en la base, {len(sobran)} de la base "
                             "no están en el JSON")
    (r.ok if not problemas else lambda n: r.fallo(n, "; ".join(problemas[:5])))("lotes_completos")

    # 7. Cada columna básica coincide con la copia original de su celda.
    malas = []
    columnas = ("tipo", "estado", "correo_responsable", "fecha_publicacion", "fecha_cierre", "nivel_gasto",
                "pdf_convocatoria_enlace", "resultados_enlace")
    for fila in q(f"SELECT c.numero, f.nombre, {', '.join('c.' + c for c in columnas)} FROM convocatorias c "
                  "LEFT JOIN facultades f ON f.id = c.facultad_gasto_id"):
        numero, facultad, v = fila[0], fila[1], dict(zip(columnas, fila[2:]))
        o = originales[numero]
        enlaces = {t for campo, textos in o.items() if campo.endswith("_enlace") for t in textos}
        pruebas = {
            "tipo": {normalizar_tipo(t) for t in o["tipo"]},
            "estado": {normalizar_estado(t) for t in o["estado"]},
            "correo_responsable": {limpiar(t) for t in o["correo_responsable"]},
            **{f: {v[f] for t in o[f] if misma_fecha(normalizar_fecha(t), v[f])}
               for f in ("fecha_publicacion", "fecha_cierre")},
            "nivel_gasto": {clasificar_gasto(t)[1] for t in o["facultad_gasto"]},
            "pdf_convocatoria_enlace": enlaces,
            "resultados_enlace": enlaces | {limpiar(t) for t in o["resultados"]},
        }
        malas += [f"{numero} {c}" for c, admitidos in pruebas.items() if v[c] and v[c] not in admitidos]
        if facultad and facultad not in {clasificar_gasto(t)[0] for t in o["facultad_gasto"]}:
            malas.append(f"{numero} facultad_gasto")
    (r.ok if not malas else lambda n: r.fallo(n, f"{len(malas)} no coinciden: {malas[:5]}"))("columnas_vs_original")

    # 8. Texto literal: perfiles, carreras, facultades y datos salen de lo escrito en la celda.
    copias: dict[tuple[str, str], list[str]] = defaultdict(list)
    for tabla, registro, campo, texto in q("SELECT tabla_destino, registro_id, campo, texto_original FROM respaldo "
                                           "WHERE tabla_destino <> 'convocatorias'"):
        clave_copia = f"{tabla}.{campo}" if tabla == "perfiles" else tabla
        copias[(clave_copia, registro)].append(texto)

    # Los enlaces de cada perfil deben ser exactamente los que la carga produce con lo escrito.
    # Se recalculan en una copia en memoria, porque esas funciones pueden insertar.
    memoria = sqlite3.connect(":memory:")
    con.backup(memoria)
    niveles = dict(q("SELECT numero, COALESCE(tipo, 'Sin definir') FROM convocatorias"))

    malos = []
    for pid, numero, abierto in q("SELECT id, convocatoria_numero, abierto_a_todos FROM perfiles"):
        texto = next(iter(copias[("perfiles.texto_original", str(pid))]), "")
        if not texto or not any(texto in c for c in celdas[numero]):
            malos.append(f"{numero}: texto del perfil que no está en la celda")
        escrito_abierto = next(iter(copias[("perfiles.abierto_a_todos", str(pid))]), "")
        if bool(abierto) != bool(escrito_abierto) or escrito_abierto not in texto:
            malos.append(f"{numero}: abierto_a_todos sin su texto")
        sedes = [i for (i,) in q("SELECT sede_id FROM perfil_sedes WHERE perfil_id = ?", pid)]
        for relacion, columna, resolver in (
                ("perfil_carreras", "carrera_id", lambda e: ids_carrera(memoria, e, niveles[numero], sedes)),
                ("perfil_facultades", "facultad_id", lambda e: ids_facultad(memoria, e, sedes))):
            escritos = copias[(relacion, str(pid))]
            for e in escritos:
                if not respaldada(e, texto):
                    malos.append(f"{numero}: '{e}' no está en el texto")
            esperados = {i for e in escritos for i in resolver(e)}
            reales = {i for (i,) in q(f"SELECT {columna} FROM {relacion} WHERE perfil_id = ?", pid)}
            if esperados != reales:
                malos.append(f"{numero}: {relacion} no corresponde a lo escrito {escritos}")
        for did, valor in q("SELECT id, valor FROM perfil_datos_adicionales WHERE perfil_id = ?", pid):
            origen = next(iter(copias[("perfil_datos_adicionales", str(did))]), "")
            if not origen or not any(origen in c for c in celdas[numero]) or not palabras(valor) <= palabras(origen):
                malos.append(f"{numero}: dato sin respaldo '{valor}'")
    for tabla, destino in (("perfiles.texto_original", "perfiles"),
                           ("perfil_datos_adicionales", "perfil_datos_adicionales")):
        existentes = {str(i) for (i,) in q(f"SELECT id FROM {destino}")}
        borrados = [reg for (t, reg), v in copias.items() if t == tabla and v and reg not in existentes]
        if borrados:
            malos.append(f"{len(borrados)} registros borrados de {destino}")
    memoria.close()
    (r.ok if not malos else lambda n: r.fallo(n, f"{len(malos)} problemas: {malos[:5]}"))("texto_literal")

    # 9. Todo lo guardado debe ser lo que sale al repetir la carga con las copias originales y lotes_json.
    try:
        cambios = recalcular(con, carpeta_lotes)
    except Exception as error:   # un archivo dañado no puede dejar la prueba sin resultado
        cambios = [f"no se pudo recalcular ({type(error).__name__}: {error})"]
    (r.ok if not cambios else lambda n: r.fallo(n, f"{len(cambios)} diferencias: {cambios[:5]}"))("recalculo")
    return r


def misma_fecha(escrita: str | None, guardada: str | None) -> bool:
    """La fecha guardada sale del valor numérico de la celda; el texto visible puede omitir la hora o los segundos."""
    if not escrita or not guardada:
        return False
    if "T" not in escrita:
        return guardada[:10] == escrita
    return abs(datetime.fromisoformat(escrita) - datetime.fromisoformat(guardada)) <= timedelta(minutes=1)


def conservar_hora_de_celda(registro: Registro, guardada: str | None) -> None:
    """El texto visible puede omitir una hora que sí está en el valor de la celda, y `respaldo` solo guarda el texto.

    Si la base tiene, para ese mismo día, una hora distinta de 00:00 y de 23:59, se conserva. Un 00:00 se reporta.
    """
    supuesta = [a for a in registro.anomalias if a[0] == "hora_supuesta_fin_de_dia"]
    if (supuesta and guardada and guardada[:10] == registro.datos["fecha_cierre"][:10]
            and guardada[11:] not in ("00:00", "23:59")):
        registro.datos["fecha_cierre"] = guardada
        registro.anomalias = [a for a in registro.anomalias if a not in supuesta]


def recalcular(con: sqlite3.Connection, carpeta_lotes: pathlib.Path) -> list[str]:
    """Repite la carga en una base temporal, desde `respaldo` y lotes_json, y devuelve las diferencias.

    `respaldo` no guarda el valor numérico de las fechas: se usa el texto visible de la celda.
    """
    filas: dict[tuple[str, int], dict[str, Celda]] = defaultdict(lambda: defaultdict(Celda))
    for campo, texto, hoja, fila in con.execute(
            "SELECT campo, texto_original, hoja_origen, fila_origen FROM respaldo "
            "WHERE tabla_destino = 'convocatorias' ORDER BY id"):
        if campo.endswith("_enlace"):
            filas[(hoja, fila)][campo.removesuffix("_enlace")].enlaces.append(texto)
        else:
            filas[(hoja, fila)][campo].texto = texto
    registros = [construir_registro(hoja, fila, [celdas[c] for c in sorted(COLUMNAS[hoja], key=COLUMNAS[hoja].get)])
                 for (hoja, fila), celdas in filas.items()]
    perfiles = {}
    for archivo in sorted(carpeta_lotes.glob("lote_*.json")):
        for conv in json.loads(archivo.read_text(encoding="utf-8"))["convocatorias"]:
            perfiles.setdefault(conv["numero"], conv)

    with tempfile.TemporaryDirectory() as carpeta, contextlib.redirect_stdout(io.StringIO()):
        guardada, repetida = pathlib.Path(carpeta) / "guardada.sqlite", pathlib.Path(carpeta) / "repetida.sqlite"
        copia = sqlite3.connect(guardada)
        con.backup(copia)
        copia.close()
        nueva = conectar(repetida)
        with nueva:
            nueva.executemany("INSERT INTO lotes (id, numero_lote, cantidad_registros, estado, creado_en, cerrado_en) "
                              "VALUES (?, ?, ?, ?, ?, ?)", con.execute(
                                  "SELECT id, numero_lote, cantidad_registros, estado, creado_en, cerrado_en FROM lotes"))
            lotes = dict(con.execute("SELECT numero, lote_id FROM convocatorias"))
            for registro in combinar([x for x in registros if isinstance(x, Registro)]):
                if registro.numero not in lotes:
                    continue
                guardadas = con.execute("SELECT fecha_publicacion, fecha_cierre FROM convocatorias WHERE numero = ?",
                                        (registro.numero,)).fetchone()
                conservar_hora_de_celda(registro, guardadas[1])
                insertar(nueva, registro, lotes[registro.numero])
                for campo, valor in zip(("fecha_publicacion", "fecha_cierre"), guardadas):
                    if misma_fecha(registro.datos.get(campo), valor):
                        nueva.execute(f"UPDATE convocatorias SET {campo} = ? WHERE numero = ?", (valor, registro.numero))
                if registro.numero in perfiles and celdas_programa(nueva, registro.numero):
                    ingerir_convocatoria(nueva, perfiles[registro.numero])
        nueva.close()
        return diferencias(repetida, guardada)[0]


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
