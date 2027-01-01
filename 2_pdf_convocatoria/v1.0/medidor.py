"""Medidor de consumo: mira cada 5 segundos qué gasta del computador la combinación que está leyendo. Solo observa; termina cuando termina el programa.

  python medidor.py COMBINACION LOTE PROCESO

Cada combinación lo enciende sola al empezar a leer. Deja resultados_combinaciones/combinacion_N/consumo_lote_L.csv (una fila por muestra) y el resumen que muestra el visor.
Usa los contadores de Windows, sin instalar nada.
"""
import os, sys, csv, json, time, ctypes as C
from ctypes import wintypes as W

sys.dont_write_bytecode = True
import visor

CADA, LLENO, POCA = 5, 95, 1.0                            # segundos entre muestras; % de procesador y GB libres desde los que el equipo está saturado
K, PS, PDH = C.WinDLL('kernel32', use_last_error=True), C.WinDLL('psapi'), C.WinDLL('pdh')
K.OpenProcess.restype = K.CreateToolhelp32Snapshot.restype = W.HANDLE; K.OpenProcess.argtypes = [W.DWORD, W.BOOL, W.DWORD]
NUCLEOS_HILOS = os.cpu_count()

class ENTRADA(C.Structure): _fields_ = [('tam', W.DWORD), ('uso', W.DWORD), ('pid', W.DWORD), ('heap', C.c_size_t), ('mod', W.DWORD), ('hilos', W.DWORD), ('padre', W.DWORD), ('pri', W.LONG), ('fl', W.DWORD), ('exe', W.WCHAR * 260)]
class MEM(C.Structure): _fields_ = [('cb', W.DWORD), ('fallos', W.DWORD)] + [(x, C.c_size_t) for x in ('pico', 'actual', 'a', 'b', 'c', 'd', 'archivo', 'pico_archivo')]
class RAM(C.Structure): _fields_ = [('tam', W.DWORD), ('carga', W.DWORD)] + [(x, C.c_ulonglong) for x in ('total', 'libre', 'total_pag', 'libre_pag', 'tv', 'lv', 'ext')]
class VALOR(C.Structure): _fields_ = [('estado', W.DWORD), ('v', C.c_double)]
K.Process32FirstW.argtypes = K.Process32NextW.argtypes = [W.HANDLE, C.POINTER(ENTRADA)]; K.CloseHandle.argtypes = [W.HANDLE]; K.WaitForSingleObject.argtypes = [W.HANDLE, W.DWORD]
K.GetProcessTimes.argtypes = [W.HANDLE] + [C.POINTER(W.FILETIME)] * 4; PS.GetProcessMemoryInfo.argtypes = [W.HANDLE, C.POINTER(MEM), W.DWORD]
PDH.PdhAddEnglishCounterW.argtypes = [W.HANDLE, W.LPCWSTR, C.c_size_t, C.POINTER(W.HANDLE)]; PDH.PdhCollectQueryData.argtypes = [W.HANDLE]
PDH.PdhGetFormattedCounterValue.argtypes = [W.HANDLE, W.DWORD, C.POINTER(W.DWORD), C.POINTER(VALOR)]

def num(f): return (f.dwHighDateTime << 32 | f.dwLowDateTime) / 1e7
def procesos():
    s = K.CreateToolhelp32Snapshot(2, 0); e = ENTRADA(); e.tam = C.sizeof(e); P = {}; ok = K.Process32FirstW(s, C.byref(e))
    while ok: P[e.pid] = (e.padre, e.exe.lower()); ok = K.Process32NextW(s, C.byref(e))
    K.CloseHandle(s); return P
def gasto(pid):
    """Segundos de procesador usados y GB ocupados por un proceso."""
    h = K.OpenProcess(0x1000, False, pid)
    if not h: return None
    a, b, c, d = (W.FILETIME() for _ in range(4)); m = MEM(); m.cb = C.sizeof(m); K.GetProcessTimes(h, *map(C.byref, (a, b, c, d))); PS.GetProcessMemoryInfo(h, C.byref(m), m.cb); K.CloseHandle(h)
    return num(c) + num(d), m.actual / 2**30
def equipo():
    a, b, c = (W.FILETIME() for _ in range(3)); K.GetSystemTimes(*map(C.byref, (a, b, c))); return num(a), num(b) + num(c)      # reposo, total
def memoria():
    r = RAM(); r.tam = C.sizeof(r); K.GlobalMemoryStatusEx(C.byref(r)); return r.libre / 2**30, r.total / 2**30

class Contadores:
    """Páginas traídas del disco y reposo del disco. Las páginas también suben al abrir archivos: solo indican falta de memoria si además queda poca libre."""
    def __init__(s):
        s.q = W.HANDLE(); PDH.PdhOpenQueryW(None, 0, C.byref(s.q)); s.c = {}
        for k, r in {'paginas': r'\Memory\Pages Input/sec', 'reposo': r'\PhysicalDisk(_Total)\% Idle Time'}.items():
            h = W.HANDLE()
            if PDH.PdhAddEnglishCounterW(s.q, r, 0, C.byref(h)) == 0: s.c[k] = h
        PDH.PdhCollectQueryData(s.q)
    def leer(s):
        PDH.PdhCollectQueryData(s.q); r = {}
        for k, h in s.c.items():
            v = VALOR(); r[k] = v.v if PDH.PdhGetFormattedCounterValue(h, 0x200, None, C.byref(v)) == 0 else None
        return r

def grupos(P, raiz):
    """Los procesos del programa y sus hijos, y los de Tesseract."""
    G = {'programa': [], 'tesseract': []}
    for p, (_, exe) in P.items():
        q, linea = p, []
        while q in P and q not in linea: linea.append(q); q = P[q][0]
        if p == os.getpid(): continue
        if raiz in linea: G['tesseract' if 'tesseract' in exe else 'programa'].append(p)
    return G

CAMPOS = ['hora', 'pdf', 'herramienta', 'procesador', 'libre', 'disco', 'paginas', 'hilos_propios', 'gb_programa']
def etapa(n):
    try: t = open(os.path.join(visor.VISOR, 'avance', f'{n}.js'), encoding='utf-8').read(); return json.loads(t[t.index('(') + 1:-1])
    except (OSError, ValueError): return {'texto': '', 'etapa': ''}
def quien(e, h, hay_tesseract):
    for x in ('Tesseract', 'RapidOCR'):
        if x in e and e.startswith('Etapa '): return x
    return 'Tesseract' if hay_tesseract else 'El programa'

def limite(cpu, libre, disco, paginas):
    h = cpu * NUCLEOS_HILOS / 100
    if libre < POCA or (paginas > 500 and libre < 2): return 'La memoria'
    if disco > 70: return 'El disco'
    if cpu >= 85: return 'El procesador: lleno'
    if h >= NUCLEOS_HILOS / 2 * .85: return 'El procesador: todos los núcleos físicos ocupados'
    return 'Trabaja casi en un solo hilo' if h < 1.7 else 'Ninguno: queda procesador libre'

def resumir(n, lote, M):
    med = lambda L, k: sum(float(x[k] or 0) for x in L) / len(L); mx = lambda L, k: max(float(x[k] or 0) for x in L); sal = []
    for q in sorted({x['herramienta'] for x in M}, key=lambda q: -sum(x['herramienta'] == q for x in M)):
        L = [x for x in M if x['herramienta'] == q]; libre = min(float(x['libre']) for x in L)
        sal.append({'n': q, 'seg': len(L) * CADA, 'cpu': med(L, 'procesador'), 'hilos': med(L, 'procesador') * NUCLEOS_HILOS / 100, 'gb': mx(L, 'gb_programa'), 'libre': libre, 'disco': med(L, 'disco'), 'limite': limite(med(L, 'procesador'), med(L, 'libre'), med(L, 'disco'), med(L, 'paginas'))})
    x = M[-1]; visor.guardar_js(os.path.join(visor.VISOR, 'consumo', f'{n}.js'), 'visorConsumo', {'n': n, 'lote': lote, 'hora': float(x['hora']), 'hilos': NUCLEOS_HILOS, 'ram': memoria()[1],
        'ahora': {k: float(x[k] or 0) for k in ('procesador', 'libre', 'disco')}, 'seg': len(M) * CADA, 'cpu': med(M, 'procesador'), 'cpu_max': mx(M, 'procesador'), 'libre_min': min(float(y['libre']) for y in M), 'disco': med(M, 'disco'),
        'lleno': 100 * sum(float(y['procesador']) >= LLENO for y in M) / len(M), 'poca': 100 * sum(float(y['libre']) < POCA for y in M) / len(M), 'pagina': 100 * sum(float(y['paginas'] or 0) > 500 and float(y['libre']) < 2 for y in M) / len(M),
        'ajeno': max(sum(float(y['procesador']) * NUCLEOS_HILOS / 100 - float(y['hilos_propios']) for y in M) / len(M), 0), 'filas': sal})

def medir(n, lote, raiz):
    h = K.OpenProcess(0x100000 | 0x1000, False, raiz)
    if not h: raise SystemExit('ese proceso no existe')
    ruta = os.path.join(visor.SALIDA, f'combinacion_{n}', f'consumo_lote_{lote}.csv'); M = list(csv.DictReader(open(ruta, encoding='utf-8'))) if os.path.exists(ruta) else []
    if not M: csv.writer(open(ruta, 'w', encoding='utf-8', newline='')).writerow(CAMPOS)
    grupo, exacto = [], 0.; cont = Contadores(); rep, tot = equipo(); t0, vuelta = time.time(), 0; antes = {p: x[0] for L in grupos(procesos(), raiz).values() for p in L if (x := gasto(p))}
    while K.WaitForSingleObject(h, CADA * 1000) == 258:
        r2, t2 = equipo(); cpu = 100 * (1 - (r2 - rep) / max(t2 - tot, 1e-6)); rep, tot = r2, t2; ahora = time.time(); dt = ahora - t0; t0 = ahora; c = cont.leer()
        G = grupos(procesos(), raiz); usado, gb, nuevo = {}, {}, {}
        for g, L in G.items():
            usado[g] = gb[g] = 0.
            for p in L:
                x = gasto(p)
                if x: nuevo[p] = x[0]; gb[g] += x[1]; usado[g] += max(x[0] - antes[p], 0) / dt if p in antes else 0
        antes = nuevo; e = etapa(n); propios = sum(usado.values()); nuevos = visor.ejecucion.abrir_grupos(raiz); [visor.ejecucion.K.CloseHandle(g) for g in grupo]; grupo = nuevos
        if grupo:                                                                  # cuenta exacta de Windows: incluye los procesos cortos de Tesseract
            x = sum(map(visor.ejecucion.del_grupo, grupo)) + (gasto(raiz) or (exacto,))[0]; propios = (x - exacto) / dt if exacto else propios; exacto = x
        if dt > 30: visor.ejecucion.evento(n, lote, 'pausa', 'el computador estuvo detenido o suspendido', parada=round(dt))
        x = dict(zip(CAMPOS, [round(ahora, 1), e['texto'], quien(e['etapa'], usado, bool(G['tesseract'])), round(cpu, 1), round(memoria()[0], 2), round(100 - min(c['reposo'], 100), 1) if c.get('reposo') is not None else '', round(c.get('paginas') or 0),
                              round(propios, 2), round(gb['programa'], 2)]))
        M.append(x); vuelta += 1
        with open(ruta, 'a', encoding='utf-8', newline='') as f: csv.writer(f).writerow(x.values())
        if vuelta % 3 == 1:
            try: resumir(n, lote, M)
            except OSError: pass
    if M: resumir(n, lote, M)
    print('procesador gastado por el medidor:', round(time.process_time(), 1), 's en', vuelta * CADA, 's')

if __name__ == '__main__':
    if len(sys.argv) != 4: raise SystemExit(__doc__)
    medir(int(sys.argv[1]), sys.argv[2], int(sys.argv[3]))
