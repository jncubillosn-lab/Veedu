"""Junta en la base de trabajo los PDF del trabajo real (del lote 4 en adelante), con el esquema oficial y sin cambiarlo.

  python unir.py          agrega los PDF que falten y las correcciones nuevas
  python unir.py rehacer  la arma otra vez desde el principio, con el historial guardado
  python unir.py aclarar  lista lo que sigue por aclarar en toda la base

Queda en resultados_combinaciones/base_trabajo/. La base del repositorio no se toca, ni la de desarrollo (base_unica/), donde quedaron los lotes de prueba.
- Los lotes de prueba (1 a 3) no entran. El corte está en descarga.py: PRIMER_LOTE_DE_TRABAJO.
- Crece sola: al terminar cada lote entran solo los PDF nuevos, sin volver a pasar los anteriores. Si algo falla a la mitad, ese lote no entra y la base queda como estaba.
- De dónde sale cada PDF: de la ejecución más reciente que lo leyó y de la combinación 8; si a la 1 le queda menos por aclarar, de la 1. En origen.json queda anotado de cuál salió.
- Un PDF cierra aunque algo quede por aclarar. La nota sigue abierta en «incidencias» hasta que una persona la responde en la página de calificación.
- Cada PDF entra con todo: el texto final, lo que leyó cada herramienta y cómo se resolvió cada diferencia. La propia base lo revisa al cerrarlo.
- Lo que corrigió una persona va a la tabla «correcciones»; el texto original se conserva. Si un cuadro tiene varias, vale la de «id» mayor.
- Lo que una persona aclaró sobre los pendientes se guarda en la ejecución, en aclaraciones_*.json: {PDF: {"textos": {cuadro: lo que dice}, "notas": {pendiente: qué se decidió}}}. Cierra también lo que no tiene cuadro propio, como un párrafo impreso.
"""
import os, re, sys, glob, json, shutil, sqlite3
import ejecucion
from descarga import PRIMER_LOTE_DE_TRABAJO

ORDEN = (8, 1)                                   # las dos dan el mismo texto y la 8 cuesta menos
CARPETA = os.path.join(ejecucion.BASE, 'base_trabajo'); BASE, ORIGEN = (os.path.join(CARPETA, x) for x in ('transcripcion_pdf_convocatoria.sqlite', 'origen.json'))

def cargar(r): return json.load(open(r, encoding='utf-8'))

def lecturas():
    """De cada PDF, lo que guardó cada ejecución, en el orden en que se prefiere."""
    S = {}
    for e in sorted(os.listdir(ejecucion.TODAS), reverse=True):
        for n in ORDEN:
            for f in glob.glob(os.path.join(glob.escape(os.path.join(ejecucion.TODAS, e, f'combinacion_{n}')), 'lote_*', '*', 'final.json')):
                if int(os.path.basename(os.path.dirname(os.path.dirname(f))).split('_')[1]) >= PRIMER_LOTE_DE_TRABAJO: S.setdefault(os.path.basename(os.path.dirname(f)), []).append((e, n, f))
    return S

def meter(db, m, K, doc, opciones):
    """Entra la primera lectura del PDF que no deja nada por aclarar. Si todas dejan algo, la que deje menos."""
    def probar(f):
        D = m.cargar(f); D['K'] = K; D['opciones'] = {int(k): v for k, v in D['opciones'].items()}
        for c in D['cuadros']:
            if any(t['estado'] == 'no_leido' for t in c['tramos']): m.revisar(D, c, True)      # solo lo que quedó sin texto por un empate
        return m.registrar(D, db), D['pendiente_base']
    sal = []
    for e, n, f in opciones:
        db.execute('SAVEPOINT uno')
        try: r, falta = probar(f)
        except (KeyError, sqlite3.DatabaseError) as x: r, falta = f'{type(x).__name__}: {x}', None
        if r == 'cerrado' and not falta: db.execute('RELEASE uno'); return {'ejecucion': e, 'combinacion': n, 'estado': 'cerrado', 'por_aclarar': [], 'probadas': len(opciones)}
        db.execute('ROLLBACK TO uno'); db.execute('RELEASE uno'); sal.append((r != 'cerrado', falta is None, len(falta or []), len(sal), e, n, f, r, falta))
    _, falla, _, _, e, n, f, r, falta = min(sal, key=lambda x: x[:4]); d = {'ejecucion': e, 'combinacion': n, 'probadas': len(opciones)}
    if falla: return {**d, 'estado': 'fuera', 'por': r, 'por_aclarar': []}
    probar(f); return {**d, 'estado': 'cerrado' if r == 'cerrado' else 'detenido', 'por': r, 'por_aclarar': falta}

def corregir(db, m, O):
    """Lo que dijo una persona, solo donde cambia el texto. De cada cuadro cuenta su última calificación.
    Se ubica por su lugar en la hoja y no por su número: entre una ejecución y otra, el mismo cuadro pudo cambiar de número."""
    V, guardado, N = {}, {}, []
    def cuadros(e, doc, n='*'):
        if (e, doc, n) not in guardado:
            f = sorted(glob.glob(os.path.join(glob.escape(os.path.join(ejecucion.TODAS, e)), f'combinacion_{n}', 'lote_*', glob.escape(doc), 'final.json')))
            guardado[e, doc, n] = {c['id']: c for c in cargar(f[0])['cuadros'] if re.fullmatch(r'\d+\.\d+', c['id'])} if f else {}
        return guardado[e, doc, n]
    for r in sorted(glob.glob(os.path.join(glob.escape(ejecucion.TODAS), '*', 'aclaraciones_*.json'))):
        e = os.path.basename(os.path.dirname(r)); motivo = f'así lo aclaró una persona al revisar los pendientes, ejecución {e}'
        for doc, a in cargar(r).items():
            if O.get(doc, {}).get('estado') not in ('cerrado', 'detenido'): continue
            if O[doc]['ejecucion'] != e: print('   AVISO', doc[:10], '| se volvió a leer: lo aclarado sobre la lectura anterior no se aplica'); continue
            for i, v in a['textos'].items(): V[doc, *map(int, i.split('.'))] = (v, motivo)
            N += [(doc, i, f'{motivo}: {x}') for i, x in a['notas'].items()]
    for r in sorted(glob.glob(os.path.join(glob.escape(ejecucion.TODAS), '*', 'calificacion_lote_*.json'))):
        if not (x := re.fullmatch(r'calificacion_lote_(\d+)\.json', os.path.basename(r))): continue
        e = os.path.basename(os.path.dirname(r))
        for doc, q in cargar(r).items():
            if O.get(doc, {}).get('estado') not in ('cerrado', 'detenido'): continue
            suyo = cuadros(O[doc]['ejecucion'], doc, O[doc]['combinacion'])
            for i, v in q.items():
                c = cuadros(e, doc).get(i)
                if v is None or not c: continue
                igual = [k for k, z in suyo.items() if z['pag'] == c['pag'] and z['tipo'] == c['tipo'] and all(abs(a - b) <= 12 for a, b in zip(z['rect'], c['rect']))]
                if len(igual) == 1: V[doc, *map(int, igual[0].split('.'))] = (v, f'así lo leyó una persona al calificar el lote {x.group(1)}, ejecución {e}')
    sal = []; responde = lambda doc, n, k, motivo: db.execute("UPDATE incidencias SET resuelta = 1, resolucion = ? WHERE archivo = ? AND numero_cuadro = ? AND resuelta = 0 AND (cabecera = (SELECT cabecera FROM cabeceras WHERE numero_cabecera = ?) OR ? = 0 AND tipo = 'cabecera_desconocida')", (motivo, doc, k, n, n))
    for doc, i, motivo in N:
        if re.fullmatch(r'\d+\.\d+', i): responde(doc, *map(int, i.split('.')), motivo)
        else: db.execute("UPDATE incidencias SET resuelta = 1, resolucion = ? WHERE archivo = ? AND tipo = 'texto_conocido_difiere' AND resuelta = 0 AND substr(detalle, 1, length(?) + 2) = ? || ': '", (motivo, doc, i, i))
    for (doc, n, k), (v, motivo) in V.items():
        responde(doc, n, k, motivo if n else f'{motivo}: «{v}»')                   # la persona ya lo miró: su nota se cierra, cambie o no el texto
        q = db.execute('SELECT contenido, (SELECT contenido_corregido FROM correcciones c WHERE c.archivo = t.archivo AND c.numero_cabecera = t.numero_cabecera AND c.numero_cuadro = t.numero_cuadro ORDER BY id DESC LIMIT 1) FROM transcripcion t WHERE archivo = ? AND numero_cabecera = ? AND numero_cuadro = ?', (doc, n, k)).fetchone()
        if not q or m.norm(q[0] if q[1] is None else q[1]) == m.norm(v): continue
        db.execute('INSERT INTO correcciones (archivo, numero_cabecera, numero_cuadro, contenido_corregido, motivo) VALUES (?,?,?,?,?)', (doc, n, k, v, motivo)); sal.append((doc[:10], f'{n}.{k}', q[0], v))
    return sal

def abrir(ruta): db = sqlite3.connect(ruta, isolation_level=None); db.execute('PRAGMA foreign_keys = ON'); db.execute('PRAGMA recursive_triggers = ON'); return db
def forma(db): return db.execute('SELECT type, name, sql FROM sqlite_master ORDER BY 1, 2').fetchall()

def unir(rehacer=False):
    ejecucion.unico('unir'); import v1_0 as m; K, _ = m.conocidos(); S = lecturas(); os.makedirs(CARPETA, exist_ok=True); copia = BASE + '.tmp'
    sql = open(m.ESQUEMA, encoding='utf-8').read(); molde = sqlite3.connect(':memory:'); molde.executescript(sql); O = cargar(ORIGEN) if os.path.exists(ORIGEN) and os.path.exists(BASE) else {}
    if O and not rehacer:                                                          # se arma de nuevo solo si cambió una regla de la base, si quedó a medias o si un PDF con algo por aclarar se volvió a leer
        db = abrir(BASE); rehacer = forma(db) != forma(molde) or {a for a, in db.execute('SELECT archivo FROM documentos')} != {d for d, o in O.items() if o['estado'] != 'fuera'} or any((o['estado'] != 'cerrado' or o.get('por_aclarar')) and len(S.get(d, [])) != o['probadas'] for d, o in O.items()); db.close()
    rehacer = rehacer or not O
    if rehacer:
        O = {}
        if os.path.exists(copia): os.remove(copia)
    db = abrir(copia if rehacer else BASE)
    if rehacer: db.executescript(sql)
    try:
        db.execute('BEGIN IMMEDIATE'); antes = forma(db); db.execute('CREATE INDEX temporal_unir ON incidencias (archivo)')      # solo mientras trabaja: sin él, cada PDF tarda más que el anterior
        nuevos = [d for d in sorted(S) if O.get(d, {}).get('estado', 'fuera') == 'fuera']
        for doc in nuevos: O[doc] = meter(db, m, K, doc, S[doc])
        C = corregir(db, m, O); db.execute('DROP INDEX temporal_unir')
        if forma(db) != antes: raise SystemExit('la estructura de la base única cambió: no se guarda y queda como estaba')
        db.execute('COMMIT')
    except sqlite3.OperationalError as e: raise SystemExit(f'la base única está abierta en otro programa: ciérralo y corre unir.py otra vez. Quedó como estaba ({e})')
    finally: db.close()                                                            # si no llegó a guardar, aquí se deshace
    if rehacer:
        try: os.replace(copia, BASE)
        except PermissionError: os.remove(copia); raise SystemExit('la base única está abierta en otro programa: ciérralo y corre unir.py otra vez. Quedó como estaba')
    P = pendientes()
    for d, o in O.items(): o['por_aclarar'] = [x for x in o['por_aclarar'] if x.split(':')[0] in P.get(d, ())]
    with open(ORIGEN + '.tmp', 'w', encoding='utf-8') as f: json.dump(O, f, ensure_ascii=False, indent=1)
    os.replace(ORIGEN + '.tmp', ORIGEN); cuantos = lambda e: sum(o['estado'] == e for o in O.values())
    print(f'base única: {len(O)} PDF, {len(nuevos)} nuevos | cerrados {cuantos("cerrado")} | detenidos {cuantos("detenido")} | por fuera {cuantos("fuera")} | correcciones nuevas {len(C)} | por aclarar: {sum(len(o["por_aclarar"]) for o in O.values())} cuadros en {sum(bool(o["por_aclarar"]) for o in O.values())} PDF')
    for d, o in O.items():
        if o['estado'] != 'cerrado': print('  ', o['estado'], d[:10], '|', o['por'])
    for d in nuevos:
        for x in O[d]['por_aclarar']: print('   por aclarar', d[:10], '|', x)
    for c in C: print('   corrección', *c[:2], '|', repr(c[2][:80]), '->', repr(c[3][:80]))

def pendientes():
    """De cada PDF, los cuadros cuya nota sigue abierta en la base."""
    db = abrir(BASE); P = {}
    for a, tipo, n, k, d in db.execute('SELECT i.archivo, i.tipo, c.numero_cabecera, i.numero_cuadro, i.detalle FROM incidencias i LEFT JOIN cabeceras c USING (cabecera) WHERE i.resuelta = 0'): P.setdefault(a, set()).add(d.split(': ')[0] if tipo == 'texto_conocido_difiere' else f'{n or 0}.{k}')
    db.close(); return P

def aclarar():
    O = cargar(ORIGEN); L = [(d, x) for d, o in O.items() for x in o['por_aclarar']]
    for d, x in L: print(d[:10], '|', x)
    print(len(L), 'cuadros por aclarar')

if __name__ == '__main__':
    orden = sys.argv[1:]
    if orden not in ([], ['rehacer'], ['aclarar']): raise SystemExit(__doc__)
    aclarar() if orden == ['aclarar'] else unir(orden == ['rehacer'])
