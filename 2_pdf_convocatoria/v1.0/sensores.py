"""Sensores de fricción: qué se pierde en el paso de una herramienta a otra. Solo observan: no leen nada, no deciden nada y no cambian ningún resultado.

  python sensores.py COMBINACION LOTE [CARPETA_DE_SALIDA]     junta lo que marcaron y deja combinacion_N/sensores_lote_L.json

Dos partes:
  1. Mientras corre: cada combinación y el conductor anotan en combinacion_N/sensores_lote_L.jsonl. Una línea por documento y orden, y una por cada entrega.
  2. Al cerrar la combinación: el resumen, que sale de esas marcas, de lo ya guardado y del registro de cada sesión. No corre a la par de ninguna lectura.

Qué mira cada sensor:
  reloj       de principio a fin, quién trabajaba en cada momento: el computador, una sesión o nadie. Lo que nadie trabajó es espera, separada por causa.
  pasos       tiempo propio y veces de cada función del programa: abrir, ubicar, recortar, decidir, guardar, mostrar.
  repetido    lo que se hizo otra vez con la misma entrada: el mismo recorte, el mismo PDF abierto en otra orden, la misma imagen leída por la misma herramienta.
  llamadas    lo que cuesta llamar a un lector aunque el recorte sea mínimo, aparte de lo que cuesta leer.
  idioma      en qué se distinguen dos herramientas ante el mismo cuadro: solo formato, o letras y números de verdad.
  dudas       qué juez se llamó, cuántas dudas cerró y cuántas llamadas no cerraron ninguna.
  sesiones    tokens antes de abrir nada, los de las hojas, los de la respuesta y los de después de responder.
  residuos    archivos que quedan, los repetidos, los que nadie vuelve a leer y los programas que siguen abiertos.

Si un sensor falla, lo anota y la lectura sigue igual.
"""
import os, re, sys, csv, glob, json, time, hashlib, functools, collections

AQUI = os.path.dirname(os.path.abspath(__file__))
ahora = time.perf_counter

# ======================================================================= 1. mientras corre
PASOS = ('abrir', 'realzar', 'enderezar', 'letras_hoja', 'pagina_en_color', 'ubicar_cuadros', 'repartir', 'ubicar', 'celdas_opencv', 'celdas_img2table', 'celdas_archivo', 'zona', 'hay_tinta', 'recorte', 'del_archivo', 'franja', 'trazo', 'separar_casillas',
         'calibrar', 'leer_documento', 'juzgar', 'util', 'tramar', 'resolver', 'revisar', 'afinar', 'comprobar_documento', 'tinta_suelta', 'hojas_lectura', 'hojas_dudas', 'pintar_hojas', 'oir', 'registrar', 'resumen',
         'entregar', 'retomar', 'recortar', 'buscar_lineas', 'guardar', 'cargar', 'recordar', 'memoria', 'mostrar', 'conocidos', 'reglas', 'medir_lote')
ORDENES = ('control', 'alistar', 'leer', 'dudas', 'cerrar')

def del_cuadro(D, c, *_): return c.get('id'), c['pag'], tuple(c['rect']), c['margen'], str(c.get('borrar'))
ENTRADA = {                                                                        # qué hace que dos llamadas sean la misma
    'recorte': del_cuadro, 'del_archivo': del_cuadro,
    'revisar': lambda D, c, agotado=False: (c['id'], agotado, len(c['lecturas']), 'suelta' in c),      # las notas de los lectores sí pueden haber cambiado
    'tramar': lambda c, pegar=True: (c.get('id'), pegar, len(c['lecturas']), str(c['lecturas'][-1:]) if 'id' not in c else ''),
    'cargar': lambda ruta: os.path.basename(ruta), 'guardar': lambda ruta, x: os.path.basename(ruta)}

class Marca:
    """Lo que va anotando este programa. Se vacía en el disco al pasar de un documento al siguiente."""
    def __init__(s): s.ruta, s.orden, s.pila, s.fallas = None, '', [], {}; s.limpiar('')
    def limpiar(s, doc): s.doc, s.pasos, s.vistas, s.lecturas, s.procesos, s.sensor, s.desde = doc, {}, {}, [], {}, 0., time.time()
    def falla(s, e): k = f'{type(e).__name__}: {e}'[:160]; s.fallas[k] = s.fallas.get(k, 0) + 1
    def vaciar(s, doc=''):
        try:
            if s.ruta and (s.pasos or s.lecturas):
                escribir(s.ruta, {'que': 'documento', 'orden': s.orden, 'doc': s.doc, 'desde': round(s.desde, 2), 'hasta': round(time.time(), 2), 'pasos': {k: [n, round(t, 4), round(p, 4), r, round(tr, 4)] for k, (n, t, p, r, tr) in s.pasos.items()},
                                  'lecturas': s.lecturas, 'procesos': {k: [n, *(round(x, 4) for x in y)] for k, (n, *y) in s.procesos.items()}, 'sensor': round(s.sensor, 4), **({'fallas': s.fallas} if s.fallas else {})}); s.fallas = {}
        except Exception as e: s.falla(e)
        s.limpiar(doc)
M = Marca()

def escribir(ruta, x):
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    with open(ruta, 'a', encoding='utf-8') as f: f.write(json.dumps(x, ensure_ascii=False) + '\n')

def observar(nombre, f):
    """La misma función, con un reloj por fuera. El tiempo propio es el suyo sin el de las que llama por dentro."""
    firma = ENTRADA.get(nombre)
    @functools.wraps(f)
    def con_reloj(*a, **k):
        q = ahora()
        try:
            d = a[0].get('documento') if a and isinstance(a[0], dict) else None
            if d and d != M.doc:
                if M.doc: M.vaciar(d)
                else: M.doc = d
            repe = False
            if firma: e = firma(*a, **k); v = M.vistas.setdefault(nombre, set()); repe = e in v; v.add(e)
        except Exception as x: M.falla(x); repe = False
        M.pila.append([nombre, 0.]); t = ahora(); M.sensor += t - q
        try: return f(*a, **k)
        finally:
            z = ahora(); _, dentro = M.pila.pop(); p = M.pasos.setdefault(nombre, [0, 0., 0., 0, 0.]); p[0] += 1; p[1] += z - t; p[2] += z - t - dentro; p[3] += repe; p[4] += (z - t) * repe
            y = ahora(); M.sensor += y - z
            if M.pila: M.pila[-1][1] += y - q                                     # lo que gasta el sensor no se le carga a nadie
    return con_reloj

def observar_lector(Turno, sesiones):
    """Cada vez que un lector mira un recorte: cuánto tardó, en qué paso, si ya lo tenía y si abrió un programa aparte."""
    leer = Turno.leer
    @functools.wraps(leer)
    def con_reloj(s, c, ajuste=None):
        if s.nombre in sesiones: return leer(s, c, ajuste)
        q = ahora(); paso = next((n for n, _ in reversed(M.pila) if n in ('calibrar', 'juzgar', 'ubicar_cuadros', 'leer_documento')), M.orden); habia = len(s.visto); a = {k: v[0] for k, v in M.procesos.items()}; w = sum(v[2] for v in M.procesos.values()); M.pila.append(['lector', 0.]); t = ahora(); M.sensor += t - q
        try: r = leer(s, c, ajuste); return r
        finally:
            z = ahora(); M.pila.pop()
            try:
                if len(s.visto) == habia: M.lecturas.append([s.nombre, paso, 'ya lo tenía'])
                else: M.lecturas.append([s.nombre, paso, hashlib.sha1(repr((c.shape, ajuste or s.ajuste)).encode() + c.tobytes()).hexdigest()[:12], int(c.shape[1]), int(c.shape[0]), round(z - t, 4), sum(v[0] - a.get(k, 0) for k, v in M.procesos.items()), round(sum(v[2] for v in M.procesos.values()) - w, 4), bool(r[0])])
            except Exception as x: M.falla(x)
            y = ahora(); M.sensor += y - z
            if M.pila: M.pila[-1][1] += y - q
    Turno.leer = con_reloj

def observar_programas():
    """Cada programa aparte que se abre: cuántos, lo que toma abrirlos y cuánto viven."""
    import subprocess; abrir, hablar = subprocess.Popen.__init__, subprocess.Popen.communicate
    def nuevo(s, args, *a, **k):
        t = ahora()
        try: return abrir(s, args, *a, **k)
        finally:
            try: n = os.path.basename(str(args if isinstance(args, str) else args[0])).lower(); s._marca = n, t; p = M.procesos.setdefault(n, [0, 0., 0.]); p[0] += 1; p[1] += ahora() - t
            except Exception as x: M.falla(x)
    def termina(s, *a, **k):
        try: return hablar(s, *a, **k)
        finally:
            if (m := getattr(s, '_marca', None)) and m[0] in M.procesos: M.procesos[m[0]][2] += ahora() - m[1]
    subprocess.Popen.__init__, subprocess.Popen.communicate = nuevo, termina

def nacio():
    """A qué hora abrió Windows este programa: lo que pasó desde entonces fue cargar librerías."""
    import ctypes as C, ejecucion as j; a, b, c, d = (j.W.FILETIME() for _ in range(4)); j.K.GetProcessTimes(j.K.GetCurrentProcess(), *map(C.byref, (a, b, c, d))); return (a.dwHighDateTime << 32 | a.dwLowDateTime) / 1e7 - 11644473600

def poner(g):
    """Pone los sensores en una combinación que va a correr. Se llama una sola vez, desde su propio programa."""
    try:
        for n in PASOS:
            if n in g: g[n] = observar(n, g[n])
        if hasattr(g['Turno'], 'adelantar'): g['Turno'].adelantar = observar('adelantar', g['Turno'].adelantar)
        observar_lector(g['Turno'], g['SESIONES']); observar_programas()
        for n in ORDENES:
            if n in g: g[n] = orden(n, g[n], g['SALIDA'], nacio())
    except Exception as e: print('sensores sin poner:', type(e).__name__, e, flush=True)

def orden(nombre, f, salida, desde):
    @functools.wraps(f)
    def con_marca(lote, *a):
        M.orden = nombre; M.ruta = os.path.join(salida, f'sensores_lote_{lote}.jsonl'); t = time.time(); x = {'que': 'orden', 'orden': nombre + (f' {a[0]}' if nombre == 'control' else ''), 'nacio': round(desde, 2), 'empezo': round(t, 2)}; M.limpiar('')
        try: return f(lote, *a)
        finally: M.vaciar(); escribir(M.ruta, {**x, 'termino': round(time.time(), 2)})
    return con_marca

def marca(raiz, n, lote, que, **x):
    """Una entrega vista desde el conductor: orden lanzada, hojas pedidas o sesión recibida."""
    try: escribir(os.path.join(raiz, f'combinacion_{n}', f'sensores_lote_{lote}.jsonl'), {'que': que, 'hora': round(time.time(), 2), **x})
    except Exception as e: print('sensor sin anotar:', type(e).__name__, e, flush=True)

def abiertos(raiz_pid):
    """Programas nuestros que siguen abiertos después de terminar una orden."""
    try:
        import medidor; P = medidor.procesos(); hijos = lambda p: [q for q, (pa, _) in P.items() if pa == p and q != p]; cola, sal = hijos(raiz_pid), []
        while cola: q = cola.pop(); sal.append(P[q][1]); cola += hijos(q)
        return sal + [e for _, e in P.values() if e == 'tesseract.exe']
    except Exception as e: return [f'sin mirar: {type(e).__name__}']

def sesion(registro):
    """Una sesión por dentro. Solo números: no guarda nada de lo que dice."""
    from datetime import datetime
    L = [x for x in map(json.loads, filter(str.strip, open(registro, encoding='utf-8'))) if x.get('type') in ('user', 'assistant') and x.get('timestamp')]; h = lambda x: datetime.fromisoformat(x['timestamp'].replace('Z', '+00:00')).timestamp()
    V, leidos, escrita = collections.OrderedDict(), collections.Counter(), None
    for x in L:
        m = x.get('message') or {}; c = m.get('content') if isinstance(m.get('content'), list) else []
        if x['type'] == 'assistant' and m.get('usage'): u = m['usage']; V[m['id']] = {'nueva': (u.get('input_tokens') or 0) + (u.get('cache_creation_input_tokens') or 0), 'releida': u.get('cache_read_input_tokens') or 0, 'salida': u.get('output_tokens') or 0, 'despues': bool(escrita) and V.get(m['id'], {}).get('despues', True)}
        for b in c:
            if b.get('type') == 'tool_use':
                if b['name'] == 'Read': leidos[os.path.basename(str(b['input'].get('file_path', '')).replace('\\', '/'))] += 1
                if b['name'] in ('Write', 'Edit'): escrita = h(x); V[m['id']]['despues'] = False
    v = list(V.values()); t = lambda q: sum(x['nueva'] + x['releida'] + x['salida'] for x in q)
    return {'desde': round(h(L[0]), 2), 'escribio': round(escrita, 2) if escrita else None, 'hasta': round(h(L[-1]), 2), 'vueltas': len(v), 'carga_inicial': v[0]['nueva'] + v[0]['releida'], 'crecio': v[-1]['nueva'] + v[-1]['releida'] - v[0]['nueva'] - v[0]['releida'],
            'releida': sum(x['releida'] for x in v), 'nueva': sum(x['nueva'] for x in v), 'salida': sum(x['salida'] for x in v), 'total': t(v), 'despues_de_responder': t([x for x in v if x['despues']]), 'abrio_de_nuevo': sum(n - 1 for n in leidos.values())}

# ======================================================================= 2. el resumen, con la combinación ya cerrada
def cargar(r): return json.load(open(r, encoding='utf-8'))
def unir(T):
    """Tramos de tiempo sin contar dos veces lo que se cruza."""
    S = []
    for a, b in sorted(T):
        if S and a <= S[-1][1]: S[-1][1] = max(S[-1][1], b)
        else: S.append([a, b])
    return S
def largo(T): return sum(b - a for a, b in T)
def quitar(T, Q):
    for a, b in Q: T = [x for p, q in T for x in ((p, min(q, a)), (max(p, b), q)) if x[1] > x[0]]
    return T

def ver_reloj(L):
    """Reparte todo el tiempo entre el computador, las sesiones y la espera. La espera se separa por lo que se estaba esperando."""
    O = [x for x in L if x['que'] == 'lanzada']; S = [x for x in L if x['que'] == 'recibida' and x.get('desde')]; P = [x for x in L if x['que'] == 'pedido']
    if not O: return None
    a, b = min(x['empezo'] for x in O), max(x['hora'] for x in O); pc = unir([(x['empezo'], x['hora']) for x in O]); se = unir([(x['desde'], x['hasta']) for x in S]); nadie = quitar([(a, b)], pc + se); E = collections.Counter(); tandas = []
    for p in P:
        suyas = [x for x in S if x['carpeta'] in p['carpetas'] and x['desde'] >= p['hora']]
        if not suyas: continue
        i, f, r = min(x['desde'] for x in suyas), max(x['hasta'] for x in suyas), max(x['hora'] for x in suyas); sigue = min((x['empezo'] for x in O if x['empezo'] >= r), default=r)
        tandas.append({'sesiones': len(suyas), 'hasta_lanzar_la_primera': round(i - p['hora'], 1), 'entre_la_primera_y_la_ultima_lanzada': round(max(x['desde'] for x in suyas) - i, 1), 'de_la_primera_a_la_ultima_en_acabar': round(f - i, 1), 'suma_de_las_sesiones': round(sum(x['hasta'] - x['desde'] for x in suyas), 1),
                       'hasta_recibirlas': round(r - f, 1), 'hasta_seguir': round(sigue - r, 1)})
        for causa, t in (('antes de lanzar la primera sesión', (p['hora'], i)), ('entre que acaba una sesión y se recibe', (f, r)), ('entre recibirlas y seguir', (r, sigue))): E[causa] += largo([(max(x, t[0]), min(y, t[1])) for x, y in nadie if min(y, t[1]) > max(x, t[0])])
    return {'total': round(b - a, 1), 'computador': round(largo(pc), 1), 'solo_sesiones': round(largo(quitar(se, pc)), 1), 'espera': round(largo(nadie), 1), 'espera_por': {**{k: round(v, 1) for k, v in E.items()}, 'otra': round(largo(nadie) - sum(E.values()), 1)}, 'ordenes': {x['orden']: round(x['hora'] - x['empezo'], 1) for x in O}, 'tandas': tandas}

def ver_pasos(L):
    R = {}
    for x in L:
        if x['que'] != 'documento': continue
        o = R.setdefault(x['orden'], {'documentos': 0, 'segundos': 0., 'sensor': 0., 'pasos': {}}); o['documentos'] += bool(x['doc']); o['segundos'] += x['hasta'] - x['desde']; o['sensor'] += x['sensor']
        for k, v in x['pasos'].items(): p = o['pasos'].setdefault(k, dict(veces=0, segundos=0., propio=0., repetidas=0, segundos_repetidos=0.)); [p.__setitem__(c, p[c] + y) for c, y in zip(p, v)]
    for o in R.values(): o['pasos'] = {k: {c: round(y, 3) for c, y in v.items()} for k, v in sorted(o['pasos'].items(), key=lambda q: -q[1]['propio'])}; o['segundos'] = round(o['segundos'], 1); o['sensor'] = round(o['sensor'], 3)
    for x in L:
        if x['que'] == 'orden': R.setdefault(x['orden'].split()[0], {'pasos': {}}).setdefault('cargar_librerias', []).append(round(x['empezo'] - x['nacio'], 2))
    return R

def ver_llamadas(L):
    """Tiempo de cada llamada contra el tamaño del recorte. La recta dice cuánto cuesta llamar y cuánto cuesta leer."""
    import numpy as np; H = {}; visto = {}
    for x in L:
        if x['que'] != 'documento' or x['orden'] == 'control': continue
        for l in x['lecturas']:
            h = H.setdefault(l[0], dict(llamadas=0, ya_lo_tenia=0, segundos=0., programas=0, segundos_en_programas=0., vacias=0, repetidas_en_el_documento=0, segundos_repetidos=0., iguales_en_otro_documento=0, segundos_iguales_en_otro=0., por_paso={}, puntos=[]))
            if l[2] == 'ya lo tenía': h['ya_lo_tenia'] += 1; continue
            _, paso, firma, an, al, s, np_, sp, algo = l; h['llamadas'] += 1; h['segundos'] += s; h['programas'] += np_; h['segundos_en_programas'] += sp; h['vacias'] += not algo; q = h['por_paso'].setdefault(paso, [0, 0.]); q[0] += 1; q[1] = round(q[1] + s, 2)
            donde = visto.setdefault((l[0], firma), set())
            if x['doc'] in donde: h['repetidas_en_el_documento'] += 1; h['segundos_repetidos'] += s
            elif donde: h['iguales_en_otro_documento'] += 1; h['segundos_iguales_en_otro'] += s
            donde.add(x['doc']); h['puntos'].append((an * al / 1e6, s, np_ or 1))
    for h in H.values():
        p = np.array(h.pop('puntos') or [(0, 0, 1)], float)
        if len(p) > 20 and np.ptp(p[:, 0]) > 0:                                   # recta que minimiza el error absoluto: unas pocas llamadas raras no la mueven
            A = np.c_[p[:, 2], p[:, 0] * p[:, 2]]; w = np.ones(len(p))
            for _ in range(60): z = np.linalg.lstsq(A * w[:, None], p[:, 1] * w, rcond=None)[0]; w = 1 / np.sqrt(np.maximum(abs(A @ z - p[:, 1]), 1e-4))
            h['segundos_por_llamar'], h['segundos_por_millon_de_puntos'] = round(float(z[0]), 4), round(float(z[1]), 4); h['parte_que_es_solo_llamar'] = round(float(z[0] * p[:, 2].sum() / max(p[:, 1].sum(), 1e-9)), 3)
        h['cuartos'] = np.quantile(p[:, 1], [0, .25, .5, .75, 1]).round(3).tolist()
        for k, v in h.items():
            if isinstance(v, float): h[k] = round(v, 3)
    return H

def ver_idioma(docs, m):
    """Ante el mismo cuadro leído completo, en qué se distinguen dos herramientas. Formato: espacios, tildes sueltas, signos o mayúsculas. Fondo: letras, números, o palabras de más o de menos."""
    import medicion; R, peores = {}, {}
    for D in docs:
        for c in D['cuadros']:
            if c['blanco'] or c['tipo'] != 'texto': continue
            T = {}
            for l in c['lecturas']:
                if l['desde'] is None: T.setdefault(l['lector'], l['texto'])
            H = sorted(T)
            for i, a in enumerate(H):
                for b in H[i + 1:]:
                    r = R.setdefault(f'{a} y {b}', collections.Counter()); r['cuadros'] += 1; x, y = m.norm(T[a]), m.norm(T[b])
                    if x == y: r['iguales'] += 1; continue
                    if not x or not y: r['una no leyó nada'] += 1; continue
                    if m.clave(x) == m.clave(y): r['espacios'] += 1; continue
                    if m.silueta(x) == m.silueta(y): r['letras que se ven igual'] += 1; continue
                    q = medicion.comparar(x, y); k = 'palabras de más o de menos' if q['faltan'] or q['inventa'] else 'números' if q['numeros'] else 'letras' if q['otras letras'] else 'tildes' if q['tildes'] else 'mayúsculas' if q['mayusculas'] else 'signos'; r[k] += 1
                    peores.setdefault(f'{a} y {b}', collections.Counter())[c.get('cabecera') or c['id'].split('.')[0]] += 1
    return {k: {**v, 'donde_mas': peores.get(k, collections.Counter()).most_common(4)} for k, v in sorted(R.items())}

def ver_dudas(docs):
    J, nace, motivo = {}, collections.Counter(), collections.Counter()
    for D in docs:
        for c in D['cuadros']:
            if c['blanco']: continue
            R = c.get('resolvio', []); en = [x for x, *_ in R]
            for juez, antes, quedan in R: j = J.setdefault(juez, collections.Counter()); j['llamadas'] += 1; j['dudas'] += antes; j['cerradas'] += max(antes - quedan, 0); j['no cerraron ninguna'] += quedan >= antes; j['sin duda que cerrar'] += not antes
            lectores = set(c.get('leyeron', [])); sin = [q for q in c['usados'] if q not in lectores | {x.split(',')[0] for x in en}]
            if R: nace[c['tipo'] if c['tipo'] == 'casilla' else c['clase']] += 1
            for t in c['tramos']: motivo[f'{t["estado"]}, {t.get("por") or "sin motivo"}'] += 1
    return {'jueces': {k: dict(v) for k, v in J.items()}, 'cuadros_con_duda_por_clase': dict(nace.most_common()), 'como_terminan_los_trozos': dict(motivo.most_common())}

def ver_sesiones(mio, lote, aportes):
    """Cada papel: en qué se fueron los tokens y cuánto de lo que leyó hizo falta."""
    import ejecucion; R, detalle = {}, []
    for f in sorted(glob.glob(os.path.join(mio, f'lote_{lote}', '*', '*_*', 'tiempo*.json'))):
        d = os.path.dirname(f); papel, quien = os.path.basename(d).split('_'); k = f'{quien.capitalize()}, {papel}'; t = cargar(f)
        try: s = sesion(ejecucion.registro(t['sesion']))
        except (SystemExit, OSError, ValueError, IndexError): continue
        r = R.setdefault(k, collections.Counter()); r['sesiones'] += 1; r['rechazadas'] += not f.endswith('tiempo.json'); rec = len(cargar(os.path.join(d, 'respuesta.json'))) if os.path.exists(os.path.join(d, 'respuesta.json')) else 0; r['recortes'] += rec; r['hojas'] += len(glob.glob(os.path.join(d, 'hoja*.png')))
        for x in ('vueltas', 'carga_inicial', 'crecio', 'releida', 'nueva', 'salida', 'total', 'despues_de_responder', 'abrio_de_nuevo'): r[x] += s[x]
        r['segundos'] += s['hasta'] - s['desde']; r['segundos_despues_de_responder'] += s['hasta'] - (s['escribio'] or s['hasta']); detalle.append({'doc': os.path.basename(os.path.dirname(d))[:10], 'papel': k, 'recortes': rec, **s})
    for k, r in R.items():
        r['segundos'] = round(r['segundos'], 1); r['segundos_despues_de_responder'] = round(r['segundos_despues_de_responder'], 1); r['la_carga_inicial_repetida_en_cada_vuelta'] = sum(x['carga_inicial'] * x['vueltas'] for x in detalle if x['papel'] == k)
    return {'papeles': {k: dict(v) for k, v in R.items()}, 'aporte': {h: aportes[h] for h in ('Haiku', 'Sonnet') if h in aportes}, 'cada_una': detalle}

def ver_base(mio, lote):
    """Las notas que abre la base con cada documento: las que se explican solas y las que quedan por aclarar."""
    R = collections.Counter(); P = {}
    for f in glob.glob(os.path.join(mio, f'lote_{lote}', '*', 'resumen.json')):
        s = cargar(f); R.update(s.get('incidencias', {}))
        if s.get('pendiente_base'): P[s['documento'][:10]] = s['pendiente_base']
    return {'incidencias': dict(R.most_common()), 'por_aclarar': P}

def ver_residuos(mio, lote, L):
    """Lo que queda en disco al terminar, lo que está dos veces y los programas que no se cerraron."""
    clase = lambda f: re.sub(r'\d+', 'N', os.path.basename(f)) if not f.endswith('.js') else 'visor'; T, H = {}, {}; raiz = os.path.dirname(mio)
    F = [f for f in glob.glob(os.path.join(mio, '**', '*'), recursive=True) + glob.glob(os.path.join(raiz, 'visor', '**', '*'), recursive=True) if os.path.isfile(f)]
    for f in F: k = clase(f); t = T.setdefault(k, [0, 0]); n = os.path.getsize(f); t[0] += 1; t[1] += n; H.setdefault((n, hashlib.sha1(open(f, 'rb').read()).hexdigest()), []).append(k)
    doble, bytes_dobles, suma = collections.Counter(), 0, collections.Counter()
    for (n, _), ks in H.items():
        if len(ks) > 1: doble[' = '.join(sorted(set(ks)))] += len(ks) - 1; bytes_dobles += n * (len(ks) - 1)
    for f in glob.glob(os.path.join(mio, f'lote_{lote}', '*', 'final.json')):                      # el expediente y el final guardan casi lo mismo
        e = f.replace('final.json', 'expediente.json')
        if not os.path.exists(e): continue
        A, B = cargar(f), cargar(e); suma['expedientes'] += 1; suma['bytes'] += os.path.getsize(e); suma['bytes_iguales_al_final'] += sum(len(json.dumps(B[k], ensure_ascii=False)) for k in B if A.get(k) == B[k]); ca, cb = ({c['id']: c for c in X['cuadros']} for X in (A, B)); suma['cuadros'] += len(cb); suma['cuadros_que_cambiaron'] += sum({k: v for k, v in ca[i].items() if k != 'final'} != cb[i] for i in cb if i in ca)
    temporal = os.environ.get('TEMP', ''); quedan = collections.Counter(p for x in L if x['que'] == 'lanzada' for p in x.get('abiertos', []))
    return {'archivos': {k: {'cuantos': a, 'bytes': b} for k, (a, b) in sorted(T.items(), key=lambda q: -q[1][1])}, 'bytes': sum(b for _, b in T.values()), 'repetidos': dict(doble.most_common(8)), 'bytes_repetidos': bytes_dobles, 'expediente_contra_final': dict(suma),
            'temporales_de_tesseract': len(glob.glob(os.path.join(temporal, 'tess_*'))) if temporal else None, 'a_medio_escribir': len([f for f in F if f.endswith('.tmp')]), 'programas_abiertos_al_terminar_una_orden': dict(quedan)}

def entre_ordenes(pasos):
    """Abrir y ubicar el mismo PDF otra vez en cada orden: lo que tomó desde la segunda."""
    R = {}
    for n in ('abrir', 'ubicar_cuadros', 'repartir'):
        t = {o: x['pasos'].get(n, {}).get('segundos', 0) for o, x in pasos.items()}; v = {o: x['pasos'].get(n, {}).get('veces', 0) for o, x in pasos.items()}; orden = [o for o in ORDENES if v.get(o)]
        if orden: R[n] = {'veces': {o: v[o] for o in orden}, 'segundos': {o: round(t[o], 2) for o in orden}, 'segundos_desde_la_segunda_orden': round(sum(t[o] for o in orden[1:]), 2)}
    return R

def juntar(n, lote, salida=None):
    import importlib, ejecucion
    a, sys.argv = sys.argv, ['x']; m = importlib.import_module(ejecucion.PROGRAMAS[n]); sys.argv = a; mio = os.path.join(ejecucion.carpeta(), f'combinacion_{n}'); r = os.path.join(mio, f'sensores_lote_{lote}.jsonl')
    L = [json.loads(x) for x in open(r, encoding='utf-8')] if os.path.exists(r) else []; docs = [cargar(f) for f in sorted(glob.glob(os.path.join(mio, f'lote_{lote}', '*', 'final.json')))]
    f = os.path.join(mio, f'medicion_lote_{lote}.json'); aportes = cargar(f).get('aportes', {}) if os.path.exists(f) else {}; R = {'combinacion': n, 'lote': str(lote), 'documentos': len(docs)}; pasos = {}
    for k, ver in (('reloj', lambda: ver_reloj(L)), ('pasos', lambda: pasos.update(ver_pasos(L)) or pasos), ('pdf_abierto_otra_vez', lambda: entre_ordenes(pasos)), ('llamadas', lambda: ver_llamadas(L)), ('idioma', lambda: ver_idioma(docs, m)), ('dudas', lambda: ver_dudas(docs)), ('sesiones', lambda: ver_sesiones(mio, lote, aportes)), ('base', lambda: ver_base(mio, lote)), ('residuos', lambda: ver_residuos(mio, lote, L))):
        try: R[k] = ver()
        except Exception as e: R[k] = {'falló': f'{type(e).__name__}: {e}'}; print('sensor sin resumen:', k, type(e).__name__, e, flush=True)
    R['fallas_de_los_sensores'] = dict(sum((collections.Counter(x.get('fallas', {})) for x in L), collections.Counter()))
    d = os.path.join(salida or mio, f'sensores_lote_{lote}.json' if not salida else f'sensores_{n}_lote_{lote}.json')
    with open(d, 'w', encoding='utf-8') as s: json.dump(R, s, ensure_ascii=False, indent=1)
    print('sensores de la combinación', n, 'listos:', d); return R

if __name__ == '__main__':
    if len(sys.argv) not in (3, 4): raise SystemExit(__doc__)
    juntar(int(sys.argv[1]), sys.argv[2], *sys.argv[3:])
