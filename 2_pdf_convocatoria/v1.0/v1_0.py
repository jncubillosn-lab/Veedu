"""v1.0: Haiku lee y Sonnet resuelve.
Tesseract y Haiku leen todo; en las hojas escaneadas lee también RapidOCR. Sonnet solo ve lo que ellos no cierran.
Sigue las etapas de la arquitectura. Cada documento se trabaja completo y por separado.

Uso, siempre con el Python de entornos/entorno_ocr:
  python v1_0.py comprobar                        cada herramienta responde
  python v1_0.py alistar LOTE CARPETA_CON_PDF     deja las hojas que leen Haiku y Sonnet como lectores; va antes de «leer»
  python v1_0.py leer LOTE CARPETA_CON_PDF        etapas 1 a 7, un documento a la vez; deja las hojas con las dudas
  python v1_0.py control LOTE inicio|fin          mide si el computador está igual; va antes y después de «leer»
  python v1_0.py dudas LOTE CARPETA_CON_PDF       recibe lo que juzgó Haiku y deja para Sonnet solo lo que siga en duda
  python v1_0.py cerrar LOTE                      etapas 8 a 10, con las respuestas de Sonnet
  python v1_0.py entrenar LOTE CALIFICACION.json  aprende de lo calificado y crea otra versión de las reglas
  python v1_0.py calificar LOTE                   efectividad y precisión de cada herramienta, y palabras faltantes (modelo Rasch)
  python v1_0.py congelar                         deja la versión estable; después ya no admite entrenamiento

Haiku y Sonnet trabajan en sesiones aparte, una por documento y papel. Cada sesión recibe solo su carpeta
(lectura_haiku, lectura_sonnet, dudas_haiku o dudas_sonnet, con instruccion.txt y hojas) y deja ahí respuesta.json.
CALIFICACION.json: {"documento": {"cuadro": "texto correcto"}}. Con null, la persona no estaba segura: no enseña nada.
"""
import sys, os, json, re, glob, math, time, sqlite3, hashlib, difflib, unicodedata
import contextlib, threading, shutil
from concurrent.futures import ThreadPoolExecutor
import numpy as np, cv2, pypdfium2, pdfplumber
import versiones

# ======================================================================= la combinación
NUMERO = 8
NOMBRE = 'Haiku lee y Sonnet resuelve'
GRUPOS = [                                            # quién lee la imagen y quién juzga, en orden
    {'nombre': 'PDF digital', 'zona': 'digital', 'clases': [], 'leen': ['Tesseract', 'Haiku'], 'jueces': ['RapidOCR']},
    {'nombre': 'Hoja escaneada', 'zona': 'imagen', 'clases': [], 'leen': ['Tesseract', 'RapidOCR', 'Haiku'], 'jueces': []},
]
CASILLAS = 'Haiku'                                   # confirma las casillas donde no hay texto del archivo
FINAL = 'Sonnet'                                      # juez final, en otra sesión: solo ve lo que nadie pudo resolver
LETRA = 'Tesseract'                                   # da el primer vistazo a las cabeceras que solo están en imagen

# ======================================================================= lugares
AQUI = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.dirname(AQUI)
ESQUEMA = os.path.join(RAIZ, 'repo', '2_pdf_convocatoria', 'esqueleto_base_datos.sql')
import ejecucion                                      # cada ejecución queda guardada para siempre en su carpeta
SALIDA = os.path.join(ejecucion.carpeta(), f'combinacion_{NUMERO}')
VERSION = os.path.join(SALIDA, 'version.json')

# ======================================================================= el molde (etapa 0)
# Dice dónde mirar y qué clase de dato esperar. Nunca dice qué está escrito: los textos salen de la base.
FORMATO = ('U.FT.05.007.013', '2.0')
CLASES = {1: 'cifras', 2: 'cifras', 3: 'corto', 4: 'corto', 7: 'cifras', 8: 'largo', 9: 'corto', 10: 'largo', 12: 'cifras',
          13: 'cifras', 14: 'cifras', 15: 'largo', 16: 'cifras', 17: 'cifras', 18: 'cifras', 19: 'largo', 20: 'cifras',
          21: 'cifras', 22: 'cifras'}                 # cifras = números, fechas, correos y enlaces
CON_PARRAFO = (12, 13, 14)                            # en estas cabeceras un cuadro de varios renglones es texto largo

ORIGEN = {'pdfplumber': 'archivo', 'pypdfium2': 'archivo', 'OpenCV': 'trazo', 'Tesseract': 'letra', 'RapidOCR': 'letra', 'Haiku': 'vision', 'Sonnet': 'vision'}
SESIONES = ('Haiku', 'Sonnet')                        # los que leen en su propia sesión. Son de la misma familia: cuentan como un solo origen
DPI = 300
DISTINGUE = 6                                         # de 255: desde esta diferencia con el fondo la letra se ve; por debajo es texto oculto
HUECO = .12                                           # hueco entre dos letras, contra su tamaño, desde el que hay un espacio: dentro de palabra no pasa de 0,01 y entre palabras no baja de 0,21
INICIO = {'version': 1, 'estado': 'entrenamiento', 'margen': 1.0, 'fichas': {}, 'jueces': {g['nombre']: g['jueces'] for g in GRUPOS}}
INSTRUCCION = """Eres un lector de documentos. Recibes hojas con recortes numerados de un formulario en español. En cada franja, el número de la izquierda identifica el recorte y a la derecha está la imagen que debes leer.

1. Transcribe cada recorte de forma literal, tal como se ve. No corrijas ortografía, no completes palabras y no agregues nada que no esté en la imagen. No marques negrita, cursiva ni ningún otro formato: nada de asteriscos ni guiones bajos que no estén en la imagen.
2. Escribe un \\n donde termina cada renglón de la imagen y un solo espacio entre palabras. Si un enlace o un correo pasa al renglón siguiente, córtalo con \\n en ese mismo punto, sin agregar espacios ni guiones.
3. En enlaces y correos mira cada signo: el guion bajo puede verse apenas sobre el subrayado, y la i mayúscula, la ele y el uno se parecen. Escribe lo que veas en ese recorte. No lo deduzcas de otro recorte ni de lo que sería lógico. Un guion o un punto pequeño también es texto: escríbelo aunque parezca fuera de lugar.
4. Las casillas se escriben ☒ si están marcadas y ☐ si no lo están. Si la casilla y la opción están en el mismo recorte, devuelve las dos.
5. Un renglón cortado por el borde del recorte se lee solo si se distinguen todas sus letras. Las líneas de la tabla no son texto: no las escribas como guiones.
6. Si un recorte no se puede leer, su valor es NO_LEIDO.
7. No uses ningún otro archivo ni información externa: solo las hojas de esta carpeta.

El resultado es un objeto JSON en UTF-8, con el número del recorte como clave, tal como aparece en la hoja, y el texto literal como valor. No lleva explicaciones ni formato adicional. Guárdalo en esta misma carpeta con el nombre respuesta.json."""

def conocidos():
    """Textos conocidos y opciones, tomados de la base: 18 de calibración y 19 de verificación."""
    db = sqlite3.connect(':memory:'); db.executescript(open(ESQUEMA, encoding='utf-8').read())
    K = {r: (t, g) for r, t, g in db.execute('SELECT referencia, texto, grupo FROM textos_conocidos')}
    opciones = dict(db.execute('SELECT numero_cabecera, COUNT(*) FROM opciones GROUP BY 1')); db.close()
    if set(CLASES) | set(opciones) != {int(r.split()[1]) for r in K if r.startswith('Cabecera ')}:
        raise SystemExit('El molde no coincide con las cabeceras de la base')
    return K, opciones

# ======================================================================= texto
def norm(t): return ' '.join(re.sub('[ﬀ-ﬆ]', lambda m: unicodedata.normalize('NFKC', m.group()), t).replace('⛝', '☒').split())
def sin_pagina(t): return re.split(r'\s*P[áa]gina\b', t)[0]
def parecido(a, b): return difflib.SequenceMatcher(None, a, b, autojunk=False).ratio()
def ilegible(t): return bool(re.search('\ufffd|\\(cid:|[\ue000-\uf8ff]', t))      # el archivo no sabe qué letra es

def simbolo(t):
    """Casilla escrita por un lector, en cualquiera de las formas que usan."""
    marcada = re.search(r'[☒☑⛝⊠■✓✔✗✘]|\[ ?[xX✓] ?\]|\\boxtimes|\\checkmark', t); vacia = re.search(r'[☐□▢◻]|\[ ?\]|\\square|\\Box', t)
    return None if bool(marcada) == bool(vacia) else '☒' if marcada else '☐'

def rasgo(x):
    if x.isspace(): return 'espacio'
    if x.isdigit(): return 'digito'
    if not x.isalpha(): return 'signo'
    if len(unicodedata.normalize('NFD', x)) > 1: return 'tilde'                    # incluye la ñ
    return 'mayuscula' if x.isupper() else 'minuscula'

def clave(t): return re.sub(r'\s', '', norm(t))                                    # dos lecturas que solo cambian en espacios o cortes de renglón son la misma

PARECIDAS = str.maketrans({**dict.fromkeys('Il1|', 'l'), **dict.fromkeys('O0', '0'), **dict.fromkeys('ij', 'i'), **dict.fromkeys('-–—‐‑−', '-'), **dict.fromkeys('"“”„', '"'), **dict.fromkeys("'’‘´`", "'"),
                           **dict.fromkeys('•·●▪', '•'), **dict.fromkeys('º°', 'º'), '_': None})
def silueta(t): return clave(t).translate(PARECIDAS)                               # la forma, sin lo que en la imagen casi no se distingue: I/l/1, O/0, rayas, comillas, º/° y el guion bajo sobre un subrayado

def sobrante(corto, largo):
    """Lo que «largo» trae de más si contiene a «corto» completo y en orden; None si no lo contiene."""
    a, b, i, mas = clave(corto), clave(largo), 0, []
    for x in b:
        if i < len(a) and x == a[i]: i += 1
        else: mas.append(x)
    return ''.join(mas) if i == len(a) else None

def agregado(corto, largo):
    """¿«largo» trae palabras o pedazos que «corto» no tiene, o solo es una palabra leída con letras de más por dentro? Lo segundo es una mala lectura, no un agregado."""
    if len(sobrante(corto, largo) or '') < 2: return False
    a, b = norm(corto).split(), norm(largo).split()
    return len(a) != len(b) or any(x != y and (y.startswith(x) or y.endswith(x)) for x, y in zip(a, b))

PAGINA = r'\s*P[áa]gina\s*(\d+)\s*de\s*(\d+)'

def esperados(K, molde): return ([K[molde][0]] if molde in K else []) + versiones.TEXTOS.get(molde, []) + (versiones.CABECERAS.get(int(molde.split()[1]), []) + versiones.DENTRO.get(int(molde.split()[1]), []) if re.fullmatch(r'Cabecera \d+', molde) else [])

def impreso(K, c, texto):
    """¿Esta lectura es justo un texto impreso del formulario, en alguna de sus versiones? Leer mal y que salga exacto el texto del formato no pasa por azar.
    Devuelve el texto como debe quedar, o None."""
    if not c.get('molde') or not norm(texto): return None
    t, cola = texto, ''
    if c['molde'] == 'Pie de página':
        m = re.search(PAGINA + r'\s*$', norm(t))
        if m and int(m.group(1)) != c['pag'] + 1: return None
        if m: t = norm(t)[:m.start()]; cola = f' Página {m.group(1)} de {m.group(2)}'
    x = clave(t)
    for k in esperados(K, c['molde']):
        if clave(k) == x: return norm(k) + cola
        if c.get('parte') and len(x) > 11 and (clave(k).startswith(x) or clave(k).endswith(x)): return norm(texto)      # el cuadro sigue en otra hoja
    return None

def falta_signo(K, c, texto):
    """¿Tiene las mismas letras que un texto impreso del formulario y cambia un signo? Puede ser otra redacción o un signo que nadie vio: se mira otra vez, no se corrige solo."""
    if not c.get('molde') or not norm(texto) or impreso(K, c, texto): return False
    t = re.sub(PAGINA + r'\s*$', '', norm(texto)) if c['molde'] == 'Pie de página' else texto; letras = lambda x: ''.join(filter(str.isalnum, x)); forma = lambda x: re.sub('[☐☒]', '', silueta(x))
    return any(letras(norm(k)) == letras(norm(t)) and forma(k) != forma(t) for k in esperados(K, c['molde']))

# ======================================================================= tiempos
RELOJ, RELOJ_CPU, PILA = {}, {}, []

@contextlib.contextmanager
def crono(quien):
    """Tiempo propio de cada herramienta en el documento. Si una trabaja dentro de otra, su tiempo no se cuenta dos veces."""
    t0, p0 = time.perf_counter(), ejecucion.procesador(); PILA.append([0., 0.])
    try: yield
    finally:
        d, p = time.perf_counter() - t0, ejecucion.procesador() - p0; a, b = PILA.pop(); RELOJ[quien] = RELOJ.get(quien, 0.) + d - a; RELOJ_CPU[quien] = RELOJ_CPU.get(quien, 0.) + p - b
        if PILA: PILA[-1][0] += d; PILA[-1][1] += p

# ======================================================================= imagen y cuadros (etapa 2)
def pagina_en_color(pg):
    with crono('pypdfium2'): return np.array(pg.render(scale=DPI / 72).to_pil().convert('RGB'))

def letras_hoja(pg):
    """Las letras del archivo con su lugar en la imagen: su orden en la hoja, x0, y0, x1, y1, qué letra es y su color."""
    return [(i, *(max(int(v * DPI / 72), 0) for v in (c['x0'], c['top'], c['x1'] + 1, c['bottom'] + 1)), c['text'], str(c.get('non_stroking_color'))) for i, c in enumerate(pg.chars)]

@crono('OpenCV')
def realzar(rgb, g, L):
    """Oscurece en la imagen de trabajo la letra muy clara o de color claro. La compara con el fondo de su propio renglón, no con un nivel fijo de gris, así que vale
    para cualquier tono que se distinga del fondo. Del archivo solo usa el lugar de cada letra; qué dice lo siguen leyendo los lectores en la imagen.
    Devuelve las zonas cambiadas, las letras claras y las que no se distinguen del fondo."""
    grupos, zonas, claras, ocultas = [], [], [], []
    for l in L:
        if l[5].isspace() or g[l[2]:l[4], l[1]:l[3]].size == 0: continue
        u = grupos[-1][-1] if grupos else None
        if u and u[6] == l[6] and abs(u[2] - l[2]) < 4 and -20 < l[1] - u[3] < 60: grupos[-1].append(l)
        else: grupos.append([l])
    for G in grupos:
        if np.median([g[l[2]:l[4], l[1]:l[3]].min() for l in G]) < 128: continue      # ya se ve oscura
        x0, y0, x1, y1 = max(min(l[1] for l in G) - 3, 0), max(min(l[2] for l in G) - 3, 0), max(l[3] for l in G) + 3, max(l[4] for l in G) + 3
        z = rgb[y0:y1, x0:x1].astype(int); q, k = np.unique(z[..., 0] << 16 | z[..., 1] << 8 | z[..., 2], return_counts=True); f = int(q[k.argmax()])
        dif = abs(z - [f >> 16, f >> 8 & 255, f & 255]).max(2); fuerza = float(np.median([dif[l[2] - y0:l[4] - y0, l[1] - x0:l[3] - x0].max() for l in G]))
        if fuerza < DISTINGUE: ocultas += G; continue
        g[y0:y1, x0:x1] = np.minimum(g[y0:y1, x0:x1], np.clip(255 - 255 * dif / fuerza, 0, 255)).astype(np.uint8); zonas.append((x0, y0, x1, y1)); claras += G
    return zonas, claras, ocultas

@crono('OpenCV')
def pagina_en_gris(rgb):
    gris = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    gris[(cv2.max(cv2.max(rgb[..., 0], rgb[..., 1]), rgb[..., 2]) >= 200) & (gris >= 90)] = 255                            # el resaltado es fondo; el texto de color se conserva
    fondo = cv2.blur(cv2.morphologyEx(gris, cv2.MORPH_CLOSE, np.ones((31, 31), np.uint8)), (9, 9)); m = (fondo > 90) & (fondo < 255)                                    # donde el papel ya es blanco no hay nada que aclarar
    gris[m] = np.clip(gris[m] * 255. / fondo[m], 0, 255).astype(np.uint8)          # resaltado en gris, sombras y papel oscuro quedan blancos
    return gris

@crono('OpenCV')
def enderezar(g):
    raya = cv2.morphologyEx((g < 160).astype(np.uint8) * 255, cv2.MORPH_OPEN, np.ones((1, 40), np.uint8))
    L = cv2.HoughLinesP(raya, 1, np.pi / 1800, 200, minLineLength=g.shape[1] // 4, maxLineGap=30)
    if L is None: return g
    a = float(np.median([math.degrees(math.atan2(y2 - y1, x2 - x1)) for x1, y1, x2, y2 in np.reshape(L, (-1, 4))]))
    if not .1 < abs(a) < 8: return g
    h, w = g.shape
    return cv2.warpAffine(g, cv2.getRotationMatrix2D((w / 2, h / 2), a, 1), (w, h), flags=cv2.INTER_CUBIC, borderValue=255)

LINEAS = {}                                                                        # de cada hoja abierta, sus líneas: se buscan una sola vez
def lineas(g, reforzada):
    k = id(g), reforzada
    if k not in LINEAS: LINEAS[k] = buscar_lineas(g, reforzada)
    return LINEAS[k]

@crono('OpenCV')
def buscar_lineas(g, reforzada):
    if reforzada:                                                                  # líneas borradas o con cortes
        u, _ = cv2.threshold(cv2.GaussianBlur(g, (5, 5), 0), 0, 255, cv2.THRESH_OTSU); tinta = (g < max(u, 150)).astype(np.uint8) * 255
        tinta = cv2.morphologyEx(tinta, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
    else: tinta = (g < 128).astype(np.uint8) * 255
    h = cv2.morphologyEx(tinta, cv2.MORPH_OPEN, np.ones((1, 90), np.uint8)); v = cv2.morphologyEx(tinta, cv2.MORPH_OPEN, np.ones((45, 1), np.uint8))
    if reforzada:
        h = cv2.morphologyEx(h, cv2.MORPH_CLOSE, np.ones((1, 121), np.uint8)); v = cv2.morphologyEx(v, cv2.MORPH_CLOSE, np.ones((61, 1), np.uint8))
        h = cv2.dilate(h, np.ones((1, 15), np.uint8)); v = cv2.dilate(v, np.ones((15, 1), np.uint8))
    return cv2.dilate(h | v, np.ones((3, 3), np.uint8))

@crono('OpenCV')
def celdas_opencv(g, reforzada):
    rej = lineas(g, reforzada); sal = []
    for c in cv2.findContours(rej, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)[0]:
        tx, ty, tw, th = cv2.boundingRect(c)
        if tw < g.shape[1] * .6 or th < 60: continue
        st = cv2.connectedComponentsWithStats((rej[ty:ty + th, tx:tx + tw] == 0).astype(np.uint8), connectivity=4)[2]
        sal += [(tx + x, ty + y, w, h) for x, y, w, h, a in st[1:].tolist() if w > 30 and h > 25 and a > .85 * w * h]
    return sal

@crono('img2table')
def celdas_img2table(g):
    from img2table.document import Image
    T = Image(src=cv2.imencode('.png', g)[1].tobytes()).extract_tables(implicit_rows=False, borderless_tables=False)
    return sorted({(c.bbox.x1, c.bbox.y1, c.bbox.x2 - c.bbox.x1, c.bbox.y2 - c.bbox.y1) for t in T for f in t.content.values() for c in f if c.bbox})

@crono('pdfplumber')
def celdas_archivo(pg):
    e = DPI / 72
    return sorted({tuple(round(v * e) for v in (x0, y0, x1 - x0, y1 - y0)) for t in pg.find_tables() for x0, y0, x1, y1 in t.cells})

def mismo(a, b):
    w = min(a[0] + a[2], b[0] + b[2]) - max(a[0], b[0]); h = min(a[1] + a[3], b[1] + b[3]) - max(a[1], b[1])
    return w > 0 and h > 0 and w * h > .75 * (a[2] * a[3] + b[2] * b[3] - w * h)

@crono('OpenCV')
def manchas(m, minimo):
    """Agrupa tinta suelta en rectángulos."""
    st = cv2.connectedComponentsWithStats(cv2.dilate(m, np.ones((25, 45), np.uint8)))[2]; sal = []
    for x, y, w, h, _ in st[1:].tolist():
        ys, xs = np.where(m[y:y + h, x:x + w])
        if len(xs) > minimo: sal.append((x + int(xs.min()), y + int(ys.min()), int(np.ptp(xs)) + 1, int(np.ptp(ys)) + 1))
    return sal

def ubicar(g, pg):
    """Cruza cuatro vías. Queda la primera que no deja tinta por fuera; si todas dejan, la que menos deja. Lo de fuera se conserva."""
    a, b = celdas_opencv(g, False), celdas_archivo(pg); iguales = bool(a) and len(a) == len(b) and all(any(mismo(c, d) for d in b) for c in a)      # el trazo y el archivo dan los mismos cuadros: otra vía no agrega nada
    vias = {'OpenCV': a, 'OpenCV reforzada': celdas_opencv(g, True), 'img2table': [] if iguales else celdas_img2table(g), 'pdfplumber': b}
    vias = {k: v for k, v in vias.items() if v}
    if not vias: return [], [], {'via': None}
    todas = [c for v in vias.values() for c in v if c[2] * c[3] < .9 * g.size]
    x0, y0 = max(min(c[0] for c in todas) - 6, 0), max(min(c[1] for c in todas) - 6, 0); x1, y1 = max(c[0] + c[2] for c in todas) + 6, max(c[1] + c[3] for c in todas) + 6
    zona = np.zeros(g.shape, np.uint8); zona[y0:y1, x0:x1] = 1
    tinta = ((g < 128) & (cv2.dilate(lineas(g, True), np.ones((5, 5), np.uint8)) == 0) & (zona == 1)).astype(np.uint8); total = max(int(tinta.sum()), 1)
    def fuera(v):
        m = tinta.copy()
        for x, y, w, h in v: m[y:y + h, x:x + w] = 0
        return m
    resto = {k: fuera(v) for k, v in vias.items()}; deja = {k: float(m.sum()) / total for k, m in resto.items()}
    via = next((k for k in vias if deja[k] < .002), min(deja, key=deja.get)); celdas = vias[via]
    return celdas, manchas(resto[via], 60), {'via': via, 'cuadros': len(celdas), 'tinta_fuera': round(deja[via], 4),
        'coinciden': {k: sum(any(mismo(c, d) for d in v) for c in celdas) for k, v in vias.items() if k != via}}

@crono('OpenCV')
def hay_tinta(c): return int((cv2.medianBlur(c, 3) < 200).sum()) > 30              # también la tinta tenue: solo lo vacío de verdad queda en blanco

@crono('OpenCV')
def renglones(c):
    """Franjas verticales de cada renglón del recorte."""
    filas = ((c < 150).sum(axis=1) > 1).tolist() + [False]; sal, ini = [], None
    for i, h in enumerate(filas):
        if h and ini is None: ini = i
        if not h and ini is not None:
            if sal and (i - ini < 9 or ini - sal[-1][1] < 4): sal[-1] = (sal[-1][0], i)        # tildes y puntos van con su renglón
            else: sal.append((ini, i))
            ini = None
    return [f for f in sal if f[1] - f[0] > 8]

def parrafos(g, y0, y1):
    fr = [(a + y0, b + y0) for a, b in renglones(g[y0:y1])]
    if not fr: return []
    lim = [np.where((g[a:b] < 150).any(axis=0))[0] for a, b in fr]; tope = max(int(x.max()) for x in lim); sal, act = [], []
    for f, x in zip(fr, lim):
        act.append((f, int(x.min()), int(x.max())))
        if x.max() < tope * .9: sal.append(act); act = []                          # un renglón corto termina el párrafo
    if act: sal.append(act)
    return [(max(min(a[1] for a in p) - 10, 0), max(p[0][0][0] - 10, 0), max(a[2] for a in p) - min(a[1] for a in p) + 20, p[-1][0][1] - p[0][0][0] + 20) for p in sal]

@crono('OpenCV')
def casilla(c):
    """El cuadrito de la casilla y el corte de gris con que se ve; el segundo es para trazos tenues."""
    for u in (128, 200):
        cand = [cv2.boundingRect(k) for k in cv2.findContours((c < u).astype(np.uint8), cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)[0]]
        cand = [r for r in cand if 24 <= r[2] <= 60 and 24 <= r[3] <= 60 and .85 < r[2] / r[3] < 1.18]
        if cand: return [*max(cand, key=lambda r: r[2] * r[3]), u]

def separar_casillas(D, p, r, h):
    """Una celda con varias casillas y sin líneas entre ellas se parte en una por casilla, por el hueco más ancho que haya entre dos seguidas. Si no hay un hueco claro, queda entera."""
    img = recorte(D, {'pag': p, 'rect': r, 'margen': 5}); R = []
    def marco(b, u): q = img[b[1]:b[1] + b[3], b[0]:b[0] + b[2]] < u; return min(q[:4].any(0).mean(), q[-4:].any(0).mean(), q[:, :4].any(1).mean(), q[:, -4:].any(1).mean()) > .9      # los cuatro lados con trazo: una letra no los tiene
    for u in (128, 200):
        for b in sorted(map(cv2.boundingRect, cv2.findContours((img < u).astype(np.uint8), cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)[0]), key=lambda b: -b[2] * b[3]):
            if 24 <= b[2] <= 60 and 24 <= b[3] <= 60 and .85 < b[2] / b[3] < 1.18 and marco(b, u) and not any(abs(b[0] + b[2] / 2 - x[0] - x[2] / 2) < 30 and abs(b[1] + b[3] / 2 - x[1] - x[3] / 2) < 30 for x in R): R.append(b)
        if R: break
    R.sort()
    if len(R) < 2 or max(b[1] for b in R) - min(b[1] for b in R) > 20: return [(p, r, h)]
    vacia = (img < 200).sum(0) == 0; cortes = [0]
    for a, b in zip(R, R[1:]):
        huecos, ini = [], None
        for x in range(a[0] + a[2], b[0] + 1):
            if x < b[0] and vacia[x]: ini = x if ini is None else ini
            elif ini is not None: huecos.append((x - ini, (x + ini) // 2)); ini = None
        if not huecos or max(huecos)[0] < 30: return [(p, r, h)]
        cortes.append(max(huecos)[1] + 5)
    return [(p, (r[0] + a, r[1], b - a, r[3]), h) for a, b in zip(cortes, cortes[1:] + [r[2]])]

@crono('OpenCV')
def trazo(c, q):
    """OpenCV mira la casilla de dos formas: cuánta tinta tiene y si la cruzan las diagonales. Son un solo origen: si no concuerdan, no vota.
    La oscuridad se mide contra la misma casilla, no con un número fijo: así vale también con trazo tenue o fondo gris."""
    x, y, w, h, _ = q; r = c[y:y + h, x:x + w].astype(float); v, u = np.mgrid[0:h, 0:w]; u, v = u / (w - 1), v / (h - 1); dentro = (abs(u - .5) < .28) & (abs(v - .5) < .28)
    diag = [abs(u - v) < .06, abs(u + v - 1) < .06]; lados = dentro & (abs(u - v) > .2) & (abs(u + v - 1) > .2); negro, claro = np.percentile(r, 5), np.median(r[lados])
    if claro - negro < 40: lleno = np.percentile(c, 95) - claro > 80; return dict.fromkeys(('OpenCV, tinta', 'OpenCV, diagonales'), '☒') if lleno else {}      # rellena entera
    tinta = (r[dentro] < (negro + claro) / 2).mean() > .12; cruz = min(claro - np.median(r[dentro & d]) for d in diag) > .4 * (claro - negro)
    return {'OpenCV, tinta': '☒' if tinta else '☐', 'OpenCV, diagonales': '☒' if cruz else '☐'}

# ======================================================================= lectores
def preparar(c, escala=1, binaria=False, borde=20):
    """Recorte ceñido a la tinta. Devuelve la imagen y cómo volver a las coordenadas del recorte."""
    ys, xs = np.where(cv2.medianBlur(c, 3) < 200)
    if not len(xs): return c, (0, 0, 1)
    x0, y0 = int(xs.min()), int(ys.min()); c = cv2.copyMakeBorder(c[y0:ys.max() + 1, x0:xs.max() + 1], borde, borde, borde, borde, cv2.BORDER_CONSTANT, value=255)
    if escala != 1: c = cv2.resize(c, None, fx=escala, fy=escala, interpolation=cv2.INTER_CUBIC)
    if binaria: c = cv2.threshold(c, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)[1]
    return c, (x0 - borde, y0 - borde, escala)

def abrir_tesseract():
    """El motor queda abierto, uno por hilo. Encenderlo en cada recorte costaba más que leer."""
    from tesseract_directo import Motor
    programa = shutil.which('tesseract') or r'C:\Program Files\Tesseract-OCR\tesseract.exe'; mio = threading.local()
    def leer(img):
        if not hasattr(mio, 'motor'): mio.motor = Motor(programa, os.environ.get('TESSDATA_PREFIX') or os.path.join(RAIZ, 'tessdata'))
        for modo in (6, 7, 10, 8):
            rengl, cajas = {}, []
            for r, x, y, w, h, t in mio.motor.leer(img, modo): rengl.setdefault(r, []).append(t); cajas.append((x, y, x + w, y + h, t))
            if rengl: return '\n'.join(' '.join(r) for r in rengl.values()), cajas
        return '', []
    return leer

def en_orden(res):
    """Fragmentos (caja, texto) por renglones, de izquierda a derecha."""
    cajas = [(min(p[0] for p in b), min(p[1] for p in b), max(p[0] for p in b), max(p[1] for p in b), t) for b, t in res]; rengl = []
    for c in sorted(cajas, key=lambda c: c[1] + c[3]):
        if rengl and abs((c[1] + c[3]) / 2 - np.mean([(k[1] + k[3]) / 2 for k in rengl[-1]])) < (c[3] - c[1]) * .6: rengl[-1].append(c)
        else: rengl.append([c])
    return '\n'.join(' '.join(k[4] for k in sorted(r)) for r in rengl).strip(), [(*(float(v) for v in k[:4]), k[4]) for r in rengl for k in sorted(r)]

def abrir_rapidocr():
    from rapidocr import RapidOCR
    lector = RapidOCR(params={'Global.log_level': 'error'})
    def leer(img):
        r = lector(img, use_det=True, use_cls=True, use_rec=True)                  # siempre los tres valores: si falta uno, el lector queda alterado
        if r.txts: return en_orden(list(zip(r.boxes, r.txts)))
        r = lector(img, use_det=False, use_cls=False, use_rec=True); t = ' '.join(r.txts or []).strip()
        return t, [(0, 0, img.shape[1], img.shape[0], t)] if t else []
    return leer

ABRIR = {
    'Tesseract': (abrir_tesseract, [(1, False), (1.5, False), (1, True), (.75, False)]),
    'RapidOCR': (abrir_rapidocr, [(1, False), (1.5, False), (.75, False)]),
    'Haiku': (None, [(1, False)]),
    'Sonnet': (None, [(1, False)]),
}                                                                                  # cada lector y los ajustes de imagen que admite
ABIERTOS = {}
LEIDO = {n: {} for n in SESIONES}                                                  # lo que cada uno leyó como lector de este documento

def senal(c): return hashlib.sha1(repr(c.shape).encode() + c.tobytes()).hexdigest()

class Repetidas:
    """Muchos recortes son el mismo pedazo impreso del formulario, punto por punto igual en otro PDF. Una imagen idéntica, leída con el mismo lector y el mismo ajuste, da siempre
    lo mismo: se guarda y no se lee otra vez. Es propia de cada combinación y de cada ejecución; al terminar el lote solo queda lo que sí se repitió."""
    def __init__(s, ruta): s.db = sqlite3.connect(ruta, isolation_level=None); s.db.executescript('PRAGMA synchronous = OFF; CREATE TABLE IF NOT EXISTS lecturas (clave TEXT PRIMARY KEY, lectura TEXT NOT NULL, veces INTEGER NOT NULL DEFAULT 1) WITHOUT ROWID; BEGIN')
    def buscar(s, k):
        r = s.db.execute('UPDATE lecturas SET veces = veces + 1 WHERE clave = ? RETURNING lectura', (k,)).fetchone(); return json.loads(r[0]) if r else None
    def guardar(s, k, x): s.db.execute('INSERT OR IGNORE INTO lecturas (clave, lectura) VALUES (?, ?)', (k, json.dumps(x, ensure_ascii=False)))
    def asentar(s): s.db.execute('COMMIT'); s.db.execute('BEGIN')
    def terminar(s): s.db.execute('DELETE FROM lecturas WHERE veces = 1'); s.db.execute('COMMIT'); s.db.execute('VACUUM'); s.db.close()
REPETIDAS = None
HILOS = 4                                                                          # recortes que Tesseract lee a la vez
EQUIPO = ThreadPoolExecutor(HILOS)

class Turno:
    """Un lector dentro de un documento: su ajuste, lo que ya leyó y lo que tardó."""
    def __init__(s, nombre): s.nombre, s.ajuste, s.visto, s.listos, s.uso = nombre, None, {}, {}, {'recortes': 0, 'repetidos': 0, 'segundos': 0., 'procesador': 0., 'arranque': 0., 'fallos': []}
    def mirar(s, c, a):
        """Una lectura de verdad: la imagen ajustada y lo que sale de ella, en las medidas del recorte."""
        img, (x0, y0, e) = preparar(c, *a); texto, cajas = ABIERTOS[s.nombre](img)
        return texto, None if cajas is None else [(x / e + x0, y / e + y0, x2 / e + x0, y2 / e + y0, t) for x, y, x2, y2, t in cajas]
    @contextlib.contextmanager
    def contando(s):
        t0, p0 = time.time(), ejecucion.procesador(); aparte, aparte_p = sum(RELOJ.values()), sum(RELOJ_CPU.values())
        try:
            if s.nombre not in ABIERTOS: ABIERTOS[s.nombre] = ABRIR[s.nombre][0](); s.uso['arranque'] = round(time.time() - t0, 2)
            yield
        except Exception as ex: s.uso['fallos'].append(f'{type(ex).__name__}: {ex}'[:200])
        s.uso['segundos'] = round(s.uso['segundos'] + time.time() - t0 - sum(RELOJ.values()) + aparte, 2)
        s.uso['procesador'] = round(s.uso['procesador'] + ejecucion.procesador() - p0 - sum(RELOJ_CPU.values()) + aparte_p, 2)
    def adelantar(s, recortes, ajuste=None):
        """Lee varios recortes a la vez, solo los que va a pedir enseguida. El resultado es el mismo que de uno en uno."""
        if s.nombre != 'Tesseract': return
        a = ajuste or s.ajuste or (1, False); L = {k: c for c in recortes if (k := (a, senal(c))) not in s.visto and k not in s.listos}
        for k in list(L):
            if r := REPETIDAS and REPETIDAS.buscar(f'{s.nombre} {k}'): s.listos[k] = (*r, True); del L[k]
        if not L: return
        with s.contando():
            tareas = [(k, EQUIPO.submit(s.mirar, c, a)) for k, c in L.items()]
            for k, f in tareas: s.listos[k] = (*f.result(), False)
    def leer(s, c, ajuste=None):
        a = ajuste or s.ajuste or (1, False); h = senal(c); k = (a, h)
        if k in s.visto: return s.visto[k]
        if s.nombre in SESIONES:                                                   # ya leyó, en su propia sesión y sin ver a los demás
            s.uso['recortes'] += h in LEIDO[s.nombre]; s.visto[k] = (LEIDO[s.nombre].get(h, ''), None); return s.visto[k]
        sale = s.listos.pop(k, None) or ((*r, True) if (r := REPETIDAS and REPETIDAS.buscar(f'{s.nombre} {k}')) else None); fallos = len(s.uso['fallos'])
        if not sale:
            sale = '', None, False
            with s.contando(): sale = (*s.mirar(c, a), False)
        s.uso['recortes'] += 1; s.uso['repetidos'] += sale[2]; s.visto[k] = sale[:2]
        if REPETIDAS and not sale[2] and len(s.uso['fallos']) == fallos: REPETIDAS.guardar(f'{s.nombre} {k}', sale[:2])
        return s.visto[k]

# ======================================================================= notas de cada lector (etapas 3 y 6)
def medir(cuenta, leido, verdad):
    """Suma aciertos y total por clase de letra."""
    a, b = norm(verdad), norm(leido)
    def suma(x, ok): n = cuenta.setdefault(rasgo(x), [0, 0]); n[0] += ok; n[1] += 1
    for o, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        for x in a[i1:i2]: suma(x, o == 'equal')
        if o == 'insert':
            for x in b[j1:j2]: suma(x, 0)

def peso(D, lector, rasgos):
    """Cuánto creerle en esas clases de letra: su ficha, que pesa hasta 100 letras por clase, más lo visto en este documento. La ficha junta lo aprendido en los
    entrenamientos y lo que mostró en los documentos anteriores del mismo lote."""
    s = []
    for r in rasgos:
        fa, ft = (sum(x) for x in zip(D['reglas']['fichas'].get(lector, {}).get(r, (0, 0)), D.get('memoria', {}).get(lector, {}).get(r, (0, 0))))
        f = min(1, 100 / ft) if ft else 0; a, t = D['notas'].get(lector, {}).get(r, (0, 0))
        p = (fa * f + a + 1) / (ft * f + t + 2); s.append(min(max(math.log(p / (1 - p)), 0), 6))
    return sum(s) / len(s) if s else 0

def verdad_impresa(K, c, leido):
    """El texto impreso de la versión que más se parece a lo leído: a un formulario 0.0 no se le califica con los textos del 2.0."""
    return max(esperados(K, c['molde']), key=lambda k: parecido(clave(k), clave(leido)))

def escaneado(D): return any(c['zona'] != 'digital' and not c['blanco'] for c in D['cuadros'])

def calibrar(D, nombre):
    """Fija el ajuste de imagen de este lector y su nota con los textos conocidos. En un PDF digital la hoja siempre sale igual de nítida: ahí solo se
    califica con los textos que de todos modos lee, y nadie presenta un examen completo por una sola duda."""
    t = D['turnos'].setdefault(nombre, Turno(nombre))
    if t.ajuste: return t
    todos = escaneado(D); suyos = [c for c in D['cuadros'] if c['tipo'] == 'texto' and not c['blanco'] and D['K'].get(c['ref'], ('', ''))[1] == 'calibracion' and (todos or nombre in leen(c))]; t.adelantar([recorte(D, c) for c in suyos], ABRIR[nombre][1][0])
    muestras = [(verdad_impresa(D['K'], c, del_archivo(D, c)[0] or t.leer(recorte(D, c), ABRIR[nombre][1][0])[0]), recorte(D, c)) for c in suyos]; logro = []
    for a in ABRIR[nombre][1]:
        t.adelantar([r for _, r in muestras], a)
        logro.append(sum(parecido(norm(v), norm(t.leer(r, a)[0])) for v, r in muestras) / len(muestras) if muestras else 1)
        if logro[0] >= .98 or not todos: break                                     # se lee bien sin alterar la imagen
    t.ajuste = ABRIR[nombre][1][next(i for i, n in enumerate(logro) if n >= max(logro) - .002)]; cuenta = D['notas'].setdefault(nombre, {})
    for v, r in muestras: medir(cuenta, t.leer(r)[0], v)
    return t

# ======================================================================= abrir y ubicar (etapas 1 y 2)
def recorte(D, c):
    """La imagen del cuadro. La de un cuadro que no ha cambiado de lugar se prepara una sola vez."""
    if 'recortes' not in D or 'id' not in c: return recortar(D, c)
    k = c['id'], c['pag'], *c['rect'], c['margen'], str(c.get('borrar'))
    if k not in D['recortes']: D['recortes'][k] = recortar(D, c)
    return D['recortes'][k]

def recortar(D, c):
    x, y, w, h = c['rect']; m = c['margen']; r = D['imgs'][c['pag']][max(y + m, 0):y + h - m, max(x + m, 0):x + w - m]; ajeno = D.get('ajenas', {}).get(c.get('id'), ())
    r = r.copy()
    if m and r.size:                                                               # las líneas de la tabla no son texto: ni se leen ni cuentan como tinta sin letra
        s = r < 200; f = s.mean(axis=1) > .95; k = s.mean(axis=0) > .95; k[14:-14] = False; r[cv2.dilate(f.astype(np.uint8), np.ones((5, 1), np.uint8)).ravel() > 0] = 255; r[:, cv2.dilate(k.astype(np.uint8), np.ones((5, 1), np.uint8)).ravel() > 0] = 255
        if f.any() and (L := [l for l in D.get('letras', [()] * (c['pag'] + 1))[c['pag']] if not l[5].isspace() and l[1] < x + w and l[3] > x]):      # el cuadro creció hasta sus letras y pasó la línea: lo que asoma del otro lado, sin letra encima, es de la tabla
            q = np.flatnonzero(f); lados = [(0, int(q[0]))] * int(q[0] < 20) + [(int(q[-1]) + 1, len(f))] * int(q[-1] >= len(f) - 20)
            for a, b in lados:
                libre = np.ones(r.shape[1], bool)
                for l in L:
                    if l[2] - y - m < b and l[4] - y - m > a: libre[max(l[1] - x - m - 2, 0):max(l[3] - x - m + 2, 0)] = False
                r[a:b, libre] = 255
    for x0, y0, x1, y1 in ajeno: r[max(y0 - y - m - 2, 0):max(y1 - y - m + 2, 0), max(x0 - x - m - 2, 0):max(x1 - x - m + 2, 0)] = 255      # letras de otro cuadro que asoman en este
    if c.get('borrar'): bx, by, bw, bh, _ = c['borrar']; r[max(by - 3, 0):by + bh + 3, max(bx - 3, 0):bx + bw + 3] = 255
    return r

def abrir(D):
    with crono('pypdfium2'): pdf = pypdfium2.PdfDocument(D['pdf'])
    with crono('pdfplumber'): D['plumber'] = pdfplumber.open(D['pdf']); hojas = D['plumber'].pages; [pg.chars for pg in hojas]
    D['texto2'] = []
    if len(pdf) != len(hojas): D['avisos'].append('las dos herramientas cuentan distinto número de hojas')
    D['claras'] = []; D['hojas'] = len(pdf); D['huella'] = hashlib.sha256(open(D['pdf'], 'rb').read()).hexdigest(); D['imgs'], D['letras'] = [], []
    for i, pg in enumerate(D['plumber'].pages):
        rgb = pagina_en_color(pdf[i]); g = pagina_en_gris(rgb); g = g if pg.chars else enderezar(g); L = letras_hoja(pg); zonas, claras, ocultas = realzar(rgb, g, L); fuera = {l[0] for l in ocultas}
        vis = [l[:6] for l in L if l[5].isspace() or l[0] not in fuera and (g[l[2]:l[4], l[1]:l[3]] < 200).any()]      # solo cuenta la letra que se ve en la hoja
        D['imgs'].append(g); D['letras'].append(vis); D['claras'].append(zonas)
        with crono('pypdfium2'): D['texto2'].append(pdf[i].get_textpage())
        ven = {l[0] for l in vis}; ocultas = [l[5] for l in L if l[0] not in ven]
        if claras: D['avisos'].append(f'hoja {i + 1}: {len(claras)} letras muy claras, leídas con más contraste: «{"".join(l[5] for l in claras)[:60]}»')
        if ocultas: D['avisos'].append(f'hoja {i + 1}: {len(ocultas)} letras del archivo no se distinguen del fondo y no se usan: «{"".join(ocultas)[:60]}»')

RELEVO = ('avisos', 'hojas', 'huella', 'letras', 'ajenas', 'textos', 'cuadros', 'ubicacion', 'cabeceras_leidas', 'version', 'formato')
def entregar(D, ruta):
    """Deja lo que «alistar» ya sacó del PDF, hojas, letras, cuadros y texto interno, para que las órdenes siguientes no lo abran ni lo ubiquen otra vez. «cerrar» lo borra."""
    D['textos'] = {c['id']: del_archivo(D, c) for c in D['cuadros'] if not c['blanco']}; d = os.path.join(ruta, 'relevo'); os.makedirs(d, exist_ok=True)
    for i, g in enumerate(D['imgs']): cv2.imwrite(os.path.join(d, f'{i}.png'), g, [cv2.IMWRITE_PNG_COMPRESSION, 1])
    guardar(os.path.join(d, 'relevo.json'), {k: D[k] for k in RELEVO})

def retomar(D, ruta, *solo):
    """Recibe lo que dejó «alistar», todo o solo lo que se pida, y las hojas."""
    d = os.path.join(ruta, 'relevo'); x = cargar(os.path.join(d, 'relevo.json')); D.update({k: x[k] for k in solo or RELEVO}); D['recortes'] = {}
    with crono('OpenCV'): D['imgs'] = [cv2.imread(os.path.join(d, f'{i}.png'), 0) for i in range(x['hojas'])]

def repartir(D):
    """Cada letra del archivo pertenece a un solo cuadro: el que tiene su centro. Si cae sobre una línea, al de la tabla que más la toca. El cuadro crece hasta cubrir sus letras."""
    D['dueno'], D['ajenas'] = [], {}
    for p, L in enumerate(D['letras']):
        Cs = [c for c in D['cuadros'] if c['pag'] == p]; tabla = [bool(re.match(r'Cabecera|Opción|[1-9]', c['id'])) for c in Cs]; M = {}
        if Cs and L:
            r = np.array([c['rect'] for c in Cs]); x, y, w, h = r.T; area = w * h; b = np.array([l[1:5] for l in L]); x0, y0, x1, y1 = (b[:, [i]] for i in range(4)); cuerpo = (x1 - x0) * (y1 - y0); es = np.array(tabla)
            toca = np.maximum(np.minimum(x1, x + w) - np.maximum(x0, x), 0) * np.maximum(np.minimum(y1, y + h) - np.maximum(y0, y), 0); dentro = (2 * x <= x0 + x1) & (x0 + x1 <= 2 * (x + w)) & (2 * y <= y0 + y1) & (y0 + y1 <= 2 * (y + h)); iguales = {}
            def menor(k, q): return int(np.where(q, area, np.iinfo(np.int64).max).argmin()) if q.any() else None
            def mayor(k, q): return int(np.where(q, toca[k], -1).argmax()) if q.any() else None
            for k, l in enumerate(L):
                if l[5].isspace(): continue
                q = menor(k, dentro[k] & es)
                if q is None: q = mayor(k, es & (toca[k] > .1 * cuerpo[k]))
                if q is None: q = menor(k, dentro[k])
                if q is None: q = mayor(k, toca[k] > 0)
                if q is not None: M[l[0]] = iguales.setdefault(q, [c['id'] for c in Cs if c['rect'] == Cs[q]['rect']])
            asoma = toca > np.where(es, .2 * cuerpo, 0)
            for k, l in enumerate(L):
                if l[0] in M:
                    for q in np.flatnonzero(asoma[k]):
                        if Cs[q]['id'] not in M[l[0]]: D['ajenas'].setdefault(Cs[q]['id'], []).append(l[1:5])
        tabla = [c for c, s in zip(Cs, tabla) if s]
        D['dueno'].append(M); suyas = {}                                           # el cuadro crece hasta sus letras
        for l in L:
            for i in M.get(l[0], ()): suyas.setdefault(i, []).append(l[1:5])
        for c in tabla:
            if c['id'] not in suyas: continue
            x, y, w, h = c['rect']; m = c['margen']; y0, y1 = min(l[1] for l in suyas[c['id']]) - m, max(l[3] for l in suyas[c['id']]) + m
            if y - y0 > 3 + m or y1 - y - h > 3 + m: c['rect'] = [x, min(y, y0), w, max(y + h, y1) - min(y, y0)]

def del_archivo(D, c):
    """Lectura directa del archivo en el lugar del cuadro: pdfplumber lee y pypdfium2 comprueba. Los espacios salen del hueco entre letras, que es lo que se ve en la hoja:
    así se leen igual los PDF que no los traen escritos y los que los traen donde no van. Lo que «alistar» ya sacó del PDF no se saca otra vez."""
    if 'textos' in D: return D['textos'].get(c['id'], ('', ''))
    p = c['pag']; x, y, w, h = c['rect']; e = 72 / DPI; vis = {v[0] for v in D['letras'][p] if not v[5].isspace()}; pg = D['plumber'].pages[p]
    if 'dueno' in D: vis &= {i for i, q in D['dueno'][p].items() if c.get('id') in q}
    if not vis: return '', ''
    caja = (max(x * e, 0), max(y * e, 0), min((x + w) * e, float(pg.width)), min((y + h) * e, float(pg.height)))
    with crono('pdfplumber'):
        suyos = {id(pg.chars[i]) for i in vis}; q = pg.filter(lambda o: o['object_type'] == 'char' and id(o) in suyos)
        a = (q if 'dueno' in D else q.crop(caja, strict=False)).extract_text(x_tolerance_ratio=HUECO) or ''
    if 'dueno' in D: L = [v for v in D['letras'][p] if v[0] in vis]; caja = (min(v[1] for v in L) * e, min(v[2] for v in L) * e + 1, max(v[3] for v in L) * e, max(v[4] for v in L) * e - 1)
    with crono('pypdfium2'): b = D['texto2'][p].get_text_bounded(left=caja[0], bottom=float(pg.height) - caja[3], right=caja[2], top=float(pg.height) - caja[1])
    return a, b

def zona(D, c, img):
    """Cuánta de la tinta del cuadro tiene letra del archivo debajo."""
    x, y, w, h = c['rect']; m = c['margen']; tinta = img < (128 if (img < 128).any() else 200); total = int(tinta.sum()); tapa = np.zeros(img.shape, bool)
    for _, x0, y0, x1, y1, t in D['letras'][c['pag']]:
        if not t.isspace() and x0 < x + w and x1 > x and y0 < y + h and y1 > y: tapa[max(y0 - y - m - 3, 0):max(y1 - y - m + 3, 0), max(x0 - x - m - 3, 0):max(x1 - x - m + 3, 0)] = True
    con = int((tinta & tapa).sum()) / total if total else 0
    return 'digital' if con >= .9 else 'imagen' if con < .02 else 'mixta'

def nombres_cabecera(K):
    """Todas las formas conocidas de cada cabecera, con el número que le toca en la base y si va dentro de otra."""
    n = {int(r.split()[1]) for r in K if re.fullmatch(r'Cabecera \d+', r)}
    return [(i, clave(t).lower(), False) for i in n for t in [K[f'Cabecera {i}'][0]] + versiones.CABECERAS.get(i, [])] + [(i, clave(t).lower(), True) for i, L in versiones.DENTRO.items() for t in L]

def reconocer(leidos, N):
    """Cada cabecera leída con la que significa lo mismo, sin exigir el orden ni el texto exacto de una versión. None = no se reconoce."""
    sim = sorted(((parecido(clave(t).lower(), b), i, k) for i, t in enumerate(leidos) if norm(t) for k, (_, b, _) in enumerate(N)), reverse=True); r = [None] * len(leidos); usados = set()
    for s, i, k in sim:
        if s < .75: break
        n, _, dentro = N[k]
        if r[i] is None and (n, dentro) not in usados: r[i] = n; usados.add((n, dentro))
    por_texto = [x is not None for x in r]; puntos = [(i, x) for i, x in enumerate(r) if x]
    for (i0, a), (i1, b) in zip(puntos, puntos[1:]):                               # las no reconocidas, por su posición entre dos seguras
        if i1 - i0 == b - a and not set(range(a + 1, b)) & set(r):
            for k in range(1, i1 - i0): r[i0 + k] = a + k
    return r, por_texto

def ubicar_cuadros(D):
    K, OPC = D['K'], D['opciones']; N = nombres_cabecera(K); total = len(CLASES) + len(OPC); D.pop('dueno', None); D['ajenas'] = {}; rapido = D['turnos'].setdefault(LETRA, Turno(LETRA))
    D['cuadros'], D['ubicacion'], cabs, valores, sueltos, regiones, pies, tablas = [], [], [], [], [], [], [], []; LINEAS.clear(); arriba_de = None
    def nuevo(ident, tipo, pag, rect, clase, ref=None, margen=5, **k):
        c = {'id': ident, 'tipo': tipo, 'pag': pag, 'rect': [int(v) for v in rect], 'margen': margen, 'clase': clase, 'ref': ref, 'molde': ref, **k}; D['cuadros'].append(c); return c
    def vistazo(p, r):
        c = {'pag': p, 'rect': r, 'margen': 5}; return norm(del_archivo(D, c)[0]) or norm(rapido.leer(recorte(D, c))[0])
    for p, g in enumerate(D['imgs']):
        H, W = g.shape; celdas, fuera, nota = ubicar(g, D['plumber'].pages[p]); D['ubicacion'].append(nota); sueltos += [(p, r) for r in fuera]
        arriba, abajo = (min(c[1] for c in celdas), max(c[1] + c[3] for c in celdas)) if celdas else (0, 0); pie = max(int(H * .9), abajo + 8)
        if arriba > 20: regiones.append((p, (0, 0, int(W * .6), arriba - 10), 'Encabezado')); arriba_de = p, arriba - 10
        elif not celdas and arriba_de:                                             # hoja sin tabla: su encabezado es el que se repite arriba de las otras, con el mismo logo
            q, b = arriba_de; otra = D['imgs'][q]
            if otra.shape == g.shape and (cv2.absdiff(otra[:b], g[:b]) > 60).mean() < .001: regiones.append((p, (0, 0, int(W * .6), b), 'Encabezado')); abajo = b - 20
        if H - pie > 30: pies.append((p, (0, pie, W, H - pie)))
        for r in parrafos(g, abajo + 20 if celdas or abajo else 0, pie): regiones.append((p, r, None))
        if not celdas: continue
        tablas.append((p, (min(c[0] for c in celdas), arriba, max(c[0] + c[2] for c in celdas) - min(c[0] for c in celdas), abajo - arriba)))
        celdas.sort(key=lambda r: (r[1], r[0])); izq = min(r[0] for r in celdas); fila1 = sorted((r for r in celdas if p == 0 and abs(r[1] - celdas[0][1]) < 15), key=lambda r: r[0])
        col = [r for r in celdas if abs(r[0] - izq) < 25]
        for i, r in enumerate(fila1[1:], 1):                                       # en la primera fila hay otra cabecera: por su texto o por el lugar del molde
            t = vistazo(p, r)
            if max(parecido(clave(t).lower(), b) for k, b, _ in N if k < 5) > .7 or (i == 2 and len(fila1) == 6): col.insert(1, r); break
        aqui = []
        for r in col:
            if hay_tinta(recorte(D, {'pag': p, 'rect': r, 'margen': 5})): cabs.append((p, r, vistazo(p, r)))
            aqui.append((r, len(cabs) - 1))                                        # sin texto: sigue la cabecera anterior
        for r in celdas:
            if r in col: continue
            cy = r[1] + r[3] / 2; pos = [(e, n) for e, n in aqui if e[0] < r[0] and e[1] - 5 <= cy <= e[1] + e[3] + 5]
            valores.append((p, r, max(pos)[1] if pos else -1))
    sigue = {}                                                                     # una cabecera cortada por el cambio de hoja: su final va arriba en la hoja siguiente
    for i in range(1, len(cabs)):
        a, b = clave(cabs[i - 1][2]).lower(), clave(cabs[i][2]).lower(); s = lambda t: max(parecido(t, k) for _, k, _ in N)
        if cabs[i][0] == cabs[i - 1][0] + 1 and s(a + b) >= .95 and max(s(a), s(b)) < .95: sigue[i] = i - 1      # juntas dicen una cabecera y ninguna la dice sola: «convocatoria» se parece a otras, pero no es una
    enteras = [i for i in range(len(cabs)) if i not in sigue]; textos = [cabs[i][2] + (' ' + cabs[i + 1][2] if i + 1 in sigue else '') for i in enteras]
    num, por_texto = reconocer(textos, N); numero = [None] * len(cabs); ids = [None] * len(cabs)
    for i, n in zip(enteras, num): numero[i] = n
    for i, j in sigue.items(): numero[i] = numero[j]
    D['cabeceras_leidas'] = [{'texto': t, 'numero': n, 'por_texto': q} for t, n, q in zip(textos, num, por_texto)]
    libres = 0
    for i, ((p, r, t), n) in enumerate(zip(cabs, numero)):
        ids[i] = f'Cabecera {n}'
        if i in sigue: nuevo(f'{ids[i - 1]}, sigue', 'texto', p, r, 'corto', molde=f'Cabecera {n}' if n else None, parte=True); ids[i] = ids[i - 1]
        elif not n: libres += 1; ids[i] = f'Cabecera desconocida {libres}'; nuevo(ids[i], 'texto', p, r, 'corto')
        elif ids[i] in ids[:i]: ids[i] += f', otra {i}'; nuevo(ids[i], 'texto', p, r, 'corto', molde=f'Cabecera {n}')
        else: nuevo(ids[i], 'texto', p, r, 'corto', ids[i], parte=i + 1 in sigue)
    grupos = {}
    for p, r, i in valores: grupos.setdefault((numero[i] or 0) if i >= 0 else 0, []).append((p, r, ids[i] if i >= 0 else None))
    ceros = [('0', p, r) for p, r in [x[:2] for x in grupos.pop(0, [])] + sueltos]
    for n, V in sorted(grupos.items()):
        k = OPC.get(n)
        if k and len(V) not in (k, 2 * k) and len(W := [x for v in V for x in separar_casillas(D, *v)]) == k: V = W
        if k and len(V) not in (k, 2 * k):                                         # una columna vacía de más no es una opción: se aparta solo si así cada casilla queda con la suya
            W = [v for v in V if hay_tinta(recorte(D, {'pag': v[0], 'rect': v[1], 'margen': 5}))]
            if len(W) in (k, 2 * k) and all(casilla(recorte(D, {'pag': p, 'rect': r, 'margen': 5})) for p, r, _ in W[:k]): D['avisos'].append(f'cabecera {n}: {len(V) - len(W)} cuadros vacíos de más, sin opción'); V = W
        if k and len(V) in (k, 2 * k):
            for i in range(k):
                p, r, h = V[i]; q = casilla(recorte(D, {'pag': p, 'rect': r, 'margen': 5})); nuevo(f'{n}.{i + 1}', 'casilla', p, r, 'corto', caja=q, cabecera=h)
                if len(V) == 2 * k: p, r, _ = V[i + k]; q = None
                nuevo(f'Opción {n}.{i + 1}', 'texto', p, r, 'corto', f'Opción {n}.{i + 1}', borrar=q)
            continue
        impresos = f'Texto impreso {n}' in K
        for i, (p, r, h) in enumerate(V, 1):
            c = nuevo(f'{n}.{i}', 'texto', p, r, CLASES.get(n, 'corto'), f'Texto impreso {n}' if impresos and i == 1 else None, cabecera=h, molde=f'Texto impreso {n}' if impresos else None, parte=impresos and len(V) > 1)
            if n in CON_PARRAFO and len(renglones(recorte(D, c))) > 3: c['clase'] = 'largo'
    previa = {}
    for p, r, nombre in regiones:
        img = D['imgs'][p][r[1]:r[1] + r[3], r[0]:r[0] + r[2]]
        if not hay_tinta(img): continue
        if nombre:
            chica = cv2.resize(img, (300, 60), interpolation=cv2.INTER_AREA).astype(float); antes = previa.get(nombre)
            if antes is not None and np.abs(chica - antes).mean() < .05 * max((255 - antes).mean(), 1) * 2: continue      # se repite igual en cada hoja
            nuevo(nombre if antes is None else f'{nombre}, hoja {p + 1}', 'texto', p, r, 'corto', nombre if antes is None else None, 0, molde=nombre); previa.setdefault(nombre, chica)
        else:
            t = vistazo(p, r); ref = next((k for k in K if k.startswith('Datos personales') and k not in {c['id'] for c in D['cuadros']} and parecido(t[:200], norm(K[k][0])[:200]) > .6), None)
            if ref: nuevo(ref, 'texto', p, r, 'largo', ref, 0)
            else: ceros.append(('0', p, r))
    for p, r in pies:
        if not hay_tinta(D['imgs'][p][r[1]:r[1] + r[3], r[0]:r[0] + r[2]]): continue
        nuevo('Pie de página' if p == 0 else f'Pie de página, hoja {p + 1}', 'texto', p, r, 'cifras', 'Pie de página' if p == 0 else None, 0, molde='Pie de página')
    for p, g in enumerate(D['imgs']):                                              # lo que quede en la hoja fuera de todo lo anterior: sellos, notas al margen
        resto = ((cv2.medianBlur(g, 3) < 128) & (cv2.dilate(lineas(g, True), np.ones((9, 9), np.uint8)) == 0)).astype(np.uint8)
        for x, y, w, h in [c['rect'] for c in D['cuadros'] if c['pag'] == p] + [r for q, r, _ in regiones if q == p] + [r for _, q, r in ceros if q == p] + [r for q, r in tablas if q == p]: resto[max(y - 6, 0):y + h + 6, max(x - 6, 0):x + w + 6] = 0
        for r in manchas(resto, 60):
            if r[0] > g.shape[1] * .55 and any(q == p and n and r[1] + r[3] <= z[1] + z[3] + 20 for q, z, n in regiones): D['ubicacion'][p]['logo'] = list(r)      # el molde lo da como imagen, no como texto
            else: ceros.append(('0', p, r))
    for i, (_, p, r) in enumerate(ceros, 1): nuevo(f'0.{i}', 'texto', p, r, 'cifras', None, 0)
    pie1 = next((vistazo(c['pag'], c['rect']) for c in D['cuadros'] if c['id'] == 'Pie de página'), ''); m = re.search(PAGINA, pie1); v = re.search(r'Versi[óo]n\s*:?\s*(\d+\.\d+)', pie1)
    repartir(D); D['cuadros'] = [c for c in D['cuadros'] if not (c['id'].startswith('0.') and c['id'] in D['ajenas'] and not hay_tinta(recorte(D, c)))]      # solo tenía letras de otro cuadro
    for c in D['cuadros']:                                                         # al repartir las letras el recorte puede crecer: la casilla se ubica otra vez en el definitivo
        if c['tipo'] == 'casilla': c['caja'] = casilla(recorte(D, c))
        elif c.get('borrar'): b = c.pop('borrar'); c['borrar'] = casilla(recorte(D, c)) or b
    for c in D['cuadros']:
        img = recorte(D, c); c['blanco'] = not hay_tinta(img); c['zona'] = zona(D, c, img); c['lecturas'] = []; c['usados'] = []; c['leyeron'] = []; c['tramos'] = []
        if c['tipo'] == 'texto' and c['molde'] and c['zona'] == 'digital': a = del_archivo(D, c)[0]; c['conocido'] = bool(impreso(K, c, re.sub('[☒☐⛝]', '', a) if c.get('borrar') else a))
    if m and int(m.group(2)) != D['hojas']: D['avisos'].append(f'el pie anuncia {m.group(2)} hojas y el archivo tiene {D["hojas"]}')
    hechas = {n for n in numero if n}; mismo_codigo = all(x in pie1 for x in FORMATO); D['version'] = v.group(1) if v else None
    D['formato'] = 'igual' if len(hechas) == total and mismo_codigo and all(por_texto) else 'variante' if len(hechas) >= total / 2 else 'otro'

# ======================================================================= expediente: tramos y decisiones (etapas 5 y 7)
def grupo(c):
    z = 'digital' if c['zona'] == 'digital' else 'imagen'
    return next(g for g in GRUPOS if g['zona'] in ('ambas', z) and (not g['clases'] or c['clase'] in g['clases']))

def leen(c):
    """Los lectores de este cuadro. Haiku y Sonnet no gastan en lo impreso que el archivo ya mostró idéntico al formulario: ahí basta con el archivo y un lector de letra."""
    if c['tipo'] == 'casilla': return [CASILLAS] if c['zona'] != 'digital' else []
    return [n for n in grupo(c)['leen'] if not (c.get('conocido') and n in SESIONES)]

def anotar(c, lector, texto, desde=None, hasta=None, objetivo=None):
    if norm(texto): c['lecturas'].append({'lector': lector, 'texto': texto, 'desde': desde, 'hasta': hasta, 'objetivo': objetivo})

def tramar(c, pegar=True):
    """Parte el cuadro en tramos donde todos dicen lo mismo y tramos donde difieren. El eje es la primera lectura."""
    if not c['lecturas']: return []
    P = norm(c['lecturas'][0]['texto']).split(); mapas, cortes = [], []
    for l in c['lecturas']:
        T = norm(l['texto']).split()
        if l['desde'] is not None: T = P[:l['desde']] + T + P[l['hasta']:]         # leyó solo unos renglones: vota solo ahí
        ops = [o for o in difflib.SequenceMatcher(None, P, T, autojunk=False).get_opcodes()]; obj = l['objetivo']
        cortes += [(i1, i2) for o, i1, i2, *_ in ops if o != 'equal' and (obj is None or any(i1 <= b and i2 >= a for a, b in obj))]
        mapas.append((l['lector'], T, [(0, 0, 0)] + [(i1, i2, j1) for o, i1, i2, j1, _ in ops if o == 'equal'] + [(len(P), len(P), len(T))], obj))
        if obj: cortes += [(a, b) for a, b in obj if a == b]
    unidos = []
    for a, b in sorted(cortes):
        if unidos and (a < unidos[-1][1] or (pegar and a == unidos[-1][1]) or [a, b] == unidos[-1]): unidos[-1][1] = max(b, unidos[-1][1])
        else: unidos.append([a, b])
    limites, i = [], 0
    for a, b in unidos + [[len(P), len(P) + 1]]:
        borde = sorted({i, a} | {x for *_, obj in mapas for o in obj or [] for x in o if i < x < a}) if a > i else []
        limites += [(*x, False) for x in zip(borde, borde[1:])]
        if b <= len(P): limites.append((a, b, True))
        i = b
    tramos = []
    for a, b, difieren in limites:
        votos = {}
        for lector, T, igual, obj in mapas:
            if obj is not None and not any(a <= y and b >= x and (a < y and b > x or a == b or x == y) for x, y in obj): continue
            dentro = [j + a - i1 for i1, i2, j in igual if i1 <= a and b <= i2]
            if dentro and not difieren: ja, jb = dentro[0], dentro[0] + b - a              # lo añadido al borde pertenece al tramo vecino
            else: ja = min((j + a - i1 for i1, i2, j in igual if i1 <= a <= i2), default=None); jb = max((j + b - i1 for i1, i2, j in igual if i1 <= b <= i2), default=None)
            if ja is None or jb is None: continue
            t = ' '.join(T[ja:jb])
            if ilegible(t): continue
            for ls in votos.values():
                if lector in ls: ls.remove(lector)                                 # si volvió a mirar este trozo, vale su última lectura
            votos.setdefault(t, []).append(lector)
        votos = {v: ls for v, ls in votos.items() if ls}
        if votos: tramos.append({'a': a, 'b': b, 'votos': votos})
    return tramos

def rasgos_en_juego(versiones):
    """Las clases de letra en que difieren las versiones."""
    r = set(); base = max(versiones, key=len)
    for v in versiones:
        for o, i1, i2, j1, j2 in difflib.SequenceMatcher(None, base, v, autojunk=False).get_opcodes():
            if o != 'equal': r |= {rasgo(x) for x in base[i1:i2] + v[j1:j2]}
    return sorted(r)

def respaldo(D, votos):
    """Votos por origen: de cada origen cuenta su lector más fuerte en lo que se discute, y cada otro que lo acompañe suma la cuarta parte de su peso."""
    R = rasgos_en_juego(list(votos)); sal = {}
    for v, ls in votos.items():
        o = {}
        for l in ls: o.setdefault(ORIGEN[l], []).append(peso(D, l, R))
        sal[v] = round(sum(max(p) + (sum(p) - max(p)) / 4 for p in o.values()), 2)
    return sal

def juntar(votos):
    """Reúne las versiones que en realidad son la misma: las que solo cambian en espacios y las que en la imagen se ven igual que el texto del archivo.
    Devuelve las versiones y si alguna se unió por la forma."""
    if any(re.search('[☐☒]', v) and any(ORIGEN[l] != 'letra' for l in ls) for v, ls in votos.items()):             # un lector de letra no sabe leer casillas: ahí no vota
        votos = {v: q for v, ls in votos.items() if (q := [l for l in ls if ORIGEN[l] != 'letra'])}
    G = {}
    for v, ls in votos.items(): G.setdefault(clave(v), {})[v] = ls
    def orden(x): v, ls = x; o = {ORIGEN[l] for l in ls}; return len(o), 'archivo' in o, 'vision' in o, len(ls)
    V = {max(g.items(), key=orden)[0]: [l for ls in g.values() for l in ls] for g in G.values()}
    A = [v for v, ls in V.items() if v and any(ORIGEN[l] == 'archivo' for l in ls)]; forma = False
    if len(A) == 1:
        for v in [v for v in V if v and v != A[0] and silueta(v) == silueta(A[0]) and v.count('_') <= A[0].count('_')]: V[A[0]] = V[A[0]] + V.pop(v); forma = True
    return V, forma

def resolver(D, votos, agotado=False, partir=True):
    """Devuelve estado, texto y por qué. Cuentan los orígenes que coinciden (archivo, letra, visión), no las notas:
      dos orígenes de acuerdo resuelven, y uno solo que se aparte no los bloquea;
      si la imagen contradice al archivo, solo vale enseguida cuando ve algo de más (un signo, un texto agregado); cambiar una letra por otra queda para una persona;
      para quitar algo hacen falta letra y visión, o archivo y visión si lo que sobra no tiene palabras.
    El desempate es solo para el trozo que se quedaría vacío teniendo lecturas: nadie coincide, ninguna tiene ventaja y no hay texto interno. Ahí queda la primera registrada."""
    V, forma = juntar(votos); O = {v: {ORIGEN[l] for l in ls} for v, ls in V.items()}
    if len(V) == 1: v = next(iter(V)); return ('resuelto' if forma else 'confirmado', v, 'forma' if forma else 'acuerdo') if len(O[v]) > 1 else ('aviso' if agotado else 'abierto', v, 'una sola fuente')
    A = [v for v in V if 'archivo' in O[v]]; dobles = [v for v in V if len(O[v]) > 1]; palabra = lambda v: bool(re.search(r'\w\w', v))
    demas = lambda m: bool(A) and all(not a or (s := sobrante(a, m)) is not None and not re.search(r'\w', s) for a in A)      # la imagen muestra lo del archivo y algo más
    if len(dobles) == 1:
        m = dobles[0]; resto = [v for v in V if v != m]
        if not m:
            if ('archivo' in O[m] or not A) and ({'letra', 'vision'} <= O[m] or 'vision' in O[m] and not any(map(palabra, resto))): return 'quitado', '', 'acuerdo'
        elif 'archivo' in O[m]:
            if {'letra', 'vision'} <= O[m] or not any('vision' in O[v] and agregado(m, v) for v in resto): return 'resuelto', m, 'acuerdo'
        elif not A or demas(m): return 'resuelto', m, 'acuerdo'
    elif len(dobles) == 2:
        x = [v for v in dobles if v and 'archivo' not in O[v] and demas(v)] or [v for v in dobles if v and agotado and {'archivo', 'vision'} <= O[v]]
        if len(x) == 1: return 'resuelto', x[0], 'acuerdo'
    junto = por_partes(D, V, agotado) if partir else None
    if junto: return junto
    W = respaldo(D, V); con = sorted((v for v in V if v), key=lambda v: -W[v])
    if not agotado: return 'abierto', con[0], ''
    con = [v for v in con if re.search(r'\w|[☐☒]', v)] or con                      # unas rayas sueltas no le ganan a un texto
    a = [v for v in A if v]
    if len(con) == 1 or W[con[0]] - W[con[1]] >= D['reglas']['margen']: return 'aviso', con[0], 'peso'
    return ('aviso', a[0], 'archivo') if len(a) == 1 else ('aviso', next(v for v in V if v in con), 'desempate')

def decidir(D, votos, agotado=False, partir=True): return resolver(D, votos, agotado, partir)[:2]

def por_partes(D, V, agotado):
    """Un trozo donde cada lector falló en una palabra distinta: se decide palabra por palabra, con las mismas reglas."""
    W = respaldo(D, V); eje = max((v for v in V if v), key=lambda v: (len(v.split()), W[v])); orden = [eje] + [v for v in V if v != eje]
    partes = tramar({'lecturas': [{'lector': l, 'texto': v, 'desde': None, 'hasta': None, 'objetivo': None} for v in orden for l in V[v]]}, False)
    if len(partes) < 2 or any(t['a'] == t['b'] for t in partes): return None
    R = [resolver(D, t['votos'], agotado, False) for t in partes]; estados = {r[0] for r in R}; texto = ' '.join(r[1] for r in R if r[1])
    if 'abierto' in estados or any(r[2] == 'desempate' for r in R): return None
    return 'aviso' if 'aviso' in estados else 'resuelto' if texto else 'quitado', texto, 'por partes'

FIRMES = ('confirmado', 'resuelto', 'quitado')

def cierra(t):
    """Lo que la base puede cerrar: lo firme y el desempate de una diferencia leve, como un guion. Lo demás que quedó en duda conserva su texto y lo mira una persona."""
    return t['estado'] in FIRMES or t.get('por') == 'desempate' and len({re.sub(r'[\W_]', '', v) for v in t['votos'] if v}) == 1 and not any(re.search('[☐☒]', v) for v in t['votos'])

def revisar(D, c, agotado=False):
    if c['blanco']: c['tramos'] = []; return
    if c['tipo'] == 'casilla':
        votos = {}
        for q, x in {l['lector']: l['texto'] for l in c['lecturas']}.items(): votos.setdefault(x, []).append(q)      # de cada uno, su última mirada
        o = {v: len({ORIGEN[l] for l in ls}) for v, ls in votos.items()}; orden = sorted(o, key=lambda v: -o[v])
        gana = orden and o[orden[0]] > 1 and (len(orden) == 1 or o[orden[1]] < o[orden[0]])
        if gana and not agotado and any('pdfplumber' in ls for ls in votos.values()) and 'pdfplumber' not in votos[orden[0]]: gana = False      # contradice el texto del PDF: decide el juez final
        c['tramos'] = [{'a': 0, 'b': 1, 'votos': votos, 'estado': ('confirmado' if len(orden) == 1 else 'resuelto') if gana else 'abierto' if not agotado else 'aviso' if orden else 'no_leido',
                        'texto': orden[0] if orden else '', 'por': 'acuerdo' if gana else '' if not agotado or not orden else 'una sola fuente' if len(orden) == 1 else 'desempate'}]
        return
    enteras = [(l, k) for l in c['lecturas'] if l['desde'] is None and (k := impreso(D['K'], c, l['texto']))]; orig = {ORIGEN[l['lector']] for l, _ in enteras}      # igual a lo impreso en el formulario
    if orig - {'vision'} or orig and any(ORIGEN[l['lector']] != 'vision' and parecido(clave(l['texto']), clave(enteras[0][1])) > .8 for l in c['lecturas']):
        k = enteras[0][1]; votos = {k: []}
        for l in c['lecturas']:
            if l['desde'] is None: votos.setdefault(k if any(l is e for e, _ in enteras) else norm(l['texto']), []).append(l['lector'])
        c['tramos'] = [{'a': 0, 'b': len(norm(c['lecturas'][0]['texto']).split()), 'votos': votos, 'estado': 'confirmado', 'texto': k, 'por': 'formulario'}]; return
    c['tramos'] = tramar(c) or [{'a': 0, 'b': 0, 'votos': {}}]
    for t in c['tramos']: t['estado'], t['texto'], t['por'] = resolver(D, t['votos'], agotado) if t['votos'] else ('no_leido' if agotado else 'abierto', '', '')
    c.pop('signo', None)
    if not agotado and all(t['estado'] in FIRMES for t in c['tramos']) and falta_signo(D['K'], c, texto_final(c)):      # todos de acuerdo, pero no es lo que dice el formulario: lo mira alguien más antes de darlo por bueno
        c['signo'] = True
        for t in c['tramos']: t['estado'], t['por'] = 'abierto', ''

def testigos(c): return len({l['lector'] for l in c['lecturas']} - {'OpenCV'}) + len(c.get('trazos', {})) + ('igual2' in c)

def faltan_lecturas(c): return not c['blanco'] and c['id'][0].isdigit() and testigos(c) < 3      # la base pide tres lecturas de cada cuadro

def abiertos(c): return [] if c['blanco'] else [t for t in c['tramos'] if t['estado'] == 'abierto']

def util(D, c, juez):
    """¿Puede este juez cerrar alguna duda del cuadro? Se prueba dándole la razón a cada versión. Si con ninguna se cierra, llamarlo es gastar."""
    if c['tipo'] == 'casilla': return ORIGEN[juez] == 'vision' and bool(abiertos(c))
    if c.get('signo'): return True                                                 # puede ver el signo que falta
    return any(resolver(D, {**t['votos'], v: ls + [juez]}, False, False)[0] in FIRMES for t in abiertos(c) for v, ls in t['votos'].items())

def texto_final(c):
    """Arma el cuadro con los saltos de línea de la lectura que sirve de eje. Lo que nadie pudo demostrar se marca, no se inventa."""
    if c['blanco'] or not c['lecturas']: return ''
    if c['tipo'] == 'casilla': return c['tramos'][0]['texto'] if c['tramos'][0]['estado'] != 'no_leido' else ''
    seps = re.findall(r'\s+', c['lecturas'][0]['texto'].strip()) + ['']; sal = ''
    for t in c['tramos']:
        ps = ['[NO LEÍDO]'] if t['estado'] == 'no_leido' else t['texto'].split(); n = t['b'] - t['a']
        if ps and sal and not sal[-1].isspace(): sal += ' '
        for i, x in enumerate(ps): sal += x + ((seps[t['a'] + i] if len(ps) == n else seps[t['b'] - 1] if n and i == len(ps) - 1 else ' ') if t['a'] + i < len(seps) else ' ')
    return sal.strip()

def leidas(c):
    """Cada lectura con el nombre con que entra a la base."""
    L = dict(c.get('trazos', {}))
    for l in c['lecturas']:
        if l['lector'] != 'OpenCV': L[l['lector'] if l['lector'] not in L else f'{l["lector"]}, segunda lectura'] = l['texto']
    if 'igual2' in c: L.setdefault('pypdfium2', c['igual2'])
    return L

def porque(c):
    """Cómo se resolvió una diferencia, tal como pasó. Es lo que queda escrito en la base."""
    DICE = {'archivo': 'el texto interno', 'letra': 'la lectura de letra', 'vision': 'la visión', 'trazo': 'el trazo'}; R = []
    for t in c['tramos']:
        por = t.get('por')
        if por != 'formulario' and len(t['votos']) < 2 and c['tipo'] != 'casilla': continue
        ls = t['votos'].get(t['texto'], []) if c['tipo'] == 'casilla' else juntar(t['votos'])[0].get(t['texto'], [])
        R.append({'formulario': 'es un texto impreso del formulario y coincide con él', 'forma': 'en la imagen se ven igual y el texto interno dice cuál es', 'por partes': 'decidida palabra por palabra', 'peso': 'sin acuerdo: queda la lectura con mejor nota', 'archivo': 'sin acuerdo: queda el texto interno del PDF',
                  'desempate': f'sin acuerdo: queda la primera lectura registrada{f" ({ls[0]})" if ls else ""}'}.get(por) or 'coinciden ' + ' y '.join(DICE[o] for o in DICE if o in {ORIGEN[l] for l in ls}))
    return '; '.join(dict.fromkeys(R)) or ('solo cambian los espacios o los cortes de renglón' if len({clave(x) for x in leidas(c).values() if x}) < 2 else 'la diferencia no cambia lo que quedó escrito')

def afinar(D):
    """Etapa 6: el texto digital ya confirmado mide a los lectores de imagen que no hicieron falta para confirmarlo."""
    for c in D['cuadros']:
        if c['tipo'] != 'texto' or c['zona'] != 'digital' or c['ref']: continue
        for t in c['tramos']:
            if t['estado'] not in ('confirmado', 'resuelto') or not t['texto']: continue
            buenos = juntar(t['votos'])[0].get(t['texto'], [])
            for v, ls in t['votos'].items():
                for l in ls:
                    apoyo = {ORIGEN[x] for x in buenos if x != l}
                    if ORIGEN[l] != 'archivo' and 'archivo' in apoyo and len(apoyo) > 1: medir(D['notas'].setdefault(l, {}), v, t['texto'])

# ======================================================================= lectura y jueces (etapas 4 a 7)
def leer_documento(D):
    for n in sorted({l for c in D['cuadros'] if not c['blanco'] for l in leen(c)}, key=list(ABRIR).index): calibrar(D, n)      # etapa 3
    for c in D['cuadros']:
        if c['blanco']: continue
        img = recorte(D, c); a, b = del_archivo(D, c)
        if c['tipo'] == 'casilla':
            c['trazos'] = trazo(img, c['caja']) if c['caja'] else {}
            if len(set(c['trazos'].values())) == 1: anotar(c, 'OpenCV', c['trazos']['OpenCV, tinta'])
            if simbolo(a): anotar(c, 'pdfplumber', simbolo(a))
            continue
        if c.get('borrar'): a, b = (re.sub('[☒☐⛝]', '', x) for x in (a, b))
        if D['K'].get(c['ref'], ('', ''))[1] == 'calibracion' and norm(a): medir(D['notas'].setdefault('pdfplumber', {}), a, verdad_impresa(D['K'], c, a))
        anotar(c, 'pdfplumber', a)
        if norm(a):
            if sorted(clave(a)) != sorted(clave(b)): anotar(c, 'pypdfium2', b); D['notas'].setdefault('pypdfium2', D['notas'].get('pdfplumber', {}))
            else: c['igual2'] = b                                                  # leyó las mismas letras: no es otro voto, pero sí una lectura para la base
    for n in ABRIR:                                                                # 4b: un lector a la vez sobre todos sus cuadros
        if n in D['turnos']: D['turnos'][n].adelantar([recorte(D, c) for c in D['cuadros'] if not c['blanco'] and c['tipo'] != 'casilla' and n in leen(c)])
        for c in D['cuadros']:
            if c['blanco'] or n not in leen(c): continue
            if c['tipo'] == 'casilla': votar_casilla(c, n, calibrar(D, n).leer(recorte(D, c))[0]); continue
            t, cajas = D['turnos'][n].leer(recorte(D, c)); anotar(c, n, t); c['usados'].append(n); c['leyeron'].append(n)
            if cajas: c.setdefault('cajas', []).extend((*k, n) for k in cajas)
    for c in D['cuadros']:
        if c['tipo'] == 'texto' and c['zona'] != 'digital' and len(c['lecturas']) > 1:                     # sin archivo, el eje es el lector con mejor nota
            c['lecturas'].sort(key=lambda l: -peso(D, l['lector'], ['minuscula', 'tilde', 'mayuscula', 'digito', 'signo']))
        revisar(D, c)
    afinar(D)
    for c in D['cuadros']: revisar(D, c)
    orden = {g['nombre']: [j for j in D['reglas']['jueces'][g['nombre']] if j not in SESIONES] for g in GRUPOS}      # Haiku, cuando es juez, lo hace en su sesión
    for turno in range(max(map(len, orden.values()))):
        for juez in ABRIR:
            for c in D['cuadros']:
                j = orden[grupo(c)['nombre']]
                if turno < len(j) and j[turno] == juez and (faltan_lecturas(c) or util(D, c, juez)): juzgar(D, c, juez, faltan_lecturas(c))
    for c in D['cuadros']: c['suelta'] = c['tipo'] == 'texto' and not c['blanco'] and tinta_suelta(D, c)
    for c, motivo in comprobar_documento(D):                                       # etapa 9, primera vuelta: vuelve solo la parte afectada
        for juez in orden[grupo(c)['nombre']]:
            if juez in c['usados']: continue
            juzgar(D, c, juez, True)
            if c['id'] not in {x['id'] for x, _ in comprobar_documento(D)}: break
    D['examen'] = {}                                                               # lo que cada lector leyó en el lugar de los textos conocidos, sin volver a leer nada
    for c in D['cuadros']:
        if c['ref'] not in D['K']: continue
        for l in c['lecturas']:
            if l['desde'] is None: D['examen'].setdefault(l['lector'], {}).setdefault(c['ref'], l['texto'])
        if 'igual2' in c: D['examen'].setdefault('pypdfium2', {})[c['ref']] = c['igual2']
        for n in SESIONES:
            if senal(recorte(D, c)) in LEIDO[n]: D['examen'].setdefault(n, {})[c['ref']] = calibrar(D, n).leer(recorte(D, c))[0]

def votar_casilla(c, lector, texto):
    c['usados'].append(lector)
    if simbolo(texto): anotar(c, lector, simbolo(texto))

def franja(D, c, tramos):
    """Solo los renglones en duda, cuando los renglones de la imagen y los del eje son los mismos."""
    img = recorte(D, c)
    if not c['lecturas']: return img, None, None, None
    obj = [[t['a'], t['b']] for t in tramos]; filas = [len(norm(x).split()) for x in c['lecturas'][0]['texto'].splitlines() if x.strip()]; R = renglones(img)
    if len(R) != len(filas) or len(R) < 2: return img, None, None, obj
    ini = np.cumsum([0] + filas).tolist(); n = ini[-1]
    def fila(k): return next(i for i in range(len(filas)) if ini[i] <= min(max(k, 0), n - 1) < ini[i + 1])
    f0 = min(fila(a - (a == b)) for a, b in obj); f1 = max(fila(max(b - 1, a)) for a, b in obj)
    y0 = 0 if f0 == 0 else (R[f0 - 1][1] + R[f0][0]) // 2; y1 = img.shape[0] if f1 == len(R) - 1 else (R[f1][1] + R[f1 + 1][0]) // 2 + 1
    return img[y0:y1], ini[f0], ini[f1 + 1], obj

def juzgar(D, c, juez, entero=False):
    """Un juez lee una sola vez cada cuadro y suma su lectura. No borra ninguna, y solo opina de lo que está en duda: no reabre lo que los lectores ya tenían igual."""
    if juez in c['usados'] or c['tipo'] == 'casilla': return
    antes = len(abiertos(c)); t = calibrar(D, juez); dudas = abiertos(c); entero = entero or c.get('signo', False)
    if entero: img, desde, hasta, obj = recorte(D, c), None, None, [[x['a'], x['b']] for x in dudas] if c['lecturas'] and dudas else None if not c['lecturas'] or c.get('suelta') else []
    else: img, desde, hasta, obj = franja(D, c, dudas)
    texto, cajas = t.leer(img); anotar(c, juez, texto, desde, hasta, obj); c['usados'].append(juez)
    if desde is None: c['leyeron'].append(juez)                                    # lo leyó completo: sirve para calificarlo
    if cajas and desde is None:
        c.setdefault('cajas', []).extend((*k, juez) for k in cajas)
        if c.get('suelta'): c['suelta'] = tinta_suelta(D, c)
    revisar(D, c)
    if antes: c.setdefault('resolvio', []).append([juez, antes, len(abiertos(c))])      # dudas que había y las que dejó

def variante(D, c):
    """Un texto impreso que no dice lo de la base pero está bien leído: es otra versión del formulario, no un error."""
    if not c.get('ref') or c['blanco'] or not c['tramos'] or not all(map(cierra, c['tramos'])): return False
    if impreso(D['K'], c, texto_final(c)): return True
    return any('archivo' in {ORIGEN[l] for ls in juntar(t['votos'])[0].values() for l in ls} for t in c['tramos']) or parecido(clave(texto_final(c)), clave(D['K'][c['ref']][0])) < .9      # en un escaneado, casi igual es una letra mal leída

def comprobar_documento(D):
    """Etapa 9: los textos reservados, tinta sin texto y texto sin tinta. Devuelve lo que no pasa."""
    mal = []
    for c in D['cuadros']:
        if c['tipo'] != 'texto': continue
        t = norm(texto_final(c)); r = D['K'].get(c['ref'], ('', ''))
        if r[1] == 'verificacion' and clave(sin_pagina(t) if c['ref'] == 'Pie de página' else t) != clave(r[0]) and not variante(D, c): mal.append((c, 'texto reservado distinto'))
        elif c['blanco']: continue
        elif not t: mal.append((c, 'tinta sin texto'))
        elif c['suelta']: mal.append((c, 'tinta que ningún lector cubrió'))
    return mal

def tinta_suelta(D, c):
    """¿Queda en el cuadro algún grupo de tinta que ningún lector cubrió?"""
    img = recorte(D, c); m = (img < 128).astype(np.uint8); x, y, *_ = c['rect']; g = c['margen']
    cajas = [(x0 - x - g, y0 - y - g, x1 - x - g, y1 - y - g) for _, x0, y0, x1, y1, t in D['letras'][c['pag']] if not t.isspace()] + [k[:4] for k in c.get('cajas', [])]
    for x0, y0, x1, y1 in cajas:
        if x1 > 0 and y1 > 0: m[max(int(y0) - 8, 0):int(y1) + 8, max(int(x0) - 8, 0):int(x1) + 8] = 0
    return any(r[2] > 12 and r[3] > 12 for r in manchas(m, 60))

# ======================================================================= sesiones de Haiku y Sonnet (etapas 4 y 8)
def pintar_hojas(lista, ruta):
    """Los recortes numerados, en hojas, y la instrucción. Devuelve a qué cuadro corresponde cada número."""
    os.makedirs(ruta, exist_ok=True); ancho, indice, bloques, alto, hoja = 1280, {}, [], 0, 1
    lista.sort(key=lambda x: (x[0]['pag'], x[0]['rect'][1], x[0]['rect'][0]))
    def guardar():
        nonlocal bloques, alto, hoja
        cv2.imwrite(os.path.join(ruta, f'hoja{hoja}.png'), np.vstack(bloques)); bloques, alto, hoja = [], 0, hoja + 1
    for n, (c, img, desde, hasta, obj) in enumerate(lista, 1):
        ident = f'{n:02d}'; indice[ident] = [c['id'], desde, hasta, obj]; img, _ = preparar(img, borde=10); f = min(.65, (ancho - 100) / img.shape[1])
        img = cv2.resize(img, None, fx=f, fy=f, interpolation=cv2.INTER_AREA); b = np.full((max(img.shape[0], 34) + 8, ancho), 255, np.uint8)
        b[4:4 + img.shape[0], 90:90 + img.shape[1]] = img; cv2.putText(b, ident, (10, 28), cv2.FONT_HERSHEY_SIMPLEX, .9, 0, 2); b[-2:] = 0; b[:, 78:80] = 0
        if bloques and alto + b.shape[0] > 1300: guardar()
        bloques.append(b); alto += b.shape[0]
    if bloques: guardar()
    open(os.path.join(ruta, 'instruccion.txt'), 'w', encoding='utf-8').write(INSTRUCCION)
    return indice

def hojas_lectura(D, ruta, quien):
    """Haiku o Sonnet como lector del proceso: los cuadros que le tocan en esta combinación. En los escaneados van además, mezclados, los textos conocidos. No recibe lo que leyeron los demás."""
    suyos = [c for c in D['cuadros'] if not c['blanco'] and quien in leen(c)]
    if not suyos: return {}
    lista = suyos + ([c for c in D['cuadros'] if c['ref'] in D['K'] and c not in suyos and not c['blanco']] if escaneado(D) else []); por = {c['id']: c for c in lista}
    return {n: senal(recorte(D, por[x[0]])) for n, x in pintar_hojas([(c, recorte(D, c), None, None, None) for c in lista], ruta).items()}

def respuestas(ruta): return {str(k).strip().zfill(2): '' if str(v).strip() == 'NO_LEIDO' else str(v) for k, v in cargar(ruta).items()}

def gasto(carpeta):
    r = os.path.join(carpeta, 'tiempo.json'); return cargar(r) if os.path.exists(r) else {'segundos': 0, 'tokens': 0}

def hojas_dudas(D, ruta, quien):
    """Hojas con lo que sigue en duda. A Haiku, como juez, solo va lo que él puede cerrar; a Sonnet, al final, todo lo que quede. Mezclados y sin decirlo van unos textos
    conocidos: tres en un PDF digital, para saber que la sesión lee, y los 18 de calibración en un escaneado."""
    if quien != FINAL: duda = [c for c in D['cuadros'] if not c['blanco'] and quien in D['reglas']['jueces'][grupo(c)['nombre']] and quien not in c['usados'] and util(D, c, quien)]; faltan = set()
    else: faltan = {c['id'] for c, _ in comprobar_documento(D)}; duda = [c for c in D['cuadros'] if abiertos(c) or (c['id'] in faltan and not c['blanco'])]
    if not duda: return {}
    lista = []
    for c in duda:
        obj = [[t['a'], t['b']] for t in abiertos(c) or c['tramos']] if c['lecturas'] else None
        if c['tipo'] == 'casilla': lista.append((c, recorte(D, c), None, None, None))
        elif c['ref'] in D['K'] or quien in c['leyeron']: lista.append((c, recorte(D, c), None, None, obj))      # su segunda sesión lo mira completo
        else: lista.append((c, *franja(D, c, abiertos(c) or c['tramos'])))
    muestra = [c for c in D['cuadros'] if D['K'].get(c['ref'], ('', ''))[1] == 'calibracion' and c not in duda and not c['blanco'] and c['tipo'] == 'texto']
    if not escaneado(D): muestra = sorted(muestra, key=lambda c: abs(c['rect'][3] - 110))[:3]
    return pintar_hojas(lista + [(c, recorte(D, c), 'examen', None, None) for c in muestra], ruta)

def oir(D, quien, ruta):
    """Recibe la sesión de un juez: primero se califica con los textos conocidos y después vota en las dudas."""
    R = respuestas(ruta); g = gasto(os.path.dirname(ruta)); por = {c['id']: c for c in D['cuadros']}; cuenta = D['notas'].setdefault(quien, {}); indice = D['indices'][quien]; antes = D['uso'].get(quien, {}); papel = f'{quien}, dudas'
    leido = {k: R.get(k, '') for k in indice}; D['uso'][quien] = {'recortes': antes.get('recortes', 0) + len(leido), 'segundos': round(antes.get('segundos', 0) + g['segundos'], 1), 'sin_leer': antes.get('sin_leer', 0) + sum(not v for v in leido.values())}
    D['sesiones'][papel] = {**g, 'recortes': len(leido), 'sin_leer': sum(not v for v in leido.values())}
    for k, (ident, desde, hasta, obj) in indice.items():
        c = por[ident]
        if c['ref'] not in D['K'] or not leido[k] or desde not in ('examen', None): continue
        D['examen'].setdefault(quien, {}).setdefault(c['ref'], leido[k]); D['examen_papel'].setdefault(papel, {})[c['ref']] = leido[k]
        if desde == 'examen': medir(cuenta, leido[k], verdad_impresa(D['K'], c, leido[k]))
    for k, (ident, desde, hasta, obj) in indice.items():
        c = por[ident]
        if desde == 'examen': continue
        antes = len(abiertos(c))
        if c['tipo'] == 'casilla': votar_casilla(c, quien, leido[k])
        else: anotar(c, quien, leido[k], desde, hasta, obj); c['usados'].append(quien)
        revisar(D, c, quien == FINAL); c.setdefault('resolvio', []).append([papel, antes, sum(t['estado'] not in FIRMES for t in c['tramos'])])

# ======================================================================= registro (etapa 10)
def filas_ausentes(D):
    """Cabeceras que su versión sí trae y este PDF no. Solo se afirma si no queda nada sin ubicar: todas las hojas están, toda cabecera se reconoció por su texto,
    no sobra ningún cuadro sin lugar, todo quedó leído y el nombre de la fila no aparece en ningún texto. Si algo de eso falla, sigue pendiente y la base no cierra."""
    ids = {c['id'] for c in D['cuadros']}; n = [i for i in range(1, len(CLASES) + len(D['opciones']) + 1) if f'Cabecera {i}' not in ids | set(versiones.NO_TRAE.get(D['version'], ()))]
    if not n or not D['version'] or D['formato'] == 'otro' or any('anuncia' in a or 'distinto número' in a for a in D['avisos']) or not all(x['numero'] and x['por_texto'] for x in D['cabeceras_leidas']): return []
    if any(not c['blanco'] and (c['id'].startswith(('0.', 'Cabecera desconocida')) or c.get('suelta') or not all(map(cierra, c['tramos']))) for c in D['cuadros']): return []
    if not any(c['id'] == 'Pie de página' and (m := re.search(PAGINA, texto_final(c))) and int(m.group(2)) == D['hojas'] for c in D['cuadros']): return []
    todo = '|'.join(clave(texto_final(c)).lower() for c in D['cuadros']); nombres = nombres_cabecera(D['K'])
    return [i for i in n if not any(t in todo for j, t, _ in nombres if j == i)]

def no_trae(D): return {*versiones.NO_TRAE.get(D['version'], ()), *(r for n in filas_ausentes(D) for r in D['K'] if r == f'Cabecera {n}' or r == f'Texto impreso {n}' or r.startswith(f'Opción {n}.'))}

NOTA = {'lecturas_distintas': 'las lecturas no coinciden; quedó', 'no_leido': 'no se pudo leer completo; quedó', 'cabecera_desconocida': 'este texto no tiene lugar en el formulario:', 'cuadro_de_mas': 'es un cuadro de más; dice',
        'cabecera_texto_difiere': 'su cabecera no dice lo esperado; el cuadro dice', 'cabecera_contradictoria': 'su cabecera no corresponde a ese lugar; el cuadro dice', 'texto_conocido_difiere': 'un texto impreso del formulario no quedó igual:'}

def registrar(D, db=None):
    """Pasa el documento al esquema oficial. Con «db» entra a esa base, que tiene los demás: así crece la base única (unir.py). Sin ella se prueba en memoria, para saber qué queda por aclarar.
    El documento cierra aunque algo quede por aclarar: su nota sigue abierta en «incidencias», y D['pendiente_base'] la dice en palabras. Lo que depende de la versión del formulario se explica solo."""
    sql = open(ESQUEMA, encoding='utf-8').read(); propia = db is None
    if propia: db = sqlite3.connect(':memory:', isolation_level=None); db.executescript(sql); db.execute('BEGIN')
    a = D['documento']; ver = D['version'] or 'sin identificar'
    espacios = sql[sql.index('WITH RECURSIVE'):]; db.execute('INSERT INTO documentos (archivo) VALUES (?)', (a,)); db.execute(espacios[:espacios.index(';') + 1], {'archivo': a})
    por = {c['id']: c for c in D['cuadros']}; firmes = set(); metodos = set(D['examen']); miran = ['OpenCV, tinta', 'pdfplumber', 'pypdfium2']; faltan = no_trae(D); ausentes = set(filas_ausentes(D))
    def lectura(m, n, cab, k, x, blanco): db.execute('INSERT INTO lecturas (archivo, metodo, numero_cabecera_posicion, cabecera_leida, numero_cuadro, texto, estado_lectura) VALUES (?,?,?,?,?,?,?)', (a, m, n, norm(cab), k, x, 'en_blanco' if blanco else 'leido' if x else 'no_leido'))
    def pasar(n, k, x, blanco):
        db.execute("""INSERT INTO transcripcion (archivo, numero_cabecera, cabecera, numero_cuadro, contenido, estado_lectura)
            VALUES (?1, ?2, (SELECT cabecera FROM cabeceras WHERE numero_cabecera = ?2), ?3, ?4, ?5) ON CONFLICT (archivo, numero_cabecera, numero_cuadro)
            DO UPDATE SET contenido = excluded.contenido, estado_lectura = excluded.estado_lectura""", (a, n, k, x, 'en_blanco' if blanco else 'leido' if x else 'no_leido'))
    def sin_fila(n): return 'este PDF no trae esta fila: se revisaron todas las hojas y no aparece' if n in ausentes else f'la versión {ver} del formulario no trae esta cabecera'
    def explicar(i, razon): db.execute('UPDATE incidencias SET resuelta = 1, resolucion = ? WHERE id = ?', (razon, i))
    for c in D['cuadros']:
        if not re.fullmatch(r'\d+\.\d+', c['id']): continue
        n, k = map(int, c['id'].split('.')); cab = por.get(c.get('cabecera')); final = texto_final(c); votos = dict.fromkeys(miran, '') if c['blanco'] else leidas(c)
        if not c['blanco']:
            for m in c['usados']: votos.setdefault(m, '')                          # lo intentó y no leyó nada
        corto = len(votos) < 3
        if corto: [votos.setdefault(m, '') for m in miran]                         # las herramientas del archivo y del trazo también miraron ahí; que falte una lectura queda por aclarar
        for m, x in votos.items(): lectura(m, n, (D['examen'].get(m, {}).get(cab['ref']) if cab and cab['ref'] else '') or (texto_final(cab) if cab else ''), k, x, c['blanco'])
        metodos |= set(votos)
        if n == 0: continue                                                        # la base no tiene lugar para él: queda en lecturas y en incidencias
        pasar(n, k, final, c['blanco'])
        if c['blanco'] or all(map(cierra, c['tramos'])) and not corto: firmes.add((n, k))
    for n in range(1, len(CLASES) + len(D['opciones']) + 1):                       # la versión no trae esta cabecera: queda en blanco, y se dice por qué
        if f'Cabecera {n}' in faltan and f'Cabecera {n}' not in por:
            for k in [x for x, in db.execute('SELECT numero_cuadro FROM transcripcion WHERE archivo = ? AND numero_cabecera = ?', (a, n)).fetchall()] or [1]:
                for m in miran: lectura(m, n, '', k, '', True)
                pasar(n, k, '', True); firmes.add((n, k))
            metodos |= set(miran)
    for n, k in db.execute("SELECT numero_cabecera, numero_cuadro FROM transcripcion WHERE archivo = ? AND estado_lectura = 'pendiente'", (a,)).fetchall():      # no apareció en ninguna hoja: se dice, y la base abre su nota
        for m in miran: lectura(m, n, '', k, '', False)
        pasar(n, k, '', False); metodos |= set(miran)
    def entera(t): s = por.get(f'{t["id"]}, sigue'); return norm(texto_final(t) + ' ' + texto_final(s)) if s else norm(texto_final(t)), ', y está partida entre dos hojas' if s else ''      # una cabecera cortada por el cambio de hoja se compara completa
    vistos = {c['ref'] for c in D['cuadros']}; mal = {c['ref'] for c, _ in comprobar_documento(D)} | (set(D['K']) - vistos - faltan)
    for m in sorted(metodos):
        for ref in D['K']:
            x = D['examen'].get(m, {}).get(ref, ''); db.execute('INSERT INTO validaciones VALUES (?,?,?,?)', (a, m, ref, sin_pagina(x) if ref == 'Pie de página' else x))
            e = entera(next(c for c in D['cuadros'] if c['ref'] == ref)) if ref in vistos else ('', '')
            if m.startswith('OpenCV'): razon = 'OpenCV mira casillas y tinta; no lee texto'
            elif ref in mal: razon = ''
            elif ref not in vistos: razon = f'la versión {ver} del formulario puede no traer este texto, y no aparece'
            else: razon = ('' if x else 'a este método no se le pidió leer este texto. ') + ('el texto final coincide con la base' if clave(sin_pagina(e[0])) == clave(D['K'][ref][0]) else f'la versión {ver} del formulario lo escribe distinto, y así quedó leído') + e[1]
            if razon: db.execute("UPDATE incidencias SET resuelta = 1, resolucion = ? WHERE archivo = ? AND tipo = 'texto_conocido_difiere' AND resuelta = 0 AND metodo = ? AND substr(detalle, 1, ?) = ?", (razon, a, m, len(ref) + 2, ref + ': '))
    for i, tipo, cab, k in db.execute('SELECT i.id, i.tipo, c.numero_cabecera, i.numero_cuadro FROM incidencias i JOIN cabeceras c USING (cabecera) WHERE i.archivo = ? AND i.resuelta = 0', (a,)).fetchall():
        q = por.get(f'{cab}.{k}'); t = por.get(q['cabecera']) if q and q.get('cabecera') else None
        if tipo == 'lecturas_distintas' and (cab, k) in firmes: explicar(i, porque(q) if q else sin_fila(cab))
        elif tipo == 'cabecera_texto_difiere' and not q and (cab, k) in firmes: explicar(i, sin_fila(cab))
        elif tipo in ('cabecera_texto_difiere', 'cabecera_contradictoria') and t and all(map(cierra, t['tramos'])): explicar(i, f'la versión {ver} del formulario escribe esta cabecera así: {entera(t)[0]}{entera(t)[1]}')
        elif tipo == 'cuadro_de_mas' and q and (cab in versiones.DENTRO and t and t['id'] != f'Cabecera {cab}' or f'{cab}.{k - 1}' in por and por[f'{cab}.{k - 1}']['pag'] < q['pag']):
            explicar(i, f'corresponde a «{norm(texto_final(t))}», que en la versión {ver} va aparte' if t and t['id'] != f'Cabecera {cab}' else 'es el mismo cuadro, que sigue en la hoja siguiente')
    conocido = {ref: clave(x) for ref, (x, _) in D['K'].items() if ref.startswith('Datos personales')}; sigue = {}
    for i, k in db.execute("SELECT id, numero_cuadro FROM incidencias WHERE archivo = ? AND tipo = 'cabecera_desconocida' AND resuelta = 0", (a,)).fetchall():
        x = clave(texto_final(por[f'0.{k}'])) if f'0.{k}' in por else ''
        if len(x) > 11 and (ref := next((ref for ref, y in conocido.items() if y.endswith(x)), None)): sigue[ref] = k; explicar(i, f'es el final de «{ref}», un texto impreso del formulario que pasa a esta hoja')
    for ref, k in sigue.items():
        if ref in por and conocido[ref].startswith(clave(texto_final(por[ref]))): db.execute("UPDATE incidencias SET resuelta = 1, resolucion = ? WHERE archivo = ? AND tipo = 'texto_conocido_difiere' AND resuelta = 0 AND substr(detalle, 1, ?) = ?", (f'empieza aquí y termina en la hoja siguiente, en 0.{k}: lo leído es igual al formulario', a, len(ref) + 2, ref + ': '))
    def cerrar_documento(): db.execute("UPDATE documentos SET estado = 'cerrado' WHERE archivo = ?", (a,)); return 'cerrado'
    try: r = cerrar_documento()
    except sqlite3.DatabaseError:                                                  # un texto armado que ninguna lectura trae completo: se le abre su nota y se cierra
        db.execute("""INSERT INTO incidencias (archivo, tipo, cabecera, numero_cuadro, detalle) SELECT t.archivo, 'lecturas_distintas', t.cabecera, t.numero_cuadro, 'ninguna lectura trae completo el texto que quedó' FROM transcripcion t
            WHERE t.archivo = ? AND t.estado_lectura = 'leido' AND NOT EXISTS (SELECT 1 FROM lecturas l WHERE l.archivo = t.archivo AND l.numero_cabecera_posicion = t.numero_cabecera AND l.numero_cuadro = t.numero_cuadro AND l.texto = t.contenido)
            AND NOT EXISTS (SELECT 1 FROM incidencias i WHERE i.archivo = t.archivo AND i.cabecera = t.cabecera AND i.numero_cuadro = t.numero_cuadro AND i.resuelta = 0)""", (a,))
        try: r = cerrar_documento()
        except sqlite3.DatabaseError as e: db.execute("UPDATE documentos SET estado = 'detenido' WHERE archivo = ?", (a,)); r = f'la base no lo cierra: {e}'
    N = {}                                                                         # una nota por cuadro, aunque la hayan abierto varias lecturas
    for tipo, cab, k, d in db.execute('SELECT i.tipo, c.numero_cabecera, i.numero_cuadro, i.detalle FROM incidencias i LEFT JOIN cabeceras c USING (cabecera) WHERE i.archivo = ? AND i.resuelta = 0 ORDER BY i.id', (a,)):
        ref = d.split(': ')[0] if tipo == 'texto_conocido_difiere' else f'{cab or 0}.{k}'; c = por.get(ref); N.setdefault(ref, f'{ref}: {NOTA[tipo]} «{norm(texto_final(c))[:90]}»' if c else f'{ref}: no se encontró en el PDF')
    D['por_aclarar'], D['pendiente_base'] = list(N), list(N.values()); D['incidencias'] = {f'{x}, {"explicada" if q else "por aclarar"}': n for x, q, n in db.execute('SELECT tipo, resuelta, COUNT(*) FROM incidencias WHERE archivo = ? GROUP BY 1, 2', (a,))}
    if propia: db.close()
    return r

def resumen(D):
    cuenta, por_que = {}, {}
    for c in D['cuadros']:
        if c['blanco']: cuenta['en_blanco'] = cuenta.get('en_blanco', 0) + 1
        for t in c['tramos']: cuenta[t['estado']] = cuenta.get(t['estado'], 0) + 1; por_que[t.get('por') or 'sin resolver'] = por_que.get(t.get('por') or 'sin resolver', 0) + 1
    mal = {c['id']: m for c, m in comprobar_documento(D)}; reservados = [r for r, (_, g) in D['K'].items() if g == 'verificacion']; vistos = {c['ref'] for c in D['cuadros']}; faltan = no_trae(D); suyos = versiones.NO_TRAE.get(D['version'], ())
    marcas = {}
    for c in D['cuadros']:
        if c['tipo'] == 'casilla': marcas.setdefault(c['id'].split('.')[0], []).append(texto_final(c))
    avisos = D['avisos'] + [f'cabecera {n}: {v.count("☒")} casillas marcadas' for n, v in marcas.items() if v.count('☒') != 1]
    avisos += [f'no aparece: {r}' + (f' (la versión {D["version"]} puede no traerlo)' if r in suyos else ' (este PDF no trae esa fila)' if r in faltan else '') for r in D['K'] if r not in vistos] + [f'{k}: {m}' for k, m in mal.items()]
    avisos += [f'{c["id"]}: el formulario dice «{norm(texto_final(c))}»' for c in D['cuadros'] if c['ref'] in D['K'] and c['ref'].startswith('Cabecera') and not impreso(D['K'], c, texto_final(c)) and variante(D, c)]
    return {'documento': D['documento'], 'combinacion': NUMERO, 'version': D['reglas']['version'], 'estado_reglas': D['reglas']['estado'], 'formato': D['formato'], 'version_formulario': D['version'], 'hojas': D['hojas'], 'huella': D['huella'],
            'tramos': cuenta, 'por_que': por_que, 'reservados': f'{sum(r in vistos and r not in mal for r in reservados)} de {len([r for r in reservados if r in vistos or r not in faltan])}',
            'zonas': {z: sum(c['zona'] == z for c in D['cuadros'] if not c['blanco']) for z in ('digital', 'mixta', 'imagen')}, 'uso': D['uso'], 'ubicacion': D['ubicacion'], 'avisos': avisos}

# ======================================================================= órdenes
def guardar(ruta, x):
    with open(ruta + '.tmp', 'w', encoding='utf-8') as f: f.write(json.dumps(x, ensure_ascii=False, separators=(',', ':')))
    os.replace(ruta + '.tmp', ruta)

def cargar(ruta): return json.load(open(ruta, encoding='utf-8'))

def reglas():
    if not os.path.exists(VERSION): os.makedirs(SALIDA, exist_ok=True); guardar(VERSION, INICIO)
    v = cargar(VERSION)
    if v['estado'] == 'estable' and v['programa'] != hashlib.sha256(open(__file__, 'rb').read()).hexdigest(): raise SystemExit('El programa cambió después de congelar la versión estable')
    return v

def memoria(lote, doc):
    """Lo que cada lector mostró en los demás documentos del lote. Al entrenar pasa a su ficha."""
    r = os.path.join(SALIDA, f'memoria_lote_{lote}.json'); S = {}
    for d, notas in (cargar(r) if os.path.exists(r) else {}).items():
        for l, n in notas.items() if d != doc else ():
            for x, (a, t) in n.items(): q = S.setdefault(l, {}).setdefault(x, [0, 0]); q[0] += a; q[1] += t
    return S

def recordar(lote, D): r = os.path.join(SALIDA, f'memoria_lote_{lote}.json'); guardar(r, {**(cargar(r) if os.path.exists(r) else {}), D['documento']: D['notas']})

GUARDA = ('documento', 'reglas', 'memoria', 'formato', 'version', 'hojas', 'huella', 'avisos', 'ubicacion', 'cabeceras_leidas', 'opciones', 'cuadros', 'notas', 'uso', 'indices', 'examen', 'sesiones', 'examen_papel')

def mostrar(ruta, lote):
    """Pasa el documento al visor. Si el visor falla, la lectura no se pierde."""
    try: import visor; visor.agregar(ruta, NUMERO, NOMBRE, lote)
    except Exception as e: print('el visor no se actualizó:', type(e).__name__, e, flush=True)

def tiempos(D, total, procesador, antes):
    """Suma al consumo de los lectores el de las herramientas del archivo y de la imagen. Lo que sobra es el trabajo del propio programa: comparar, decidir y controlar."""
    for n, s in RELOJ.items(): D['uso'][n] = {'segundos': round(s, 2), 'procesador': round(RELOJ_CPU.get(n, 0), 2)}
    for n, x in antes['uso'].items():                                              # lo que ya había hecho «alistar» con este PDF, que no se repite
        u = D['uso'].setdefault(n, {}); u.update({k: round(u.get(k, 0) + x[k], 2) for k in x})
    total += antes['segundos']; procesador += antes['procesador']
    D['uso']['programa'] = {k: round(t - sum(x[k] for x in D['uso'].values()), 2) for k, t in (('segundos', total), ('procesador', procesador))}; D['uso']['total_segundos'] = round(total, 1)

LECTORES = [n for n in SESIONES if n == CASILLAS or any(n in g['leen'] for g in GRUPOS)]      # los que leen en su sesión antes que los demás
JUECES = [n for n in SESIONES if n != FINAL and any(n in g['jueces'] for g in GRUPOS)]        # los que juzgan en su sesión antes del juez final

def con_memoria():
    global REPETIDAS
    os.makedirs(SALIDA, exist_ok=True); REPETIDAS = Repetidas(os.path.join(SALIDA, 'lecturas_repetidas.sqlite'))

def alistar(lote, carpeta):
    """Abre y ubica cada documento y deja las hojas que Haiku y Sonnet leen como lectores, antes de que lean los demás."""
    global PREPARANDO
    PREPARANDO = True; ejecucion.permitir(__file__); ejecucion.empezar(NUMERO, lote, 'alistar'); R = reglas(); K, OPC = conocidos(); con_memoria()
    try: import visor
    except Exception as e: visor = None; print('sin contador:', type(e).__name__, e, flush=True)
    for pdf in sorted(glob.glob(os.path.join(carpeta, '*.pdf')), reverse=True):
        doc = os.path.splitext(os.path.basename(pdf))[0]; ruta = os.path.join(SALIDA, f'lote_{lote}', doc); t0, p0 = time.time(), ejecucion.procesador(); RELOJ.clear(); RELOJ_CPU.clear()
        if os.path.exists(os.path.join(ruta, 'lectura.json')): print(doc, 'ya alistado'); continue
        os.makedirs(ruta, exist_ok=True); D = {'documento': doc, 'pdf': pdf, 'K': K, 'opciones': OPC, 'reglas': R, 'avisos': [], 'turnos': {}, 'notas': {}, 'uso': {}}
        try:
            abrir(D); ubicar_cuadros(D); D['recortes'] = {}; entregar(D, ruta); I = {n: hojas_lectura(D, os.path.join(ruta, f'lectura_{n.lower()}'), n) for n in LECTORES}; uso = {n: {k: t.uso[k] for k in ('recortes', 'segundos', 'procesador')} for n, t in D['turnos'].items() if t.uso['recortes']} | {n: {'segundos': s, 'procesador': RELOJ_CPU.get(n, 0)} for n, s in RELOJ.items()}
            guardar(os.path.join(ruta, 'lectura.json'), {'indices': I, 'escaneado': escaneado(D), 'hojas': D['hojas'], 'tomo': {'uso': uso, 'segundos': time.time() - t0, 'procesador': ejecucion.procesador() - p0}})
            REPETIDAS.asentar()
            if visor:
                try: visor.hojas(D)                                                # mientras el PDF está abierto
                except Exception as e: print('el visor no guardó las hojas:', type(e).__name__, e, flush=True)
            print(doc, '| recortes para leer:', {n: len(x) for n, x in I.items()}, '| escaneado' if escaneado(D) else '| digital', '|', round(time.time() - t0, 1), 's', flush=True)
        except Exception as e: print(doc, 'SEÑALADO:', type(e).__name__, e, flush=True); ejecucion.evento(NUMERO, lote, 'error', f'{doc[:11]}, al preparar las hojas: {type(e).__name__}: {e}'[:300])
        finally:
            if 'plumber' in D: D['plumber'].close()
    ejecucion.evento(NUMERO, lote, 'fin', 'termina «alistar»', orden='alistar')

def dejar_dudas(D, ruta):
    """Escribe las hojas del próximo juez: Haiku si puede cerrar algo y todavía no ha juzgado; si no, Sonnet."""
    for n in [x for x in JUECES if x not in D['indices']] + [FINAL]:
        D['indices'][n] = hojas_dudas(D, os.path.join(ruta, f'dudas_{n.lower()}'), n)
        if D['indices'][n]: return n

def leer(lote, carpeta):
    ejecucion.permitir(__file__)
    try: import visor                                                              # lleva el contador de avance
    except Exception as e: print('sin contador:', type(e).__name__, e, flush=True)
    try:
        import subprocess; os.makedirs(SALIDA, exist_ok=True); nada = subprocess.DEVNULL                                     # mide el consumo del computador y termina con este programa
        subprocess.Popen([sys.executable, '-X', 'utf8', os.path.join(AQUI, 'medidor.py'), str(NUMERO), lote, str(os.getpid())], stdin=nada, stdout=nada, stderr=nada)
    except Exception as e: print('sin medidor:', type(e).__name__, e, flush=True)
    ejecucion.contar(); ejecucion.empezar(NUMERO, lote, 'leer')
    con_memoria(); R = reglas(); K, OPC = conocidos(); pdfs = sorted(glob.glob(os.path.join(carpeta, '*.pdf')), reverse=True); print(len(pdfs), 'documentos | reglas', R['version'], R['estado'])
    for pdf in pdfs:
        doc = os.path.splitext(os.path.basename(pdf))[0]; ruta = os.path.join(SALIDA, f'lote_{lote}', doc); RELOJ.clear(); RELOJ_CPU.clear()
        if os.path.exists(os.path.join(ruta, 'expediente.json')): print(doc, 'ya leído'); continue
        if not os.path.exists(os.path.join(ruta, 'lectura.json')): print(doc, 'falta alistarlo', flush=True); continue
        alistado = cargar(os.path.join(ruta, 'lectura.json')); tomo = alistado['tomo']; previas = {n: (os.path.join(ruta, f'lectura_{n.lower()}'), x) for n, x in alistado['indices'].items() if x}
        if espera := [n for n, (d, _) in previas.items() if not os.path.exists(os.path.join(d, 'respuesta.json'))]: print(doc, 'espera la lectura de', espera, flush=True); continue
        for n in SESIONES: LEIDO[n].clear()
        for n, (d, x) in previas.items(): X = respuestas(os.path.join(d, 'respuesta.json')); LEIDO[n].update({h: X.get(i, '') for i, h in x.items()})
        t0, p0 = time.time(), ejecucion.procesador(); D = {'sesiones': {}, 'examen_papel': {}, 'indices': {}, 'documento': doc, 'pdf': pdf, 'K': K, 'opciones': OPC, 'reglas': R, 'memoria': memoria(lote, doc), 'avisos': [], 'turnos': {}, 'notas': {}, 'uso': {}}
        try:
            retomar(D, ruta); leer_documento(D); juez = dejar_dudas(D, ruta); D['uso'] = {n: t.uso for n, t in D['turnos'].items() if t.uso['recortes']}
            tiempos(D, time.time() - t0, ejecucion.procesador() - p0, tomo)
            for n, (d, x) in previas.items():                                      # su sesión va aparte del tiempo del computador
                g = gasto(d); D['uso'].setdefault(n, {'recortes': len(x)})['segundos'] = g['segundos']; D['sesiones'][f'{n}, lectura'] = {**g, 'recortes': len(x), 'sin_leer': sum(not v for v in LEIDO[n].values())}; D['examen_papel'][f'{n}, lectura'] = dict(D['examen'].get(n, {}))
            guardar(os.path.join(ruta, 'expediente.json'), {k: D[k] for k in GUARDA}); recordar(lote, D); mostrar(ruta, lote); REPETIDAS.asentar()
            for x in D['avisos']:
                if 'anuncia' in x: ejecucion.evento(NUMERO, lote, 'aviso', f'{doc[:11]}: {x}')
            print(doc, 'versión', D['version'], D['formato'], '|', len(D['cuadros']), 'cuadros | en duda:', len({v[0] for v in D['indices'].get(juez, {}).values() if v[1] != 'examen'}), 'para', juez or 'nadie', '|', D['uso']['total_segundos'], 's', flush=True)
        except Exception as e:                                                     # queda señalado y el lote sigue
            guardar(os.path.join(ruta, 'fallo.json'), {'documento': doc, 'error': f'{type(e).__name__}: {e}'}); print(doc, 'SEÑALADO:', type(e).__name__, e, flush=True); mostrar(ruta, lote); ejecucion.evento(NUMERO, lote, 'error', f'{doc[:11]}: {type(e).__name__}: {e}'[:300])
            if os.environ.get('COMBINACIONES_DETALLE'): raise
    REPETIDAS.terminar(); ejecucion.evento(NUMERO, lote, 'fin', 'termina «leer»', orden='leer'); medir_lote(lote)

def medir_lote(lote):
    """Aciertos, aportes y fiabilidad del lote. Si falla, no se pierde nada: se vuelve a calcular con medicion.py."""
    try: import medicion; medicion.medir(NUMERO, lote, sys.modules[__name__])
    except Exception as e: print('la medición no se calculó:', type(e).__name__, e, flush=True)

def dudas(lote, carpeta):
    """Entre los dos jueces de sesión: suma lo que juzgó Haiku y deja a Sonnet solo lo que siga en duda."""
    K, _ = conocidos(); ejecucion.permitir(__file__); ejecucion.empezar(NUMERO, lote, 'dudas')
    for f in sorted(glob.glob(os.path.join(SALIDA, f'lote_{lote}', '*', 'expediente.json')), reverse=True):
        ruta = os.path.dirname(f); D = cargar(f); D['K'] = K; D['opciones'] = {int(k): v for k, v in D['opciones'].items()}
        if FINAL in D['indices']: continue                                         # ya tiene las hojas del juez final, o no las necesita
        n = list(D['indices'])[-1]; resp = os.path.join(ruta, f'dudas_{n.lower()}', 'respuesta.json')
        if not os.path.exists(resp): print(D['documento'], 'espera a', n); continue
        retomar(D, ruta, 'letras', 'ajenas', 'textos'); oir(D, n, resp); juez = dejar_dudas(D, ruta); guardar(f, {k: D[k] for k in GUARDA}); mostrar(ruta, lote); print(D['documento'], '| quedan para', juez or 'nadie', len({v[0] for v in D['indices'].get(juez, {}).values() if v[1] != 'examen'}), flush=True)
    ejecucion.evento(NUMERO, lote, 'fin', 'termina «dudas»', orden='dudas')

def cerrar(lote):
    K, _ = conocidos(); ejecucion.empezar(NUMERO, lote, 'cerrar')
    for f in sorted(glob.glob(os.path.join(SALIDA, f'lote_{lote}', '*', 'expediente.json')), reverse=True):
        ruta = os.path.dirname(f); D = cargar(f); D['K'] = K; D['opciones'] = {int(k): v for k, v in D['opciones'].items()}; resp = os.path.join(ruta, f'dudas_{FINAL.lower()}', 'respuesta.json')
        if os.path.exists(os.path.join(ruta, 'resumen.json')): print(D['documento'], 'ya cerrado'); continue
        if FINAL not in D['indices']: print(D['documento'], 'falta «dudas»'); continue
        if D['indices'][FINAL]:
            if not os.path.exists(resp): print(D['documento'], 'espera a', FINAL); continue
            oir(D, FINAL, resp)
        for c in D['cuadros']: revisar(D, c, True)
        for c in D['cuadros']: c['final'] = texto_final(c)
        D['base'] = registrar(D); s = resumen(D); s['base'] = D['base']; s['pendiente_base'] = D['pendiente_base']; s['por_aclarar'] = D['por_aclarar']; s['incidencias'] = D['incidencias']
        guardar(os.path.join(ruta, 'final.json'), {k: D[k] for k in GUARDA}); recordar(lote, D); guardar(os.path.join(ruta, 'resumen.json'), s); mostrar(ruta, lote); shutil.rmtree(os.path.join(ruta, 'relevo'), ignore_errors=True); print(D['documento'], s['tramos'], '| reservados', s['reservados'], '|', s['base'], *s['pendiente_base'][:6], sep=' ')
    ejecucion.evento(NUMERO, lote, 'fin', 'termina «cerrar»', orden='cerrar'); medir_lote(lote)

def margen_nuevo(decisiones, actual):
    """La ventaja más pequeña con la que, entre lo aceptado, no falla más de 1 de cada 100. La manda la proporción de errores, no el peor: si para lograrlo hubiera que
    botar más de una de cada diez buenas, se queda como está, y el error lo paga la ficha de la herramienta que lo cometió."""
    if len(decisiones) < 30: return actual
    buenas = sum(ok for _, ok in decisiones)
    for m in sorted({.5, actual} | {round(d + .01, 2) for d, ok in decisiones if not ok and d > .5}):
        pasan = [ok for d, ok in decisiones if d >= m]
        if pasan and pasan.count(False) <= .01 * len(pasan): return min(m, 6) if sum(pasan) >= .9 * buenas else actual
    return actual

def entrenar(lote, calificacion):
    """Suma a la ficha de cada lector lo que mostró en el lote, reordena los jueces y ajusta el margen. Los textos reservados y las respuestas dudosas no entran."""
    R = reglas(); K, _ = conocidos(); cal = {d: {i: t for i, t in x.items() if t is not None} for d, x in cargar(calificacion).items()}; decisiones = []
    if R['estado'] == 'estable': raise SystemExit('La versión estable no se entrena')
    if lote in [x['lote'] for x in R.get('historia', [])]: raise SystemExit(f'El lote {lote} ya se usó para entrenar')
    for f in glob.glob(os.path.join(SALIDA, f'lote_{lote}', '*', 'final.json')):
        D = cargar(f); D['reglas'] = R; D['K'] = K; bien = cal.get(D['documento'], {})
        for l, n in D['notas'].items():
            for r, (a, t) in n.items(): x = R['fichas'].setdefault(l, {}).setdefault(r, [0, 0]); x[0] += a; x[1] += t
        for c in D['cuadros']:
            if c['id'] not in bien or c['tipo'] != 'texto' or c['ref'] in K: continue
            V = norm(bien[c['id']])
            for l in c['lecturas']:
                t = norm(l['texto']); v = V
                if l['desde'] is not None:                                         # leyó unos renglones: se mide contra esa parte
                    b = [x for x in difflib.SequenceMatcher(None, V, t, autojunk=False).get_matching_blocks() if x.size > 2]
                    if not b: continue
                    v = V[max(b[0].a - b[0].b, 0):b[-1].a + b[-1].size + len(t) - b[-1].b - b[-1].size]
                medir(R['fichas'].setdefault(l['lector'], {}), t, v)
            for t in c['tramos']:
                if t.get('por') != 'peso': continue
                W = respaldo(D, juntar(t['votos'])[0]); decisiones.append((W[t['texto']] - max((W[v] for v in W if v != t['texto']), default=0), clave(t['texto']) in clave(V)))
    antes = R['margen']; R['margen'] = margen_nuevo(decisiones, antes)
    def acierto(l, clases):
        a, t = (sum(R['fichas'].get(l, {}).get(r, (0, 0))[i] for r in clases) for i in (0, 1)); return a / t if t >= 200 else None
    for g in GRUPOS:
        clases = ('digito', 'signo') if g['clases'] == ['cifras'] else ('minuscula', 'mayuscula', 'tilde', 'digito', 'signo'); notas = {j: acierto(j, clases) for j in g['jueces'] if j not in SESIONES}
        if notas and None not in notas.values(): R['jueces'][g['nombre']] = sorted(notas, key=lambda j: -notas[j]) + [j for j in g['jueces'] if j in SESIONES]
    R['version'] += 1; R.setdefault('historia', []).append({'lote': lote, 'cuadros_calificados': sum(map(len, cal.values())), 'decididas_por_peso': len(decisiones), 'mal': sum(not ok for _, ok in decisiones), 'margen_antes': antes})
    os.replace(VERSION, VERSION.replace('.json', f'_{R["version"] - 1}.json')); guardar(VERSION, R); print('reglas', R['version'], '| margen', R['margen'], '| jueces', R['jueces'], '|', R['historia'][-1])

def congelar():
    R = reglas()
    if R['estado'] == 'estable': raise SystemExit('Ya es estable')
    R['estado'] = 'estable'; R['programa'] = hashlib.sha256(open(__file__, 'rb').read()).hexdigest(); guardar(VERSION, R); print('versión', R['version'], 'estable')

def calificar(lote):
    import calificador_rasch as r
    r.calificar([SALIDA], lote, conocidos()[0], os.path.join(SALIDA, f'herramientas_lote_{lote}.json'))

def control(lote, momento):
    """Los mismos 10 recortes, iguales para todas las combinaciones, leídos al empezar y al terminar. Si el tiempo cambia, cambió el computador."""
    ejecucion.permitir(__file__); ejecucion.contar(); fotos = [cv2.imread(f, 0) for f in sorted(glob.glob(os.path.join(RAIZ, 'paquete', 'control', '*.png')))]; r = {}
    if len(fotos) != 10: raise SystemExit('faltan los recortes de paquete/control')
    for n in ABRIR:
        if n in SESIONES: continue
        a = Turno(n); a.leer(np.full((60, 200), 255, np.uint8)); t = Turno(n); L = [t.leer(f, (1, False))[0] for f in fotos]
        r[n] = {**t.uso, 'arranque': a.uso['segundos'], 'huella': hashlib.sha256(json.dumps(L, ensure_ascii=False).encode()).hexdigest()[:16]}; print('control', momento, n, r[n]['segundos'], 's', flush=True)
    os.makedirs(SALIDA, exist_ok=True); f = os.path.join(SALIDA, f'control_lote_{lote}.json'); L = cargar(f) if os.path.exists(f) else []
    guardar(f, L + [{'momento': momento, 'hora': round(time.time(), 1), 'lectores': r}]); medir_lote(lote)

def comprobar():
    img = np.full((90, 760), 255, np.uint8); cv2.putText(img, 'Convocatoria 2026', (20, 60), cv2.FONT_HERSHEY_DUPLEX, 1.6, 0, 2); conocidos()
    for n in ABRIR:
        if n in SESIONES: continue                                                 # se consultan en su propia sesión
        t = Turno(n); texto, _ = t.leer(img); print(f'{n}: {"responde" if texto else "NO RESPONDE"} | {texto!r} | {t.uso["segundos"]} s', *t.uso['fallos'], flush=True)

if __name__ == '__main__':
    orden, *resto = sys.argv[1:] or ['']
    try: import sensores; sensores.poner(globals())                               # solo observan dónde hay fricción; no cambian nada de lo que se lee
    except Exception as e: print('sin sensores:', type(e).__name__, e, flush=True)
    ORDENES = {'comprobar': (comprobar, 0), 'control': (control, 2), 'alistar': (alistar, 2), 'leer': (leer, 2), 'dudas': (dudas, 2), 'cerrar': (cerrar, 1), 'entrenar': (entrenar, 2), 'calificar': (calificar, 1), 'congelar': (congelar, 0)}
    if orden not in ORDENES or len(resto) != ORDENES[orden][1]: raise SystemExit(__doc__)
    ORDENES[orden][0](*resto)
