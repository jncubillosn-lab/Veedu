"""python correr.py MOTOR  -> resultados/MOTOR.json con las tres variantes (digital, escaneo bueno, escaneo malo)"""
import sys, os, json, time, subprocess, glob, tempfile
import numpy as np, cv2
import comun
from comun import ajustar, casilla, lista, pagina

NIVELES = ['digital', 'escaneo_bueno', 'escaneo_malo']

def ordenar(items):   # items: (yc, x, alto, texto) -> texto por renglones
    items.sort(key=lambda c: c[0]); L = []
    for c in items:
        if L and abs(c[0] - np.mean([k[0] for k in L[-1]])) < c[2] * .6: L[-1].append(c)
        else: L.append([c])
    return '\n'.join(' '.join(k[3] for k in sorted(l, key=lambda k: k[1])) for l in L).strip()

def caja(b, t): return (np.mean([p[1] for p in b]), min(p[0] for p in b), max(p[1] for p in b) - min(p[1] for p in b), t)

def renglones(c):
    on = list((c < 128).any(axis=1)) + [False]; ini = None; L = []
    for i, h in enumerate(on):
        if h and ini is None: ini = i
        if not h and ini is not None:
            if i - ini > 12: L.append(c[max(ini - 6, 0):i + 6])
            ini = None
    return L

def motor(nombre):
    tmp = tempfile.mkdtemp()
    if nombre == 'tesseract':
        from lectura import motor_tesseract; return motor_tesseract()
    if nombre == 'easyocr':
        from lectura import motor_easyocr; return motor_easyocr()
    if nombre == 'rapidocr_v6':
        from rapidocr import RapidOCR
        m = RapidOCR(params={'Global.log_level': 'error'})
        def leer(img):
            r = m(img, use_det=True, use_cls=True, use_rec=True)
            if r.txts: return ordenar([caja(b, t) for b, t in zip(r.boxes, r.txts)])
            r = m(img, use_det=False, use_cls=False, use_rec=True); return ' '.join(r.txts or []).strip()
        return leer
    if nombre == 'rapidocr_viejo':
        from rapidocr_onnxruntime import RapidOCR
        m = RapidOCR()
        def leer(img):
            r, _ = m(img, use_det=True, use_cls=True, use_rec=True)
            if r: return ordenar([caja(b, t) for b, t, _ in r])
            r, _ = m(img, use_det=False, use_cls=False, use_rec=True); return ' '.join(x[0] for x in r).strip() if r else ''
        return leer
    if nombre.startswith('onnxtr'):
        from onnxtr.models import ocr_predictor, recognition_predictor
        arch = {'onnxtr_crnn': 'crnn_vgg16_bn', 'onnxtr_parseq': 'parseq'}[nombre]
        m = ocr_predictor(det_arch='db_resnet50', reco_arch=arch); solo = recognition_predictor(arch)
        def leer(img):
            rgb = cv2.cvtColor(img, cv2.COLOR_GRAY2RGB)
            t = m([rgb]).render().strip()
            return t if t else solo([rgb])[0][0].strip()
        return leer
    def externo(cmd, ext):
        def leer(img):
            f = f'{tmp}/r.{ext}'; cv2.imwrite(f, img)
            p = subprocess.run(cmd(f), capture_output=True, timeout=120)
            if nombre == 'cuneiform':
                s = f'{tmp}/r.txt'
                if p.returncode or not os.path.exists(s): return ''
                t = open(s, encoding='utf-8', errors='replace').read(); os.remove(s); return t.strip()
            return p.stdout.decode('utf-8', 'replace').strip()
        return leer
    if nombre == 'cuneiform': return externo(lambda f: ['cuneiform', '-l', 'spa', '-o', f'{tmp}/r.txt', f], 'png')
    if nombre == 'ocrad': return externo(lambda f: ['ocrad', '--format=utf8', f], 'pgm')
    if nombre == 'gocr': return externo(lambda f: ['gocr', f], 'pgm')
    raise SystemExit('motor desconocido')

def calamari(crops):
    d = tempfile.mkdtemp(); partes = {}
    for k, c in crops.items():
        for j, l in enumerate(renglones(c)):
            f = f'{d}/{k}_{j:02d}.png'; cv2.imwrite(f, l); partes.setdefault(k, []).append(f[:-4] + '.pred.txt')
    ck = sorted(glob.glob(os.environ['CALAMARI_MODELO'] + '/*.ckpt.json')   # carpeta uw3-modern-english)
    p = subprocess.run([os.environ.get('CALAMARI', 'calamari-predict'), '--checkpoint', *ck, '--data.images', f'{d}/*.png'], capture_output=True, text=True)
    if p.returncode: raise SystemExit('calamari falló: ' + p.stderr[-800:])
    return {k: '\n'.join(open(f, encoding='utf-8').read().strip() for f in partes.get(k, [])) for k in crops}

nombre = sys.argv[1]
L = lista(); sal = {}
leer = None if nombre == 'calamari' else motor(nombre)
for nivel in NIVELES:
    pags = [pagina(i, nivel) for i in range(3)]; crops = {}
    for ident, rol, ref, p, (x, y, w, h) in L:
        if rol == 'cas': continue
        c = pags[p][y:y + h, x:x + w].copy()
        if rol == 'comb':
            q = casilla(c)
            if q: a, b, cw, ch = q; c[b - 3:b + ch + 3, a - 3:a + cw + 3] = 255
        crops[ident] = ajustar(c)
    t0 = time.time()
    textos = calamari(crops) if nombre == 'calamari' else {}
    if leer:
        for k, c in crops.items():
            try: textos[k] = leer(c)
            except Exception as e: textos[k] = ''; print('error', k, str(e)[:100])
    sal[nivel] = {'segundos': round(time.time() - t0, 1), 'textos': textos}
    print(nombre, nivel, sal[nivel]['segundos'], 's', flush=True)
json.dump(sal, open(os.path.join(comun.AQUI, 'resultados', f'{nombre}.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
