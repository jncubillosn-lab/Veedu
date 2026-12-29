#!/usr/bin/env python3
"""Ingiere los perfiles extraídos por Haiku desde 1_tabla/lotes_json/*.json.

El formato está en ../docs/instrucciones_extraccion.md.

Antes de guardar se comprueba contra la celda "Programa curricular":
- cada `texto_original` aparece literalmente en la celda;
- las palabras de cada carrera y facultad aparecen en el fragmento del perfil,
  y las de la sede en la celda;
- las palabras de cada valor adicional aparecen en su `texto_original`.
- cada perfil recoge algún dato, y ningún trozo de la celda queda sin recoger.
Si algo no cumple, se rechaza la convocatoria completa y se dice qué falta.
Esto comprueba que las palabras existen en la tabla, no que la interpretación sea correcta.

La facultad de cada carrera de pregrado se infiere aquí, con referencia_pregrado.csv. Haiku no infiere.

Un lote pasa a 'cerrado' cuando todas sus convocatorias tienen perfiles
(salvo las que tienen la celda vacía).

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

from cargar_tabla import (RE_OTRA_SEDE, SEDE_DEFECTO, ZONA, anotar, clave, conectar, facultad_canonica,
                          id_sede, limpiar)

RAIZ = pathlib.Path(__file__).resolve().parent
RUTA_DB_DEFECTO = RAIZ / "convocatorias.sqlite"
CARPETA_DEFECTO = RAIZ.parent / "lotes_json"

TIPOS_DATO = {"avance", "cupos", "habilidad", "otro"}
PALABRAS_VACIAS = {"de", "del", "la", "las", "el", "los", "y", "e", "o", "u", "en", "facultad", "facultades",
                   "sede", "programa", "carrera"}
# Palabras que no aportan un dato: no hace falta recogerlas.
RELLENO = {"a", "al", "con", "para", "por", "que", "un", "una", "uno", "se", "su", "sus", "ser",
           "estudiante", "estudiantes", "activo", "activa", "activos", "activas", "pregrado", "alguno", "alguna",
           "algunos", "algunas", "programas", "curricular", "curriculares", "carreras", "sedes", "siguientes",
           "universidad", "nacional", "colombia", "unal"}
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
        for d in p.get("datos_adicionales") or []:
            origen = limpiar(d.get("texto_original"))
            for m in re.finditer(re.escape(origen), texto) if origen else ():
                cubierto[m.start():m.end()] = [True] * (m.end() - m.start())
    for m in re.finditer(r"perfil\w*\s*\d+\s*[º°]?", texto, flags=re.I):
        cubierto[m.start():m.end()] = [True] * (m.end() - m.start())
    # Cada mención se recoge una vez: "Química, Ingeniería Química" son dos carreras.
    recogidas = Counter(w for p in perfiles for campo in ("carreras", "facultades", "sedes")
                        for valor in p.get(campo) or [] for w in palabras(valor))

    trozos, inicio, fin = [], None, None
    for m in re.finditer(r"\w+(?:[.,]\w+)*%?", texto):
        palabra = clave(m.group()).rstrip("%")
        recogida = all(cubierto[m.start():m.end()]) or palabra in RELLENO or palabra in PALABRAS_VACIAS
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


def validar_convocatoria(con: sqlite3.Connection, conv: dict) -> list[str]:
    numero = conv.get("numero")
    if not con.execute("SELECT 1 FROM convocatorias WHERE numero = ?", (numero,)).fetchone():
        return [f"{numero}: la convocatoria no está en la base"]
    celdas = celdas_programa(con, numero)
    todo = " ".join(celdas)
    perfiles = conv.get("perfiles")
    if not perfiles:
        return [f"{numero}: sin perfiles"]

    errores, ordenes = [], set()
    for p in perfiles:
        orden = p.get("orden")
        if not isinstance(orden, int) or orden in ordenes:
            errores.append(f"{numero}: 'orden' debe ser un entero sin repetir")
            continue
        ordenes.add(orden)
        donde = f"{numero} perfil {orden}"
        fragmento = limpiar(p.get("texto_original"))
        if not fragmento or not any(fragmento in c for c in celdas):
            errores.append(f"{donde}: el texto_original no aparece en la tabla")
            continue
        for carrera in p.get("carreras") or []:
            if clave(carrera).startswith("facultad") or not respaldada(carrera, fragmento):
                errores.append(f"{donde}: carrera sin respaldo en el texto: '{carrera}'")
        for facultad in p.get("facultades") or []:
            if not respaldada(facultad, fragmento):
                errores.append(f"{donde}: facultad sin respaldo en el texto: '{facultad}'")
        for sede in p.get("sedes") or []:
            if not nombre_sede(sede):
                errores.append(f"{donde}: sede no reconocida: '{sede}'")
            elif not respaldada(sede, todo):
                errores.append(f"{donde}: sede sin respaldo en el texto: '{sede}'")
        if not (p.get("carreras") or p.get("facultades") or p.get("datos_adicionales")):
            errores.append(f"{donde}: no recoge ningún dato")
        for d in p.get("datos_adicionales") or []:
            origen = limpiar(d.get("texto_original"))
            if d.get("tipo") not in TIPOS_DATO:
                errores.append(f"{donde}: tipo de dato no permitido: '{d.get('tipo')}'")
            if not origen or not any(origen in c for c in celdas):
                errores.append(f"{donde}: dato adicional sin texto_original de la tabla")
            elif not (palabras(d.get("valor")) and palabras(d.get("valor")) <= palabras(origen)):
                errores.append(f"{donde}: valor sin respaldo en el texto: '{d.get('valor')}'")
    if celdas:
        errores += [f"{numero}: texto sin recoger: '{t}'" for t in sin_recoger(celdas[0], perfiles)]
    return errores


def copiar(con: sqlite3.Connection, tabla: str, registro: str, campo: str, texto: str, numero: str) -> None:
    con.execute(
        "INSERT INTO respaldo (tabla_destino, registro_id, campo, texto_original, hoja_origen, fila_origen) "
        "SELECT ?, ?, ?, ?, hoja_origen, fila_origen FROM convocatorias WHERE numero = ?",
        (tabla, registro, campo, texto, numero))


def ingerir_convocatoria(con: sqlite3.Connection, conv: dict) -> None:
    numero = conv["numero"]
    nivel = con.execute("SELECT tipo FROM convocatorias WHERE numero = ?", (numero,)).fetchone()[0] or "Sin definir"
    for p in conv["perfiles"]:
        sedes = list(dict.fromkeys(nombre_sede(s) for s in p.get("sedes") or [])) or [SEDE_DEFECTO]
        if sedes != [SEDE_DEFECTO] or RE_OTRA_SEDE.search(clave(p["texto_original"])):
            anotar(con, numero, "otra_sede", f"Perfil {p['orden']}: '{limpiar(p['texto_original'])}'", None, None)
        perfil_id = con.execute("INSERT INTO perfiles (convocatoria_numero, orden) VALUES (?, ?)",
                                (numero, p["orden"])).lastrowid
        copiar(con, "perfiles", str(perfil_id), "texto_original", p["texto_original"], numero)

        ids_sede = [id_sede(con, s) for s in sedes]
        for sede_id in ids_sede:
            con.execute("INSERT INTO perfil_sedes (perfil_id, sede_id) VALUES (?, ?)", (perfil_id, sede_id))

        for nombre in p.get("facultades") or []:
            for facultad_id in ids_facultad(con, nombre, ids_sede):
                con.execute("INSERT OR IGNORE INTO perfil_facultades (perfil_id, facultad_id) VALUES (?, ?)",
                            (perfil_id, facultad_id))
            copiar(con, "perfil_facultades", str(perfil_id), "facultad", nombre, numero)

        for nombre in p.get("carreras") or []:
            for carrera_id in ids_carrera(con, nombre, nivel, ids_sede):
                con.execute("INSERT OR IGNORE INTO perfil_carreras (perfil_id, carrera_id) VALUES (?, ?)",
                            (perfil_id, carrera_id))
            copiar(con, "perfil_carreras", str(perfil_id), "carrera", nombre, numero)

        for d in p.get("datos_adicionales") or []:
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


def ingerir(carpeta: pathlib.Path, ruta_db: pathlib.Path) -> None:
    con = conectar(ruta_db)
    ingeridas = omitidas = rechazadas = 0
    for archivo in sorted(carpeta.glob("*.json")):
        for conv in json.loads(archivo.read_text(encoding="utf-8")).get("convocatorias", []):
            numero = conv.get("numero")
            if con.execute("SELECT 1 FROM perfiles WHERE convocatoria_numero = ?", (numero,)).fetchone():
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
    print(f"Ingeridas: {ingeridas}. Ya existentes: {omitidas}. Rechazadas: {rechazadas}.")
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
