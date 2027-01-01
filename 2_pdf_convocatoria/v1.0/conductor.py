"""Lleva un lote completo por todas las combinaciones que hay en esta carpeta, una a la vez y siempre en el mismo orden.

  python conductor.py LOTE                          sigue desde donde vaya; se puede cortar y volver a lanzar cuando sea
  python conductor.py LOTE sesiones SESION...       recibe sesiones de Haiku o Sonnet ya terminadas: las revisa y las anota; «todas» busca las del lote que falten por recibir
  python conductor.py LOTE calificado ARCHIVO.json  guarda lo que calificó una persona y corre las cuentas que dependen de eso

Orden de cada combinación: preparar las hojas y su lectura (Haiku o Sonnet), control del equipo, leer, control del equipo, dudas con Haiku si él puede cerrarlas, dudas con Sonnet, cerrar.
Al terminar todas: recalcula las mediciones, arma la página de revisión, borra los PDF, pasa todo a la base única (unir.py) y se detiene a esperar la calificación. El calificador de herramientas corre después de ella, no antes.

Si una combinación falla, se intenta una vez más; si vuelve a fallar, pasa una hora sin avanzar o no se logra una sesión en tres intentos, se salta, queda en saltos.json con su causa y sigue la próxima.
Lo que alcanzó a leer se conserva, y mientras haya una saltada los PDF no se borran. Para retomarla, se quita de saltos.json.

Los programas no pueden llamar a Haiku ni a Sonnet. Cuando hacen falta, este se detiene con el código 3 y deja la lista de carpetas pendientes, cada una con el modelo que le toca.
De cada sesión comprueba en su registro que la hizo ese modelo, que vio todas las hojas, que no abrió nada fuera de su carpeta y que respondió todos los recortes. Si algo falla, la rechaza y la pide otra vez.
"""
import os, re, sys, csv, glob, json, time, shutil, hashlib, subprocess, ctypes
import ejecucion, visor, sensores

AQUI = os.path.dirname(os.path.abspath(__file__))
LOTES = os.environ.get('COMBINACIONES_LOTES') or os.path.join(os.path.dirname(AQUI), 'paquete', 'lotes')
NUMEROS = ejecucion.COMBINACIONES
PAPELES = {'lectura_haiku': 'Haiku', 'lectura_sonnet': 'Sonnet', 'dudas_haiku': 'Haiku', 'dudas_sonnet': 'Sonnet'}      # carpeta de cada sesión y quién la hace
MENSAJE = 'Carpeta: {}  Lee ahí instruccion.txt y haz exactamente lo que pide. Las hojas son {}. Usa solo Read y Write, y solo dentro de esa carpeta. Pide la instrucción y todas las hojas juntas, en tu primer mensaje, y léelas completas antes de responder. Escribe tú la respuesta en respuesta.json, en esa carpeta, y en ese mismo mensaje entrega tu informe final, que es solo la palabra «listo»: no revises ni abras nada después.'

def cargar(r): return json.load(open(r, encoding='utf-8'))
def hay(*p): return os.path.exists(os.path.join(*p))
def decir(*x): print(time.strftime('%H:%M'), *x, flush=True)
class Alto(Exception): pass
class Salto(Alto): pass
ESPERA = 3600                                    # segundos sin ningún avance para dar una orden por trabada

class Lote:
    def __init__(s, lote):
        s.lote, s.raiz, s.pdf = lote, ejecucion.carpeta(), os.path.join(LOTES, f'lote_{lote}_pdf'); r = os.path.join(LOTES, f'lote_{lote}_descargados.csv')
        if not os.path.exists(r): raise Alto(f'el lote {lote} no se ha descargado')
        s.lista = {os.path.splitext(x['archivo'])[0]: x['sha256'] for x in csv.DictReader(open(r, encoding='utf-8-sig'))}
    def saltos(s): r = os.path.join(s.raiz, f'saltos_lote_{s.lote}.json'); return cargar(r) if os.path.exists(r) else {}
    def saltar(s, n, causa):
        S = {**s.saltos(), str(n): causa}; json.dump(S, open(os.path.join(s.raiz, f'saltos_lote_{s.lote}.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
        ejecucion.evento(n, s.lote, 'error', f'combinación saltada: {causa}'[:300]); decir(f'SALTADA la combinación {n}: {causa}'); refrescar(s)
    def ruta(s, n, *p): return os.path.join(s.raiz, f'combinacion_{n}', f'lote_{s.lote}', *p)
    def fallo(s, n, d): return hay(s.ruta(n, d), 'fallo.json') and not hay(s.ruta(n, d), 'expediente.json')
    def leido(s, n, d): return hay(s.ruta(n, d), 'expediente.json') or s.fallo(n, d)
    def cerrado(s, n): return all(hay(s.ruta(n, d), 'resumen.json') or s.fallo(n, d) for d in s.lista)
    def resumenes(s, n): return {d: cargar(s.ruta(n, d, 'resumen.json')) for d in s.lista if hay(s.ruta(n, d), 'resumen.json')}
    def sin_cerrar(s, n): return {d: ' '.join(r['base'].split()) for d, r in s.resumenes(n).items() if r['base'] != 'cerrado'}
    def por_aclarar(s, n): return {d: r['pendiente_base'] for d, r in s.resumenes(n).items() if r.get('pendiente_base')}
    def balance(s, n):
        malos, falta = [d[:10] for d in s.lista if s.fallo(n, d)], s.sin_cerrar(n)
        return f'PDF que no se pudieron leer: {", ".join(malos) or "ninguno"} | PDF que la base no cerró: {", ".join(f"{d[:10]} ({por})" for d, por in falta.items()) or "ninguno"} | por aclarar: {sum(map(len, s.por_aclarar(n).values()))} cuadros en {len(s.por_aclarar(n))} PDF'
    def pdf_completos(s):
        """Los mismos PDF que se descargaron, sin cambios."""
        mal = [d for d, h in s.lista.items() if not hay(s.pdf, d + '.pdf') or hashlib.sha256(open(os.path.join(s.pdf, d + '.pdf'), 'rb').read()).hexdigest() != h]; sobran = {os.path.splitext(x)[0] for x in os.listdir(s.pdf)} - set(s.lista)
        if mal or sobran: raise Alto(f'los PDF no son los del lote: faltan o cambiaron {mal}; sobran {sorted(sobran)}')
    def controles(s, n):
        r = os.path.join(s.raiz, f'combinacion_{n}', f'control_lote_{s.lote}.json'); return {x['momento'] for x in cargar(r)} if os.path.exists(r) else set()
    def pendientes(s, n, papel):
        """Carpetas con hojas que todavía no se han respondido, o cuya sesión no se ha recibido."""
        return [s.ruta(n, d, papel).replace('\\', '/') for d in s.lista if hay(s.ruta(n, d, papel), 'instruccion.txt') and not s.fallo(n, d) and not (hay(s.ruta(n, d, papel), 'respuesta.json') and hay(s.ruta(n, d, papel), 'tiempo.json'))]

def correr(s, n, orden, *mas):
    """Una orden de una combinación, sola. Lo que diga queda en registros."""
    r = os.path.join(s.raiz, 'registros', f'lote_{s.lote}_combinacion_{n}_{orden}{"_" + mas[0] if orden == "control" else ""}.txt'); decir(f'combinación {n}: {orden}', *(mas if orden == 'control' else ())); t = time.time()
    with open(r, 'a', encoding='utf-8') as f:
        p = subprocess.Popen([sys.executable, '-u', '-X', 'utf8', '-B', os.path.join(AQUI, f'{ejecucion.PROGRAMAS[n]}.py'), orden, s.lote, *mas], stdout=f, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
        while True:
            try: c = p.wait(30); break
            except subprocess.TimeoutExpired:
                ultimo = max([t, *(os.path.getmtime(x) for x in [r, *glob.glob(s.ruta(n, '*', '*.json'))] if os.path.exists(x))])
                if time.time() - ultimo > ESPERA: subprocess.run(['taskkill', '/T', '/F', '/PID', str(p.pid)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL); p.wait(); raise Alto(f'la combinación {n} se trabó en «{orden}»: {ESPERA // 60} minutos sin avanzar; ver {r}')
    if c: raise Alto(f'la combinación {n} no terminó «{orden}» (código {c}); ver {r}')
    decir(f'   listo en {(time.time() - t) / 60:.1f} min'); sensores.marca(s.raiz, n, s.lote, 'lanzada', orden=' '.join([orden, *(mas if orden == 'control' else ())]), empezo=round(t, 2), abiertos=sensores.abiertos(os.getpid())); refrescar(s)

def refrescar(s):
    for n in NUMEROS: visor.avance_guardado(n)
    for n in s.saltos(): visor.anota_avance(int(n), texto='Saltada por una falla', etapa='Lo leído se conserva; la causa está en el registro', por=0)

def pedir(s, n, que, *papeles):
    P = [(p, PAPELES[papel]) for papel in papeles for p in s.pendientes(n, papel)]
    if not P: return
    if peor := [p for p, _ in P if len(glob.glob(os.path.join(p, 'tiempo_rechazado_*.json'))) >= 3]: raise Salto(f'no se logró una sesión válida en tres intentos: {[p.split("/")[-2][:10] for p in peor]}')
    refrescar(s); decir(f'combinación {n}: {que}; faltan {len(P)} sesiones'); [print(m, '|', MENSAJE.format(p, ', '.join(f'hoja{i}.png' for i in range(1, len(glob.glob(os.path.join(p, 'hoja*.png'))) + 1)))) for p, m in P]; sensores.marca(s.raiz, n, s.lote, 'pedido', carpetas=['/'.join(p.split('/')[-2:]) for p, _ in P]); raise SystemExit(3)

def composicion(s, n):
    """Cuántos PDF del lote son digitales y cuántos traen algo que solo está como imagen. Un lote sin escaneados no dice nada de cómo se leen."""
    L = {d: cargar(s.ruta(n, d, 'lectura.json')) for d in s.lista if hay(s.ruta(n, d), 'lectura.json')}; e = [d[:10] for d, x in L.items() if x['escaneado']]
    texto = f'el lote {s.lote} trae {len(L) - len(e)} PDF digitales y {len(e)} con cuadros que solo están como imagen' + (f': {", ".join(e)}' if e else '. Sus resultados no sirven para juzgar la lectura de escaneados'); decir(texto)
    if not any(x['detalle'] == texto for x in ejecucion.bitacora(0, s.lote)): ejecucion.evento(0, s.lote, 'aviso', texto)

def combinacion(s, n):
    if s.cerrado(n): return
    if any(not s.leido(n, d) for d in s.lista):
        s.pdf_completos()
        if any(not hay(s.ruta(n, d), 'lectura.json') and not s.leido(n, d) for d in s.lista): correr(s, n, 'alistar', s.pdf)
        for d in s.lista:
            if not hay(s.ruta(n, d), 'lectura.json') and not s.leido(n, d):            # no se pudo preparar: queda señalado y el lote sigue
                os.makedirs(s.ruta(n, d), exist_ok=True); json.dump({'documento': d, 'error': 'no se pudieron preparar sus hojas; ver registros'}, open(s.ruta(n, d, 'fallo.json'), 'w', encoding='utf-8'), ensure_ascii=False)
        composicion(s, n); pedir(s, n, 'lectura, antes que los demás', 'lectura_haiku', 'lectura_sonnet')
        if 'inicio' not in s.controles(n): correr(s, n, 'control', 'inicio')
        correr(s, n, 'leer', s.pdf); falta = [d for d in s.lista if not s.leido(n, d)]
        if falta: raise Alto(f'la combinación {n} no leyó {falta}')
    if 'fin' not in s.controles(n): correr(s, n, 'control', 'fin')
    pedir(s, n, 'dudas que Haiku puede cerrar', 'dudas_haiku')
    if any('Sonnet' not in cargar(s.ruta(n, d, 'expediente.json'))['indices'] for d in s.lista if not s.fallo(n, d)): s.pdf_completos(); correr(s, n, 'dudas', s.pdf)
    pedir(s, n, 'dudas del final', 'dudas_sonnet'); correr(s, n, 'cerrar')
    if not s.cerrado(n): raise Alto(f'la combinación {n} no cerró todos sus documentos')
    for d, por in s.sin_cerrar(n).items(): ejecucion.evento(n, s.lote, 'aviso', f'{d[:11]}: {por}'[:300])
    for d, L in s.por_aclarar(n).items():
        for x in L: ejecucion.evento(n, s.lote, 'aviso', f'{d[:11]} por aclarar, {x}'[:300])
    c, r = ayuda(s, 'sensores.py', str(n), s.lote)
    if c: decir(f'AVISO: los sensores no dejaron resumen; ver {r}')
    decir(f'combinación {n} TERMINADA | {s.balance(n)}')

def ayuda(s, prog, *a):
    r = os.path.join(s.raiz, 'registros', f'lote_{s.lote}_{prog[:-3]}.txt')
    with open(r, 'a', encoding='utf-8') as f: return subprocess.run([sys.executable, '-u', '-X', 'utf8', '-B', os.path.join(AQUI, prog), *a], stdout=f, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL).returncode, r

def juntar(s):
    """Lo leído y lo corregido pasan a la base única. Si falla, la anterior queda igual y se repite con unir.py."""
    c, r = ayuda(s, 'unir.py'); L = open(r, encoding='utf-8').read().splitlines()
    if c: return decir(f'AVISO: la base única no se actualizó; ver {r}')
    L = L[max(i for i, x in enumerate(L) if x.startswith('base única')):]; decir(L[0]); [decir(x.strip().replace('por aclarar', 'POR ACLARAR', 1)) for x in L[1:] if x.startswith('   por aclarar')]

def terminar(s):
    """El cierre del lote. Los PDF solo se borran cuando la página de revisión ya tiene sus imágenes."""
    saltos = s.saltos()
    for n in NUMEROS:
        c, r = ayuda(s, 'medicion.py', str(n), s.lote)
        if c and str(n) in saltos: decir(f'AVISO: sin medición de la combinación {n}, que se saltó'); continue
        if c: raise Alto(f'no se pudo recalcular la medición de la combinación {n}; ver {r}')
    pagina = os.path.join(s.raiz, f'revision_lote_{s.lote}.html'); vistos = [d for d in s.lista if any(hay(s.ruta(n, d), 'final.json') for n in NUMEROS)]
    if not os.path.exists(pagina):
        s.pdf_completos(); decir('página de revisión'); c, r = ayuda(s, 'revision_a_ciegas.py', 'preparar', s.lote, s.pdf)
        if c: raise Alto(f'no se pudo armar la página de revisión y los PDF se conservan; ver {r}')
    t = open(pagina, encoding='utf-8').read(); sin = [d for d in vistos if f'"doc": {json.dumps(d, ensure_ascii=False)}' not in t]
    if sin: raise Alto(f'la página de revisión no trae {sin}; los PDF se conservan')
    for d in vistos if not saltos else []:
        if hay(s.pdf, d + '.pdf'): os.remove(os.path.join(s.pdf, d + '.pdf'))
    refrescar(s); visor.indice(); decir('página de revisión lista |', pagina, '| PDF conservados:', f'todos, por las combinaciones saltadas {sorted(saltos)}' if saltos else [d for d in s.lista if d not in vistos] or 'ninguno')
    for n in NUMEROS:
        if str(n) not in saltos: decir(f'combinación {n} | {s.balance(n)}')
    juntar(s); decir('LOTE TERMINADO: espera tu calificación')

def calificado(s, archivo):
    """Lo que calificó una persona: queda en la ejecución y con eso se rehacen las mediciones y se califica a las herramientas."""
    destino = os.path.join(s.raiz, f'calificacion_lote_{s.lote}.json')
    if not isinstance(cargar(archivo), dict): raise Alto('ese archivo no es una calificación')
    if os.path.exists(destino): shutil.copy2(destino, destino.replace('.json', time.strftime('_%Y%m%d_%H%M%S.json')))      # la anterior no se pierde
    if os.path.abspath(archivo) != os.path.abspath(destino): shutil.copy2(archivo, destino)
    for prog, *a in [('medicion.py', str(n), s.lote) for n in NUMEROS] + [('revision_a_ciegas.py', 'resultado', s.lote, destino), ('calificador_rasch.py', s.lote)]:
        decir(prog, *a[:1]); c, r = ayuda(s, prog, *a)
        if c: decir(f'AVISO: {prog} falló; ver {r}')
    juntar(s); visor.indice(); decir('calificación recibida')

# ======================================================================= sesiones de Haiku y Sonnet
def en_marcha(sesion):
    """¿La sesión sigue trabajando? Todavía no entregó su informe y su registro se movió hace menos de diez minutos. Si se cayó, pasado ese tiempo se revisa como cualquiera."""
    r = ejecucion.registro(sesion); usos = [u for x in map(json.loads, filter(str.strip, open(r, encoding='utf-8'))) if isinstance(c := (x.get('message') or {}).get('content'), list) for u in c if u.get('type') == 'tool_use']
    return not any(u['name'] == 'SubagentHandback' for u in usos) and time.time() - os.path.getmtime(r) < 600

def recibir(s, sesion):
    """Reconoce la carpeta por lo que la propia sesión escribió, la revisa y la anota. Devuelve si quedó aceptada. A la que no ha terminado no la toca."""
    if en_marcha(sesion): decir(f'SIN TERMINAR {sesion}: se recibe cuando entregue'); return False
    usos = {}                                                                      # en el orden en que ocurrieron
    for x in map(json.loads, filter(str.strip, open(ejecucion.registro(sesion), encoding='utf-8'))):
        c = (x.get('message') or {}).get('content')
        for u in c if isinstance(c, list) else []:
            if u.get('type') == 'tool_use': usos[u['id']] = (u['name'], u['input'])
    igual = lambda r: os.path.normcase(os.path.abspath(r)).replace('\\', '/')
    abre = [(h, igual(e['file_path'])) for h, e in usos.values() if h in ('Read', 'Write', 'Edit')]; escribe = {r for h, r in abre if h != 'Read'}
    P = {igual(p): (n, papel, p) for n in NUMEROS for papel in PAPELES for p in s.pendientes(n, papel)}; suyas = {os.path.dirname(r) for _, r in abre} & set(P)
    if len(suyas) != 1:
        ejecucion.evento(0, s.lote, 'error', f'sesión {sesion}: no corresponde a una sola carpeta pendiente'); decir(f'RECHAZADA {sesion}: no corresponde a una sola carpeta pendiente'); return False
    k = suyas.pop(); n, papel, ruta = P[k]; gasto = ejecucion.gasto_sesion(sesion); doc = ruta.split('/')[-2]; resp = os.path.join(ruta, 'respuesta.json'); mal = []
    orden = list(usos.values()); final = max((i for i, (h, e) in enumerate(orden) if h in ('Write', 'Edit') and igual(e['file_path']) == igual(resp)), default=len(orden)); PROPIAS = {'Read', 'Write', 'Edit', 'SubagentHandback'}
    otras = sorted({h for i, (h, _) in enumerate(orden) if h not in PROPIAS and i < final}); despues = sorted({h for i, (h, _) in enumerate(orden) if h not in PROPIAS and i > final}); fuera = sorted({r for _, r in abre if os.path.dirname(r) != k and os.path.exists(r)}); hojas = {igual(h) for h in glob.glob(os.path.join(ruta, 'hoja*.png'))}
    if not re.fullmatch(rf'claude-{PAPELES[papel].lower()}-[\w-]+', gasto['modelo']): mal.append(f'la hizo {gasto["modelo"]}, y le toca a {PAPELES[papel]}')
    if otras: mal.append(f'usó otras herramientas antes de responder: {otras}')
    if despues:                                                                    # con la respuesta ya escrita no cambian lo leído, siempre que el archivo siga siendo el que escribió
        try: intacta = orden[final][0] == 'Write' and json.loads(orden[final][1]['content']) == cargar(resp)
        except (OSError, ValueError, KeyError): intacta = False
        if not intacta: mal.append(f'usó otras herramientas y la respuesta no es la que escribió: {despues}')
    if fuera: mal.append(f'abrió archivos de otro lugar: {fuera}')
    if escribe - {igual(resp)}: mal.append('escribió otros archivos')
    if hojas - {r for h, r in abre if h == 'Read'}: mal.append(f'no abrió {len(hojas - {r for h, r in abre if h == "Read"})} de {len(hojas)} hojas')
    espera = set(cargar(s.ruta(n, doc, 'lectura.json' if papel.startswith('lectura') else 'expediente.json'))['indices'][PAPELES[papel]])
    try: dio = {str(x).strip().zfill(2) for x in cargar(resp)}
    except (OSError, ValueError, TypeError) as e: mal.append(f'la respuesta no se puede leer: {type(e).__name__}')
    else:
        if dio != espera: mal.append(f'faltan {len(espera - dio)} recortes y sobran {len(dio - espera)}')
    v = 1 + len(glob.glob(os.path.join(ruta, 'tiempo_rechazado_*.json'))) if mal else 0
    if mal and os.path.exists(resp): os.replace(resp, os.path.join(ruta, f'respuesta_rechazada_{v}.json'))
    json.dump(gasto, open(os.path.join(ruta, f'tiempo_rechazado_{v}.json' if mal else 'tiempo.json'), 'w', encoding='utf-8'))
    if mal: ejecucion.evento(n, s.lote, 'error', f'{doc[:11]}, {PAPELES[papel]} {"como lector" if papel.startswith("lectura") else "en las dudas"}, sesión rechazada: {"; ".join(mal)}'[:300], tokens=gasto['tokens'])
    try: vista = sensores.sesion(ejecucion.registro(sesion))
    except Exception as e: vista = {'sin_medir': type(e).__name__}
    sensores.marca(s.raiz, n, s.lote, 'recibida', carpeta=f'{doc}/{papel}', aceptada=not mal, **vista)
    decir('RECHAZADA, hay que repetirla' if mal else 'aceptada', f'| combinación {n} | {papel} | {doc[:11]} | {gasto["tokens"]:,} tokens | {gasto["segundos"]:.0f} s', '|', '; '.join(mal)); return not mal

def por_recibir(s):
    """Las sesiones que trabajaron en carpetas de este lote y todavía no se han revisado."""
    vistas = {cargar(f)['sesion'] for f in glob.glob(s.ruta('*', '*', '*', 'tiempo*.json'))}; marca = re.compile(rf'{re.escape(os.path.basename(s.raiz))}[^"]{{1,6}}combinacion_\d+[^"]{{1,6}}lote_{s.lote}\b'); desde = os.path.getctime(os.path.join(s.raiz, 'ejecucion.json')) - 60; sal = []
    for f in glob.glob(os.path.join(os.path.expanduser('~'), '.claude', 'projects', '*', '*', 'subagents', 'agent-*.jsonl')):
        i = os.path.basename(f)[6:-6]
        if i in vistas or os.path.getmtime(f) < desde: continue
        if any(x.get('type') == 'assistant' and '"file_path"' in l and marca.search(l) for l in open(f, encoding='utf-8') if (x := json.loads(l))): sal.append(i)
    return sal

def main(lote, *mas):
    ejecucion.unico('conductor'); i = ejecucion.actual()
    if not mas and (not i or ejecucion.ficha(i)['estado'] != 'en curso'): i = ejecucion.nueva(f'Lote {lote}, combinaciones {", ".join(map(str, NUMEROS))}'); visor.usar(i)
    s = Lote(lote)
    if mas and mas[0] == 'calificado': return calificado(s, mas[1])
    if mas:
        for x in por_recibir(s) if mas[1:] == ('todas',) else mas[1:]: recibir(s, x)
        refrescar(s); import importlib, medicion; a = sys.argv; sys.argv = ['x']                      # los tokens pasan enseguida al visor
        for n in NUMEROS:
            if glob.glob(s.ruta(n, '*', '*_*', 'tiempo*.json')): medicion.medir(n, lote, importlib.import_module(ejecucion.PROGRAMAS[n]))
        sys.argv = a; visor.indice(); return
    ctypes.windll.kernel32.SetThreadExecutionState(0x80000001)                          # mientras corre, el computador no se suspende solo; no cambia ninguna configuración
    visor.indice()
    for n in NUMEROS:
        if str(n) in s.saltos(): continue
        for intento in (1, 2):
            try: combinacion(s, n); break
            except Alto as e:
                if intento == 2 or isinstance(e, Salto): s.saltar(n, str(e)); break
                ejecucion.evento(n, s.lote, 'error', f'se intenta otra vez: {e}'[:300]); decir('se intenta otra vez:', e)
    terminar(s)

if __name__ == '__main__':
    a = sys.argv[1:]
    if not a or (len(a) > 1 and (a[1] not in ('sesiones', 'calificado') or len(a) < 3)): raise SystemExit(__doc__)
    try: main(*a)
    except Alto as e: decir('ALTO:', e); raise SystemExit(1)
