"""Historial de ejecuciones. Cada una vive para siempre en su propia carpeta, resultados_combinaciones/ejecuciones/FECHA_HORA/, y ninguna orden la borra ni la reemplaza.

  python ejecucion.py nueva "motivo"      abre una ejecución; la que estaba en curso queda guardada como detenida
  python ejecucion.py terminar "nota"     cierra la que está en curso
  python ejecucion.py ver                 lista el historial

Cada ejecución guarda una copia de los programas con que se hizo. Si un programa cambia, no puede seguir escribiendo en ella: se abre otra.
"""
import os, re, sys, json, glob, time, shutil, hashlib, ctypes as C
from ctypes import wintypes as W

AQUI = os.path.dirname(os.path.abspath(__file__))
BASE = os.environ.get('COMBINACIONES_SALIDA') or os.path.join(os.path.dirname(AQUI), 'resultados_combinaciones')
PROGRAMAS = {8: 'v1_0'}                                                      # número interno -> nombre del programa (v1.0)
COMBINACIONES = sorted(PROGRAMAS)                                             # las que hay: una por programa
TODAS, ACTUAL = os.path.join(BASE, 'ejecuciones'), os.path.join(BASE, 'ejecucion_actual.txt')

def huella(ruta): return hashlib.sha256(open(ruta, 'rb').read()).hexdigest()
def actual(): return open(ACTUAL, encoding='utf-8').read().strip() if os.path.exists(ACTUAL) else ''
def carpeta():
    if not actual(): raise SystemExit('No hay ninguna ejecución abierta: python ejecucion.py nueva "motivo"')
    return os.path.join(TODAS, actual())
def ficha(i): return json.load(open(os.path.join(TODAS, i, 'ejecucion.json'), encoding='utf-8'))
def anotar(i, f):
    r = os.path.join(TODAS, i, 'ejecucion.json')
    with open(r + '.tmp', 'w', encoding='utf-8') as s: json.dump(f, s, ensure_ascii=False, indent=1)
    os.replace(r + '.tmp', r)
def lista(): return [ficha(os.path.basename(os.path.dirname(f))) for f in sorted(glob.glob(os.path.join(TODAS, '*', 'ejecucion.json')), reverse=True)]

UNICOS = {}
def unico(que):
    """Solo un programa de esta clase a la vez. Windows lo suelta solo cuando el programa termina, también si se cae."""
    if que in UNICOS: return
    K.CreateMutexW.restype = W.HANDLE; K.CreateMutexW.argtypes = [C.c_void_p, W.BOOL, W.LPCWSTR]; C.set_last_error(0)
    h = K.CreateMutexW(None, False, f'veedu_{que}_{hashlib.sha1(os.path.abspath(BASE).lower().encode()).hexdigest()[:12]}')
    if C.get_last_error() == 183: raise SystemExit(f'ya hay otro en marcha ({que}): cada combinación corre sola')
    UNICOS[que] = h

def permitir(programa):
    """Antes de leer: no hay otra combinación en marcha, la ejecución sigue abierta y el programa es el mismo con que empezó."""
    unico('combinacion')
    f = ficha(actual()) if actual() else None
    if not f: carpeta()
    if f['estado'] != 'en curso': raise SystemExit(f'La ejecución {f["id"]} ya está {f["estado"]}: abre otra')
    for n in (os.path.basename(programa), 'versiones.py'):
        if f['programas'].get(n) != huella(os.path.join(AQUI, n)): raise SystemExit(f'{n} cambió desde que empezó la ejecución {f["id"]}: abre otra para no mezclar resultados')

def terminar(estado, nota=''):
    if not actual(): return
    f = ficha(actual())
    if f['estado'] == 'en curso': f.update(estado=estado, fin=time.strftime('%Y-%m-%d %H:%M'), nota=nota); anotar(f['id'], f)

def heredar(de, a):
    """Lo que cada combinación aprendió en la ejecución anterior pasa a la nueva. Copia las reglas; la ejecución anterior no cambia. Sin entrenar no hay nada que pasar."""
    sal = {}
    for n in COMBINACIONES:
        r = os.path.join(TODAS, de, f'combinacion_{n}', 'version.json') if de else ''
        if not os.path.exists(r): continue
        v = json.load(open(r, encoding='utf-8'))
        if not v.get('historia'): continue
        os.makedirs(os.path.join(a, f'combinacion_{n}'), exist_ok=True); shutil.copy2(r, os.path.join(a, f'combinacion_{n}', 'version.json')); sal[str(n)] = {'version': v['version'], 'lotes': [x['lote'] for x in v['historia']], 'viene_de': de}
    return sal

def nueva(motivo):
    antes = actual(); terminar('detenida', 'se abrió otra ejecución'); i = time.strftime('%Y-%m-%d_%H%M%S'); d = os.path.join(TODAS, i); os.makedirs(os.path.join(d, 'registros')); os.makedirs(os.path.join(d, 'programas')); P = {}
    for f in sorted(glob.glob(os.path.join(AQUI, '*.py'))): shutil.copy2(f, os.path.join(d, 'programas')); P[os.path.basename(f)] = huella(f)
    esquema = os.path.join(os.path.dirname(AQUI), 'repo', '2_pdf_convocatoria', 'esqueleto_base_datos.sql')
    anotar(i, {'id': i, 'inicio': time.strftime('%Y-%m-%d %H:%M'), 'motivo': motivo, 'estado': 'en curso', 'programas': P, 'esquema': huella(esquema), 'reglas_heredadas': heredar(antes, d)})
    with open(ACTUAL, 'w', encoding='utf-8') as s: s.write(i)
    return i

# ======================================================================= lo que gastan Haiku y Sonnet
def registro(sesion):
    f = glob.glob(os.path.join(os.path.expanduser('~'), '.claude', 'projects', '*', '*', 'subagents', f'agent-{sesion}.jsonl'))
    if len(f) != 1: raise SystemExit(f'no se encontró el registro de la sesión {sesion}')
    return f[0]

def gasto_sesion(sesion):
    """Tokens y segundos del registro que la propia aplicación guarda de esa sesión. Dice también qué modelo la hizo.
    El tiempo va desde que recibe el encargo: antes el registro trae notas con horas de otra conversación."""
    from datetime import datetime
    U, H, modelos = {}, [], set()
    for x in map(json.loads, filter(str.strip, open(registro(sesion), encoding='utf-8'))):
        if x.get('timestamp') and x.get('type') in ('user', 'assistant'): H.append(datetime.fromisoformat(x['timestamp'].replace('Z', '+00:00')))
        m = x.get('message') or {}
        if m.get('usage'): U[m['id']] = m['usage']; modelos.add(m['model'])      # un mensaje aparece varias veces: vale la última
    if not U: raise SystemExit(f'la sesión {sesion} no tiene registro de consumo')
    s = lambda k: sum(u.get(k) or 0 for u in U.values()); g = {'entrada': s('input_tokens') + s('cache_creation_input_tokens'), 'releida': s('cache_read_input_tokens'), 'salida': s('output_tokens')}
    return {'segundos': round((max(H) - min(H)).total_seconds(), 1), 'tokens': sum(g.values()), **g, 'modelo': ' y '.join(sorted(modelos)), 'sesion': sesion}

# ======================================================================= bitácora: qué pasó y cuándo
def evento(n, lote, tipo, detalle='', **x):
    with open(os.path.join(carpeta(), 'bitacora.jsonl'), 'a', encoding='utf-8') as s: s.write(json.dumps({'hora': round(time.time(), 1), 'combinacion': n, 'lote': str(lote), 'tipo': tipo, 'detalle': detalle, **x}, ensure_ascii=False) + '\n')

def bitacora(n=None, lote=None, donde=None):
    r = os.path.join(donde or carpeta(), 'bitacora.jsonl')
    L = [json.loads(x) for x in open(r, encoding='utf-8')] if os.path.exists(r) else []
    return [x for x in L if (n is None or x['combinacion'] == n) and (lote is None or x['lote'] == str(lote))]

def empezar(n, lote, orden):
    """Anota el inicio de una orden, si no hay otra combinación en marcha. Si la anterior no llegó a su fin, queda escrito que se cortó y cuánto estuvo parada."""
    unico('combinacion'); L = [x for x in bitacora(n, lote) if x.get('orden') == orden]
    if L and L[-1]['tipo'] != 'fin':                                              # última señal de vida: lo último que guardó o la última muestra del medidor
        d = os.path.join(carpeta(), f'combinacion_{n}'); vivo = max([L[-1]['hora']] + [os.path.getmtime(f) for f in glob.glob(os.path.join(d, f'lote_{lote}', '*', '*.json')) + glob.glob(os.path.join(d, f'consumo_lote_{lote}.csv'))])
        evento(n, lote, 'corte', f'la orden «{orden}» se cortó y se retomó', orden=orden, parada=max(round(time.time() - vivo), 0))
    evento(n, lote, 'inicio', f'empieza «{orden}»', orden=orden)

# ======================================================================= procesador exacto: el de este programa y todo lo que abra, también lo que ya cerró
class CUENTA(C.Structure): _fields_ = [('usuario', C.c_longlong), ('sistema', C.c_longlong), ('u', C.c_longlong), ('s', C.c_longlong), ('a', W.DWORD), ('b', W.DWORD), ('c', W.DWORD), ('d', W.DWORD)]
class LIMITE(C.Structure): _fields_ = [('t1', C.c_longlong), ('t2', C.c_longlong), ('reglas', W.DWORD), ('m1', C.c_size_t), ('m2', C.c_size_t), ('n', W.DWORD), ('af', C.c_size_t), ('p', W.DWORD), ('s', W.DWORD), ('io', C.c_ulonglong * 6), ('mem', C.c_size_t * 4)]
K = C.WinDLL('kernel32', use_last_error=True); K.SetInformationJobObject.argtypes = [W.HANDLE, C.c_int, C.c_void_p, W.DWORD]; K.CloseHandle.argtypes = [W.HANDLE]; K.CreateJobObjectW.restype = K.OpenJobObjectW.restype = K.GetCurrentProcess.restype = W.HANDLE
K.CreateJobObjectW.argtypes = [C.c_void_p, W.LPCWSTR]; K.OpenJobObjectW.argtypes = [W.DWORD, W.BOOL, W.LPCWSTR]; K.AssignProcessToJobObject.argtypes = [W.HANDLE, W.HANDLE]
K.QueryInformationJobObject.argtypes = [W.HANDLE, C.c_int, C.c_void_p, W.DWORD, C.c_void_p]
K.GetProcessTimes.argtypes = [W.HANDLE] + [C.POINTER(W.FILETIME)] * 4
GRUPOS, FUERA, MAXIMO = [], [], 8                         # Windows no deja juntar en un grupo programas que ya vienen de grupos distintos: se abre otro

def contar():
    """Desde aquí, cada programa que este abra entra a un grupo de Windows que lleva la cuenta exacta, también la de los que ya cerraron.
    Se agregan uno por uno porque el lanzador del entorno de Python los deja fuera de los grupos heredados."""
    import subprocess
    if GRUPOS: return
    def otro():                                                                    # si este programa muere, Windows apaga lo que haya abierto
        q = LIMITE(); q.reglas = 0x2000; GRUPOS.append(K.CreateJobObjectW(None, f'combinacion_{os.getpid()}_{len(GRUPOS)}')); K.SetInformationJobObject(GRUPOS[-1], 9, C.byref(q), C.sizeof(q))
    otro(); abrir = subprocess.Popen.__init__
    def nuevo(s, *a, **k):
        abrir(s, *a, **k); i = 0
        while not K.AssignProcessToJobObject(GRUPOS[i], int(s._handle)):
            i += 1
            if i == MAXIMO: FUERA.append(C.get_last_error()); print('un programa quedó fuera de la cuenta de procesador: error', FUERA[-1], flush=True); break
            if i == len(GRUPOS): otro()
    subprocess.Popen.__init__ = nuevo

def abrir_grupos(pid): return [h for i in range(MAXIMO) if (h := K.OpenJobObjectW(4, False, f'combinacion_{pid}_{i}'))]
def del_grupo(h):
    q = CUENTA(); return (q.usuario + q.sistema) / 1e7 if h and K.QueryInformationJobObject(h, 1, C.byref(q), C.sizeof(q), None) else 0.
def procesador():
    """Segundos de procesador gastados por este programa y por todos los que ha abierto."""
    a, b, c, d = (W.FILETIME() for _ in range(4)); K.GetProcessTimes(K.GetCurrentProcess(), *map(C.byref, (a, b, c, d)))
    return sum(x.dwHighDateTime << 32 | x.dwLowDateTime for x in (c, d)) / 1e7 + sum(map(del_grupo, GRUPOS))

if __name__ == '__main__':
    orden, *x = sys.argv[1:] or ['']
    if orden == 'nueva' and len(x) == 1: print(nueva(x[0]))
    elif orden == 'terminar' and len(x) == 1: terminar('terminada', x[0])
    elif orden != 'ver': raise SystemExit(__doc__)
    for f in lista(): print(f['id'], '|', f['estado'], '|', f['motivo'])
    import visor; visor.indice()
