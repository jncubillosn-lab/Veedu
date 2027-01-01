"""Calificador de las herramientas: modelo Mth (tipo Rasch) con dos dificultades por palabra, una para letra y otra para visión.

Uso, siempre con el Python de entornos/entorno_ocr:
  python v1_0.py calificar LOTE       con lo que leyó esa combinación
  python calificador_rasch.py LOTE             juntando lo que leyeron todas: es donde más herramientas leyeron la misma palabra

Corre después de la revisión de una persona (calificacion_lote_LOTE.json en la carpeta de la ejecución), que usa como verdad. Los textos impresos del formulario no entran:
son siempre los mismos, todas los leen bien y tapan las diferencias en lo que importa.
Solo califica: no cambia ningún texto ni ninguna decisión.

  logit P(la herramienta j lee bien la palabra i) = capacidad_j,hoja + clase_j + documento + cuadro_j + facilidad_i,origen
  (facilidad para letra, facilidad para visión) ~ Normal(0, S), correlacionadas

La verdad se ancla en lo que se conoce: lo calificado y el texto del archivo donde sus dos lectores coinciden.
En los demás cuadros cada palabra hallada puede ser real o inventada, y el modelo reparte la probabilidad entre las dos.
Una palabra cuenta como leída solo si es idéntica, con tildes y puntuación, y está en su lugar.
"""
import sys, os, re, glob, json, math, difflib
import numpy as np, torch
from concurrent.futures import ProcessPoolExecutor, as_completed
torch.set_default_dtype(torch.float64)

AQUI = os.path.dirname(os.path.abspath(__file__))
import ejecucion
SALIDA = ejecucion.carpeta()
LECTORES = ['Tesseract', 'RapidOCR', 'Haiku', 'Sonnet']      # los que miran la imagen; los del archivo sirven de ancla
ORIGEN = torch.tensor([0, 0, 1, 1])                                                 # 0 letra, 1 visión
HOJAS = ['digital', 'imagen']
CLASES = ['cifras', 'corto', 'largo']
J = len(LECTORES)

# ======================================================================= de las lecturas a los conteos
def palabras(t): return t.replace('[NO LEÍDO]', ' ').replace('⛝', '☒').split()

def iguales(base, texto):
    """Qué palabras de la base leyó idénticas, y las que escribió de más, con el lugar donde las puso."""
    B, T = palabras(base), palabras(texto); vistas, demas = set(), []
    for o, i1, i2, j1, j2 in difflib.SequenceMatcher(None, B, T, autojunk=False).get_opcodes():
        if o == 'equal': vistas |= set(range(i1, i2))
        else:
            veces = {}
            for x in T[j1:j2]: veces[x] = veces.get(x, 0) + 1; demas.append((i1, x, veces[x]))
    return vistas, demas

def reunir(carpetas, lote, K, calificado):
    """Junta por documento y cuadro lo que leyó completo cada herramienta."""
    C = {}
    for carpeta in carpetas:
        for f in sorted(glob.glob(os.path.join(carpeta, f'lote_{lote}', '*', 'final.json'))):
            D = json.load(open(f, encoding='utf-8')); doc = D['documento']
            for c in D['cuadros']:
                if c['tipo'] == 'casilla' or c['blanco'] or c['ref'] in K or c.get('molde'): continue
                x = C.setdefault((doc, c['id']), {'doc': doc, 'id': c['id'], 'hoja': 0 if c['zona'] == 'digital' else 1, 'clase': CLASES.index(c['clase']),
                                                  'final': c['final'], 'lee': {}, 'verdad': None, 'archivo': None})
                completas = {l['lector']: l['texto'] for l in c['lecturas'] if l['desde'] is None}
                for n in c['leyeron']: x['lee'].setdefault(n, completas.get(n, ''))
                archivo = {l['lector']: l['texto'] for l in c['lecturas'] if l['lector'] in ('pdfplumber', 'pypdfium2')}
                x['archivo'] = archivo.get('pdfplumber', '')
                if x['verdad'] is None and c['zona'] == 'digital' and list(archivo) == ['pdfplumber'] and not re.search('\ufffd|\\(cid:|[\ue000-\uf8ff]', x['archivo']): x['verdad'] = x['archivo']
                if c['id'] in calificado.get(doc, {}): x['verdad'] = calificado[doc][c['id']]
    return [x for x in C.values() if any(n in LECTORES for n in x['lee'])]

def contar(C):
    """Por cuadro, cuántas palabras vio cada grupo exacto de herramientas. La fila k es «ninguna» en el cuadro k."""
    docs = sorted({x['doc'] for x in C}); filas = {(k, (0,) * J): [0, 0] for k in range(len(C))}; n = len(C)
    lee, falsas, varias, total, solo_archivo, perdidas = np.zeros((n, J)), np.zeros((n, J)), np.zeros(n), np.zeros(n), np.zeros(n), np.zeros(n)
    for k, x in enumerate(C):
        L = [j for j, l in enumerate(LECTORES) if l in x['lee']]; lee[k, L] = 1; cierto = x['verdad'] is not None; base = x['verdad'] if cierto else x['final']
        N = len(palabras(base)); visto, demas = {}, {}
        for j in L:
            v, d = iguales(base, x['lee'][LECTORES[j]])
            for i in v: visto.setdefault(i, set()).add(j)
            for d_ in d: demas.setdefault(d_, set()).add(j)
        patron = lambda s: tuple(int(j in s) for j in range(J))
        for i in range(N):
            s = visto.get(i, set())
            if cierto: filas.setdefault((k, patron(s)), [0, 0])[0] += 1
            elif s: filas.setdefault((k, patron(s)), [0, 0])[1] += 1
            else: solo_archivo[k] += 1                                             # la dio el archivo o un juez que leyó una franja
        for s in demas.values():
            if not cierto: filas.setdefault((k, patron(s)), [0, 0])[1] += 1
            elif len(s) == 1: falsas[k, next(iter(s))] += 1
            else: varias[k] += 1
        total[k] = N if cierto else 0
        if cierto: perdidas[k] = N - len(iguales(base, x['final'])[0])
    llaves = list(filas); t = torch.tensor
    return {'docs': docs, 'doc': t([docs.index(x['doc']) for x in C]), 'hoja': t([x['hoja'] for x in C]), 'clase': t([x['clase'] for x in C]), 'cierto': t([x['verdad'] is not None for x in C]),
            'lee': t(lee), 'falsas': t(falsas), 'varias': t(varias), 'N': t(total), 'solo_archivo': solo_archivo, 'perdidas': perdidas, 'k': t([k for k, _ in llaves]),
            'y': t([p for _, p in llaves], dtype=torch.float64), 'reales': t([float(filas[l][0]) for l in llaves]), 'halladas': t([float(filas[l][1]) for l in llaves])}

# ======================================================================= el modelo
class Modelo:
    ESCALAS = {'s_cap': 1., 's_clase': 1., 's_doc': 1., 's_cuadro': 1., 's_letra': 2., 's_vision': 2., 's_fal': 1., 's_falcuadro': 1.5}      # media normal con esta escala

    def __init__(s, X, nodos=7):
        s.X = X; n, d = len(X['doc']), len(X['docs']); s.formas = {'media': (2,), 'cap': (J, 2), 'cla': (J, len(CLASES)), 'dcto': (d, 2), 'cua': (n, J), 'rho': (1,), 'mfal': (1,), 'fal': (J, 2),
                                                               'falcua': (n, J), 'varias': (2,), **{e: (1,) for e in s.ESCALAS}}
        s.dim = sum(math.prod(f) for f in s.formas.values()); x, w = np.polynomial.hermite.hermgauss(nodos); x, w = x * math.sqrt(2), w / math.sqrt(math.pi)
        s.x1, s.x2 = (torch.tensor(v.ravel()) for v in np.meshgrid(x, x, indexing='ij')); s.lw = torch.log(torch.tensor(np.outer(w, w).ravel()))
        s.g, s.gw = torch.tensor(x), torch.tensor(w); s.m = X['lee'].sum(1); s.cuantas = X['y'].sum(1); s.uno = X['y'].argmax(1)

    def abrir(s, u):
        P, i = {}, 0
        for nombre, f in s.formas.items(): t = math.prod(f); P[nombre] = u[i:i + t].reshape(f); i += t
        for e in s.ESCALAS: P['log_' + e] = P[e]; P[e] = torch.exp(P[e])
        return P

    def inicio(s, gen):
        u = .1 * torch.randn(s.dim, generator=gen); P, i = {'media': 3., 'mfal': -4., 'varias': -6., **{e: -.5 for e in s.ESCALAS}}, 0
        for nombre, f in s.formas.items(): t = math.prod(f); u[i:i + t] += P.get(nombre, 0.); i += t
        return u

    def partes(s, P):
        """Probabilidad de cada patrón y tasa de palabras inventadas en cada cuadro."""
        X, k, h = s.X, s.X['k'], s.X['hoja']; rho = torch.tanh(P['rho'])
        eta = P['media'][h][:, None] + P['s_cap'] * P['cap'][:, h].T + P['s_clase'] * P['cla'][:, X['clase']].T + P['s_doc'] * P['dcto'][X['doc']][:, ORIGEN] + P['s_cuadro'] * P['cua']
        letra = P['s_letra'] * s.x1; vision = P['s_vision'] * (rho * s.x1 + torch.sqrt(1 - rho ** 2) * s.x2); th = torch.stack([letra, vision], 1)[:, ORIGEN]      # [nodo, lector]
        z = (2 * X['y'][:, None, :] - 1) * (eta[k][:, None, :] + th[None]); lpi = torch.logsumexp((torch.nn.functional.logsigmoid(z) * X['lee'][k][:, None, :]).sum(2) + s.lw, 1)
        f = torch.exp(P['mfal'] + P['s_fal'] * P['fal'][:, h].T + P['s_falcuadro'] * P['falcua']); v = torch.exp(P['varias'])[h]
        return lpi, f, v

    def logp(s, u):
        P = s.abrir(u); X, n = s.X, len(s.X['doc']); lpi, f, v = s.partes(P); si, no = X['cierto'], ~X['cierto']; k = X['k']; hay = s.m >= 2
        p = (X['reales'] * lpi).sum()                                              # donde se conoce la verdad: cada palabra real, también las que nadie vio
        N = X['N'].clamp(min=1); L = X['lee'] * (si & (X['N'] > 0))[:, None]
        p = p + (L * (X['falsas'] * torch.log(f * N[:, None]) - N[:, None] * f)).sum() + ((si & hay & (X['N'] > 0)) * (X['varias'] * torch.log(v * N) - N * v)).sum()
        grupos = (2 ** s.m - s.m - 1).clamp(min=1); F = torch.where(s.cuantas > 1, (v / grupos)[k], f[k, s.uno]); q = X['halladas'] > 0
        T = torch.zeros(n).index_add(0, k, X['halladas']); R = -torch.expm1(lpi[:n]) + (X['lee'] * f).sum(1) + v * hay      # donde no: el total del cuadro se integra con previa 1/N
        p = p + (X['halladas'][q] * torch.log(torch.exp(lpi[q]) + F[q])).sum() - (T * torch.log(R) * no).sum()
        for z in ('cap', 'cla', 'dcto', 'cua', 'fal', 'falcua', 'rho'): p = p - .5 * (P[z] ** 2).sum()
        p = p - .5 * (((P['media'] - 3) / 2) ** 2).sum() - .5 * (((P['mfal'] + 4) / 2) ** 2).sum() - .5 * (((P['varias'] + 6) / 2) ** 2).sum()
        for e, escala in s.ESCALAS.items(): p = p + (P['log_' + e] - .5 * (P[e] / escala) ** 2).sum()
        return p

    def grad(s, u):
        u = u.detach().requires_grad_(True); p = s.logp(u); g, = torch.autograd.grad(p, u); return p.item(), g

    def resumir(s, u, gen):
        """Con una muestra: efectividad y precisión en un documento nuevo, y palabras que nadie leyó en cada documento."""
        P = s.abrir(u); X, n = s.X, len(s.X['doc'])
        eta = P['media'][None, :, None] + (P['s_cap'] * P['cap'])[:, :, None] + (P['s_clase'] * P['cla'])[:, None, :]; origen = torch.cat([P['s_letra'], P['s_vision']])[ORIGEN]
        ancho = torch.sqrt(origen ** 2 + P['s_doc'] ** 2 + P['s_cuadro'] ** 2)[:, None, None, None]; ef = (torch.sigmoid(eta[..., None] + ancho * s.g) * s.gw).sum(-1)      # [lector, hoja, clase]
        inventa = torch.exp(P['mfal'] + P['s_fal'] * P['fal'] + P['s_falcuadro'] ** 2 / 2)[:, :, None]; lpi, f, v = s.partes(P); pi0 = torch.exp(lpi[:n])
        T = torch.zeros(n).index_add(0, X['k'], X['halladas']); R = 1 - pi0 + (X['lee'] * f).sum(1) + v * (s.m >= 2); no = ~X['cierto'] & (T > 0)
        total = torch.zeros(n); total[no] = torch._standard_gamma(T[no], generator=gen) / R[no]; nadie = torch.poisson(total * pi0, generator=gen).numpy()
        faltan = np.where(X['cierto'].numpy(), X['perdidas'], np.maximum(nadie - X['solo_archivo'], 0))
        return ef.numpy(), (ef / (ef + inventa)).numpy(), np.bincount(X['doc'].numpy(), faltan, len(X['docs'])), torch.tanh(P['rho']).item()

# ======================================================================= muestreo: Monte Carlo hamiltoniano
def cadena(X, semilla, calienta, saca, sigue=None):
    """Una cadena en su propio proceso. Con «sigue» continúa donde iba, sin volver a calentar."""
    torch.set_num_threads(1); return semilla, *muestrear(Modelo(X), semilla, 0 if sigue else calienta, saca, sigue)

def muestrear(M, semilla, calienta, saca, sigue=None):
    gen = torch.Generator().manual_seed(semilla); u = M.inicio(gen); p, g = M.grad(u); var = torch.ones(M.dim); paso = .01; mu = math.log(10 * paso); Hm = lm = 0.; t = 0; sal = []; malas = 0
    ventanas = [int(calienta * x) for x in (.15, .35, .6, .9)]; suma = suma2 = torch.zeros(M.dim); cuenta = 0
    if sigue: u, var, paso, marca = sigue; p, g = M.grad(u); gen.set_state(marca)
    for it in range(calienta + saca):
        r = torch.randn(M.dim, generator=gen) / torch.sqrt(var); E0 = -p + .5 * (var * r * r).sum().item(); u1, g1, p1 = u, g, p
        for _ in range(min(100, max(1, math.ceil((.5 + .5 * torch.rand(1, generator=gen).item()) * math.pi / 2 / paso)))):
            r = r + paso / 2 * g1; u1 = u1 + paso * var * r; p1, g1 = M.grad(u1); r = r + paso / 2 * g1
            if not math.isfinite(p1): break
        E1 = -p1 + .5 * (var * r * r).sum().item() if math.isfinite(p1) else math.inf; d = E0 - E1; a = min(1., math.exp(min(d, 0.))) if math.isfinite(d) else 0.
        if it >= calienta and not d > -1000: malas += 1
        if torch.rand(1, generator=gen).item() < a: u, p, g = u1.detach(), p1, g1
        if it < calienta:                                                          # ajusta el paso para aceptar cerca de 8 de cada 10, y la escala de cada parámetro
            t += 1; Hm = (1 - 1 / (t + 10)) * Hm + (.8 - a) / (t + 10); l = mu - math.sqrt(t) / .05 * Hm; w = t ** -.75; lm = w * l + (1 - w) * lm; paso = math.exp(l)
            if ventanas[0] <= it < ventanas[-1]: suma = suma + u; suma2 = suma2 + u * u; cuenta += 1
            if it + 1 in ventanas[1:]:
                var = (cuenta * (suma2 / cuenta - (suma / cuenta) ** 2) + 5e-3) / (cuenta + 5); suma = suma2 = torch.zeros(M.dim); cuenta = 0; paso = math.exp(lm); mu = math.log(10 * paso); Hm = lm = 0.; t = 0
            if it + 1 == calienta: paso = math.exp(lm)
        else: sal.append(M.resumir(u, gen))
    return sal, malas, (u, var, paso, gen.get_state())

def rhat(cadenas):
    """Compara las mitades de cada cadena: cerca de 1 quiere decir que todas llegaron al mismo resultado."""
    m = np.array([x for c in cadenas for x in (c[:len(c) // 2], c[len(c) // 2:2 * (len(c) // 2)])]); n = m.shape[1]; W = m.var(1, ddof=1).mean(0); B = m.mean(1).var(0, ddof=1)
    return np.sqrt((n - 1) / n + B / np.maximum(W, 1e-300))

# ======================================================================= órdenes
def calificar(carpetas, lote, K, destino, cadenas=4, calienta=600, saca=600, vueltas=8):
    """Cuatro cadenas a la vez, que siguen sacando muestras hasta que las cuatro den lo mismo (R menor que 1,05) o se acaben las vueltas."""
    ruta = os.path.join(SALIDA, f'calificacion_lote_{lote}.json'); cal = json.load(open(ruta, encoding='utf-8')) if os.path.exists(ruta) else {}
    if not cal: raise SystemExit(f'Falta la calificación del lote {lote}: este cálculo va después de la revisión')
    cal = {d: {i: t for i, t in x.items() if t is not None} for d, x in cal.items()}
    C = reunir(carpetas, lote, K, cal)
    if not C: raise SystemExit(f'No hay documentos cerrados del lote {lote}')
    X = contar(C); print(len(X['docs']), 'documentos |', len(C), 'cuadros, con verdad conocida', int(X['cierto'].sum()), '| cuadros calificados por revisión', sum(map(len, cal.values())), flush=True)
    usadas = {(j, X['hoja'][k].item(), X['clase'][k].item()) for k in range(len(C)) for j in range(J) if X['lee'][k, j]}; todo = {100 + i: [] for i in range(cadenas)}; sigue, malas = {}, 0
    with ProcessPoolExecutor(cadenas) as P:
        for v in range(1, vueltas + 1):
            for f in as_completed([P.submit(cadena, X, s, calienta, saca, sigue.get(s)) for s in todo]): s, m, x, fin = f.result(); todo[s] += m; sigue[s] = fin; malas += x; print(f'vuelta {v}: cadena {s - 99} de {cadenas} lista', flush=True)
            T = [c[len(c) // 2 if v > 1 else 0:] for c in todo.values()]; ef, pr, fa = (np.array([[x[i] for x in c] for c in T]) for i in range(3)); rho = np.array([[x[3] for x in c] for c in T])      # al seguir, la primera mitad se descarta
            peor = max([float(rhat(rho))] + [float(rhat(ef[:, :, j, h, c])) for j, h, c in usadas]); print(f'vuelta {v}: R mayor {peor:.3f}', flush=True)
            if peor < 1.05: break
    filas = []
    r = lambda a: [round(float(v), 4) for v in np.quantile(a, [.5, .025, .975])]
    for j, h, c in sorted(usadas):
        R = float(rhat(ef[:, :, j, h, c]))
        filas.append({'herramienta': LECTORES[j], 'hoja': HOJAS[h], 'clase': CLASES[c], 'efectividad': r(ef[:, :, j, h, c]), 'precision': r(pr[:, :, j, h, c]), 'rhat': round(R, 3)})
    docs = [{'documento': d, 'faltantes': r(fa[:, :, i]), 'probabilidad_de_que_no_falte_ninguna': round(float((fa[:, :, i] == 0).mean()), 3)} for i, d in enumerate(X['docs'])]
    confiable = peor < 1.05 and malas == 0; S = {'lote': lote, 'confiable': confiable, 'peor_rhat': round(peor, 3), 'trayectorias_malas': malas, 'correlacion_letra_vision': r(rho), 'herramientas': filas, 'documentos': docs}
    json.dump(S, open(destino, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print('Cada valor va con su rango del 95 %'); pct = lambda v: f'{100 * v[0]:5.1f} % ({100 * v[1]:.1f} a {100 * v[2]:.1f})'
    for f in filas: print(f'{f["herramienta"]:13} {f["hoja"]:8} {f["clase"]:7} efectividad {pct(f["efectividad"])} | precisión {pct(f["precision"])}')
    for d in docs: print(f'{d["documento"]} | faltantes {d["faltantes"][0]:.0f} ({d["faltantes"][1]:.0f} a {d["faltantes"][2]:.0f}) | probabilidad de que no falte ninguna {d["probabilidad_de_que_no_falte_ninguna"]:.1%}')
    if not confiable: print('NO CONFIABLE: el cálculo no se estabilizó; no usar estas tasas. Peor R:', round(peor, 3), '| trayectorias malas:', malas)
    print(destino)

if __name__ == '__main__':
    if len(sys.argv) != 2: raise SystemExit(__doc__)
    from v1_0 import conocidos
    calificar(sorted(glob.glob(os.path.join(SALIDA, 'combinacion_*'))), sys.argv[1], conocidos()[0], os.path.join(SALIDA, f'herramientas_lote_{sys.argv[1]}.json'))
