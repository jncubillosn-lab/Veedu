#!/usr/bin/env python3
"""Carga la tabla general a la base del espacio 1_tabla, por lotes de 25.

Entrada: uno o varios archivos JSON con la respuesta de la API de Google Sheets
(spreadsheets.get con datos de celdas). Es la única forma que conserva los enlaces.
Se deben pasar TODOS los archivos de la tabla a la vez, para ordenar y detectar repetidos.

Uso:
    python 1_tabla/db/cargar_tabla.py FUENTE.json [FUENTE2.json ...]   # carga el siguiente lote
    python 1_tabla/db/cargar_tabla.py FUENTE.json --lotes 3 --ruta-db X

Comportamiento:
- Toma las convocatorias que aún no están en la base, de la más reciente a la más antigua.
- No crea un lote nuevo mientras haya uno 'abierto' (sin perfiles ingeridos).
- Ninguna convocatoria se rechaza: si le falta información básica, se carga con una etiqueta.
- Un número repetido queda en una sola convocatoria; se guardan las copias de todas sus filas.
"""

from __future__ import annotations

import argparse
import csv
import json
import pathlib
import re
import sqlite3
import sys
import unicodedata
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

RAIZ = pathlib.Path(__file__).resolve().parent
ESQUEMA = RAIZ / "schema.sql"
REFERENCIA = RAIZ / "referencia_pregrado.csv"
RUTA_DB_DEFECTO = RAIZ / "convocatorias.sqlite"
ZONA = ZoneInfo("America/Bogota")

HOJA_ABIERTAS = "Convocatorias Abiertas"
HOJA_CERRADAS = "Convocatorias Cerradas"
SEDE_DEFECTO = "Bogotá"
TAMANO_LOTE = 25

# Nombre del campo -> posición de la columna en cada hoja (0 = primera).
COLUMNAS = {
    HOJA_ABIERTAS: {"tipo": 0, "facultad_gasto": 1, "programa_curricular": 2, "numero": 3, "estado": 4,
                    "nombre_convocatoria": 5, "correo_responsable": 6, "fecha_publicacion": 7,
                    "fecha_cierre": 8, "numero_columna_final": 9},
    HOJA_CERRADAS: {"tipo": 0, "facultad_gasto": 1, "programa_curricular": 2, "columna_pdf": 3, "estado": 4,
                    "resultados": 5, "nombre_convocatoria": 6, "correo_responsable": 7,
                    "fecha_publicacion": 8, "fecha_cierre": 9, "numero": 10},
}
# Celdas cuyo enlace es el PDF de la convocatoria, en orden de preferencia.
COLUMNAS_PDF = {HOJA_ABIERTAS: ("numero", "numero_columna_final"), HOJA_CERRADAS: ("columna_pdf", "numero")}

FACULTADES = (
    "Facultad de Artes",
    "Facultad de Ciencias",
    "Facultad de Ciencias Agrarias",
    "Facultad de Ciencias Económicas",
    "Facultad de Ciencias Humanas",
    "Facultad de Derecho, Ciencias Políticas y Sociales",
    "Facultad de Enfermería",
    "Facultad de Ingeniería",
    "Facultad de Medicina",
    "Facultad de Medicina Veterinaria y de Zootecnia",
    "Facultad de Odontología",
)

# Información básica de una convocatoria, además del número: nombre -> columna de la tabla.
BASICOS = {"tipo": "tipo", "dependencia responsable": "facultad_gasto", "estado": "estado",
           "correo del responsable": "correo_responsable", "fecha de publicación": "fecha_publicacion",
           "fecha de cierre": "fecha_cierre"}

RE_NUMERO = re.compile(r"^(\d{4})-C(\d+)$")
RE_OTRA_SEDE = re.compile(r"\bsede\s+(de\s+)?(la paz|medellin|manizales|palmira|orinoquia|amazonia|caribe|tumaco)\b")

MESES = {"ene": 1, "feb": 2, "mar": 3, "abr": 4, "may": 5, "jun": 6,
         "jul": 7, "ago": 8, "sep": 9, "oct": 10, "nov": 11, "dic": 12}


def limpiar(texto: str | None) -> str:
    """Quita espacios sobrantes y saltos de línea. No cambia el contenido."""
    return " ".join((texto or "").split())


def clave(texto: str | None) -> str:
    """Para comparar: minúsculas, sin tildes y sin espacios sobrantes."""
    base = unicodedata.normalize("NFKD", limpiar(texto).casefold())
    return "".join(c for c in base if not unicodedata.combining(c))


# ---------------------------------------------------------------- normalización

def _fecha(anio: int, mes: int, dia: int, hora: str | None = None, minuto: str | None = None,
           ampm: str | None = None) -> str | None:
    """Arma la fecha ISO. Devuelve None si la fecha u hora no existen."""
    try:
        if hora is None:
            return datetime(anio, mes, dia).date().isoformat()
        h = int(hora)
        if ampm:
            if ampm.lower() == "a" and h > 12:
                return None
            if h <= 12:
                h = h % 12 + (12 if ampm.lower() == "p" else 0)
        return datetime(anio, mes, dia, h, int(minuto)).isoformat(timespec="minutes")
    except ValueError:
        return None


def _mes(texto: str) -> int | None:
    return int(texto) if texto.isdigit() else MESES.get(clave(texto)[:3])


MES_RE = r"([a-z]{3,})"


def _tiempo(texto: str) -> tuple[int, int] | None | str:
    """Hora de un texto ya en minúsculas y sin tildes. None si no hay hora, "?" si es ambigua o inválida."""
    horas = list(re.finditer(r"(?<![\d:])(\d{1,2})\s*h?\s*:\s*(\d{2})(?::\d{2})?\s*"
                             r"(a\.?\s*m\.?|p\.?\s*m\.?|m\b|hrs\b|horas\b)?", texto))
    sueltas = list(re.finditer(r"(?<![\d:])(\d{1,2})\s*(a\.?\s*m\.?|p\.?\s*m\.?|m\.?)(?![a-z\d])", texto))
    marcas = [(m.start(), m.end(), int(m.group(1)), int(m.group(2)), m.group(3)) for m in horas]
    marcas += [(m.start(), m.end(), int(m.group(1)), 0, m.group(2)) for m in sueltas
               if not any(h[0] <= m.start() < h[1] for h in marcas)]
    if not marcas:
        return None
    if len(marcas) > 1:
        return "?"
    _, _, h, minuto, sufijo = marcas[0]
    if minuto > 59:
        return "?"
    if sufijo:
        sufijo = sufijo.replace(" ", "").replace(".", "")
        if sufijo[0] in "ap":
            if h > 12 or h == 0:
                return "?"
            if sufijo[0] == "a":
                h = 0 if h == 12 else h
            else:
                h = h if h == 12 else h + 12
        elif sufijo == "m" and (h > 12 or h == 0):      # "m" suelto: mediodía (12:00m, 12 m)
            return "?"
        # "horas" y "hrs" ya son de 24 horas
    if h > 23:
        return "?"
    return h, minuto


def normalizar_fecha(texto: str | None) -> str | None:
    """Fechas de la tabla a ISO 8601. Devuelve None si no las reconoce, no existen o son ambiguas.

    Acepta fecha numérica (dd/mm/aaaa, dd-mm-aa), con mes escrito (15 de febrero de 2024, febrero 12 de 2024,
    12-feb-2024) y hora opcional (9:00 a.m., 17h:00, 12 m, 23:55 HRS). No inventa año ni mes.
    """
    t = clave(texto)
    t = re.sub(r"^(lunes|martes|miercoles|jueves|viernes|sabado|domingo),?\s+", "", t)
    t = re.sub(r"^fecha:\s*", "", t)
    if not t or not re.search(r"\d", t):
        return None

    fecha = None
    patrones = (
        (r"(\d{1,2})\s*(?:de\s+)?" + MES_RE + r"\.?\s*(?:de\s+|del\s+|,\s*)?(\d{4})", "dmy"),
        (MES_RE + r"\s+(\d{1,2})\s*(?:de\s+)?(?:del?\s+)?(\d{4})", "mdy"),
        (r"(\d{1,2})\s*[/-]\s*(\d{1,2})\s*[/-]\s*(\d{4}|\d{2})(?!\d)", "dmy_num"),
        (r"(\d{1,2})\s*[/-]\s*" + MES_RE + r"\s*[/-]\s*(\d{4}|\d{2})(?!\d)", "dmy_txt"),
    )
    hallazgos = []
    for patron, forma in patrones:
        for m in re.finditer(patron, t):
            hallazgos.append((m, forma))
    if len(hallazgos) != 1:
        return None
    m, forma = hallazgos[0]
    if forma in ("dmy", "dmy_txt"):
        dia, mes, anio = int(m.group(1)), _mes(m.group(2)), m.group(3)
    elif forma == "mdy":
        mes, dia, anio = _mes(m.group(1)), int(m.group(2)), m.group(3)
    else:
        dia, mes, anio = int(m.group(1)), int(m.group(2)), m.group(3)
    if mes is None:
        return None
    anio_n = int(anio) + (2000 if len(anio) == 2 else 0)

    resto = t[:m.start()] + " " + t[m.end():]
    hora = _tiempo(resto)
    if hora == "?":
        return None
    if hora is None:
        return _fecha(anio_n, mes, dia)
    return _fecha(anio_n, mes, dia, str(hora[0]), str(hora[1]))


def hora_escrita(texto: str | None) -> bool:
    """True si el texto visible de la celda trae una hora, aunque sea ambigua."""
    return _tiempo(clave(texto)) is not None


def fecha_de_serial(numero: float, con_hora: bool) -> str:
    """Valor numérico de fecha de Google Sheets (días desde 1899-12-30)."""
    # Se redondea al segundo y se trunca al minuto: 23:59:59 queda 23:59, no 00:00 del día siguiente.
    momento = datetime(1899, 12, 30) + timedelta(seconds=round(numero * 86400) // 60 * 60)
    return momento.isoformat(timespec="minutes") if con_hora else momento.date().isoformat()


def normalizar_estado(texto: str) -> str | None:
    m = re.match(r"^(abierta|cerrada)\b", clave(texto))
    return m.group(1).title() if m else None


def normalizar_tipo(texto: str) -> str | None:
    return {"pregrado": "Pregrado", "pregado": "Pregrado", "posgrado": "Posgrado",
            "postgrado": "Posgrado"}.get(clave(texto))


def facultad_canonica(texto: str) -> str | None:
    """Nombre único de la facultad, aunque venga en mayúsculas, sin tildes o con departamento."""
    t = clave(texto).replace("medicina veterinaria y zootecnia", "medicina veterinaria y de zootecnia")
    for nombre in sorted(FACULTADES, key=len, reverse=True):
        base = clave(nombre)
        if t == base or re.match(re.escape(base) + r"\s*[-–—,.(]", t):
            return nombre
    return None


def clasificar_gasto(texto: str) -> tuple[str | None, str | None]:
    """(facultad, nivel). Lo que no es una facultad conocida queda como nivel, tal como está escrito."""
    t = limpiar(texto)
    if not t:
        return None, None
    facultad = facultad_canonica(t)
    return (facultad, None) if facultad else (None, t)


# ---------------------------------------------------------------- lectura de la fuente

@dataclass
class Celda:
    texto: str = ""
    numero: float | None = None
    enlaces: list[str] = field(default_factory=list)


def leer_celda(cruda: dict) -> Celda:
    enlaces = [cruda.get("hyperlink")]
    enlaces += [(c.get("chip") or {}).get("richLinkProperties", {}).get("uri") for c in cruda.get("chipRuns", [])]
    enlaces += [(r.get("format") or {}).get("link", {}).get("uri") for r in cruda.get("textFormatRuns", [])]
    return Celda(texto=cruda.get("formattedValue", ""),
                 numero=(cruda.get("effectiveValue") or {}).get("numberValue"),
                 enlaces=list(dict.fromkeys(e for e in enlaces if e)))


def leer_fuentes(rutas: list[pathlib.Path]) -> list[tuple[str, int, list[Celda]]]:
    """Devuelve (hoja, fila, celdas) de cada fila con datos. La fila 1 es el encabezado."""
    filas: dict[tuple[str, int], list[Celda]] = {}
    for ruta in rutas:
        datos = json.loads(ruta.read_text(encoding="utf-8"))
        for hoja in datos.get("content", datos)["sheets"]:
            titulo = hoja["properties"]["title"]
            if titulo not in COLUMNAS:
                continue
            for bloque in hoja.get("data", []):
                inicio = bloque.get("startRow", 0)
                for i, fila in enumerate(bloque.get("rowData", [])):
                    numero_fila = inicio + i + 1
                    celdas = [leer_celda(c) for c in fila.get("values", [])]
                    if numero_fila == 1 or not any(c.texto.strip() for c in celdas):
                        continue
                    filas[(titulo, numero_fila)] = celdas
    orden = {HOJA_ABIERTAS: 0, HOJA_CERRADAS: 1}
    return [(h, n, filas[(h, n)]) for h, n in sorted(filas, key=lambda k: (orden[k[0]], k[1]))]


# ---------------------------------------------------------------- construcción de registros

@dataclass
class Registro:
    numero: str
    anio: int | None                # None si el número no es válido
    consecutivo: int | None
    hoja: str
    fila: int
    celdas: dict[str, Celda]
    datos: dict[str, str | None] = field(default_factory=dict)
    anomalias: list[tuple[str, str]] = field(default_factory=list)   # (tipo, descripción)
    etiquetas: list[tuple[str, str]] = field(default_factory=list)   # (etiqueta, detalle)
    otras_filas: list["Registro"] = field(default_factory=list)

    def orden(self) -> tuple[int, int]:
        """Para ordenar por fecha. Sin número válido se usa el año de publicación."""
        return self.anio or int((self.datos.get("fecha_publicacion") or "0")[:4]), self.consecutivo or 0

    def copias(self) -> list[tuple[str, str, str, int]]:
        """(campo, texto, hoja, fila) de todas las celdas y enlaces de todas sus filas."""
        salida = []
        for r in [self, *self.otras_filas]:
            for campo, c in r.celdas.items():
                salida.append((campo, c.texto, r.hoja, r.fila))
                salida += [(f"{campo}_enlace", e, r.hoja, r.fila) for e in c.enlaces]
        return salida


def construir_registro(hoja: str, fila: int, celdas_fila: list[Celda]) -> Registro | str:
    """Devuelve el Registro, o el texto de la anomalía si la fila no es una convocatoria.

    Un número mal escrito se conserva tal como está. Sin número, se identifica por hoja y fila.
    """
    celdas = {campo: (celdas_fila[i] if i < len(celdas_fila) else Celda())
              for campo, i in COLUMNAS[hoja].items()}
    numero = limpiar(celdas["numero"].texto)
    m = RE_NUMERO.match(numero)
    if not numero and not any(limpiar(c.texto) for campo, c in celdas.items() if campo != "estado"):
        return f"Fila sin convocatoria. Contenido: '{limpiar(celdas['estado'].texto)}'"

    r = Registro(numero or f"Sin número ({hoja}, fila {fila})", int(m.group(1)) if m else None,
                 int(m.group(2)) if m else None, hoja, fila, celdas)
    if not m:
        detalle = f"número de convocatoria: escrito '{numero}'" if numero else "número de convocatoria: vacío en la tabla"
        r.anomalias.append(("numero_invalido", detalle))
        r.etiquetas.append(("informacion_incompleta", detalle))
    texto = {campo: c.texto for campo, c in celdas.items()}

    final = limpiar(texto.get("numero_columna_final", numero))
    if final != numero:
        r.anomalias.append(("numero_inconsistente", f"Columna final '{final}' distinta de '{numero}'"))

    r.datos["tipo"] = normalizar_tipo(texto["tipo"])
    r.datos["estado"] = normalizar_estado(texto["estado"])
    r.datos["correo_responsable"] = limpiar(texto["correo_responsable"]) or None
    for campo in ("tipo", "estado"):
        if limpiar(texto[campo]) and r.datos[campo] is None:
            r.anomalias.append((f"{campo}_no_normalizado", f"{campo}: '{limpiar(texto[campo])}'"))

    for campo, con_hora in (("fecha_publicacion", False), ("fecha_cierre", True)):
        celda = celdas[campo]
        valor = (fecha_de_serial(celda.numero, con_hora) if celda.numero is not None
                 else normalizar_fecha(celda.texto))
        if valor and r.anio and abs(int(valor[:4]) - r.anio) > 1:
            r.anomalias.append(("fecha_fuera_de_rango", f"{campo}: '{limpiar(celda.texto)}'"))
            valor = None
        elif valor is None and limpiar(celda.texto):
            r.anomalias.append(("fecha_no_normalizada", f"{campo}: '{limpiar(celda.texto)}'"))
        if (campo == "fecha_cierre" and valor and not hora_escrita(celda.texto)
                and (len(valor) == 10 or valor.endswith("T00:00"))):
            # Cierre sin hora en la fuente: termina al final de ese día. La medianoche de un valor
            # numérico sin hora no es una hora de la fuente.
            valor = f"{valor[:10]}T23:59"
            r.anomalias.append(("hora_supuesta_fin_de_dia", f"{campo}: '{limpiar(celda.texto)}' -> {valor}"))
        r.datos[campo] = valor
    publicacion, cierre = r.datos["fecha_publicacion"], r.datos["fecha_cierre"]
    if publicacion and cierre and cierre[:10] < publicacion:
        r.anomalias.append(("cierre_antes_de_publicacion", f"publicación {publicacion}, cierre {cierre}"))

    r.datos["facultad_gasto"], r.datos["nivel_gasto"] = clasificar_gasto(texto["facultad_gasto"])

    for nombre, campo in BASICOS.items():
        escrito = limpiar(texto[campo])
        if not escrito:
            r.etiquetas.append(("informacion_incompleta", f"{nombre}: vacío en la tabla"))
        elif not (r.datos.get(campo) or campo == "facultad_gasto"):
            r.etiquetas.append(("transcripcion_incompleta", f"{nombre}: escrito '{escrito}', no se pudo normalizar"))

    for campo in ("facultad_gasto", "programa_curricular"):
        if RE_OTRA_SEDE.search(clave(texto[campo])):
            r.anomalias.append(("otra_sede", f"{campo} menciona otra sede: '{limpiar(texto[campo])}'"))

    # Enlaces. El nombre es el texto visible de la celda enlazada.
    for columna in COLUMNAS_PDF[hoja]:
        if celdas[columna].enlaces:
            r.datos["pdf_convocatoria_nombre"] = limpiar(celdas[columna].texto) or None
            r.datos["pdf_convocatoria_enlace"] = celdas[columna].enlaces[0]
            break
    resultados = celdas.get("resultados", Celda())
    if resultados.enlaces:
        visible = limpiar(resultados.texto)
        r.datos["resultados_nombre"] = None if visible.startswith("http") else visible or None
        r.datos["resultados_enlace"] = resultados.enlaces[0]
    elif resultados.texto.startswith("http"):
        r.datos["resultados_enlace"] = limpiar(resultados.texto)

    return r


def combinar(registros: list[Registro]) -> list[Registro]:
    """Una convocatoria por número. Principal: la de Cerradas; si no, la primera en la hoja."""
    por_numero: dict[str, list[Registro]] = {}
    for r in registros:
        por_numero.setdefault(r.numero, []).append(r)

    finales = []
    for numero, lista in por_numero.items():
        lista.sort(key=lambda r: (r.hoja != HOJA_CERRADAS, r.fila))
        principal, otras = lista[0], lista[1:]
        if otras:
            principal.otras_filas = otras
            tipo = "aparece_en_ambas_hojas" if len({r.hoja for r in lista}) > 1 else "numero_repetido"
            distintos = sorted({campo for o in otras for campo, c in o.celdas.items()
                                if campo in principal.celdas and c != principal.celdas[campo]})
            filas = "; ".join(f"{r.hoja} fila {r.fila}" for r in lista)
            principal.anomalias.append((tipo, f"Filas: {filas}. Campos que difieren: "
                                              f"{', '.join(distintos) or 'ninguno'}"))
        finales.append(principal)
    finales.sort(key=Registro.orden, reverse=True)
    return finales


def preparar(rutas: list[pathlib.Path]) -> tuple[list[Registro], list[tuple[str, str, int]]]:
    """Lee la fuente y devuelve (convocatorias únicas ordenadas, filas que no son convocatoria)."""
    registros, invalidas = [], []
    for hoja, fila, celdas in leer_fuentes(rutas):
        r = construir_registro(hoja, fila, celdas)
        if isinstance(r, Registro):
            registros.append(r)
        else:
            invalidas.append((r, hoja, fila))
    return combinar(registros), invalidas


# ---------------------------------------------------------------- escritura

def conectar(ruta_db: pathlib.Path) -> sqlite3.Connection:
    con = sqlite3.connect(ruta_db)
    con.executescript(ESQUEMA.read_text(encoding="utf-8"))
    con.execute("PRAGMA foreign_keys = ON")
    cargar_referencia(con)
    con.commit()
    return con


def cargar_referencia(con: sqlite3.Connection) -> None:
    """Carreras de pregrado con su sede y facultad. Repetirlo no duplica nada."""
    with REFERENCIA.open(encoding="utf-8", newline="") as archivo:
        for fila in csv.DictReader(archivo):
            sede = id_sede(con, fila["sede"])
            facultad = id_facultad(con, fila["facultad"], sede) if fila["facultad"] else None
            con.execute("INSERT OR IGNORE INTO carreras (nombre, nivel, sede_id, facultad_id) "
                        "VALUES (?, 'Pregrado', ?, ?)", (fila["carrera"], sede, facultad))


def id_sede(con: sqlite3.Connection, nombre: str) -> int:
    con.execute("INSERT OR IGNORE INTO sedes (nombre) VALUES (?)", (nombre,))
    return con.execute("SELECT id FROM sedes WHERE nombre = ?", (nombre,)).fetchone()[0]


def id_facultad(con: sqlite3.Connection, nombre: str, sede_id: int) -> int:
    con.execute("INSERT OR IGNORE INTO facultades (nombre, sede_id) VALUES (?, ?)", (nombre, sede_id))
    return con.execute("SELECT id FROM facultades WHERE nombre = ? AND sede_id = ?",
                       (nombre, sede_id)).fetchone()[0]


def anotar(con: sqlite3.Connection, numero: str, tipo: str, descripcion: str,
           hoja: str, fila: int) -> None:
    con.execute("INSERT OR IGNORE INTO anomalias (convocatoria_numero, tipo, descripcion, hoja_origen, fila_origen) "
                "VALUES (?, ?, ?, ?, ?)", (numero, tipo, descripcion, hoja, fila))


def etiquetar(con: sqlite3.Connection, numero: str, etiqueta: str, detalle: str) -> None:
    con.execute("INSERT OR IGNORE INTO etiquetas (convocatoria_numero, etiqueta, detalle) VALUES (?, ?, ?)",
                (numero, etiqueta, detalle))


def insertar(con: sqlite3.Connection, r: Registro, lote_id: int) -> None:
    sede = id_sede(con, SEDE_DEFECTO)
    d = r.datos
    facultad = id_facultad(con, d["facultad_gasto"], sede) if d.get("facultad_gasto") else None
    columnas = ("tipo", "estado", "correo_responsable", "fecha_publicacion", "fecha_cierre", "nivel_gasto",
                "pdf_convocatoria_nombre", "pdf_convocatoria_enlace", "resultados_nombre", "resultados_enlace")
    valores = [r.numero, r.anio, r.consecutivo, sede, facultad, r.hoja, r.fila, lote_id]
    valores += [d.get(c) for c in columnas]
    con.execute(
        "INSERT INTO convocatorias (numero, anio, consecutivo, sede_id, facultad_gasto_id, hoja_origen, "
        f"fila_origen, lote_id, {', '.join(columnas)}) VALUES ({', '.join('?' * len(valores))})", valores)

    adendas = {}
    for campo, texto, hoja, fila in r.copias():
        con.execute("INSERT INTO respaldo (tabla_destino, registro_id, campo, texto_original, hoja_origen, "
                    "fila_origen) VALUES ('convocatorias', ?, ?, ?, ?, ?)", (r.numero, campo, texto, hoja, fila))
        if "adenda" in clave(texto) and not campo.endswith("_enlace"):
            adendas.setdefault(texto, (hoja, fila))
    for texto, (hoja, fila) in adendas.items():
        con.execute("INSERT INTO adendas (convocatoria_numero, texto, hoja_origen, fila_origen) VALUES (?, ?, ?, ?)",
                    (r.numero, texto, hoja, fila))
    for tipo, descripcion in r.anomalias:
        anotar(con, r.numero, tipo, descripcion, r.hoja, r.fila)
    for etiqueta, detalle in r.etiquetas:
        etiquetar(con, r.numero, etiqueta, detalle)


def cargar(rutas: list[pathlib.Path], ruta_db: pathlib.Path, cantidad_lotes: int) -> None:
    finales, invalidas = preparar(rutas)
    if not finales:
        sys.exit("La fuente no tiene convocatorias. ¿Son respuestas de la API de Sheets con datos de celdas?")
    con = conectar(ruta_db)

    cargadas = {n for (n,) in con.execute("SELECT numero FROM convocatorias")}
    pendientes = [r for r in finales if r.numero not in cargadas]
    with con:
        for descripcion, hoja, fila in invalidas:
            anotar(con, "", "fila_sin_convocatoria", descripcion, hoja, fila)
    print(f"En la fuente: {len(finales)} convocatorias. Pendientes de cargar: {len(pendientes)}.")

    for _ in range(cantidad_lotes):
        if not pendientes:
            break
        abierto = con.execute("SELECT numero_lote FROM lotes WHERE estado = 'abierto'").fetchone()
        if abierto:
            print(f"El lote {abierto[0]} está abierto: ingiere sus perfiles antes de cargar otro.")
            break
        lote, pendientes = pendientes[:TAMANO_LOTE], pendientes[TAMANO_LOTE:]
        with con:
            numero = con.execute("SELECT COALESCE(MAX(numero_lote), 0) + 1 FROM lotes").fetchone()[0]
            lote_id = con.execute(
                "INSERT INTO lotes (numero_lote, cantidad_registros, estado, creado_en) VALUES (?, ?, 'abierto', ?)",
                (numero, len(lote), datetime.now(ZONA).isoformat(timespec="seconds"))).lastrowid
            for r in lote:
                insertar(con, r, lote_id)
        print(f"Lote {numero}: {len(lote)} convocatorias ({lote[0].numero} a {lote[-1].numero}), abierto.")
    con.close()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("fuentes", type=pathlib.Path, nargs="+", help="JSON de la API de Google Sheets")
    parser.add_argument("--ruta-db", type=pathlib.Path, default=RUTA_DB_DEFECTO)
    parser.add_argument("--lotes", type=int, default=1, help="Cuántos lotes intentar cargar (por defecto 1)")
    args = parser.parse_args()
    cargar(args.fuentes, args.ruta_db, args.lotes)


if __name__ == "__main__":
    main()
