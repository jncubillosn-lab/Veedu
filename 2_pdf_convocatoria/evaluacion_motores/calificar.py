import os, json, re, difflib, unicodedata, itertools, glob
import comun
L = [(i, rol, ref) for i, rol, ref, p, r in comun.lista() if rol != 'cas']
R = comun.referencia()
M = ['tesseract','rapidocr_v6','rapidocr_viejo','easyocr','onnxtr_parseq','onnxtr_crnn','cuneiform','calamari','gocr','ocrad']
NIV = ['digital','escaneo_bueno','escaneo_malo']
D = {m: json.load(open(os.path.join(comun.AQUI, 'resultados', f'{m}.json'), encoding='utf-8')) for m in M}
def tipo(i, rol):
    r = R[i]
    if '@' in r or 'http' in r: return 'correo/enlace'
    if len(r) > 80: return 'texto largo'
    if rol in ('cab','eti','comb'): return 'cabeceras y opciones'
    if re.search(r'\d', r) and not re.search(r'[A-Za-zÁÉÍÓÚáéíóúñ]{7,}', r): return 'número/fecha'
    return 'texto corto'
T = {i: tipo(i, rol) for i, rol, _ in L}
TIPOS = ['cabeceras y opciones','número/fecha','texto corto','texto largo','correo/enlace']
def n(m, niv, i):
    rol, ref = next((a, b) for j, a, b in L if j == i)
    return comun.limpia(D[m][niv]['textos'].get(i, ''), rol, ref)
N = {(m, v, i): n(m, v, i) for m in M for v in NIV for i, _, _ in L}
def flojo(t): return ''.join(c for c in unicodedata.normalize('NFD', t.lower()) if c.isalnum())
res = {}
for m in M:
    for v in NIV:
        ex = [i for i, _, _ in L if N[m, v, i] == R[i]]
        fl = [i for i, _, _ in L if flojo(N[m, v, i]) == flojo(R[i])]
        sim = sum(difflib.SequenceMatcher(None, R[i], N[m, v, i], autojunk=False).ratio() for i, _, _ in L) / len(L)
        c90 = [i for i, _, _ in L if difflib.SequenceMatcher(None, R[i], N[m, v, i], autojunk=False).ratio() >= .9]
        res[m, v] = dict(exacto=len(ex), flojo=len(fl), c90=len(c90), sim=round(sim * 100, 1), seg=D[m][v]['segundos'],
                         tipos={t: (sum(T[i] == t for i in ex), sum(x == t for x in T.values())) for t in TIPOS})
if __name__ == '__main__':
    print('recortes de texto:', len(L), {t: sum(x == t for x in T.values()) for t in TIPOS})
    for v in NIV:
        print('\n==', v)
        for m in M:
            r = res[m, v]
            print(f"{m:15} exacto {r['exacto']:2} salvo tildes/signos {r['flojo']:2} ≥90% {r['c90']:2} parecido {r['sim']:5} {r['seg']:6}s |", ' '.join(f"{a}/{b}" for a, b in r['tipos'].values()))
    print('\n-- cuadros que SOLO un motor acierta exacto, y cobertura de todos juntos')
    for v in NIV:
        cub = [i for i, _, _ in L if any(N[m, v, i] == R[i] for m in M)]
        solo = {m: sum(N[m, v, i] == R[i] and not any(N[o, v, i] == R[i] for o in M if o != m) for i, _, _ in L) for m in M}
        print(v, 'cubiertos', len(cub), 'de', len(L), '| únicos', {k: x for k, x in solo.items() if x})
    print('\n-- parejas: coinciden y es correcto / coinciden pero mal')
    for v in NIV:
        P = []
        for a, b in itertools.combinations(M, 2):
            ig = [i for i, _, _ in L if N[a, v, i] and N[a, v, i] == N[b, v, i]]
            P.append((sum(N[a, v, i] == R[i] for i in ig), sum(N[a, v, i] != R[i] for i in ig), a, b))
        print(v, sorted(P, reverse=True)[:8])
