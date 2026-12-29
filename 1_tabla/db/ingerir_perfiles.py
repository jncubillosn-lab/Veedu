#!/usr/bin/env python3
"""Ingiere los perfiles extraídos por Haiku desde 1_tabla/lotes_json/*.json.

El formato está en ../docs/instrucciones_extraccion.md.

Antes de guardar se comprueba contra la celda "Programa curricular":
- cada `texto_original` aparece literalmente en la celda;
- las palabras de cada carrera y facultad aparecen en el fragmento del perfil,
  y las de la sede en la celda;
- las palabras de cada valor adicional aparecen en su `texto_original`.
- `abierto_a_todos` es un fragmento literal de la celda.
Ninguna convocatoria se rechaza. Lo que no cumple se descarta y queda en la anomalía
`dato_descartado`; lo demás se carga. Si una parte de la celda queda sin recoger, la
convocatoria lleva la etiqueta `transcripcion_incompleta` con ese trozo.
Esto comprueba que las palabras existen en la tabla, no que la interpretación sea correcta.

La facultad de cada carrera de pregrado se infiere aquí, con referencia_pregrado.csv. Haiku no infiere.

Un lote pasa a 'cerrado' cuando todas sus convocatorias tienen perfiles, completos o
etiquetados (salvo las que tienen la celda vacía). Al cerrar se informan las etiquetas.

Uso:
    python 1_tabla/db/ingerir_perfiles.py [--carpeta X] [--ruta-db Y]
"""

from __future__ import annotations

import argparse
import json
import pathlib
import re
import sqlite3
import sys
from collections import Counter
from datetime import datetime

from cargar_tabla import (RE_OTRA_SEDE, SEDE_DEFECTO, ZONA, anotar, clave, conectar, etiquetar,
                          facultad_canonica, id_sede, limpiar)

RAIZ = pathlib.Path(__file__).resolve().parent
RUTA_DB_DEFECTO = RAIZ / "convocatorias.sqlite"
CARPETA_DEFECTO = RAIZ.parent / "lotes_json"

TIPOS_DATO = {"avance", "cupos", "habilidad", "otro"}
PALABRAS_VACIAS = {"de", "del", "la", "las", "el", "los", "y", "e", "o", "u", "en", "facultad", "facultades",
                   "sede", "programa", "carrera"}
# Palabras que no aportan un dato: no hace falta recogerlas.
# El nivel general (pregrado o posgrado) lo da la columna de tipo, así que sus palabras no hace falta recogerlas.
RELLENO = {"a", "al", "con", "para", "por", "que", "un", "una", "uno", "se", "su", "sus", "ser",
           "estudiante", "estudiantes", "activo", "activa", "activos", "activas", "pregrado", "posgrado",
           "alguno", "alguna", "algun", "algunos", "algunas", "programas", "curricular", "curriculares", "carreras",
           "sedes", "siguientes", "matriculado", "matriculada", "matriculados", "matriculadas",
           "maestria", "doctorado", "universidad", "nacional", "colombia", "unal"}
SEDES = ("Bogotá", "Medellín", "Manizales", "Palmira", "La Paz", "Amazonía", "Caribe", "Orinoquía", "Tumaco")
RE_POSGRADO = re.compile(r"^(maestria|magister|doctorado|especializacion|especialidad)\b")


def palabras(texto: str | None) -> set[str]:
    return set(re.findall(r"\w+(?:[.,]\w+)*", clave(texto)))


def respaldada(valor: str, texto: str) -> bool:
    propias = palabras(valor) - PALABRAS_VACIAS
    return bool(propias) and propias <= palabras(texto)


def nombre_sede(texto: str | None) -> str | None:
    """Nombre único de la sede ("Sede Palmira", "palmira" -> "Palmira"). None si no es una sede conocida."""
    t = re.sub(r"^sede\s+(de\s+)?", "", clave(texto))
    return next((s for s in SEDES if clave(s) == t), None)


def buscar_unico(nombre: str, opciones: list[tuple[int, str]]) -> int | None:
    """La opción con las mismas palabras; si no hay, la única que las contiene todas. Con duda, None."""
    buscadas = palabras(nombre) - PALABRAS_VACIAS
    if not buscadas:
        return None
    candidatas = [(i, palabras(n) - PALABRAS_VACIAS) for i, n in opciones]
    iguales = [i for i, p in candidatas if p == buscadas]
    if iguales:
        return iguales[0]
    parciales = [i for i, p in candidatas if buscadas <= p]
    return parciales[0] if len(parciales) == 1 else None


def ids_facultad(con: sqlite3.Connection, nombre: str, ids_sede: list[int]) -> list[int]:
    """La facultad en cada sede del perfil. Si no se reconoce, se guarda como está escrita y sin sede."""
    halladas = [buscar_unico(facultad_canonica(nombre) or nombre, con.execute(
        "SELECT id, nombre FROM facultades WHERE sede_id = ?", (s,)).fetchall()) for s in ids_sede]
    halladas = [i for i in halladas if i]
    if halladas:
        return halladas
    for i, n in con.execute("SELECT id, nombre FROM facultades WHERE sede_id IS NULL"):
        if clave(n) == clave(nombre):
            return [i]
    return [con.execute("INSERT INTO facultades (nombre) VALUES (?)", (limpiar(nombre),)).lastrowid]


def ids_carrera(con: sqlite3.Connection, nombre: str, nivel: str, ids_sede: list[int]) -> list[int]:
    """La carrera de la referencia en cada sede del perfil, con su facultad.

    Solo pregrado. Si no está en la referencia o hay duda, se guarda como está escrita, sin sede ni facultad.
    """
    if RE_POSGRADO.match(clave(nombre)):
        nivel = "Posgrado"
    if nivel == "Pregrado":
        halladas = [buscar_unico(nombre, con.execute(
            "SELECT id, nombre FROM carreras WHERE nivel = 'Pregrado' AND sede_id = ?", (s,)).fetchall())
            for s in ids_sede]
        halladas = [i for i in halladas if i]
        if halladas:
            return halladas
    for i, n in con.execute("SELECT id, nombre FROM carreras WHERE sede_id IS NULL AND nivel = ?", (nivel,)):
        if clave(n) == clave(nombre):
            return [i]
    return [con.execute("INSERT INTO carreras (nombre, nivel) VALUES (?, ?)", (limpiar(nombre), nivel)).lastrowid]


def sin_recoger(celda: str, perfiles: list[dict]) -> list[str]:
    """Trozos de la celda que ningún campo recoge. Las palabras de relleno no cuentan."""
    texto = limpiar(celda)
    cubierto = [False] * len(texto)
    for p in perfiles:
        for origen in [d["texto_original"] for d in p["datos_adicionales"]] + [p["abierto_a_todos"] or ""]:
            for m in re.finditer(re.escape(origen), texto) if origen else ():
                cubierto[m.start():m.end()] = [True] * (m.end() - m.start())
    for m in re.finditer(r"perfil\w*\s*\d+\s*[º°]?", texto, flags=re.I):
        cubierto[m.start():m.end()] = [True] * (m.end() - m.start())
    # Cada mención se recoge una vez: "Química, Ingeniería Química" son dos carreras.
    recogidas = Counter(w for p in perfiles for campo in ("carreras", "facultades", "sedes")
                        for valor in p[campo] for w in palabras(valor))

    trozos, inicio, fin = [], None, None
    for m in re.finditer(r"\w+(?:[.,]\w+)*%?", texto):
        palabra = clave(m.group()).rstrip("%")
        recogida = all(cubierto[m.start():m.end()])
        if not recogida and (palabra in RELLENO or palabra in PALABRAS_VACIAS):
            continue                                    # el relleno no falta, pero tampoco parte un trozo
        if not recogida and recogidas[palabra]:
            recogidas[palabra] -= 1
            recogida = True
        if recogida:
            if inicio is not None:
                trozos.append(texto[inicio:fin])
                inicio = None
            continue
        inicio, fin = (m.start() if inicio is None else inicio), m.end()
    if inicio is not None:
        trozos.append(texto[inicio:fin])
    return trozos


def celdas_programa(con: sqlite3.Connection, numero: str) -> list[str]:
    """Texto de la celda en cada fila de la convocatoria (hay varias si el número se repite)."""
    return [limpiar(t) for (t,) in con.execute(
        "SELECT texto_original FROM respaldo WHERE tabla_destino = 'convocatorias' "
        "AND registro_id = ? AND campo = 'programa_curricular'", (numero,)) if limpiar(t)]


def lista(p: dict, campo: str) -> list:
    valor = p.get(campo)
    return valor if isinstance(valor, list) else []


def depurar(numero: str, perfiles: list, celdas: list[str]) -> tuple[list[dict], list[str], list[str]]:
    """Deja en los perfiles solo lo que el texto respalda. No rechaza la convocatoria.

    Devuelve (perfiles, datos descartados, trozos del texto que quedaron sin recoger).
    """
    todo = " ".join(celdas)
    limpios, descartes = [], []

    def descartar(donde: str, que: str, valor: object) -> None:
        descartes.append(f"{donde}: {que}: '{valor}'")

    for p in perfiles:
        if not isinstance(p, dict):
            descartar("perfiles", "no tiene el formato esperado", p)
            continue
        usados = {q["orden"] for q in limpios}
        orden = p.get("orden")
        if type(orden) is not int or orden in usados:
            orden = max(usados, default=0) + 1
        donde = f"Perfil {orden}"
        fragmento = limpiar(p.get("texto_original"))
        if not fragmento or not any(fragmento in c for c in celdas):
            if fragmento:
                descartar(donde, "texto_original que no aparece en la tabla (se usa la celda)", fragmento)
            fragmento = celdas[0]
        limpio = {"orden": orden, "texto_original": fragmento, "abierto_a_todos": None,
                  "sedes": [], "facultades": [], "carreras": [], "datos_adicionales": []}

        abierto = p.get("abierto_a_todos")
        if abierto:
            if isinstance(abierto, str) and limpiar(abierto) in fragmento:
                limpio["abierto_a_todos"] = limpiar(abierto)
            else:
                descartar(donde, "abierto_a_todos sin su texto de la tabla", abierto)
        for carrera in lista(p, "carreras"):
            if isinstance(carrera, str) and not clave(carrera).startswith("facultad") and respaldada(carrera, fragmento):
                limpio["carreras"].append(carrera)
            else:
                descartar(donde, "carrera sin respaldo en el texto", carrera)
        for facultad in lista(p, "facultades"):
            if isinstance(facultad, str) and respaldada(facultad, fragmento):
                limpio["facultades"].append(facultad)
            else:
                descartar(donde, "facultad sin respaldo en el texto", facultad)
        for sede in lista(p, "sedes"):
            if isinstance(sede, str) and nombre_sede(sede) and respaldada(sede, todo):
                limpio["sedes"].append(sede)
            else:
                descartar(donde, "sede sin respaldo en el texto o no reconocida", sede)
        for d in lista(p, "datos_adicionales"):
            d = d if isinstance(d, dict) else {"valor": d}
            origen, valor = limpiar(str(d.get("texto_original") or "")), limpiar(str(d.get("valor") or ""))
            if not origen or not any(origen in c for c in celdas):
                descartar(donde, "dato adicional sin texto de la tabla", valor)
            elif not (palabras(valor) and palabras(valor) <= palabras(origen)):
                descartar(donde, "valor sin respaldo en el texto", valor)
            else:
                tipo = d.get("tipo") if d.get("tipo") in TIPOS_DATO else "otro"
                limpio["datos_adicionales"].append({"tipo": tipo, "valor": valor, "texto_original": origen})
        limpios.append(limpio)

    if not limpios:
        limpios = [{"orden": 1, "texto_original": celdas[0], "abierto_a_todos": None,
                    "sedes": [], "facultades": [], "carreras": [], "datos_adicionales": []}]
    faltantes = sin_recoger(celdas[0], limpios)
    if not faltantes:
        faltantes = [p["texto_original"] for p in limpios if not any(
            p[c] for c in ("abierto_a_todos", "carreras", "facultades", "datos_adicionales"))]
    return limpios, descartes, faltantes


def copiar(con: sqlite3.Connection, tabla: str, registro: str, campo: str, texto: str, numero: str) -> None:
    con.execute(
        "INSERT INTO respaldo (tabla_destino, registro_id, campo, texto_original, hoja_origen, fila_origen) "
        "SELECT ?, ?, ?, ?, hoja_origen, fila_origen FROM convocatorias WHERE numero = ?",
        (tabla, registro, campo, texto, numero))


def ingerir_convocatoria(con: sqlite3.Connection, conv: dict) -> None:
    numero = conv["numero"]
    perfiles, descartes, faltantes = depurar(numero, lista(conv, "perfiles"), celdas_programa(con, numero))
    for d in descartes:
        anotar(con, numero, "dato_descartado", d, None, None)
        print(f"{numero}: descartado. {d}")
    for trozo in faltantes:
        etiquetar(con, numero, "transcripcion_incompleta", f"programa curricular: sin recoger '{trozo}'")
        print(f"{numero}: sin recoger '{trozo}'")
    nivel = con.execute("SELECT tipo FROM convocatorias WHERE numero = ?", (numero,)).fetchone()[0] or "Sin definir"
    for p in perfiles:
        sedes = list(dict.fromkeys(nombre_sede(s) for s in p["sedes"])) or [SEDE_DEFECTO]
        if sedes != [SEDE_DEFECTO] or RE_OTRA_SEDE.search(clave(p["texto_original"])):
            anotar(con, numero, "otra_sede", f"Perfil {p['orden']}: '{limpiar(p['texto_original'])}'", None, None)
        perfil_id = con.execute("INSERT INTO perfiles (convocatoria_numero, orden, abierto_a_todos) VALUES (?, ?, ?)",
                                (numero, p["orden"], int(bool(p["abierto_a_todos"])))).lastrowid
        copiar(con, "perfiles", str(perfil_id), "texto_original", p["texto_original"], numero)
        if p["abierto_a_todos"]:
            copiar(con, "perfiles", str(perfil_id), "abierto_a_todos", p["abierto_a_todos"], numero)

        ids_sede = [id_sede(con, s) for s in sedes]
        for sede_id in ids_sede:
            con.execute("INSERT INTO perfil_sedes (perfil_id, sede_id) VALUES (?, ?)", (perfil_id, sede_id))

        for nombre in p["facultades"]:
            for facultad_id in ids_facultad(con, nombre, ids_sede):
                con.execute("INSERT OR IGNORE INTO perfil_facultades (perfil_id, facultad_id) VALUES (?, ?)",
                            (perfil_id, facultad_id))
            copiar(con, "perfil_facultades", str(perfil_id), "facultad", nombre, numero)

        for nombre in p["carreras"]:
            for carrera_id in ids_carrera(con, nombre, nivel, ids_sede):
                con.execute("INSERT OR IGNORE INTO perfil_carreras (perfil_id, carrera_id) VALUES (?, ?)",
                            (perfil_id, carrera_id))
            copiar(con, "perfil_carreras", str(perfil_id), "carrera", nombre, numero)

        for d in p["datos_adicionales"]:
            dato_id = con.execute(
                "INSERT INTO perfil_datos_adicionales (perfil_id, tipo, valor) VALUES (?, ?, ?)",
                (perfil_id, d["tipo"], limpiar(d["valor"]))).lastrowid
            copiar(con, "perfil_datos_adicionales", str(dato_id), d["tipo"], d["texto_original"], numero)


def cerrar_lotes(con: sqlite3.Connection) -> None:
    for lote_id, numero_lote in con.execute("SELECT id, numero_lote FROM lotes WHERE estado = 'abierto'").fetchall():
        faltan = [n for (n,) in con.execute(
            "SELECT numero FROM convocatorias c WHERE lote_id = ? AND NOT EXISTS "
            "(SELECT 1 FROM perfiles p WHERE p.convocatoria_numero = c.numero)", (lote_id,)).fetchall()
            if celdas_programa(con, n)]
        if faltan:
            print(f"Lote {numero_lote} sigue abierto: faltan perfiles de {len(faltan)}: {', '.join(faltan)}")
            continue
        with con:
            con.execute("UPDATE lotes SET estado = 'cerrado', cerrado_en = ? WHERE id = ?",
                        (datetime.now(ZONA).isoformat(timespec="seconds"), lote_id))
        print(f"Lote {numero_lote} cerrado.")
        for etiqueta in ("informacion_incompleta", "transcripcion_incompleta"):
            numeros = [n for (n,) in con.execute(
                "SELECT DISTINCT e.convocatoria_numero FROM etiquetas e JOIN convocatorias c "
                "ON c.numero = e.convocatoria_numero WHERE c.lote_id = ? AND e.etiqueta = ?", (lote_id, etiqueta))]
            print(f"  {etiqueta}: {len(numeros)}" + (f" ({', '.join(numeros)})" if numeros else ""))


def ingerir(carpeta: pathlib.Path, ruta_db: pathlib.Path) -> None:
    con = conectar(ruta_db)
    ingeridas = omitidas = 0
    for archivo in sorted(carpeta.glob("*.json")):
        try:
            convocatorias = json.loads(archivo.read_text(encoding="utf-8"))["convocatorias"]
        except (ValueError, KeyError, TypeError) as error:
            print(f"{archivo.name}: no se pudo leer ({error}). Sus convocatorias siguen en la base, sin perfiles.")
            continue
        for conv in convocatorias:
            numero = conv.get("numero") if isinstance(conv, dict) else str(conv)
            if not con.execute("SELECT 1 FROM convocatorias WHERE numero = ?", (numero,)).fetchone():
                print(f"{archivo.name}: '{numero}' no corresponde a ninguna convocatoria cargada")
            elif con.execute("SELECT 1 FROM perfiles WHERE convocatoria_numero = ?", (numero,)).fetchone():
                omitidas += 1
            elif celdas_programa(con, numero):
                with con:
                    ingerir_convocatoria(con, conv)
                ingeridas += 1
    print(f"Ingeridas: {ingeridas}. Ya existentes: {omitidas}.")
    cerrar_lotes(con)
    con.close()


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
