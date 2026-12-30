"""Imagen visible de cada página -> cuadros del formato, en orden de lectura.
No usa la capa de texto del PDF: solo lo que se ve."""
import sys, json
import numpy as np, cv2, pypdfium2 as pdfium

DPI = 300

def paginas(pdf):
    d = pdfium.PdfDocument(pdf)
    for i in range(len(d)):
        rgb = np.array(d[i].render(scale=DPI / 72).to_pil().convert('RGB'))
        luz = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
        luz[(rgb.max(axis=2) >= 200) & (luz >= 90)] = 255   # resaltado de color = fondo; el texto de color se conserva
        yield luz

def lineas(gris):
    tinta = (gris < 128).astype(np.uint8) * 255
    h = cv2.morphologyEx(tinta, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (90, 1)))
    v = cv2.morphologyEx(tinta, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (1, 45)))
    return cv2.dilate(h | v, np.ones((3, 3), np.uint8))

def cuadros(gris):
    rej = lineas(gris)
    cont, _ = cv2.findContours(rej, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    tablas = [cv2.boundingRect(c) for c in cont]
    tablas = [t for t in tablas if t[2] > gris.shape[1] * 0.6 and t[3] > 60]
    salida = []
    for tx, ty, tw, th in sorted(tablas, key=lambda t: t[1]):
        hueco = (rej[ty:ty + th, tx:tx + tw] == 0).astype(np.uint8)
        n, _, st, _ = cv2.connectedComponentsWithStats(hueco, connectivity=4)
        for x, y, w, h, area in st[1:]:
            if w > 30 and h > 25 and area > 0.9 * w * h:
                salida.append((tx + x, ty + y, w, h))
        # nada se descarta en silencio: toda tinta de la tabla debe quedar dentro de algún cuadro
        resto = ((gris[ty:ty + th, tx:tx + tw] < 128) & (rej[ty:ty + th, tx:tx + tw] == 0)).astype(np.uint8)
        for x, y, w, h in salida:
            if x >= tx and ty <= y < ty + th: resto[y - ty:y - ty + h, x - tx:x - tx + w] = 0
        if resto.sum() > 150:
            raise SystemExit(f'DETENIDO: hay tinta fuera de los cuadros en la tabla {(tx, ty, tw, th)}')
    return salida, [(tx, ty, tw, th) for tx, ty, tw, th in tablas]

if __name__ == '__main__':
    for p, g in enumerate(paginas(sys.argv[1]), 1):
        c, t = cuadros(g)
        print('pagina', p, 'tablas', t, 'cuadros', len(c))
        for x, y, w, h in sorted(c, key=lambda r: (r[1], r[0])):
            print('   ', x, y, w, h)
