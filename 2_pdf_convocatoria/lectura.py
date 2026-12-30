"""Lectura de un PDF de convocatoria sobre la imagen visible.
  python lectura.py ocr    PDF SALIDA   -> lecturas de Tesseract y EasyOCR
  python lectura.py hojas  PDF SALIDA   -> hojas de recortes numerados para el lector de visión (Haiku)
  python lectura.py cargar PDF SALIDA   -> carga las tres lecturas en la base y reporta
"""
import sys, os, json, re, time, sqlite3, difflib
import numpy as np, cv2
from recorte import paginas, cuadros

AQUI = os.path.dirname(os.path.abspath(__file__))
ESQUEMA = os.path.join(AQUI, 'esqueleto_base_datos.sql')
OPCIONES = {5: 2, 6: 5, 11: 3}          # cabeceras de opciones del formato base

def una_linea(t): return ' '.join(t.split())
def norm(t): return ' '.join(t.replace('⛝', '☒').split())

def interior(g, r, m=5):
    x, y, w, h = r
    return g[y + m:y + h - m, x + m:x + w - m]

def hay_tinta(c): return int((c < 128).sum()) > 30

def ajustar(c, pad=20):
    ys, xs = np.where(c < 160)
    if len(xs) == 0: return c
    c = c[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
    return cv2.copyMakeBorder(c, pad, pad, pad, pad, cv2.BORDER_CONSTANT, value=255)

# ---------- estructura: qué recorte corresponde a qué cabecera y cuadro (posición) ----------
def estructura(pdf):
    imgs = list(paginas(pdf))
    cab, val, regiones, pos = {}, {}, [], 0
    for p, g in enumerate(imgs):
        celdas, tablas = cuadros(g)
        izq = min(t[0] for t in tablas)
        celdas.sort(key=lambda r: (r[1], r[0]))
        encabezados = []                                   # (celda, numero)
        fila1 = sorted([r for r in celdas if p == 0 and abs(r[1] - celdas[0][1]) < 15], key=lambda r: r[0])
        columna = [r for r in celdas if abs(r[0] - izq) < 25]
        if fila1: columna.insert(1, fila1[2])              # formato base: 3.ª celda de la fila 1 es cabecera
        for r in columna:
            if hay_tinta(interior(g, r)):
                pos += 1
                cab[pos] = (p, r)
            encabezados.append((r, pos))
        usadas = {r for r, _ in encabezados}
        for r in celdas:
            if r in usadas: continue
            cy = r[1] + r[3] / 2
            posibles = [(e, n) for e, n in encabezados if e[0] < r[0] and e[1] - 5 <= cy <= e[1] + e[3] + 5]
            if not posibles: raise SystemExit(f'DETENIDO: cuadro sin cabecera en la página {p+1}: {r}')
            _, n = max(posibles, key=lambda t: t[0][0])
            val.setdefault(n, []).append((p, r))
        H, W = g.shape
        arriba, abajo = min(t[1] for t in tablas), max(t[1] + t[3] for t in tablas)
        regiones.append(('Encabezado', p, (0, 0, int(W * .6), arriba - 10)))
        y_pie = max(int(H * .9), abajo + 8)
        regiones.append(('Pie de página', p, (0, y_pie, int(W * .62), H - y_pie)))
        if p == len(imgs) - 1:
            for i, rr in enumerate(parrafos(g, abajo + 20, int(H * .9)), 1):
                regiones.append((f'Datos personales, párrafo {i}', p, rr))
    return imgs, cab, val, regiones

def parrafos(g, y0, y1):
    zona = g[y0:y1] < 128
    filas, ini = [], None
    for i, hay in enumerate(list(zona.any(axis=1)) + [False]):
        if hay and ini is None: ini = i
        if not hay and ini is not None:
            if i - ini > 8:
                xs = np.where(zona[ini:i].any(axis=0))[0]
                filas.append((ini, i, xs.min(), xs.max()))
            ini = None
    if not filas: return []
    margen = max(f[3] for f in filas)
    grupos, actual = [], []
    for f in filas:
        actual.append(f)
        if f[3] < margen * .9: grupos.append(actual); actual = []   # línea corta = fin de párrafo
    if actual: grupos.append(actual)
    return [(min(f[2] for f in gr) - 10, y0 + gr[0][0] - 10,
             max(f[3] for f in gr) - min(f[2] for f in gr) + 20, gr[-1][1] - gr[0][0] + 20) for gr in grupos]

# ---------- casillas ----------
def casilla(c):
    _, b = cv2.threshold(c, 128, 255, cv2.THRESH_BINARY_INV)
    cont, _ = cv2.findContours(b, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
    cand = [cv2.boundingRect(k) for k in cont]
    cand = [r for r in cand if 24 <= r[2] <= 60 and 24 <= r[3] <= 60 and .85 < r[2] / r[3] < 1.18]
    return max(cand, key=lambda r: r[2] * r[3]) if cand else None

def por_tinta(c, r):
    x, y, w, h = r; m = int(w * .22)
    return '☒' if (c[y + m:y + h - m, x + m:x + w - m] < 128).mean() > .10 else '☐'

def por_diagonales(c, r):
    x, y, w, h = r
    d = cv2.dilate((c < 128).astype(np.uint8), np.ones((3, 3), np.uint8))
    t = np.linspace(.22, .78, 25)
    a = np.mean([d[int(y + v * h), int(x + v * w)] for v in t])
    b = np.mean([d[int(y + v * h), int(x + (1 - v) * w)] for v in t])
    return '☒' if min(a, b) > .6 else '☐'

# ---------- motores de OCR ----------
def preparar(c, escala, binarizar):
    c = ajustar(c)
    if escala != 1: c = cv2.resize(c, None, fx=escala, fy=escala, interpolation=cv2.INTER_CUBIC)
    if binarizar: _, c = cv2.threshold(c, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    return c

def motor_tesseract():
    import pytesseract
    def leer(img):
        for psm in (6, 7, 10, 8):
            t = pytesseract.image_to_string(img, lang='spa', config=f'--psm {psm}').strip()
            if t: return t
        return ''
    return leer

def motor_easyocr():
    import easyocr
    r = easyocr.Reader(['es'], gpu=False, verbose=False)
    def leer(img):
        res = r.readtext(img, detail=1) or r.recognize(img, detail=1)
        cajas = sorted(([np.mean([p[1] for p in b]), min(p[0] for p in b), max(p[1] for p in b) - min(p[1] for p in b), t]
                        for b, t, _ in res), key=lambda c: c[0])
        lineas = []
        for c in cajas:
            if lineas and abs(c[0] - np.mean([k[0] for k in lineas[-1]])) < c[2] * .6: lineas[-1].append(c)
            else: lineas.append([c])
        return '\n'.join(' '.join(k[3] for k in sorted(l, key=lambda k: k[1])) for l in lineas).strip()
    return leer

def conocidos():
    db = sqlite3.connect(':memory:'); db.executescript(open(ESQUEMA, encoding='utf-8').read())
    return {r: (t, g) for r, t, g in db.execute('SELECT referencia, texto, grupo FROM textos_conocidos')}

def recortes_de_calibracion(imgs, cab, val, regiones, K):
    lista = []
    for n, (p, r) in cab.items():
        if K[f'Cabecera {n}'][1] == 'calibracion': lista.append((f'Cabecera {n}', interior(imgs[p], r)))
    for n in (5, 11):
        V, k = val[n], OPCIONES[n]
        for i in range(k):
            p, r = V[i + k] if len(V) == 2 * k else V[i]
            c = interior(imgs[p], r).copy(); q = casilla(c)
            if q: x, y, w, h = q; c[y - 3:y + h + 3, x - 3:x + w + 3] = 255
            lista.append((f'Opción {n}.{i+1}', c))
    p, r = val[8][0]; lista.append(('Texto impreso 8', interior(imgs[p], r)))
    nombre, p, r = next(x for x in regiones if x[0] == 'Encabezado')
    lista.append(('Encabezado', imgs[p][r[1]:r[1] + r[3], r[0]:r[0] + r[2]]))
    return lista

def calibrar(leer, variantes, muestras, K):
    notas = []
    for v in variantes:
        s = [difflib.SequenceMatcher(None, norm(K[ref][0]), norm(leer(preparar(c, *v))), autojunk=False).ratio()
             for ref, c in muestras]
        notas.append((sum(s) / len(s), v))
        print('   variante', v, 'acierto en calibración %.4f' % notas[-1][0], flush=True)
    mejor = max(n for n, _ in notas)
    return next(v for n, v in notas if n >= mejor - .002)   # en empate gana el primero: imagen sin alterar

def leer_documento(leer, detector, v, imgs, cab, val, regiones, K):
    sal = {'cabeceras': {}, 'cuadros': {}, 'validaciones': {}}
    for n, (p, r) in cab.items():
        t = leer(preparar(interior(imgs[p], r), *v))
        sal['cabeceras'][n] = una_linea(t); sal['validaciones'][f'Cabecera {n}'] = t
    def texto(p, r):
        c = interior(imgs[p], r)
        if not hay_tinta(c): return ['', 'en_blanco']
        t = leer(preparar(c, *v))
        return [t, 'leido' if t else 'no_leido']
    for n, V in sorted(val.items()):
        if n not in OPCIONES:
            for k, (p, r) in enumerate(V, 1): sal['cuadros'][f'{n}.{k}'] = texto(p, r)
            continue
        k = OPCIONES[n]
        if len(V) not in (k, 2 * k): raise SystemExit(f'DETENIDO: la cabecera {n} tiene {len(V)} cuadros')
        for i in range(k):
            p, r = V[i]; c = interior(imgs[p], r).copy(); q = casilla(c)
            sal['cuadros'][f'{n}.{i+1}'] = [detector(c, q), 'leido'] if q else ['', 'no_leido']
            if len(V) == 2 * k: p, r = V[i + k]; c = interior(imgs[p], r).copy()
            elif q: x, y, w, h = q; c[y - 3:y + h + 3, x - 3:x + w + 3] = 255
            sal['validaciones'][f'Opción {n}.{i+1}'] = leer(preparar(c, *v))
    sal['validaciones']['Texto impreso 8'] = sal['cuadros']['8.1'][0]
    for nombre, p, (x, y, w, h) in regiones:
        t = leer(preparar(imgs[p][y:y + h, x:x + w], *v))
        if nombre == 'Pie de página': t = re.sub(r'\s*P[áa]gina.*', '', t, flags=re.S)
        previo = sal['validaciones'].get(nombre)
        if previo is None or norm(previo) == norm(K[nombre][0]): sal['validaciones'][nombre] = t
    return sal

def ocr(pdf, out):
    K = conocidos(); E = estructura(pdf)
    muestras = recortes_de_calibracion(*E, K)
    planes = [('tesseract', motor_tesseract, por_tinta, [(1, False), (1.5, False), (1, True), (.75, False)]),
              ('easyocr', motor_easyocr, por_diagonales, [(1, False), (.75, False), (.5, False)])]
    for nombre, motor, det, variantes in planes:
        leer = motor(); print(nombre, flush=True); t0 = time.time()
        v = calibrar(leer, variantes, muestras, K); t1 = time.time()
        sal = leer_documento(leer, det, v, *E, K)
        sal['_ajuste'] = v; sal['_segundos_calibrar'] = round(t1 - t0, 1); sal['_segundos_leer'] = round(time.time() - t1, 1)
        json.dump(sal, open(f'{out}/{nombre}.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
        print('   ajuste elegido', v, 'calibrar', sal['_segundos_calibrar'], 's; leer', sal['_segundos_leer'], 's', flush=True)

# ---------- hojas para el lector de visión ----------
def piezas(pdf):
    imgs, cab, val, regiones = estructura(pdf)
    lista, vistos = [], set()
    for n, (p, r) in cab.items(): lista.append((p, r[1], r[0], ('cab', n), interior(imgs[p], r)))
    for n, V in val.items():
        k = OPCIONES.get(n)
        for i, (p, r) in enumerate(V):
            c = interior(imgs[p], r)
            if not hay_tinta(c): continue
            if not k: rol = ('val', f'{n}.{i+1}')
            elif len(V) == k: rol = ('comb', f'{n}.{i+1}')
            elif i < k: rol = ('cas', f'{n}.{i+1}')
            else: rol = ('eti', f'{n}.{i-k+1}')
            lista.append((p, r[1], r[0], rol, c))
    for nombre, p, (x, y, w, h) in regiones:
        if nombre in vistos: continue
        vistos.add(nombre)
        lista.append((p, y, x, ('reg', nombre), imgs[p][y:y + h, x:x + w]))
    return sorted(lista, key=lambda t: t[:3])

def hojas(pdf, out):
    indice, hoja, alto, num, bloques = {}, 1, 0, 0, []
    ANCHO = 1280
    def cerrar():
        nonlocal bloques, hoja, alto
        cv2.imwrite(f'{out}/hoja{hoja}.png', np.vstack(bloques)); bloques, alto = [], 0; hoja += 1
    for p, y, x, rol, c in piezas(pdf):
        num += 1; ident = f'{num:02d}'; indice[ident] = rol
        c = ajustar(c, 10); f = min(.5, (ANCHO - 100) / c.shape[1])
        c = cv2.resize(c, None, fx=f, fy=f, interpolation=cv2.INTER_AREA)
        b = np.full((max(c.shape[0], 34) + 8, ANCHO), 255, np.uint8)
        b[4:4 + c.shape[0], 90:90 + c.shape[1]] = c
        cv2.putText(b, ident, (10, 28), cv2.FONT_HERSHEY_SIMPLEX, .9, 0, 2)
        b[-2:] = 0; b[:, 78:80] = 0
        if alto + b.shape[0] > 1100 and bloques: cerrar()
        bloques.append(b); alto += b.shape[0]
    cerrar()
    json.dump(indice, open(f'{out}/indice.json', 'w', encoding='utf-8'), ensure_ascii=False)
    print(len(indice), 'recortes en', hoja - 1, 'hojas')

if __name__ == '__main__':
    orden, pdf, out = sys.argv[1:4]
    os.makedirs(out, exist_ok=True)
    if orden == 'ocr': ocr(pdf, out)
    elif orden == 'hojas': hojas(pdf, out)
    else:
        from cargar import cargar; cargar(pdf, out)
