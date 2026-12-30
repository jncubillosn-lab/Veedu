import sys, os, re, json, numpy as np, cv2, pypdfium2 as pdfium
AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(AQUI, '..'))
from lectura import estructura, interior, ajustar, hay_tinta, OPCIONES, casilla, norm
PDF = os.environ.get('PDF_MUESTRA', '2026-C2451.pdf')   # el PDF de muestra no está en el repositorio

def degradar(rgb, nivel):
    if nivel == 'digital': return rgb
    dpi, desenfoque, ruido, calidad = {'escaneo_bueno': (200, .6, 6, 70), 'escaneo_malo': (130, .9, 14, 40)}[nivel]
    h, w = rgb.shape[:2]
    im = cv2.resize(rgb, None, fx=dpi / 300, fy=dpi / 300, interpolation=cv2.INTER_AREA)
    im = cv2.GaussianBlur(im, (0, 0), desenfoque)
    n = np.random.default_rng(7).normal(0, ruido, im.shape[:2])[..., None]
    im = np.clip(im * .92 + 12 + n, 0, 255).astype(np.uint8)
    im = cv2.imdecode(cv2.imencode('.jpg', im, [cv2.IMWRITE_JPEG_QUALITY, calidad])[1], 1)
    return cv2.resize(im, (w, h), interpolation=cv2.INTER_CUBIC)

def pagina(i, nivel, giro=0):
    d = pdfium.PdfDocument(PDF)
    rgb = np.array(d[i].render(scale=300 / 72).to_pil().convert('RGB'))
    if giro:
        h, w = rgb.shape[:2]
        rgb = cv2.warpAffine(rgb, cv2.getRotationMatrix2D((w / 2, h / 2), giro, 1), (w, h), flags=cv2.INTER_LINEAR, borderValue=(255, 255, 255))
    rgb = degradar(rgb, nivel)
    luz = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    luz[(rgb.max(axis=2) >= 200) & (luz >= 90)] = 255
    return luz

def lista():
    """(id, rol, ref, pagina, rectangulo_recorte) de cada recorte del documento"""
    imgs, cab, val, regiones = estructura(PDF)
    L = []
    def r_int(r, m=5): x, y, w, h = r; return (x + m, y + m, w - 2 * m, h - 2 * m)
    for n, (p, r) in cab.items(): L.append(('cab', str(n), p, r_int(r)))
    for n, V in val.items():
        k = OPCIONES.get(n)
        for i, (p, r) in enumerate(V):
            if not hay_tinta(interior(imgs[p], r)): continue
            rol, ref = ('val', f'{n}.{i+1}') if not k else ('comb', f'{n}.{i+1}') if len(V) == k else ('cas', f'{n}.{i+1}') if i < k else ('eti', f'{n}.{i-k+1}')
            L.append((rol, ref, p, r_int(r)))
    vistos = set()
    for nombre, p, r in regiones:
        if nombre in vistos: continue
        vistos.add(nombre); L.append(('reg', nombre, p, r))
    L.sort(key=lambda t: (t[2], t[3][1], t[3][0]))
    return [(f'{i:02d}', *t) for i, t in enumerate(L, 1)]

def limpia(t, rol, ref):
    t = re.sub('[☒☐⛝]', '', t)
    if rol == 'reg' and ref == 'Pie de página': t = re.sub(r'\s*P[áa]gina.*', '', t, flags=re.S)
    return ' '.join(t.split())

def referencia():
    """Texto de la capa del PDF dentro de cada recorte: solo sirve para calificar."""
    d = pdfium.PdfDocument(PDF); sal = {}
    for ident, rol, ref, p, (x, y, w, h) in lista():
        pg = d[p]; H = pg.get_height(); s = 72 / 300
        t = pg.get_textpage().get_text_bounded(x * s, H - (y + h) * s, (x + w) * s, H - y * s)
        sal[ident] = limpia(t.replace('\r', ''), rol, ref)
    return sal
