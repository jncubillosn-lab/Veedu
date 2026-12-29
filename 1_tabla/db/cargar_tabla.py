#!/usr/bin/env python3
"""Carga la tabla general a la base del espacio 1_tabla, por lotes de 25.

Entrada: la exportación CSV de la hoja, con secciones '## Sheet name: ...'.

Qué hace:
- Normaliza los campos limpios (número, tipo, estado, correo, fechas, facultad o nivel).
- Guarda la copia original de cada campo en `respaldo`.
- Une las convocatorias que aparecen en ambas hojas en una sola fila (estado Cerrada)
  y registra la anomalía en `anomalias`.
- Procesa de la convocatoria más reciente a la más antigua, en lotes de 25.
  Cada lote se inserta en una transacción y se marca como cerrado en `lotes`.

Uso:
    python 1_tabla/db/cargar_tabla.py RUTA_CSV                 # carga todos los lotes pendientes
    python 1_tabla/db/cargar_tabla.py RUTA_CSV --lote 3        # carga solo el lote 3
    python 1_tabla/db/cargar_tabla.py RUTA_CSV --ruta-db X     # otra base

Es reanudable: los lotes ya cerrados se omiten.
Un lote solo se carga si el anterior está cerrado.
"""

from __future__ import annotations

import argparse
import csv
import io
import pathlib
import re
import sqlite3
import sys
from dataclasses import dataclass, field
from datetime import datetime
from zoneinfo import ZoneInfo

RAIZ = pathlib.Path(__file__).resolve().parent
ESQUEMA = RAIZ / "schema.sql"
RUTA_DB_DEFECTO = RAIZ / "convocatorias.sqlite"
ZONA = ZoneInfo("America/Bogota")

HOJA_ABIERTAS = "Convocatorias Abiertas"
HOJA_CERRADAS = "Convocatorias Cerradas"
SEDE_DEFECTO = "Bogotá"
TAMANO_LOTE_DEFECTO = 25

# Posición de cada campo en cada hoja (0 = primera columna).
COLUMNAS = {
    HOJA_ABIERTAS: dict(tipo=0, facultad=1, programa=2, numero=3, estado=4,
                        nombre=5, correo=6, pub=7, cierre=8, numero_alt=9,
                        columna_pdf=None, resultados=None),
    HOJA_CERRADAS: dict(tipo=0, facultad=1, programa=2, numero=10, estado=4,
                        nombre=6, correo=7, pub=8, cierre=9, numero_alt=None,
                        columna_pdf=3, resultados=5),
}

MESES = {"ene": 1, "feb": 2, "mar": 3, "abr": 4, "may": 5, "jun": 6,
         "jul": 7, "ago": 8, "sep": 9, "sept": 9, "oct": 10, "nov": 11, "dic": 12}

RE_NUMERO = re.compile(r"^(\d{4})-C(\d+)$")
RE_FECHA_TEXTO = re.compile(r"^(\d{1,2})-([A-Za-z]+)-(\d{4})$")
RE_FECHA_HORA = re.compile(
    r"^(\d{1,2})/(\d{1,2})/(\d{4})(?:\s+(\d{1,2}):(\d{2})(?::\d{2})?\s*([aApP])\.?\s*[mM]\.?)?$"
)
RE_ENCABEZADO_HOJA = re.compile(r"^## Sheet name:\s*(.+?)\s*$")
RE_URL = re.compile(r"^https?://\S+$")


def limpiar(texto: str | None) -> str:
    """Quita espacios sobrantes y colapsa los saltos de línea. No cambia el contenido."""
    return " ".join((texto or "").split())


def _mes_num(texto: str) -> int | None:
    """Mes por sus tres primeras letras, sin tildes: 'Febrero', 'feb', 'Febr' -> 2."""
    sin_tildes = (texto.lower()
                  .replace("á", "a").replace("é", "e").replace("í", "i")
                  .replace("ó", "o").replace("ú", "u"))
    return MESES.get(sin_tildes[:3]) if len(sin_tildes) >= 3 else None


def _hora24(hora: str, minuto: str, ampm: str | None) -> str:
    h = int(hora)
    if ampm:
        h = h % 12 + (12 if ampm.lower() == "p" else 0)
    return f"T{h:02d}:{int(minuto):02d}"


def normalizar_fecha(texto: str | None) -> str | None:
    """Convierte las fechas de la tabla a ISO 8601 (YYYY-MM-DD, o YYYY-MM-DDTHH:MM).

    Formatos reconocidos:
      17-dic-2026 · 6-feb-24 · 13-feb-24
      20/1/2027 4:00:00 p. m. · 17/12/2026 5:00:00 p. m. · 15/02/2024 23:59:00
      11/Mar/2024 12:00 p.m. · 1/Mar/2024 23:59 p.m.
      20 de febrero de 2024 a las 10:00 AM (también con el día de la semana al inicio)
      01-02-2024 · 15 / 02 / 2024

    Devuelve None si no reconoce el formato. El texto original queda en `respaldo`.
    """
    t = limpiar(texto)
    if not t or t in {"-", "—"}:
        return None
    t = re.sub(r"^(lunes|martes|mi[eé]rcoles|jueves|viernes|s[aá]bado|domingo),?\s+", "", t, flags=re.I)
    t = re.sub(r"^fecha:\s*", "", t, flags=re.I)

    # 17-dic-2026, 6-feb-24
    m = re.match(r"^(\d{1,2})-([A-Za-zÁÉÍÓÚáéíóú]+)-(\d{2,4})$", t)
    if m:
        dia, mes_txt, anio = m.groups()
        mes = _mes_num(mes_txt)
        if mes is None:
            return None
        anio = int(anio) + (2000 if len(anio) == 2 else 0)
        return f"{anio:04d}-{mes:02d}-{int(dia):02d}"

    # 20/1/2027 4:00:00 p. m. · 11/Mar/2024 12:00 p.m. · 15/02/2024 23:59:00
    m = re.match(
        r"^(\d{1,2})\s*/\s*([A-Za-zÁÉÍÓÚáéíóú]+|\d{1,2})\s*/\s*(\d{4})"
        r"(?:\s+(\d{1,2}):(\d{2})(?::\d{2})?\s*(?:([aApP])\.?\s*[mM]\.?)?)?$",
        t)
    if m:
        dia, mes_txt, anio, hora, minuto, ampm = m.groups()
        mes = int(mes_txt) if mes_txt.isdigit() else _mes_num(mes_txt)
        if mes is None:
            return None
        fecha = f"{int(anio):04d}-{mes:02d}-{int(dia):02d}"
        return fecha if hora is None else fecha + _hora24(hora, minuto, ampm)

    # 01-02-2024 · 15 / 02 / 2024
    m = re.match(r"^(\d{1,2})\s*[-/]\s*(\d{1,2})\s*[-/]\s*(\d{4})$", t)
    if m:
        dia, mes, anio = m.groups()
        return f"{int(anio):04d}-{int(mes):02d}-{int(dia):02d}"

    # 20 de febrero de 2024 a las 10:00 AM
    m = re.match(
        r"^(\d{1,2})\s+de\s+([A-Za-zÁÉÍÓÚáéíóú]+)\s+de\s+(\d{4})"
        r"(?:\s+a\s+las\s+(\d{1,2}):(\d{2})\s*(?:([aApP])\.?\s*[mM]\.?)?)?$",
        t, flags=re.I)
    if m:
        dia, mes_txt, anio, hora, minuto, ampm = m.groups()
        mes = _mes_num(mes_txt)
        if mes is None:
            return None
        fecha = f"{int(anio):04d}-{mes:02d}-{int(dia):02d}"
        return fecha if hora is None else fecha + _hora24(hora, minuto, ampm)

    return None


def leer_hojas(ruta: pathlib.Path) -> dict[str, str]:
    """Separa el archivo exportado en secciones por hoja."""
    hojas: dict[str, str] = {}
    actual: str | None = None
    buffer: list[str] = []
    for linea in ruta.read_text(encoding="utf-8").splitlines(keepends=True):
        m = RE_ENCABEZADO_HOJA.match(linea.rstrip("\r\n"))
        if m:
            if actual is not None:
                hojas[actual] = "".join(buffer)
            actual, buffer = m.group(1), []
        elif actual is not None:
            buffer.append(linea)
    if actual is not None:
        hojas[actual] = "".join(buffer)
    return hojas


def filas_de_hoja(texto: str) -> list[tuple[int, list[str]]]:
    """Devuelve (fila, celdas) de cada registro. La fila 1 es el encabezado, como en Google Sheets.

    Un registro puede ocupar varias líneas del CSV (celdas con saltos de línea);
    el número de fila cuenta registros, no líneas.
    """
    registros = []
    for numero_fila, fila in enumerate(csv.reader(io.StringIO(texto)), start=1):
        if numero_fila == 1:
            continue
        if not any(celda.strip() for celda in fila):
            continue
        registros.append((numero_fila, fila))
    return registros


def celda(fila: list[str], indice: int | None) -> str:
    if indice is None or indice >= len(fila):
        return ""
    return fila[indice]


def clasificar_gasto(texto: str) -> tuple[str | None, str | None]:
    """Separa facultad (que ordena el gasto) de nivel (p. ej. 'Nivel central', 'Nivel Nacional')."""
    t = limpiar(texto)
    if not t:
        return None, None
    if re.match(r"^facultad\b", t, re.IGNORECASE):
        return t, None
    return None, t


@dataclass
class Anomalia:
    tipo: str
    descripcion: str
    hoja: str | None
    fila: int | None


@dataclass
class Registro:
    numero: str
    anio: int
    consecutivo: int
    hoja: str
    fila: int
    campos: dict[str, str] = field(default_factory=dict)      # copia original: campo -> texto
    datos: dict[str, str | None] = field(default_factory=dict)  # capa principal normalizada
    adendas: list[str] = field(default_factory=list)
    anomalias: list[Anomalia] = field(default_factory=list)


def construir_registro(hoja: str, fila_num: int, fila: list[str],
                       anomalias_sin_registro: list[Anomalia]) -> Registro | None:
    c = COLUMNAS[hoja]
    numero = limpiar(celda(fila, c["numero"]))
    m = RE_NUMERO.match(numero)
    if not m:
        contenido = " | ".join(limpiar(c) for c in fila)
        anomalias_sin_registro.append(Anomalia(
            "numero_invalido",
            f"Número de convocatoria no reconocido: '{numero}'. Copia de la fila: {contenido}",
            hoja, fila_num))
        return None

    r = Registro(numero=numero, anio=int(m.group(1)), consecutivo=int(m.group(2)),
                 hoja=hoja, fila=fila_num)

    # Copia original de cada campo (sin modificar).
    copias = {
        "numero": celda(fila, c["numero"]),
        "tipo": celda(fila, c["tipo"]),
        "estado": celda(fila, c["estado"]),
        "correo_responsable": celda(fila, c["correo"]),
        "fecha_publicacion": celda(fila, c["pub"]),
        "fecha_cierre": celda(fila, c["cierre"]),
        "facultad_gasto": celda(fila, c["facultad"]),
        "nombre_convocatoria": celda(fila, c["nombre"]),
        "programa_curricular": celda(fila, c["programa"]),
    }
    if c["numero_alt"] is not None:
        copias["numero_alt"] = celda(fila, c["numero_alt"])
    if c["columna_pdf"] is not None:
        copias["columna_pdf"] = celda(fila, c["columna_pdf"])
    if c["resultados"] is not None:
        copias["resultados"] = celda(fila, c["resultados"])
    r.campos = copias

    # Número alterno inconsistente.
    if c["numero_alt"] is not None and limpiar(copias["numero_alt"]) != numero:
        r.anomalias.append(Anomalia(
            "numero_inconsistente",
            f"Número de la columna final '{limpiar(copias['numero_alt'])}' distinto de '{numero}'",
            hoja, fila_num))

    # Campos limpios normalizados.
    r.datos["tipo"] = limpiar(copias["tipo"]).title() or None
    estado = limpiar(copias["estado"]).lower()
    r.datos["estado"] = {"abierta": "Abierta", "cerrada": "Cerrada"}.get(estado, limpiar(copias["estado"]) or None)
    r.datos["correo_responsable"] = limpiar(copias["correo_responsable"]) or None

    for campo_destino, campo_origen in (("fecha_publicacion", "fecha_publicacion"), ("fecha_cierre", "fecha_cierre")):
        raw = copias[campo_origen]
        norm = normalizar_fecha(raw)
        r.datos[campo_destino] = norm
        if limpiar(raw) and norm is None:
            r.anomalias.append(Anomalia(
                "fecha_no_normalizada", f"{campo_origen}: '{limpiar(raw)}'", hoja, fila_num))

    facultad, nivel = clasificar_gasto(copias["facultad_gasto"])
    r.datos["facultad_gasto"] = facultad
    r.datos["nivel_gasto"] = nivel

    # Enlaces: solo se guarda la URL. El nombre del archivo no aparece en la celda.
    columna_pdf = limpiar(copias.get("columna_pdf", ""))
    if columna_pdf and RE_URL.match(columna_pdf):
        r.datos["pdf_convocatoria_enlace"] = columna_pdf
    resultados = limpiar(copias.get("resultados", ""))
    if resultados and RE_URL.match(resultados):
        r.datos["resultados_enlace"] = resultados

    # Adendas: texto tal cual, en cualquier celda que la mencione.
    for campo in ("nombre_convocatoria", "programa_curricular", "resultados"):
        texto = copias.get(campo, "")
        if "adenda" in texto.lower():
            r.adendas.append(texto)

    return r


def combinar(registros: list[Registro]) -> list[Registro]:
    """Una fila por número. Si aparece en ambas hojas, gana la de cerradas."""
    por_numero: dict[str, list[Registro]] = {}
    for r in registros:
        por_numero.setdefault(r.numero, []).append(r)

    finales = []
    for numero, lista in por_numero.items():
        if len(lista) == 1:
            finales.append(lista[0])
            continue
        cerradas = [r for r in lista if r.hoja == HOJA_CERRADAS]
        principal = cerradas[0] if cerradas else lista[0]
        hojas = {r.hoja for r in lista}
        tipo = "aparece_en_ambas_hojas" if len(hojas) > 1 else "duplicado_en_hoja"
        detalle = "; ".join(f"{r.hoja} fila {r.fila}" for r in lista)
        principal.anomalias.append(Anomalia(
            tipo, f"Convocatoria {numero} presente en: {detalle}. Se registra una sola fila.",
            principal.hoja, principal.fila))
        finales.append(principal)
    return finales


def obtener_o_crear(con: sqlite3.Connection, tabla: str, nombre: str, extra_col: str | None = None,
                    extra_val=None) -> int:
    if extra_col is None:
        fila = con.execute(f"SELECT id FROM {tabla} WHERE nombre = ?", (nombre,)).fetchone()
        if fila:
            return fila[0]
        return con.execute(f"INSERT INTO {tabla} (nombre) VALUES (?)", (nombre,)).lastrowid
    fila = con.execute(f"SELECT id FROM {tabla} WHERE nombre = ? AND {extra_col} IS ?",
                       (nombre, extra_val)).fetchone()
    if fila:
        return fila[0]
    return con.execute(f"INSERT INTO {tabla} (nombre, {extra_col}) VALUES (?, ?)",
                       (nombre, extra_val)).lastrowid


def insertar_registro(con: sqlite3.Connection, r: Registro) -> None:
    sede_id = obtener_o_crear(con, "sedes", SEDE_DEFECTO)
    facultad_id = None
    if r.datos.get("facultad_gasto"):
        facultad_id = obtener_o_crear(con, "facultades", r.datos["facultad_gasto"], "sede_id", sede_id)

    d = r.datos
    con.execute(
        """INSERT INTO convocatorias (numero, anio, consecutivo, tipo, estado, correo_responsable,
               fecha_publicacion, fecha_cierre, sede_id, facultad_gasto_id, nivel_gasto,
               pdf_convocatoria_nombre, pdf_convocatoria_enlace, resultados_nombre, resultados_enlace,
               hoja_origen, fila_origen)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (r.numero, r.anio, r.consecutivo, d.get("tipo"), d.get("estado"), d.get("correo_responsable"),
         d.get("fecha_publicacion"), d.get("fecha_cierre"), sede_id, facultad_id, d.get("nivel_gasto"),
         d.get("pdf_convocatoria_nombre"), d.get("pdf_convocatoria_enlace"),
         d.get("resultados_nombre"), d.get("resultados_enlace"),
         r.hoja, r.fila))

    for campo, texto in r.campos.items():
        con.execute(
            """INSERT INTO respaldo (tabla_destino, registro_id, campo, texto_original, hoja_origen, fila_origen)
               VALUES ('convocatorias', ?, ?, ?, ?, ?)""",
            (r.numero, campo, texto, r.hoja, r.fila))

    for texto in r.adendas:
        con.execute(
            "INSERT INTO adendas (convocatoria_numero, texto, hoja_origen, fila_origen) VALUES (?, ?, ?, ?)",
            (r.numero, texto, r.hoja, r.fila))

    for a in r.anomalias:
        con.execute(
            """INSERT INTO anomalias (convocatoria_numero, tipo, descripcion, hoja_origen, fila_origen)
               VALUES (?, ?, ?, ?, ?)""",
            (r.numero, a.tipo, a.descripcion, a.hoja, a.fila))


def cargar(ruta_csv: pathlib.Path, ruta_db: pathlib.Path, tamano: int, solo_lote: int | None) -> None:
    hojas = leer_hojas(ruta_csv)
    if HOJA_ABIERTAS not in hojas and HOJA_CERRADAS not in hojas:
        sys.exit(f"No encuentro las hojas '{HOJA_ABIERTAS}' ni '{HOJA_CERRADAS}' en {ruta_csv}")

    anomalias_sin_registro: list[Anomalia] = []
    registros: list[Registro] = []
    for hoja in (HOJA_ABIERTAS, HOJA_CERRADAS):
        if hoja not in hojas:
            print(f"Aviso: no encontré la hoja '{hoja}' en el archivo.")
            continue
        for fila_num, fila in filas_de_hoja(hojas[hoja]):
            r = construir_registro(hoja, fila_num, fila, anomalias_sin_registro)
            if r is not None:
                registros.append(r)

    finales = combinar(registros)
    finales.sort(key=lambda r: (r.anio, r.consecutivo), reverse=True)

    ruta_db.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(ruta_db)
    con.execute("PRAGMA foreign_keys = ON")
    con.executescript(ESQUEMA.read_text(encoding="utf-8"))
    con.commit()

    with con:
        for a in anomalias_sin_registro:
            con.execute(
                "INSERT INTO anomalias (convocatoria_numero, tipo, descripcion, hoja_origen, fila_origen) "
                "VALUES (NULL, ?, ?, ?, ?)", (a.tipo, a.descripcion, a.hoja, a.fila))

    total_lotes = (len(finales) + tamano - 1) // tamano
    print(f"Registros únicos: {len(finales)} en {total_lotes} lotes de {tamano}.")

    lotes = range(1, total_lotes + 1) if solo_lote is None else [solo_lote]
    for numero_lote in lotes:
        if numero_lote < 1 or numero_lote > total_lotes:
            sys.exit(f"El lote {numero_lote} no existe (hay {total_lotes}).")

        anterior = con.execute("SELECT estado FROM lotes WHERE numero_lote = ?", (numero_lote - 1,)).fetchone()
        if numero_lote > 1 and (anterior is None or anterior[0] != "cerrado"):
            sys.exit(f"El lote {numero_lote - 1} no está cerrado. Ciérralo antes de cargar el {numero_lote}.")

        existente = con.execute("SELECT estado FROM lotes WHERE numero_lote = ?", (numero_lote,)).fetchone()
        if existente and existente[0] == "cerrado":
            print(f"Lote {numero_lote}: ya estaba cerrado, se omite.")
            continue

        inicio = (numero_lote - 1) * tamano
        lote = finales[inicio:inicio + tamano]
        hojas_lote = {r.hoja for r in lote}
        hoja_lote = hojas_lote.pop() if len(hojas_lote) == 1 else "mixta"
        filas = [r.fila for r in lote]

        with con:
            con.execute(
                """INSERT INTO lotes (numero_lote, hoja_origen, fila_desde, fila_hasta, cantidad_registros, estado)
                   VALUES (?, ?, ?, ?, ?, 'abierto')""",
                (numero_lote, hoja_lote, min(filas), max(filas), len(lote)))
            for r in lote:
                insertar_registro(con, r)
            cerrado_en = datetime.now(ZONA).isoformat(timespec="seconds")
            con.execute("UPDATE lotes SET estado = 'cerrado', cerrado_en = ? WHERE numero_lote = ?",
                        (cerrado_en, numero_lote))
        print(f"Lote {numero_lote}: {len(lote)} registros cerrados ({hoja_lote}).")

    con.close()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("ruta_csv", type=pathlib.Path, help="Exportación CSV de la hoja de convocatorias")
    parser.add_argument("--ruta-db", type=pathlib.Path, default=RUTA_DB_DEFECTO)
    parser.add_argument("--tamano-lote", type=int, default=TAMANO_LOTE_DEFECTO)
    parser.add_argument("--lote", type=int, default=None, help="Carga solo este lote")
    args = parser.parse_args()
    cargar(args.ruta_csv, args.ruta_db, args.tamano_lote, args.lote)


if __name__ == "__main__":
    main()
