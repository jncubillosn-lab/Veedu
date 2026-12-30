"""Carga las tres lecturas en la base. Nada se elige por un solo método:
se transcribe solo cuando al menos dos coinciden; si no, el cuadro queda pendiente."""
import json, sqlite3, os, re
from lectura import ESQUEMA, norm, una_linea, OPCIONES

METODOS = ('tesseract', 'easyocr', 'haiku')

def de_haiku(out):
    crudo = json.load(open(f'{out}/haiku_crudo.json', encoding='utf-8'))
    indice = json.load(open(f'{out}/indice.json', encoding='utf-8'))
    s = {'cabeceras': {}, 'cuadros': {}, 'validaciones': {}}
    for ident, (rol, ref) in indice.items():
        t = crudo.get(ident, 'NO_LEIDO')
        if t == 'NO_LEIDO': t = ''
        estado = 'leido' if t else 'no_leido'
        if rol == 'cab':
            s['cabeceras'][str(ref)] = una_linea(t); s['validaciones'][f'Cabecera {ref}'] = t
        elif rol == 'val':
            s['cuadros'][ref] = [t, estado]
            if ref == '8.1': s['validaciones']['Texto impreso 8'] = t
        elif rol == 'cas':
            s['cuadros'][ref] = [t.strip(), estado]
        elif rol == 'eti':
            s['validaciones'][f'Opción {ref}'] = t
        elif rol == 'comb':
            m = re.search('[☒☐]', t)
            s['cuadros'][ref] = [m.group(0), 'leido'] if m else ['', 'no_leido']
            s['validaciones'][f'Opción {ref}'] = re.sub('[☒☐]', '', t).strip()
        elif rol == 'reg':
            if ref == 'Pie de página': t = re.sub(r'\s*P[áa]gina.*', '', t, flags=re.S)
            s['validaciones'][ref] = t
    return s

def cargar(pdf, out):
    lect = {m: json.load(open(f'{out}/{m}.json', encoding='utf-8')) for m in METODOS[:2]}
    lect['haiku'] = de_haiku(out)
    ruta = f'{out}/base.sqlite'
    if os.path.exists(ruta): os.remove(ruta)
    db = sqlite3.connect(ruta, isolation_level=None)
    sql = open(ESQUEMA, encoding='utf-8').read(); db.executescript(sql)
    abrir = sql[sql.index('WITH RECURSIVE'):]; abrir = abrir[:abrir.index(';') + 1]
    arch = os.path.splitext(os.path.basename(pdf))[0]
    db.execute('INSERT INTO documentos (archivo) VALUES (?)', (arch,))
    db.execute(abrir, {'archivo': arch})
    escribir = """INSERT INTO transcripcion (archivo, numero_cabecera, cabecera, numero_cuadro, contenido, estado_lectura)
      VALUES (?, ?, (SELECT cabecera FROM cabeceras WHERE numero_cabecera = ?), ?, ?, ?)
      ON CONFLICT (archivo, numero_cabecera, numero_cuadro)
      DO UPDATE SET contenido = excluded.contenido, estado_lectura = excluded.estado_lectura"""
    for m in METODOS:
        for clave, (t, e) in lect[m]['cuadros'].items():
            n, k = map(int, clave.split('.'))
            db.execute('INSERT INTO lecturas (archivo, metodo, numero_cabecera_posicion, cabecera_leida, numero_cuadro, texto, estado_lectura) VALUES (?,?,?,?,?,?,?)',
                       (arch, m, n, lect[m]['cabeceras'].get(str(n), ''), k, t, e))
        for ref, (in_t) in [(r, x) for r, x in lect[m]['validaciones'].items()]:
            db.execute('INSERT INTO validaciones VALUES (?,?,?,?)', (arch, m, ref, in_t))
        faltan = db.execute("SELECT referencia FROM textos_conocidos WHERE referencia NOT IN (SELECT referencia FROM validaciones WHERE metodo = ?)", (m,)).fetchall()
        for (ref,) in faltan:
            db.execute('INSERT INTO validaciones VALUES (?,?,?,?)', (arch, m, ref, ''))
    claves = sorted({c for m in METODOS for c in lect[m]['cuadros']}, key=lambda c: tuple(map(int, c.split('.'))))
    acuerdo = {3: 0, 2: 0, 1: 0}
    for c in claves:
        n, k = map(int, c.split('.'))
        ls = [lect[m]['cuadros'].get(c) for m in METODOS]
        grupos = {}
        for x in ls:
            if x: grupos.setdefault((norm(x[0]), x[1]), []).append(x)
        llave, mejor = max(grupos.items(), key=lambda g: len(g[1]))
        acuerdo[len(mejor)] += 1
        h = lect['haiku']['cuadros'].get(c)
        if h and h in mejor: mejor = [h] + mejor             # entre iguales, los saltos de línea de Haiku
        if len(mejor) >= 2: db.execute(escribir, (arch, n, n, k, mejor[0][0], mejor[0][1]))
        else: db.execute(escribir, (arch, n, n, k, '', 'pendiente'))
    try:
        db.execute("UPDATE documentos SET estado = 'cerrado' WHERE archivo = ?", (arch,)); cierre = 'cerrado'
    except sqlite3.DatabaseError as e:
        db.execute("UPDATE documentos SET estado = 'detenido' WHERE archivo = ?", (arch,)); cierre = f'detenido: {e}'
    print('cuadros:', len(claves), '| coinciden los 3:', acuerdo[3], '| coinciden 2:', acuerdo[2], '| ninguno:', acuerdo[1])
    print('estado:', cierre)
    print('validaciones de verificación:')
    for m in METODOS:
        r = db.execute("""SELECT SUM(resultado='coincide'), COUNT(*) FROM resultado_validaciones v JOIN textos_conocidos k USING (referencia)
                          WHERE k.grupo='verificacion' AND v.metodo=?""", (m,)).fetchone()
        print('  ', m, f'{r[0]} de {r[1]}')
    print('incidencias:', db.execute('SELECT tipo, resuelta, COUNT(*) FROM incidencias GROUP BY 1,2').fetchall())
    # informe completo: cada cuadro con sus tres lecturas
    with open(f'{out}/comparacion.md', 'w', encoding='utf-8') as f:
        f.write(f'# Comparación de lecturas: {arch}\n\nEstado en la base: {cierre}\n\n## Cuadros\n')
        for c in claves:
            n, k = map(int, c.split('.'))
            cab, t, e = db.execute('SELECT cabecera, contenido, estado_lectura FROM transcripcion WHERE archivo=? AND numero_cabecera=? AND numero_cuadro=?', (arch, n, k)).fetchone()
            v = [lect[m]['cuadros'].get(c, ['', 'sin lectura']) for m in METODOS]
            iguales = len({(norm(x[0]), x[1]) for x in v}) == 1
            f.write(f'\n### {n}. {cab} · cuadro {k} — {"coinciden los tres" if iguales else "DIFIEREN"}\n')
            f.write(f'\nTranscrito ({e}):\n```\n{t}\n```\n')
            if not iguales:
                for m, x in zip(METODOS, v): f.write(f'\n{m} ({x[1]}):\n```\n{x[0]}\n```\n')
        f.write('\n## Textos conocidos que difieren (verificación y calibración)\n')
        for m, ref, res, leido, g in db.execute("""SELECT v.metodo, v.referencia, v.resultado, v.texto_leido, k.grupo
                FROM resultado_validaciones v JOIN textos_conocidos k USING (referencia) WHERE resultado<>'coincide' ORDER BY 1,2"""):
            f.write(f'\n### {m} · {ref} ({g}) — {res}\n```\n{leido}\n```\n')
