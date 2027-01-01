"""Visor de resultados: a la izquierda el texto obtenido, en el orden de la base; a la derecha la hoja, con cada palabra marcada por las herramientas que la leyeron.

Las combinaciones lo actualizan solas al leer y al cerrar cada documento. La página abierta se refresca cada 5 segundos.
Se abre con doble clic: resultados_combinaciones/visor.html

  python visor.py        vuelve a armarlo con todo lo que haya en resultados_combinaciones
  python visor.py avance   solo refresca los contadores
"""
import os, re, sys, csv, glob, json, time, sqlite3, difflib, functools

AQUI = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.dirname(AQUI)
import ejecucion
BASE, NUMEROS = ejecucion.BASE, ejecucion.COMBINACIONES

def usar(i):
    """La ejecución a la que se escribe. Los datos de cada una quedan en su carpeta; la página es una sola. Una ejecución que ya terminó no se vuelve a escribir."""
    global EJECUCION, SALIDA, VISOR, VIVA
    EJECUCION = i; SALIDA = os.path.join(ejecucion.TODAS, i) if i else ''; VISOR = os.path.join(SALIDA, 'visor'); VIVA = bool(i) and ejecucion.ficha(i)['estado'] == 'en curso'
usar(ejecucion.actual())
ESQUEMA = os.path.join(RAIZ, 'repo', '2_pdf_convocatoria', 'esqueleto_base_datos.sql')
HERRAMIENTAS = [('pdfplumber', '#1b7f4b'), ('pypdfium2', '#84b81e'), ('OpenCV', '#6b7280'), ('Tesseract', '#1f6feb'), ('RapidOCR', '#f08c00'),
                ('Haiku', '#c2703d'), ('Sonnet', '#a855c7')]
LEEN, JUZGAN = ('lectura_haiku', 'lectura_sonnet'), ('dudas_haiku', 'dudas_sonnet')      # carpetas de las sesiones
NUM = {n: i for i, (n, _) in enumerate(HERRAMIENTAS)}
E = 300 / 72                                          # de puntos del PDF a píxeles a 300 dpi, que es como miden los programas

def guardar_js(ruta, funcion, x):
    if not VIVA and os.path.abspath(ruta).startswith(os.path.abspath(VISOR) + os.sep): return
    x = {'ejecucion': EJECUCION, **x}
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    with open(ruta + '.tmp', 'w', encoding='utf-8') as f: f.write(f'{funcion}({json.dumps(x, ensure_ascii=False, separators=(",", ":"))})')
    for i in range(10):
        try: return os.replace(ruta + '.tmp', ruta)
        except PermissionError:                           # el navegador lo está leyendo en ese instante
            if i == 9: raise
            time.sleep(.2)

# ======================================================================= la hoja: se guarda mientras el PDF existe
def hojas(D):
    """Imagen de cada hoja y lugar de cada palabra del archivo. Lo llama el programa que está leyendo, antes de que se borre el PDF."""
    import cv2, pypdfium2
    d = os.path.join(VISOR, 'hojas', D['documento'])
    if not VIVA or os.path.exists(os.path.join(d, 'hojas.json')): return
    os.makedirs(d, exist_ok=True); pdf = pypdfium2.PdfDocument(D['pdf']); H = []
    for i, (g, letras) in enumerate(zip(D['imgs'], D['letras'])):
        pg = D['plumber'].pages[i]; vis = {id(pg.chars[v[0]]) for v in letras}; img = pdf[i].render(scale=E).to_numpy()[:, :, :3] if pg.chars else g      # sin texto propio: la hoja ya enderezada, para que las marcas caigan en su lugar
        for x0, y0, x1, y1 in D.get('claras', [()] * (i + 1))[i]: img = img.copy(); img[y0:y1, x0:x1] = g[y0:y1, x0:x1, None]      # la letra casi blanca se muestra con más contraste
        cv2.imwrite(os.path.join(d, f'{i + 1}.jpg'), cv2.resize(img, None, fx=.5, fy=.5, interpolation=cv2.INTER_AREA), [cv2.IMWRITE_JPEG_QUALITY, 82])
        P = pg.filter(lambda o: o['object_type'] != 'char' or id(o) in vis).extract_words(keep_blank_chars=False) if vis else []
        H.append({'w': g.shape[1], 'h': g.shape[0], 'palabras': [[p['text'], *(round(p[k] * E) for k in ('x0', 'top', 'x1', 'bottom'))] for p in P]})
    json.dump(H, open(os.path.join(d, 'hojas.json'), 'w', encoding='utf-8'), ensure_ascii=False)

# ======================================================================= un resultado: quién leyó cada palabra y dónde está
def palabras(t): return re.sub('[ﬀ-ﬆ]', lambda m: {'ﬁ': 'fi', 'ﬂ': 'fl', 'ﬀ': 'ff', 'ﬃ': 'ffi', 'ﬄ': 'ffl'}.get(m.group(), m.group()), t).replace('⛝', '☒').split()

def casar(A, B): return difflib.SequenceMatcher(None, A, B, autojunk=False).get_opcodes()

def por_letras(final, sal, fuentes):
    """Lugar de las palabras que ninguna fuente trae iguales: cuando el archivo las trae pegadas o un lector cambió un signo, se ubican por sus letras.
    Manda la caja de un lector si reconoce casi toda la palabra; si no, el pedazo que le toca del trozo del archivo."""
    res = [None] * len(final)
    if all(sal): return res
    letras = [(x, i) for i, p in enumerate(final) for x in ''.join(p.split())]; mejor = [0.] * len(final)
    for f in fuentes:
        L = [(x, (k[0] + (k[2] - k[0]) * n / len(w), k[1], k[0] + (k[2] - k[0]) * (n + 1) / len(w), k[3])) for p, k in f for w in [''.join(' '.join(palabras(p)).split())] for n, x in enumerate(w)]; toca = {}
        for o, i1, i2, j1, j2 in casar([x for x, _ in letras], [x for x, _ in L]):
            if o == 'equal':
                for d in range(i2 - i1): toca.setdefault(letras[i1 + d][1], []).append(L[j1 + d][1])
        for i, K in toca.items():
            if sal[i]: continue
            y = max({k[1::2] for k in K}, key=lambda r: sum(k[1::2] == r for k in K)); K = [k for k in K if min(k[3], y[1]) - max(k[1], y[0]) > .5 * (y[1] - y[0])]; parte = len(K) / max(len(''.join(final[i].split())), 1)      # solo lo que está en el mismo renglón
            nota = parte + (.25 if f is not fuentes[0] and parte >= .8 else 0)
            if parte >= .5 and nota > mejor[i]: mejor[i] = nota; res[i] = [round(v) for v in (min(k[0] for k in K), min(k[1] for k in K), max(k[2] for k in K), max(k[3] for k in K))]
    return res

def lugares(c, final, archivo):
    """Lugar en la hoja de cada palabra final: primero las del archivo, después las cajas de los lectores de letra."""
    x, y, w, h = c['rect']; m = c.get('margen', 0); fuentes = [[(p[0], p[1:]) for p in archivo if x <= (p[1] + p[3]) / 2 <= x + w and y <= (p[2] + p[4]) / 2 <= y + h]]; por = {}
    for x0, y0, x1, y1, texto, lector in c.get('cajas', []):
        i = 0; largo = max(len(texto), 1); lista = por.setdefault(lector, [])
        for p in re.finditer(r'\S+', texto): lista.append((p.group(), [round(v) for v in (x + m + x0 + (x1 - x0) * p.start() / largo, y + m + y0, x + m + x0 + (x1 - x0) * p.end() / largo, y + m + y1)]))
    fuentes = [f for f in fuentes + sorted(por.values(), key=len, reverse=True) if f]; sal = [None] * len(final); cerca = [None] * len(final)
    for f in fuentes:
        for o, i1, i2, j1, j2 in casar(final, [' '.join(palabras(p)) for p, _ in f]):
            for i in range(i1, i2):
                if o == 'equal': sal[i] = sal[i] or f[j1 + i - i1][1]
                elif o == 'replace': cerca[i] = cerca[i] or f[j1 + (i - i1) * (j2 - j1) // (i2 - i1)][1]
    return [a or b or c for a, b, c in zip(sal, por_letras(final, sal, fuentes), cerca)]

def cuadro(c, archivo):
    if c['blanco']: return {'id': c['id'], 'pag': c['pag'], 'tipo': c['tipo'], 'blanco': 1, 'p': [], 'v': []}
    T = c['tramos']; final, estado, tramo, versiones = [], [], [], []
    for n, t in enumerate(T):
        ps = ['[NO', 'LEÍDO]'] if t['estado'] == 'no_leido' else palabras(t['texto']); final += ps; estado += [t['estado']] * len(ps); tramo += [n] * len(ps)
        versiones.append([[v, [NUM[l] for l in ls if l in NUM]] for v, ls in t['votos'].items()] if len(t['votos']) > 1 else 0)
    if c['tipo'] == 'casilla':
        x, y, *_ = c['rect']; m = c.get('margen', 0); k = c.get('caja'); quien = [{NUM[l['lector']] for l in c['lecturas'] if l['lector'] in NUM and palabras(l['texto']) == final}]
        if final and any(v == final[0] for v in c.get('trazos', {}).values()): quien[0].add(NUM['OpenCV'])
        sitio = [[x + m + k[0], y + m + k[1], x + m + k[0] + k[2], y + m + k[1] + k[3]] if k else c['rect'][:2] + [x + c['rect'][2], y + c['rect'][3]]] * len(final); quien *= len(final)
    else:
        sitio, quien = lugares(c, final, archivo), [set() for _ in final]
        for l in c['lecturas']:
            if l['lector'] not in NUM: continue
            for o, i1, i2, *_ in casar(final, palabras(l['texto'])):
                if o == 'equal':
                    for i in range(i1, i2): quien[i].add(NUM[l['lector']])
        if any(l['lector'] == 'pdfplumber' for l in c['lecturas']) and not any(l['lector'] == 'pypdfium2' for l in c['lecturas']):
            for q in quien:                                                        # pypdfium2 solo deja lectura aparte cuando difiere: si no, leyó lo mismo
                if NUM['pdfplumber'] in q: q.add(NUM['pypdfium2'])
    saltos, i = set(), 0
    for r in (c.get('final') or '').split('\n'):
        saltos.add(i); i += len(palabras(r))
    if i != len(final): saltos = set()
    return {'id': c['id'], 'pag': c['pag'], 'tipo': c['tipo'], 'r': [t.get('por', '') for t in T], 'p': [[f, e, s, sorted(q), t, int(i > 0 and i in saltos)] for i, (f, e, s, q, t) in enumerate(zip(final, estado, sitio, quien, tramo))], 'v': versiones}

def agregar(ruta, n, nombre, lote):
    """Pasa un documento al visor: el resultado cerrado si ya existe y, si no, lo leído hasta ahora."""
    doc = os.path.basename(ruta); f = next((x for x in ('final.json', 'expediente.json', 'fallo.json') if os.path.exists(os.path.join(ruta, x))), None)
    if not f: return
    D = json.load(open(os.path.join(ruta, f), encoding='utf-8')); archivo = f'{lote}_{n}_{doc}.js'
    ficha = {'lote': str(lote), 'n': n, 'nombre': nombre, 'doc': doc, 'archivo': archivo, 'estado': {'final.json': 'cerrado', 'expediente.json': 'leído', 'fallo.json': 'señalado'}[f], 'marca': time.time()}
    if f == 'fallo.json': ficha['error'] = D['error']; cuadros, H = [], []
    else:
        h = os.path.join(VISOR, 'hojas', doc, 'hojas.json'); H = json.load(open(h, encoding='utf-8')) if os.path.exists(h) else []
        if f == 'expediente.json' and D['indices']: n_ = list(D['indices'])[-1]; ficha['estado'] = f'espera a {n_}' if D['indices'][n_] else 'leído sin dudas, falta cerrar'
        cuadros = [cuadro(c, H[c['pag']]['palabras'] if c['pag'] < len(H) else []) for c in D['cuadros']]; ficha['segundos'] = D['uso'].get('total_segundos')
        r = os.path.join(ruta, 'resumen.json')
        if f == 'final.json' and os.path.exists(r): s = json.load(open(r, encoding='utf-8')); q = len(s.get('por_aclarar', [])); ficha['base'] = s.get('base'); ficha['estado'] += f' · {q} por aclarar' if q else ''
    P = [p for q in cuadros for p in q['p']]; uso = {} if f == 'fallo.json' else D['uso']
    ficha['aparte'] = {k: (uso.get(k) or {}).get('segundos') for k in ('img2table', 'programa')}
    ficha['resumen'] = {'palabras': len(P), 'cuadros': len(cuadros), 'dudas': 0 if f == 'fallo.json' else len({v[0] for x in D['indices'].values() for v in x.values() if v[1] != 'examen'}),
                        'duda': sum(p[1] not in ('confirmado', 'resuelto', 'no_leido') for p in P), 'sin_leer': sum(t['estado'] == 'no_leido' for q in ([] if f == 'fallo.json' else D['cuadros']) for t in q['tramos'] or []),
                        'herramientas': [[sum(i in p[3] for p in P), uso.get(n, {}).get('segundos') if isinstance(uso.get(n), dict) else None, len(uso.get(n, {}).get('fallos', [])) if isinstance(uso.get(n), dict) else 0] for i, (n, _) in enumerate(HERRAMIENTAS)]}
    guardar_js(os.path.join(VISOR, 'datos', archivo), 'visorDatos', {'ficha': ficha, 'hojas': [[x['w'], x['h']] for x in H], 'cuadros': cuadros}); indice(); avance_guardado(n)

def nombre_de(n): return re.search(r"^NOMBRE = '(.*)'$", open(os.path.join(AQUI, f'{ejecucion.PROGRAMAS[n]}.py'), encoding='utf-8').read(), re.M).group(1)

def indice():
    os.makedirs(BASE, exist_ok=True); guardar_js(os.path.join(BASE, 'ejecuciones.js'), 'visorEjecuciones', {'actual': EJECUCION, 'lista': [{k: v for k, v in f.items() if k not in ('programas', 'esquema')} for f in ejecucion.lista()]})
    with open(os.path.join(BASE, 'visor.html'), 'w', encoding='utf-8') as s: s.write(PAGINA)
    if not VIVA: return
    F = []
    for f in sorted(glob.glob(os.path.join(VISOR, 'datos', '*.js'))):
        t = open(f, encoding='utf-8').read(); F.append(json.loads(t[t.index('(') + 1:-1])['ficha'])
    db = sqlite3.connect(':memory:'); db.executescript(open(ESQUEMA, encoding='utf-8').read())
    guardar_js(os.path.join(VISOR, 'indice.js'), 'visorIndice', {'fichas': F, 'numeros': NUMEROS, 'nombres': [nombre_de(n) for n in NUMEROS], 'cabeceras': db.execute('SELECT numero_cabecera, cabecera FROM cabeceras ORDER BY 1').fetchall(),
                                                                'opciones': {f'{a}.{b}': c for a, b, c in db.execute('SELECT * FROM opciones')}, 'herramientas': HERRAMIENTAS}); db.close()
    for n in NUMEROS:
        if not os.path.exists(os.path.join(VISOR, 'avance', f'{n}.js')): avance_guardado(n)

# ======================================================================= avance de cada combinación
def anota_avance(n, **x):
    """Una escritura corta, sin esperas: si el navegador tiene el archivo abierto, se anota en la vuelta siguiente."""
    if not VIVA: return
    r = os.path.join(VISOR, 'avance', f'{n}.js')
    try:
        os.makedirs(os.path.dirname(r), exist_ok=True)
        with open(r + '.tmp', 'w', encoding='utf-8') as f: f.write(f'visorAvance({json.dumps({"ejecucion": EJECUCION, "n": n, "hora": time.time(), **x}, ensure_ascii=False)})')
        os.replace(r + '.tmp', r)
    except OSError: pass

def total_lote(lote):
    r = os.path.join(RAIZ, 'paquete', 'lotes', f'lote_{lote}.csv')
    return sum(1 for f in csv.reader(open(r, encoding='utf-8-sig')) if f) - 1 if os.path.exists(r) else 0

def cuenta(n, lote):
    """Documentos leídos, terminados, aceptados por la base y sesiones respondidas, según lo que ya está guardado."""
    def hay(d, *p): return os.path.exists(os.path.join(d, *p))
    def acepto(d): return json.load(open(os.path.join(d, 'resumen.json'), encoding='utf-8')).get('base') == 'cerrado'
    L = glob.glob(os.path.join(SALIDA, f'combinacion_{n}', f'lote_{lote}', '*', '')); malos = sum(hay(d, 'fallo.json') and not hay(d, 'expediente.json') for d in L); H = lambda C, f: sum(hay(d, c, f) for d in L for c in C)
    return {'carpetas': len(L), 'leidos': sum(hay(d, 'expediente.json') for d in L) + malos, 'cerrados': sum(hay(d, 'resumen.json') for d in L) + malos, 'base': sum(hay(d, 'resumen.json') and acepto(d) for d in L),
            'dudas': H(JUZGAN, 'instruccion.txt'), 'respondidas': H(JUZGAN, 'respuesta.json'), 'alistados': sum(hay(d, 'lectura.json') for d in L), 'por_leer': H(LEEN, 'instruccion.txt'), 'leidas': H(LEEN, 'respuesta.json')}

def avance_guardado(n):
    """El avance que se deduce de las carpetas, para cuando la combinación no está leyendo. Las sesiones que leen valen el primer 10 %; las dudas y el cierre, el último 10 %."""
    lotes = sorted((os.path.basename(d.rstrip('\\/')).split('_', 1)[1] for d in glob.glob(os.path.join(SALIDA, f'combinacion_{n}', 'lote_*', ''))))
    if not lotes: return anota_avance(n, texto='En espera', etapa='', por=0)
    lote = lotes[-1]; q = cuenta(n, lote); N = max(total_lote(lote), q['carpetas']); por = (10 * q['leidas'] / q['por_leer'] if q['por_leer'] else 0) + (80 * q['leidos'] + 10 * q['cerrados']) / N
    if q['cerrados'] >= N: return anota_avance(n, texto=f'{N} de {N} PDF terminados', etapa=f'La base aceptó {q["base"]} de {N}', por=100)
    if q['alistados'] and not q['leidos'] and q['alistados'] < N: return anota_avance(n, texto=f'PDF {q["alistados"] + 1} de {N}', etapa='Preparando las hojas de lectura', por=por, viva=1)
    if q['leidas'] < q['por_leer']: return anota_avance(n, texto=f'{q["leidas"]} de {q["por_leer"]} sesiones de lectura', etapa='Etapa 4 de 10: leen Haiku o Sonnet, antes que los demás', por=por, viva=1)
    if q['leidos'] < N: return anota_avance(n, texto=f'PDF {q["leidos"] + 1} de {N}', etapa='Leyendo', por=por, viva=1)
    if q['respondidas'] < q['dudas']: return anota_avance(n, texto=f'{N} de {N} PDF leídos', etapa=f'Etapa 8 de 10: {q["respondidas"]} de {q["dudas"]} sesiones de dudas respondidas', por=por, viva=1)
    anota_avance(n, texto=f'{q["cerrados"]} de {N} PDF terminados', etapa='Etapa 10 de 10: cierre y registro', por=por, viva=1)

def seguir(m):
    """Anota en qué etapa va el programa que está leyendo. Solo mira: llama a cada función tal como es y nada de aquí puede detenerla."""
    if not all(hasattr(m, x) for x in ('NUMERO', 'Turno', 'abrir', 'juzgar')) or getattr(m, '_seguido', 0): return
    m._seguido = 1; S = {'etapa': 0, 'cal': 0, 'fin': 0, 'juez': ''}
    PESO = lambda n: 0 if n in m.SESIONES else 1                                   # Haiku y Sonnet ya leyeron en su sesión: aquí no tardan
    def anotar(etapa, que, frac, ya=False):
        S['etapa'] = etapa
        if ya or time.time() - S['fin'] > 1:
            S['fin'] = time.time(); antes = getattr(m, 'PREPARANDO', False); ini = S['ini']
            anota_avance(m.NUMERO, texto=f'PDF {S["i"]} de {S["N"]}', etapa=('Preparando las hojas de lectura: ' if antes else f'Etapa {etapa} de 10: ') + que, por=0 if antes else ini + 80 * (S['i'] - 1 + frac) / S['N'], viva=1)
    def antes(nombre, donde=m):
        def poner(aviso):
            f = getattr(donde, nombre)
            @functools.wraps(f)
            def g(*a, **k):
                try: aviso(*a, **k)
                except Exception: pass
                return f(*a, **k)
            setattr(donde, nombre, g)
        return poner
    def empieza(D, *_):
        L = sorted(glob.glob(os.path.join(os.path.dirname(D['pdf']), '*.pdf')), reverse=True); S.update(juez='', textos=0, i=[os.path.basename(x) for x in L].index(os.path.basename(D['pdf'])) + 1, N=len(L), cal=0, ini=10)
        anotar(1, 'abrir', 0, True)
    for x in ('abrir', 'retomar'):
        if hasattr(m, x): antes(x)(empieza)
    @antes('ubicar_cuadros')
    def _(D): anotar(2, 'ubicar los cuadros', .01, True)
    @antes('leer_documento')
    def _(D):
        S['faltan'] = {}; S['hechos'] = {}
        for c in D['cuadros']:
            if c['blanco']: continue
            for n in m.leen(c): S['faltan'][n] = S['faltan'].get(n, 0) + 1
        anotar(3, 'calibrar', .03, True)
    @antes('afinar')
    def _(D): anotar(6, 'afinar', .82, True)
    @antes('juzgar')
    def _(D, c, juez, entero=False):
        nuevo = juez != S['juez']; S['juez'] = juez; S['juzgados'] = 1 if nuevo else S['juzgados'] + 1; anotar(7, f'juzga {juez}, duda {S["juzgados"]}', .85, True)
    @antes('hojas_dudas')
    def _(D, ruta, quien): anotar(8, f'preparar las dudas para {quien}', .98, True)
    @antes('leer', m.Turno)
    def _(s, *a, **k):
        if S['etapa'] == 7 and S['cal']: S['textos'] = S.get('textos', 0) + 1; return anotar(7, f'calibrar {s.nombre} antes de juzgar, lectura {S["textos"]}', .85)
        if S['cal'] or S['etapa'] not in (3, 4): return
        n = s.nombre; h = S['hechos']; h[n] = h.get(n, 0) + 1; F = S['faltan']; T = sum(PESO(x) * v for x, v in F.items()) or 1
        anotar(4, f'lee {n}, cuadro {min(h[n], F.get(n, h[n]))} de {F.get(n, h[n])}', .06 + .76 * min(sum(PESO(x) * v for x, v in h.items()) / T, 1), h[n] == 1)
    cal = m.calibrar
    def calibrar(D, nombre):
        S['cal'] += 1
        try:
            try:
                nueva = nombre not in D['turnos'] or not D['turnos'][nombre].ajuste
                if S['etapa'] == 3: anotar(3, f'calibrar {nombre}', .04, nueva)
                elif nueva: anotar(7, f'calibrar {nombre} antes de juzgar', .85, True)
            except Exception: pass
            return cal(D, nombre)
        finally: S['cal'] -= 1
    m.calibrar = calibrar

# ======================================================================= la página
PAGINA = r'''<!DOCTYPE html>
<html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Visor de transcripciones</title>
<style>
:root{--fondo:#191918;--panel:#232321;--borde:#3a3a37;--texto:#ecebe6;--suave:#a5a39b;--activo:#7ab8ef;color-scheme:dark}
*{box-sizing:border-box}[hidden]{display:none!important}
body{margin:0;height:100vh;display:flex;flex-direction:column;background:var(--fondo);color:var(--texto);font:15px/1.5 "Segoe UI",system-ui,sans-serif}
header{padding:10px 16px;border-bottom:1px solid var(--borde);display:grid;gap:8px}
.fila{display:flex;flex-wrap:wrap;gap:6px 8px;align-items:center}
.nombre{color:var(--suave);min-width:104px}.larga{flex-wrap:nowrap;align-items:flex-start}.larga .nombre{padding-top:5px}
button,select{font:inherit;color:inherit;background:var(--panel);border:1px solid var(--borde);border-radius:6px;padding:4px 11px;cursor:pointer}
button:disabled{opacity:.35;cursor:default}
button[aria-pressed=true]{background:var(--activo);border-color:var(--activo);color:#10202e}
button:focus-visible,select:focus-visible{outline:2px solid var(--activo);outline-offset:2px}
.h{display:inline-flex;align-items:center;gap:7px}.h i{width:12px;height:12px;border-radius:3px;background:var(--c)}
.h[aria-pressed=true]{background:var(--panel);border-color:var(--c);color:inherit}.h[aria-pressed=false]{opacity:.5}.h small{color:var(--suave);font-variant-numeric:tabular-nums}
main{flex:1;min-height:0;display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr)}
section{overflow:auto;padding:16px}section+section{border-left:1px solid var(--borde)}
#texto h2{font-size:15px;font-weight:600;margin:20px 0 4px;color:var(--activo)}#texto h2:first-child{margin-top:0}
.cuadro{margin:0 0 8px;padding-left:12px;border-left:2px solid var(--borde);overflow-wrap:anywhere;line-height:2.1}
.vacio{color:var(--suave)}
#sinDatos{background:#5a2320;border-radius:6px;padding:7px 12px}
.w{border-radius:2px;cursor:pointer;background-repeat:no-repeat}
.w.duda{outline:1px dotted #f2c14e;outline-offset:1px}.w.falta{color:#ff8d85}
.w.aqui{outline:2px solid var(--activo);outline-offset:1px}
#hoja{position:relative;background:#fff;max-width:1000px;margin:12px auto 0}#hoja img{display:block;width:100%;filter:grayscale(1)}
#hoja .w{position:absolute;background-repeat:no-repeat}
#hoja .falta{border:1px dashed #d9342b}
#detalle{border-top:1px solid var(--borde);background:var(--panel);padding:7px 16px;min-height:38px;max-height:120px;overflow:auto}
#combis{display:grid;gap:6px}#combis button{text-align:left;padding:6px 10px;line-height:1.3}#combis small{display:block;opacity:.75;font-size:12.5px}
#resumen{flex:1}#resumen h1{font-size:20px;margin:0 0 4px}#resumen h2{font-size:15px;margin:24px 0 6px;color:var(--activo)}
table{border-collapse:collapse;width:100%;max-width:1100px}th,td{text-align:left;padding:6px 12px 6px 0;border-bottom:1px solid var(--borde);vertical-align:top}th{color:var(--suave);font-weight:400}.n{text-align:right;font-variant-numeric:tabular-nums}
#combis .barra{display:block;height:5px;border-radius:3px;background:#0005;margin:5px 0 3px;overflow:hidden}.barra b{display:block;height:100%;background:#4cc38a;width:0}button[aria-pressed=true] .barra b{background:#0d6b41}#combis small:empty{display:none}
td i{display:inline-block;width:12px;height:12px;border-radius:3px;background:var(--c);margin-right:8px}
@media(max-width:800px){#combis{grid-template-columns:repeat(2,minmax(0,1fr))}#resumen{overflow-x:auto}body{height:auto}main{display:block}section{overflow:visible}section+section{border-left:0;border-top:1px solid var(--borde)}#detalle{position:sticky;bottom:0}}
</style></head><body>
<header>
<div class="fila"><label class="nombre" for="ejec">Ejecución</label><select id="ejec"></select><span id="motivo" class="vacio"></span></div>
<div id="sinDatos" role="alert" hidden>Esta página dejó de recibir datos: lo que se ve es viejo y no va a avanzar.</div>
<div id="combis"></div>
<div class="fila"><button id="verResumen">Resumen</button><label class="nombre" for="doc" style="min-width:0">Documento</label><select id="doc"></select><span id="estado" class="vacio" role="status"></span></div>
<div class="fila larga" id="filaHerr" hidden><span class="nombre">Herramientas</span><button id="todas">Todas</button><span class="fila" id="herr"></span></div>
</header>
<section id="resumen" aria-label="Resumen de la combinación"></section>
<main hidden><section id="texto" aria-label="Texto obtenido"></section><section aria-label="Hoja original"><div class="fila" id="paginas"></div><div id="hoja"></div></section></main>
<div id="detalle" hidden></div>
<script>
let I=null,D=null,doc=null,[EJ,combi]=(h=>[h[0]||null,+h[1]||null])(decodeURIComponent(location.hash.slice(1)).split('/')),EJS=null,pag=0,on=null,cargado='';const $=i=>document.getElementById(i),crea=(e,c,t)=>{const x=document.createElement(e);if(c)x.className=c;if(t!==undefined)x.textContent=t;return x};
const H=()=>I.herramientas,NUM=()=>I.numeros||I.nombres.map((_,i)=>i+1),dudas=f=>f.resumen.dudas??f.resumen.haiku,clave=f=>f.lote+'|'+f.doc;
function pide(ruta,fin){const s=document.createElement('script');s.src=(ruta==='ejecuciones.js'?'':`ejecuciones/${EJ}/visor/`)+ruta+'?t='+Date.now();s.onload=s.onerror=e=>{s.remove();if(ruta==='ejecuciones.js')$('sinDatos').hidden=e.type!=='error';fin&&fin()};document.head.append(s)}
function abrirEj(id){if(id===EJ&&I)return;EJ=id;I=D=doc=null;on=null;cargado='';for(const o of [A,U,M])for(const k in o)delete o[k];$('combis').replaceChildren();$('resumen').replaceChildren();pide('indice.js')}
function visorEjecuciones(x){const t=JSON.stringify(x);if(EJS===t)return;const primera=!EJS;EJS=t;const L=x.lista,s=$('ejec');if(!L.some(e=>e.id===EJ))EJ=x.actual||null;
  s.replaceChildren(...L.map(e=>{const o=crea('option','',`${e.inicio} · ${e.estado}`);o.value=e.id;return o}));s.disabled=!L.length;s.value=EJ||'';const e=L.find(e=>e.id===EJ);$('motivo').textContent=e?e.motivo+(e.nota?' · '+e.nota:''):'Todavía no hay ejecuciones guardadas.'}
function visorIndice(x){if(x.ejecucion!==EJ)return;const antes=I&&JSON.stringify(I.fichas);I=x;on??=new Set(H().map((_,i)=>i));if(antes===JSON.stringify(x.fichas))return;elegir()}
const seg=s=>s==null?'—':s<90?Math.round(s)+' s':s<5400?(s/60).toFixed(1)+' min':(s/3600).toFixed(1)+' h',suma=(l,f)=>l.reduce((a,x)=>a+(f(x)||0),0),propias=n=>I.fichas.filter(f=>f.n===n);
function elegir(){combi=NUM().includes(combi)?combi:(I.fichas[0]?.n||NUM()[0]);const mias=propias(combi);if(doc&&!mias.some(f=>clave(f)===doc))doc=null;
  $('combis').style.gridTemplateColumns=innerWidth>800?`repeat(${NUM().length},minmax(0,1fr))`:'';$('combis').replaceChildren(...I.nombres.map((nombre,i)=>{const n=NUM()[i],b=crea('button','','Combinación '+n);b.title=nombre;const barra=crea('span','barra');barra.append(crea('b'));b.append(crea('small','',nombre),barra,crea('small','av'),crea('small','et'));b.setAttribute('aria-pressed',n===combi);b.onclick=()=>{combi=n;history.replaceState(null,'',`#${EJ}/${n}`);elegir()};return b}));avances();
  const s=$('doc'),ops=[crea('option','','elegir…'),...mias.map(f=>{const o=crea('option','',`Lote ${f.lote} · ${f.doc.split('_')[0]}`);o.value=clave(f);return o})];ops[0].value='';if(document.activeElement!==s||s.options.length!==ops.length)s.replaceChildren(...ops);s.value=doc||'';s.disabled=!mias.length;
  $('verResumen').setAttribute('aria-pressed',!doc);$('resumen').hidden=!!doc;document.querySelector('main').hidden=$('detalle').hidden=$('filaHerr').hidden=!doc;
  if(!doc){$('estado').textContent='';resumen(mias);return}
  if(!$('detalle').textContent)detalle();const f=mias.find(f=>clave(f)===doc);$('estado').textContent=`${f.estado}${f.base&&f.base!=='cerrado'?' · '+f.base:''}${f.error?' · '+f.error:''}${f.segundos?` · ${seg(f.segundos)}`:''}`;
  if(cargado!==f.archivo+f.marca)pide('datos/'+encodeURIComponent(f.archivo),()=>{cargado=f.archivo+f.marca})}
function tabla(cab,filas){const t=crea('table'),h=crea('tr');cab.forEach((c,i)=>h.append(crea('th',i&&c[0]!=='·'?'n':'',c.replace('·',''))));t.append(h);filas.forEach(f=>{const r=crea('tr');f.forEach((v,i)=>{const d=crea('td',i&&cab[i][0]!=='·'?'n':'');d.append(v);r.append(d)});t.append(r)});return t}
function resumen(F){const R=$('resumen'),sal=[crea('h1','',`Combinación ${combi}: ${I.nombres[NUM().indexOf(combi)]}`)];
  if(!F.length){R.replaceChildren(...sal,crea('p','vacio','Todavía no hay resultados de esta combinación. Se llena sola cuando termine de leer un documento.'),Object.assign(crea('div'),{id:'medicion'}),Object.assign(crea('div'),{id:'consumo'}));medicion();consumo();return}
  for(const l of [...new Set(F.map(f=>f.lote))]){const L=F.filter(f=>f.lote===l),bien=L.filter(f=>!f.error);
    sal.push(crea('h2','',`Lote ${l}`),crea('p','',`${L.length} documentos · ${seg(suma(bien,f=>f.segundos))} de lectura · ${suma(bien,f=>f.resumen.palabras)} palabras · ${suma(bien,dudas)} cuadros con dudas para otra sesión`+(L.some(f=>f.base)?` · la base aceptó ${L.filter(f=>f.base==='cerrado').length} de ${L.length}`:'')),
      tabla(['Documento','·Estado','Tiempo','Palabras','Cuadros con dudas','Palabras en duda','Partes sin leer'],L.map(f=>{const b=crea('button','',f.doc.split('_')[0]);b.onclick=()=>{doc=clave(f);elegir()};return [b,f.error||(f.base&&f.base!=='cerrado'?f.base:f.estado),seg(f.segundos),...(f.error?['—','—','—','—']:[f.resumen.palabras,dudas(f),f.resumen.duda,f.resumen.sin_leer].map(String))]})),
      crea('h2','',`Herramientas en el lote ${l}`),tabla(['Herramienta','Coinciden con el texto final','Tiempo','Fallos'],H().map(([n,c],i)=>{const q=suma(bien,f=>f.resumen.herramientas[i][0]);if(!q&&!bien.some(f=>f.resumen.herramientas[i][1]!=null))return;const e=crea('span');e.style.setProperty('--c',c);e.append(crea('i'),n);const t=bien.some(f=>f.resumen.herramientas[i][1]!=null);
        return [e,q+' de '+suma(bien,f=>f.resumen.palabras),t?seg(suma(bien,f=>f.resumen.herramientas[i][1])):'—',String(suma(bien,f=>f.resumen.herramientas[i][2]))]}).filter(Boolean).concat([['img2table','img2table (ubica cuadros)'],['programa','El programa (comparar, decidir y controlar)']].filter(([k])=>bien.some(f=>f.aparte&&f.aparte[k]!=null)).map(([k,n])=>[n,'no lee',seg(suma(bien,f=>f.aparte&&f.aparte[k])),'0']))),crea('p','vacio','Coincidir con el texto final no es acertar: los aciertos reales están abajo. El tiempo de Haiku y el de Sonnet son los de sus sesiones y no entran en el tiempo de lectura del computador. Las herramientas que solo juzgan leen únicamente lo dudoso; por eso cubren menos palabras.'))}
  const w=crea('div'),u=crea('div');w.id='medicion';u.id='consumo';R.replaceChildren(...sal,w,u);medicion();consumo()}
const A={};function visorAvance(x){if(x.ejecucion!==EJ)return;A[x.n]=x;avances()}
function avances(){if(!I)return;[...$('combis').children].forEach((b,i)=>{const a=A[NUM()[i]];if(!a)return;const min=Math.floor((Date.now()/1000-a.hora)/60);b.querySelector('.barra b').style.width=a.por+'%';
  b.querySelector('.av').textContent=a.texto+(a.texto==='En espera'?'':` · ${a.por<100?Math.floor(a.por*10)/10:100} %`);b.querySelector('.et').textContent=a.etapa+(a.viva&&min>=5?` · sin cambios hace ${min} min`:'')})}
const U={};function visorConsumo(x){if(x.ejecucion!==EJ)return;const v=U[x.n];U[x.n]=x;if(I&&!doc&&x.n===combi&&(!v||v.hora!==x.hora))consumo()}
function consumo(){const R=$('consumo'),x=U[combi];if(!R)return;if(!x){R.replaceChildren();return}const p=v=>Math.round(v)+' %',g=v=>v.toFixed(1)+' GB',vivo=Date.now()/1000-x.hora<60;
  const mal=[x.lleno>=1&&`procesador lleno el ${p(x.lleno)} del tiempo`,x.poca>=1&&`menos de 1 GB de memoria libre el ${p(x.poca)} del tiempo`,x.pagina>=1&&`Windows usó el disco como memoria el ${p(x.pagina)} del tiempo`].filter(Boolean);
  R.replaceChildren(crea('h2','',`Consumo del computador en el lote ${x.lote}`),crea('p','',(vivo?`Ahora: procesador ${p(x.ahora.procesador)}, memoria libre ${g(x.ahora.libre)}, disco ${p(x.ahora.disco)}. `:'')+`En ${seg(x.seg)} medidos: procesador ${p(x.cpu)} en promedio y ${p(x.cpu_max)} como máximo; memoria libre mínima ${g(x.libre_min)} de ${g(x.ram)}; disco ${p(x.disco)}.`),
    crea('p','',mal.length?'Saturación: '+mal.join('; ')+'.':'Sin saturación del computador hasta ahora.'),
    tabla(['·Mientras trabaja','Tiempo medido','Procesador',`Hilos ocupados de ${x.hilos}`,'Memoria que ocupa','Memoria libre mínima','Disco','·Qué la limita'],x.filas.map(f=>[f.n,seg(f.seg),p(f.cpu),f.hilos.toFixed(1),g(f.gb),g(f.libre),p(f.disco),f.limite])),
    crea('p','vacio',`Otros programas del computador, ajenos a la prueba, usaron ${x.ajeno.toFixed(1)} hilos en promedio.`))}
const M={};function visorMedicion(x){if(x.ejecucion!==EJ)return;const t=JSON.stringify(x);if(M[x.n]?.t===t)return;M[x.n]={t,l:x.lotes};if(I&&!doc&&x.n===combi)medicion()}
function medicion(){const R=$('medicion'),x=M[combi];if(!R)return;if(!x){R.replaceChildren(crea('h2','','Tokens de Haiku y Sonnet'),crea('p','vacio','0 tokens: todavía no hay sesiones en esta combinación.'));return}const p=v=>v==null?'—':(100*v).toFixed(2).replace('.',',')+' %',s=String,P=t=>crea('p','vacio',t),sal=[],papel=k=>{const [a,b]=k.includes(', ')?k.split(', '):['Haiku',k];return b==='lectura'?a+', como lector':b==='dudas'?a+', en las dudas':k},rol={lee:'lector',juzga:'juez, solo lo dudoso'};
  const acierto=r=>[p(r.acierto),r.rango?`${p(r.rango[0])} a ${p(r.rango[1])}`:'faltan PDF',s(r.total),s(r.faltan),s(r.cambian),s(r.inventa)],CA=['Aciertos','Rango probable','Palabras','Faltantes','Cambiadas','Inventadas'];
  for(const m of x.l){const q=m.aciertos,h2=t=>sal.push(crea('h2','',`${t} en el lote ${m.lote}`)),hk=Object.entries(m.sesiones||m.haiku||{}),mil=v=>Math.round(v).toLocaleString('de-DE'),T=k=>suma(hk,([,h])=>h[k]);
    h2('Tokens de Haiku y Sonnet');if(!hk.length)sal.push(P('0 tokens: todavía no hay sesiones en esta combinación.'));else sal.push(crea('p','',`${mil(T('tokens'))} tokens en ${T('sesiones')} sesiones: ${mil(T('entrada'))} de entrada nueva, ${mil(T('releida'))} de entrada releída y ${mil(T('salida'))} de salida.`),
      tabla(['Modelo y papel','Sesiones','Tokens','Entrada nueva','Entrada releída','Salida','Tokens por sesión','Tiempo','Recortes','Sin leer','Sesiones rechazadas'],hk.map(([k,h])=>[papel(k),s(h.sesiones),mil(h.tokens),mil(h.entrada),mil(h.releida),mil(h.salida),mil(h.tokens/h.sesiones),seg(h.segundos),s(h.recortes),s(h.sin_leer),s(h.rechazadas)])),P('Tomado del registro de cada sesión; se actualiza al terminar cada una. La entrada releída es lo que la sesión vuelve a consultar de su propia memoria en cada paso.'));
    if(q){const ex=Object.entries(q.examen).filter(e=>e[1]).sort((a,b)=>b[1].acierto-a[1].acierto);
      h2('Aciertos en los textos que ya se conocen');sal.push(P('El mismo examen para todas: los textos impresos del formato, comparados con los de la versión que usa cada documento. Es la forma más pareja de compararlas entre sí.'),tabla(['Herramienta',...CA],ex.map(([h,r])=>[h.includes(', ')?papel(h):h,...acierto(r)])));
      h2('Aciertos en los datos de la convocatoria');sal.push(P(`Comparados con el texto propio del PDF donde sus dos lectores coinciden, y con la revisión de una persona donde ya existe (${m.revisados} cuadros). Los jueces reciben lo más difícil: su cifra no se compara con la de los lectores.`));
      const L=q.lectura.sort((a,b)=>a.rol<b.rol?1:a.rol>b.rol?-1:b.acierto-a.acierto);if(L.length)sal.push(tabla(['Herramienta','·Papel',...CA],L.map(r=>[r.herramienta,rol[r.rol],...acierto(r)])));
      const F=[['Contra el texto del PDF',q.final.archivo],['Contra la revisión de una persona',q.final.revision]].filter(f=>f[1]);if(F.length){h2('Aciertos del texto final');sal.push(tabla(['·Comparado con',...CA],F.map(([t,r])=>[t,...acierto(r)])),P('La primera cifra favorece a la combinación, porque el texto del PDF también votó. La que decide es la de la revisión.'))}
      const K=[['espacios','Espacios'],['tildes','Tildes'],['mayusculas','Mayúsculas'],['signos','Signos'],['numeros','Números'],['otras letras','Otras letras']];
      if(L.length){h2('En qué fallan');sal.push(tabla(['Herramienta','·Papel',...K.map(k=>k[1])],L.map(r=>[r.herramienta,rol[r.rol],...K.map(k=>s(r[k[0]]))])))}}
    if(m.aportes){h2('Qué aporta cada una');sal.push(P('Se quita su voto y se decide otra vez con las demás lecturas guardadas. «Sostiene» son partes que sin ella quedarían sin respaldo suficiente. «Sin comprobar» son cambios que nadie ha revisado todavía.'),
      tabla(['Herramienta','Partes en que votó','Sostiene','Corrigió','Hizo daño','Cambió sin mejorar','Sin comprobar','Veces que juzgó','Dudas recibidas','Dudas resueltas'],Object.entries(m.aportes).sort((a,b)=>b[1].vota-a[1].vota).map(([h,a])=>[h,...['vota','sostiene','corrige','dana','igual_de_mal','sin_comprobar','llamada','dudas','resueltas'].map(k=>s(a[k]))])))}
    const c=m.control;h2('¿Se puede confiar en los tiempos');sal[sal.length-1].textContent+='?';
    sal.push(crea('p','',c.estable==null?`Todavía no se sabe: falta el control ${c.faltan.map(f=>f==='fin'?'del final':'del inicio').join(' y ')||''}.`:c.estable?'Sí: el computador rindió igual al empezar y al terminar.':'No: el computador no rindió igual. Los tiempos de esta combinación no se comparan con los de las demás.'));
    if(c.filas.length)sal.push(tabla(['Los mismos 10 recortes','Al inicio','Al final','Referencia','Diferencia mayor','Dio el mismo texto'],c.filas.map(f=>[f.herramienta,f.inicio==null?'—':f.inicio.toFixed(1)+' s',f.fin==null?'—':f.fin.toFixed(1)+' s',f.referencia.toFixed(1)+' s',p(f.desvio),f.igual_texto?'sí':'no'])),P('La referencia es el valor central de todas las veces que se han leído en esta ejecución. Se acepta hasta un 10 % de diferencia.'));
    if(m.tiempo)sal.push(crea('p','',`Por PDF: ${seg(m.tiempo.mediana)} en el centro, entre ${seg(m.tiempo.menor)} y ${seg(m.tiempo.mayor)}, en ${m.tiempo.documentos} documentos.`));
    if(m.alterados)for(const [d,t] of Object.entries(m.alterados))sal.push(crea('p','',`${d.split('_')[0]} no cuenta en los tiempos: ${t}.`));
    for(const e of m.sucesos)sal.push(crea('p','',`${new Date(e.hora*1000).toLocaleString('es-CO')}: ${e.detalle}${e.parada!=null?', '+seg(e.parada)+' de parada':''}.`));
    if(m.uso){h2('Consumo exacto de cada herramienta');sal.push(tabla(['Herramienta','Tiempo','Procesador','Hilos ocupados','Arranque','Recortes','Por recorte','Fallos'],Object.entries(m.uso).sort((a,b)=>b[1].segundos-a[1].segundos).map(([h,u])=>[h==='programa'?'El programa':h,seg(u.segundos),seg(u.procesador),u.segundos>=1?(u.procesador/u.segundos).toFixed(1):'—',u.arranque?seg(u.arranque):'—',u.recortes?s(u.recortes):'—',u.recortes?((u.segundos-u.arranque)/u.recortes).toFixed(2)+' s':'—',s(u.fallos)])),P('Procesador es el trabajo total sumando todos los hilos, contado por Windows, con los procesos cortos de Tesseract incluidos.'))}}
  R.replaceChildren(...sal)}
function visorDatos(x){if(x.ejecucion!==EJ)return;if(clave(x.ficha)!==doc||x.ficha.n!==combi)return;const mismo=D&&D.ficha.doc===x.ficha.doc;D=x;if(!mismo)pag=0;x.cuadros.forEach((c,i)=>c.p.forEach((p,j)=>p.k=i+'_'+j));pintar()}
function franjas(e,q,uno){const v=q.filter(i=>on.has(i));e.classList.toggle('falta',!v.length);if(!v.length){e.style.background='';return}
  if(uno){e.style.background=H()[v[0]][1]+'47';e.style.boxShadow='inset 0 0 0 1px '+H()[v[0]][1];return}
  e.style.boxShadow='';e.style.backgroundImage=v.map(i=>`linear-gradient(${H()[i][1]},${H()[i][1]})`).join();e.style.backgroundSize='100% 2px';e.style.backgroundPosition=v.map((_,k)=>`0 calc(100% - ${k*3}px)`).join();return v.length}
function palabra(p,enHoja){const e=crea('span','w',enHoja?undefined:p[0]);e.dataset.k=p.k;const n=franjas(e,p[3],on.size===1);if(!enHoja){if(n)e.style.paddingBottom=n*3+1+'px';if(!['confirmado','resuelto'].includes(p[1]))e.classList.add('duda')}return e}
function pintar(){const porId=Object.fromEntries(D.cuadros.map(c=>[c.id,c])),T=$('texto'),sub=T.scrollTop,sal=[],usados=new Set();
  const poner=(caja,c)=>{usados.add(c.id);if(c.blanco){caja.append(crea('span','vacio','(en blanco)'));return}if(!c.p.length)caja.append(crea('span','vacio','(sin texto leído)'));c.p.forEach((p,i)=>{if(p[5])caja.append(crea('br'));else if(i)caja.append(' ');caja.append(palabra(p))})};
  const titulo=t=>{const h=crea('h2','',t);sal.push(h);return h},bloque=(c,antes)=>{const b=crea('div','cuadro');if(antes)b.append(crea('span','vacio',antes+' '));poner(b,c);sal.push(b);return b};
  const suelto=(re,t)=>{const l=D.cuadros.filter(c=>re.test(c.id)&&!usados.has(c.id));if(l.length){titulo(t);l.forEach(c=>bloque(c))}};
  if(D.cuadros.length){suelto(/^Encabezado/,'Encabezado');
    for(const [n,nombre] of I.cabeceras){const h=crea('h2'),cab=porId['Cabecera '+n];h.append(n+'. ');if(cab){poner(h,cab);D.cuadros.filter(c=>c.id.startsWith('Cabecera '+n+',')).forEach(c=>{h.append(' · ');poner(h,c)})}else h.append(nombre,crea('span','vacio',' (no se encontró en el documento)'));sal.push(h);
      D.cuadros.filter(c=>c.id.startsWith(n+'.')).sort((a,b)=>a.id.split('.')[1]-b.id.split('.')[1]).forEach(c=>{const b=bloque(c),o=porId['Opción '+c.id];if(o){b.append(' ');poner(b,o)}else if(c.tipo==='casilla'&&I.opciones[c.id])b.append(' ',crea('span','vacio',I.opciones[c.id]))})}
    suelto(/^Datos personales/,'Datos personales');suelto(/^Pie de/,'Pie de página');suelto(/./,'Fuera de las cabeceras de la base')}
  else sal.push(crea('p','vacio','Este documento no se pudo leer.'));
  T.replaceChildren(...sal);T.scrollTop=sub;hoja();herramientas()}
function hoja(){const n=D.hojas.length;$('paginas').replaceChildren(...D.hojas.map((_,i)=>{const b=crea('button','','Hoja '+(i+1));b.setAttribute('aria-pressed',i===pag);b.onclick=()=>{pag=i;hoja()};return b}));
  const c=$('hoja');if(!n){c.replaceChildren();return}const [w,h]=D.hojas[pag],img=crea('img');img.src=`ejecuciones/${EJ}/visor/hojas/${encodeURIComponent(D.ficha.doc)}/${pag+1}.jpg`;img.alt='Hoja '+(pag+1);img.width=w;img.height=h;img.style.height='auto';
  c.replaceChildren(img,...D.cuadros.filter(x=>x.pag===pag).flatMap(x=>x.p.filter(p=>p[2]).map(p=>{const e=palabra(p,true),[a,b,r,s]=p[2];Object.assign(e.style,{left:100*(a-4)/w+'%',top:100*(b-3)/h+'%',width:100*(r-a+8)/w+'%',height:`calc(${100*(s-b+6)/h}% + ${on.size===1?0:3}px)`});
    if(on.size>1&&!e.classList.contains('falta'))e.style.backgroundColor='#1b7f4b24';return e})))}
function herramientas(){const P=D.cuadros.flatMap(c=>c.p),usa=new Set(P.flatMap(p=>p[3]));
  $('herr').replaceChildren(...H().map(([n,c],i)=>{const b=crea('button','h');b.style.setProperty('--c',c);b.append(crea('i'),n,crea('small','',`${P.filter(p=>p[3].includes(i)).length} de ${P.length}`));b.setAttribute('aria-pressed',on.has(i));b.disabled=!usa.has(i);
    b.title='Clic: ver solo '+n+'. Ctrl + clic: sumarla o quitarla';b.onclick=e=>{if(e.ctrlKey||e.metaKey){on.has(i)?on.delete(i):on.add(i);if(!on.size)on.add(i)}else on=on.size===1&&on.has(i)?new Set(H().map((_,j)=>j)):new Set([i]);pintar()};return b}));$('todas').disabled=on.size===H().length}
function detalle(k){const d=$('detalle');if(!k){d.textContent='Pasa el cursor por una palabra para ver quién la leyó y qué leyeron las demás. Haz clic en una herramienta para ver solo la suya.';d.className='vacio';return}
  const [i,j]=k.split('_'),c=D.cuadros[i],p=c.p[j],v=c.v[p[4]],nom=l=>l.map(x=>H()[x][0]).join(', ')||'ninguna sola';d.className='';d.replaceChildren(crea('b','',p[0]),` · cuadro ${c.id} · la leyeron: ${p[3].length?nom(p[3]):'ninguna herramienta por sí sola'} · ${({confirmado:'confirmada',resuelto:'resuelta entre varias',quitado:'quitada',aviso:'una sola fuente',abierto:'en duda',no_leido:'no leída'})[p[1]]||p[1]}`);
  const POR={acuerdo:'dos fuentes distintas leyeron lo mismo',forma:'se ven igual y el texto del PDF dice cuál es',formulario:'es un texto impreso del formulario',peso:'ganó la de mejor historial, sin respaldo suficiente',archivo:'se dejó el texto del PDF, sin respaldo suficiente','por partes':'se decidió palabra por palabra','una sola fuente':'solo una fuente la leyó',desempate:'no hubo acuerdo: quedó la primera lectura registrada'},q=c.r&&POR[c.r[p[4]]];if(q)d.append(' · '+q);if(v)v.forEach(([t,l])=>d.append(crea('div','vacio',`${nom(l)}: ${t||'(nada)'}`)))}
document.addEventListener('mouseover',e=>{const w=e.target.closest?.('.w');if(!w)return;document.querySelectorAll('.aqui').forEach(x=>x.classList.remove('aqui'));document.querySelectorAll(`[data-k="${w.dataset.k}"]`).forEach(x=>x.classList.add('aqui'));detalle(w.dataset.k)});
document.addEventListener('click',e=>{const w=e.target.closest?.('.w');if(!w)return;const k=w.dataset.k,c=D.cuadros[k.split('_')[0]];const enTexto=w.closest('#texto');if(enTexto&&c.pag!==pag){pag=c.pag;hoja()}
  document.querySelectorAll(`[data-k="${k}"]`).forEach(x=>{x.classList.add('aqui');if(!!x.closest('#texto')!==!!enTexto)x.scrollIntoView({block:'center',behavior:matchMedia('(prefers-reduced-motion:reduce)').matches?'auto':'smooth'})});detalle(k)});
$('doc').onchange=e=>{doc=e.target.value||null;elegir()};$('verResumen').onclick=()=>{doc=null;elegir()};$('ejec').onchange=e=>{history.replaceState(null,'','#'+e.target.value+'/'+(combi||1));const id=e.target.value;EJS=null;abrirEj(id);pide('ejecuciones.js')};$('todas').onclick=()=>{on=new Set(H().map((_,i)=>i));pintar()};
(function vuelta(){pide('ejecuciones.js',()=>EJ?pide('indice.js',()=>{for(const n of I?NUM():[])pide(`avance/${n}.js`);if(I&&!doc){pide(`medicion/${combi}.js`);pide(`consumo/${combi}.js`)}setTimeout(vuelta,5000)}):setTimeout(vuelta,5000))})();
</script></body></html>'''

if __name__ != '__main__':
    try: seguir(sys.modules['__main__'])
    except Exception as e: print('el contador no arrancó:', type(e).__name__, e, flush=True)
else:
    if sys.argv[1:] == ['avance']:                                                    # solo refresca los contadores
        for n in NUMEROS: avance_guardado(n)
        raise SystemExit
    for f in sorted(glob.glob(os.path.join(SALIDA, 'combinacion_*', 'lote_*', '*', ''))):
        p = f.replace('\\', '/').rstrip('/').split('/'); n = int(p[-3].split('_')[1])
        agregar(f.rstrip('\\/'), n, nombre_de(n), p[-2].split('_', 1)[1])
    indice(); print(os.path.join(BASE, 'visor.html'))
