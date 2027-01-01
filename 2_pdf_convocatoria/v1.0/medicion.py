"""Medición de un lote ya leído por una combinación: aciertos reales, aporte de cada herramienta, Haiku y Sonnet en cada uno de sus papeles y fiabilidad de los tiempos.

  python medicion.py COMBINACION LOTE

Cada combinación la calcula sola al terminar de leer y al cerrar. Solo lee lo guardado: no vuelve a leer ningún PDF ni cambia ningún resultado.
Deja combinacion_N/medicion_lote_L.json, que es lo que muestra el visor.

Con qué se compara (nunca con el texto final, que sale de las mismas herramientas):
  conocidos  los textos impresos del formato, en la versión que usa cada documento.
  archivo    el texto propio del PDF, solo donde pdfplumber y pypdfium2 coinciden. No sirve para calificar a esas dos.
  revisión   lo que calificó una persona (calificacion_lote_L.json en la carpeta de la ejecución). Donde existe, manda sobre lo anterior.
"""
import os, re, sys, csv, glob, json, difflib, unicodedata
import numpy as np
import ejecucion

CAMBIO, AJENO = .10, 2.0                                 # cambio del control y hilos ocupados por otros programas desde los que un tiempo no es comparable
ARCHIVO = ('pdfplumber', 'pypdfium2')
SESIONES = ('Haiku', 'Sonnet')
FALLAS = ('espacios', 'tildes', 'mayusculas', 'signos', 'numeros', 'otras letras')

def cargar(r): return json.load(open(r, encoding='utf-8'))
def sin_tilde(t): return ''.join(x for x in unicodedata.normalize('NFD', t) if x not in '\u0301\u0300\u0308')
def letras(t): return ''.join(x for x in t if x.isalnum())

def falla(a, b):
    """En qué se distinguen dos trozos: el cambio más leve que los explica."""
    a, b = ''.join(a), ''.join(b)
    if a == b: return 'espacios'
    if sin_tilde(a) == sin_tilde(b): return 'tildes'
    if a.lower() == b.lower(): return 'mayusculas'
    if letras(a) == letras(b): return 'signos'
    return 'numeros' if re.sub(r'\D', '', a) != re.sub(r'\D', '', b) else 'otras letras'

def comparar(verdad, leido):
    """Cuenta por palabras: total, correctas, faltantes, cambiadas, inventadas y la clase de cada cambio."""
    A, B = verdad.split(), leido.split(); r = dict.fromkeys(('total', 'bien', 'faltan', 'cambian', 'inventa') + FALLAS, 0); r['total'] = len(A)
    for o, i1, i2, j1, j2 in difflib.SequenceMatcher(None, A, B, autojunk=False).get_opcodes():
        n, k = i2 - i1, j2 - j1
        if o == 'equal': r['bien'] += n
        else:
            c = n if n and ''.join(A[i1:i2]) == ''.join(B[j1:j2]) else min(n, k)      # la misma palabra partida o pegada es un cambio, no una palabra inventada
            r['cambian'] += c; r['faltan'] += n - c; r['inventa'] += 0 if c == n and n and ''.join(A[i1:i2]) == ''.join(B[j1:j2]) else k - c
            if c: r[falla(A[i1:i2], B[j1:j2])] += c
    return r

def errores(verdad, leido): r = comparar(verdad, leido); return r['faltan'] + r['cambian'] + r['inventa']

class Cuenta:
    """Suma comparaciones por documento. El intervalo sale de volver a sortear documentos enteros, porque los errores de un mismo PDF vienen juntos."""
    def __init__(s): s.d = {}
    def sumar(s, doc, r):
        x = s.d.setdefault(doc, dict.fromkeys(r, 0))
        for k, v in r.items(): x[k] += v
    def ver(s):
        if not s.d or not sum(x['total'] for x in s.d.values()): return None
        T = {k: sum(x[k] for x in s.d.values()) for k in next(iter(s.d.values()))}; T['documentos'] = len(s.d); T['acierto'] = T['bien'] / T['total']; T['rango'] = None
        if len(s.d) >= 5:
            b, t = (np.array([x[k] for x in s.d.values()], float) for k in ('bien', 'total')); q = np.random.default_rng(1).integers(0, len(b), (2000, len(b))); T['rango'] = np.quantile(b[q].sum(1) / np.maximum(t[q].sum(1), 1), [.025, .975]).round(4).tolist()
        return T

def verdad_de(c, bien, m):
    """El texto cierto del cuadro y de dónde sale; None si todavía no se puede saber."""
    if c['id'] in bien: return m.norm(bien[c['id']]), 'revision'
    if c['ref'] or c.get('molde') or c['tipo'] != 'texto' or c['blanco'] or c['zona'] != 'digital': return None, None
    p = [l['texto'] for l in c['lecturas'] if l['lector'] == 'pdfplumber']
    return (m.norm(p[0]), 'archivo') if p and not any(l['lector'] == 'pypdfium2' for l in c['lecturas']) and not m.ilegible(p[0]) else (None, None)

def verdad_formato(c, leido, K, m):
    """Lo que dice ese texto impreso en la versión que usa el documento."""
    final = m.texto_final(c); v = m.norm(final) if m.impreso(K, c, final) else m.norm(m.verdad_impresa(K, c, leido)); return m.sin_pagina(v) if c['ref'] == 'Pie de página' else v

def medir_aciertos(docs, cal, K, m):
    """Aciertos por herramienta: en el examen común y en lo leído de la convocatoria, separando si leyó como lector o como juez."""
    examen, lee, final, clases = {}, {}, {'archivo': Cuenta(), 'revision': Cuenta()}, {}
    def uno(donde, clave): return donde.setdefault(clave, Cuenta())
    for D in docs:
        doc, bien = D['documento'], cal.get(D['documento'], {}); por_ref = {c['ref']: c for c in D['cuadros'] if c['ref'] in K}
        E = {h: x for h, x in D.get('examen', {}).items() if h not in m.SESIONES}; E.update(D.get('examen_papel') or {})
        for h, x in E.items():
            for ref, t in x.items():
                if ref in por_ref: t = m.norm(re.sub('[☐☒⛝]', '', t) if ref.startswith('Opción') else t); uno(examen, h).sumar(doc, comparar(verdad_formato(por_ref[ref], t, K, m), m.norm(m.sin_pagina(t)) if ref == 'Pie de página' else t))
        for c in D['cuadros']:
            v, fuente = verdad_de(c, bien, m)
            if v is None: continue
            for l in c['lecturas']:
                h = l['lector']
                if l['desde'] is not None or h == 'OpenCV' or (fuente == 'archivo' and h in ARCHIVO): continue      # leyó solo unos renglones: no se puede comparar con todo el cuadro
                rol = 'lee' if h in ARCHIVO or h in m.leen(c) and not (h in m.SESIONES and l['objetivo']) else 'juzga'
                uno(lee, (h, rol)).sumar(doc, comparar(v, m.norm(l['texto'])))
            final[fuente].sumar(doc, comparar(v, m.norm(' '.join('[NO LEÍDO]' if t['estado'] == 'no_leido' else t['texto'] for t in c['tramos']))))
    return {'examen': {h: x.ver() for h, x in examen.items()}, 'lectura': [{'herramienta': h, 'rol': r, **x.ver()} for (h, r), x in lee.items() if x.ver()], 'final': {k: x.ver() for k, x in final.items()}}

def medir_aportes(docs, cal, cerrados, m):
    """Qué pasaría sin cada herramienta: se quita su voto y se decide otra vez con las mismas reglas y las demás lecturas guardadas."""
    A = {}; nuevo = lambda: dict(vota=0, sostiene=0, corrige=0, dana=0, igual_de_mal=0, sin_comprobar=0, llamada=0, dudas=0, resueltas=0)
    for D in docs:
        bien, fin = cal.get(D['documento'], {}), D['documento'] in cerrados
        for c in D['cuadros']:
            for juez, antes, quedan in c.get('resolvio', []):
                a = A.setdefault(juez.split(',')[0], nuevo()); a['llamada'] += 1; a['dudas'] += antes; a['resueltas'] += max(antes - quedan, 0)
            if c['tipo'] != 'texto' or c['blanco']: continue
            v, fuente = verdad_de(c, bien, m); textos = [t['texto'] for t in c['tramos']]
            for i, t in enumerate(c['tramos']):
                for h in {l for ls in t['votos'].values() for l in ls}:
                    a = A.setdefault(h, nuevo()); a['vota'] += 1; 
                    if t.get('por') == 'formulario': a['sostiene'] += not [l for l in t['votos'].get(t['texto'], []) if l != h]; continue      # basta con que otra lo haya leído igual al formato
                    otros = {x: q for x, ls in t['votos'].items() if (q := [l for l in ls if l != h])}
                    e, x = m.decidir(D, otros, fin) if otros else ('no_leido', '')
                    if x == t['texto']: a['sostiene'] += t['estado'] in ('confirmado', 'resuelto', 'quitado') and e not in ('confirmado', 'resuelto', 'quitado'); continue
                    if v is None or (fuente == 'archivo' and h in ARCHIVO): a['sin_comprobar'] += 1; continue
                    con, sin = errores(v, m.norm(' '.join(textos))), errores(v, m.norm(' '.join(textos[:i] + [x] + textos[i + 1:])))
                    a['corrige' if con < sin else 'dana' if con > sin else 'igual_de_mal'] += 1
    return A

def medir_uso(docs, malos):
    """Tiempo y procesador de cada herramienta, sin los documentos con el tiempo alterado y separando lo que tarda en arrancar."""
    U = {}
    for D in docs:
        if D['documento'] in malos: continue
        for h, x in D['uso'].items():
            if not isinstance(x, dict) or h in SESIONES: continue
            u = U.setdefault(h, dict(segundos=0., procesador=0., arranque=0., recortes=0, fallos=0))
            for k in u: u[k] += len(x.get(k, [])) if k == 'fallos' else x.get(k, 0)
    return U

def medir_sesiones(mio, lote):
    """Lo que gastó cada sesión, desde la primera: no espera a que la combinación termine de leer."""
    H = {}
    for rol, carpeta in ((f'{n}, {p}', f'{p}_{n.lower()}') for p in ('lectura', 'dudas') for n in SESIONES):
        for f in glob.glob(os.path.join(mio, f'lote_{lote}', '*', carpeta, 'tiempo*.json')):                      # las rechazadas también gastaron
            h = H.setdefault(rol, dict(sesiones=0, segundos=0., tokens=0, entrada=0, releida=0, salida=0, recortes=0, sin_leer=0, rechazadas=0)); h['sesiones'] += 1; x = cargar(f); bien = f.endswith('tiempo.json'); r = os.path.join(os.path.dirname(f), 'respuesta.json'); h['rechazadas'] += not bien
            for k in ('segundos', 'tokens', 'entrada', 'releida', 'salida'): h[k] += x.get(k, 0)
            if bien and os.path.exists(r): R = cargar(r); h['recortes'] += len(R); h['sin_leer'] += sum(str(v).strip() in ('', 'NO_LEIDO') for v in R.values())
    return H

def medir_control(raiz, lote, n):
    """El mismo material leído al empezar y al terminar cada combinación, comparado con todas las veces que se leyó en esta ejecución."""
    todas = {}; mias = []
    for f in glob.glob(os.path.join(raiz, 'combinacion_*', f'control_lote_{lote}.json')):
        for x in cargar(f):
            if int(re.search(r'combinacion_(\d+)', f).group(1)) == n: mias.append(x)
            for h, u in x['lectores'].items(): todas.setdefault(h, []).append(u)
    sal = []
    for h, L in todas.items():
        q = {x['momento']: x['lectores'][h] for x in mias if h in x['lectores']}
        if not q: continue
        media = float(np.median([u['segundos'] for u in L])); d = max(abs(u['segundos'] / media - 1) for u in q.values()) if media else 0
        sal.append({'herramienta': h, 'inicio': q.get('inicio', {}).get('segundos'), 'fin': q.get('fin', {}).get('segundos'), 'referencia': media, 'veces': len(L), 'desvio': d, 'igual_texto': len({u['huella'] for u in L}) == 1, 'fallos': sum(len(u['fallos']) for u in q.values())})
    faltan = [x for x in ('inicio', 'fin') if x not in {y['momento'] for y in mias}]
    return {'filas': sal, 'faltan': faltan, 'estable': None if faltan or not sal else all(f['desvio'] <= CAMBIO and not f['fallos'] for f in sal)}

def documentos_alterados(D, fin, eventos, muestras):
    """Un documento pierde su tiempo si el equipo se detuvo mientras se leía o si otros programas ocuparon más de dos hilos (con el equipo tranquilo ya se ve cerca de uno)."""
    ini = fin - (D['uso'].get('total_segundos') or 0)
    if any(e['tipo'] == 'pausa' and ini <= e['hora'] and e['hora'] - e['parada'] <= fin for e in eventos): return 'el computador se detuvo mientras se leía'
    L = [x for x in muestras if ini <= x[0] <= fin]
    if L and sum(x[1] for x in L) / len(L) > AJENO: return f'otros programas ocuparon {sum(x[1] for x in L) / len(L):.1f} hilos'

def medir(n, lote, m):
    raiz = ejecucion.carpeta(); mio = os.path.join(raiz, f'combinacion_{n}'); K, _ = m.conocidos(); r = os.path.join(raiz, f'calificacion_lote_{lote}.json'); cal = {d: {i: t for i, t in x.items() if t is not None} for d, x in cargar(r).items()} if os.path.exists(r) else {}      # null = la persona no estaba segura
    docs, cerrados, alterados, tiempos = [], set(), {}, []; en_base = 0; ev = ejecucion.bitacora(n, lote); r = os.path.join(mio, f'consumo_lote_{lote}.csv')
    muestras = [(float(x['hora']), max(float(x['procesador']) * os.cpu_count() / 100 - float(x['hilos_propios']), 0)) for x in csv.DictReader(open(r, encoding='utf-8'))] if os.path.exists(r) else []
    for d in sorted(glob.glob(os.path.join(mio, f'lote_{lote}', '*', 'expediente.json'))):
        f = os.path.join(os.path.dirname(d), 'final.json'); D = cargar(f if os.path.exists(f) else d); docs.append(D)
        if os.path.exists(f): cerrados.add(D['documento'])
        r = os.path.join(os.path.dirname(d), 'resumen.json'); en_base += os.path.exists(r) and cargar(r).get('base') == 'cerrado'
        por = documentos_alterados(D, os.path.getmtime(d), ev, muestras)
        if por: alterados[D['documento']] = por
        else: tiempos.append(D['uso']['total_segundos'])
    q = {'combinacion': n, 'lote': str(lote), 'documentos': len(docs), 'terminados': len(cerrados), 'cerrados': en_base, 'revisados': sum(len(cal.get(D['documento'], {})) for D in docs), 'control': medir_control(raiz, lote, n), 'sesiones': medir_sesiones(mio, lote)}
    if docs:
        q.update(aciertos=medir_aciertos(docs, cal, K, m), aportes=medir_aportes(docs, cal, cerrados, m), uso=medir_uso(docs, alterados), alterados=alterados,
                 tiempo=None if not tiempos else {'documentos': len(tiempos), 'mediana': float(np.median(tiempos)), 'menor': min(tiempos), 'mayor': max(tiempos)})
    q['sucesos'] = [{k: e.get(k) for k in ('hora', 'tipo', 'detalle', 'parada')} for e in ev if e['tipo'] in ('pausa', 'corte', 'error')]
    f = os.path.join(mio, f'medicion_lote_{lote}.json')
    with open(f + '.tmp', 'w', encoding='utf-8') as s: json.dump(q, s, ensure_ascii=False, indent=1)
    os.replace(f + '.tmp', f); import visor
    visor.guardar_js(os.path.join(visor.VISOR, 'medicion', f'{n}.js'), 'visorMedicion', {'n': n, 'lotes': [cargar(x) for x in sorted(glob.glob(os.path.join(mio, 'medicion_lote_*.json')))]}); return q

if __name__ == '__main__':
    if len(sys.argv) != 3: raise SystemExit(__doc__)
    n, lote = int(sys.argv[1]), sys.argv[2]; sys.argv = ['medicion']; import importlib
    medir(n, lote, importlib.import_module(ejecucion.PROGRAMAS[n])); print('medido')
