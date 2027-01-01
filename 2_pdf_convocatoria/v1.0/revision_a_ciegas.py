"""Revisión a ciegas de un lote leído por las combinaciones.

Uso, siempre con el Python de entornos/entorno_ocr:
  python revision_a_ciegas.py preparar LOTE CARPETA_CON_PDF   crea la página para revisar; se corre antes de borrar los PDF
  python revision_a_ciegas.py resultado LOTE CALIFICACION.json   compara cada combinación con lo revisado

La página muestra la imagen original del cuadro y los textos distintos que salieron, sin decir de qué combinación es cada uno.
Entran los cuadros en que las combinaciones no coinciden, los que alguna dejó sin leer o sin respaldo suficiente, los que quedaron distintos del texto
propio del PDF y, como control, 3 por documento en que todo coincide: que todas digan lo mismo no prueba que esté bien.
«No estoy seguro» se guarda como null: no cuenta para nadie ni enseña nada. La página descarga CALIFICACION.json, que sirve también para «entrenar».
"""
import sys, os, json, glob, random, base64, html
import cv2, numpy as np, pypdfium2, pdfplumber, importlib

AQUI = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.dirname(AQUI)
import ejecucion
SALIDA = ejecucion.carpeta()
CONTROL = 3
MARGEN = 25                                           # píxeles a 300 dpi alrededor del cuadro

def cargar(ruta): return json.load(open(ruta, encoding='utf-8'))
def norm(t): return ' '.join(t.split())

def por_aclarar(c):
    """Algo no quedó leído o respaldado, o el texto final no es el del propio PDF."""
    if c['blanco']: return False
    archivo = [norm(l['texto'].replace('⛝', '☒')) for l in c['lecturas'] if l['lector'] == 'pdfplumber']
    return any(t['estado'] not in ('confirmado', 'resuelto', 'quitado') for t in c['tramos']) or c['tipo'] == 'texto' and bool(archivo) and ''.join(archivo[0].split()) != ''.join(c['final'].split())

def reunir(lote):
    """{documento: {combinación: {cuadro: (texto final, hoja, lugar, si quedó algo por aclarar)}}} y los documentos que alguna combinación no terminó."""
    T, combinaciones = {}, set()
    for f in glob.glob(os.path.join(SALIDA, 'combinacion_*', f'lote_{lote}', '*', 'final.json')):
        n = int(f.replace('\\', '/').split('/')[-4].split('_')[1]); D = cargar(f); combinaciones.add(n); nota = set(cargar(os.path.join(os.path.dirname(f), 'resumen.json')).get('por_aclarar', []))      # lo que la base dejó con su nota abierta siempre se pregunta
        T.setdefault(D['documento'], {})[n] = {c['id']: (norm(c['final']), c['pag'], c['rect'], por_aclarar(c) or c['id'] in nota) for c in D['cuadros']}
    return T, sorted(combinaciones)

def preparar(lote, carpeta):
    T, combinaciones = reunir(lote); azar = random.Random(f'lote {lote}'); items = []
    if not T: raise SystemExit('Ninguna combinación ha cerrado documentos de este lote')
    m = importlib.import_module(ejecucion.PROGRAMAS[int(combinaciones[0])])
    for doc in sorted(T):
        falta = [n for n in combinaciones if n not in T[doc]]
        if falta: print(doc, 'sin terminar en las combinaciones', falta)
        ids = {i for d in T[doc].values() for i in d}; distintos, iguales = [], []
        for i in ids:
            textos = {d[i][0] if i in d else None for d in T[doc].values()}        # None: esa combinación no encontró el cuadro
            (distintos if len(textos) > 1 or any(d[i][3] for d in T[doc].values() if i in d) else iguales).append(i)
        ruta = os.path.join(carpeta, doc + '.pdf'); paginas = pypdfium2.PdfDocument(ruta); plumber = pdfplumber.open(ruta); vistas = {}
        elegidos = sorted(distintos) + azar.sample(sorted(iguales), min(CONTROL, len(iguales)))
        for i in elegidos:
            _, p, (x, y, w, h), _ = next(d[i] for d in T[doc].values() if i in d)
            if p not in vistas:
                vistas[p] = np.array(paginas[p].render(scale=300 / 72).to_numpy()[:, :, :3]); rgb = m.pagina_en_color(paginas[p]); g = m.pagina_en_gris(rgb)
                for x0, y0, x1, y1 in m.realzar(rgb, g, m.letras_hoja(plumber.pages[p]))[0]: vistas[p][y0:y1, x0:x1] = g[y0:y1, x0:x1, None]      # la letra casi blanca se muestra con más contraste
            r = vistas[p][max(y - MARGEN, 0):y + h + MARGEN, max(x - MARGEN, 0):x + w + MARGEN]; r = cv2.resize(r, None, fx=.6, fy=.6, interpolation=cv2.INTER_AREA)
            textos = sorted({d[i][0] for d in T[doc].values() if i in d}); azar.shuffle(textos)
            items.append({'doc': doc, 'id': i, 'textos': textos, 'img': base64.b64encode(cv2.imencode('.png', r)[1].tobytes()).decode()})
    azar.shuffle(items); ruta = os.path.join(SALIDA, f'revision_lote_{lote}.html')     # mezclados: no se nota cuáles son de control
    datos = json.dumps(items, ensure_ascii=False).replace('</', '<\\/')
    open(ruta, 'w', encoding='utf-8').write(PAGINA.replace('@LOTE@', html.escape(str(lote))).replace('@EJECUCION@', os.path.basename(SALIDA)).replace('@DATOS@', datos)); print(len(items), 'cuadros para revisar |', len(T), 'documentos |', ruta)

def resultado(lote, calificacion):
    T, combinaciones = reunir(lote); cal = {d: {i: t for i, t in x.items() if t is not None} for d, x in cargar(calificacion).items()}; filas = []
    for n in combinaciones:
        bien = mal = sin = 0; tiempo = []
        for doc, cuadros in cal.items():
            d = T.get(doc, {}).get(n)
            for i, v in cuadros.items():
                if d is None or i not in d: sin += 1
                elif d[i][0] == norm(v): bien += 1
                else: mal += 1
        for f in glob.glob(os.path.join(SALIDA, f'combinacion_{n}', f'lote_{lote}', '*', 'final.json')): tiempo.append(cargar(f)['uso'].get('total_segundos', 0))
        filas.append({'combinacion': n, 'iguales': bien, 'distintos': mal, 'sin_cuadro': sin, 'documentos': len(tiempo), 'segundos_por_documento': round(float(np.mean(tiempo)), 1) if tiempo else None})
    filas.sort(key=lambda f: (f['distintos'] + f['sin_cuadro'], f['segundos_por_documento'] or 0))
    for f in filas: print(f)
    json.dump(filas, open(os.path.join(SALIDA, f'resultado_lote_{lote}.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)

PAGINA = '''<!DOCTYPE html>
<html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Revisión del lote @LOTE@</title>
<style>
body{font:16px/1.5 system-ui,sans-serif;margin:0;background:#f6f6f4;color:#1d1d1b}
header{position:sticky;top:0;background:#fff;border-bottom:1px solid #d4d4d0;padding:10px 24px;display:flex;gap:16px;align-items:center;flex-wrap:wrap}
header b{margin-right:auto}main{max-width:1100px;margin:24px auto;padding:0 24px}
img{max-width:100%;border:1px solid #bbb;background:#fff}
label{display:block;background:#fff;border:1px solid #d4d4d0;border-radius:6px;padding:10px 12px;margin:8px 0;cursor:pointer;white-space:pre-wrap;overflow-wrap:anywhere}
label:has(input:checked){border-color:#1f5fa8;box-shadow:inset 0 0 0 1px #1f5fa8}
mark{background:#ffe08a;color:inherit}textarea{width:100%;box-sizing:border-box;font:inherit;min-height:90px;margin-top:8px}
button{font:inherit;padding:6px 14px;border:1px solid #888;border-radius:6px;background:#fff;color:inherit;cursor:pointer}button:disabled{opacity:.4}
</style></head><body>
<header><b id="cuenta"></b><button id="atras">Anterior</button><button id="sigue">Siguiente</button><button id="falta">Ir al que falta</button><button id="baja">Descargar calificación</button></header>
<main><p>Elige el texto que dice exactamente lo que se ve en la imagen y pasa solo al siguiente. Si ninguno es exacto, escribe el correcto y pulsa Siguiente. Si la imagen no te deja decidir, marca «No estoy seguro»: ese cuadro no se cuenta. Lo resaltado es lo que cambia entre los textos.</p>
<img id="img" alt="Imagen original del cuadro"><form id="op"></form></main>
<script>
const I=@DATOS@, L='revision_@EJECUCION@_lote_@LOTE@', R=JSON.parse(localStorage.getItem(L)||'{}'); let n=0;
const $=i=>document.getElementById(i), k=x=>x.doc+'|'+x.id, hecho=x=>k(x) in R;
function pinta(t,todos){const p=t.split(' '),f=document.createElement('span');
  p.forEach((w,i)=>{const comun=todos.every(o=>(' '+o+' ').includes(' '+w+' '));const e=document.createElement(comun?'span':'mark');e.textContent=w;f.append(e,i<p.length-1?' ':'')});
  if(!t)f.textContent='(vacío: no hay nada escrito)';return f}
function guarda(v){R[k(I[n])]=v;localStorage.setItem(L,JSON.stringify(R));cuenta()}
function cuenta(){$('cuenta').textContent=`Cuadro ${n+1} de ${I.length} · revisados ${I.filter(hecho).length}`;$('atras').disabled=!n;$('sigue').disabled=n==I.length-1}
let espera,teclas=false;                              // al elegir un texto se pasa solo al siguiente; con las flechas del teclado no, para poder recorrerlos
function pasa(){clearTimeout(espera);if(!teclas&&n<I.length-1)espera=setTimeout(()=>{n++;ver();scrollTo(0,0)},300)}
function ver(){clearTimeout(espera);const x=I[n],op=$('op');$('img').src='data:image/png;base64,'+x.img;op.replaceChildren();const v=R[k(x)];
  x.textos.forEach(t=>{const l=document.createElement('label'),r=document.createElement('input');r.type='radio';r.name='t';r.checked=v===t;r.onchange=()=>guarda(t);r.onclick=pasa;l.append(r,' ',pinta(t,x.textos));op.append(l)});
  const l=document.createElement('label'),r=document.createElement('input'),a=document.createElement('textarea');r.type='radio';r.name='t';r.checked=typeof v==='string'&&!x.textos.includes(v);
  a.value=r.checked?v:x.textos[0];a.setAttribute('aria-label','Texto correcto');a.oninput=()=>{r.checked=true;guarda(a.value.trim().split(/\\s+/).join(' '))};r.onchange=()=>guarda(a.value.trim().split(/\\s+/).join(' '));
  l.append(r,' Ninguno es exacto. El correcto es:',a);op.append(l);const d=document.createElement('label'),s=document.createElement('input');s.type='radio';s.name='t';s.checked=v===null;s.onchange=()=>guarda(null);s.onclick=pasa;d.append(s,' No estoy seguro');op.append(d);cuenta()}
$('atras').onclick=()=>{n--;ver()};$('sigue').onclick=()=>{n++;ver()};
$('falta').onclick=()=>{const i=I.findIndex(x=>!hecho(x));if(i<0)alert('Ya están todos revisados');else{n=i;ver()}};
$('op').onsubmit=e=>e.preventDefault();$('op').onpointerdown=()=>{teclas=false};$('op').onkeydown=()=>{teclas=true};
$('baja').onclick=()=>{const s={};I.filter(hecho).forEach(x=>(s[x.doc]??={})[x.id]=R[k(x)]);const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([JSON.stringify(s,null,1)],{type:'application/json'}));a.download='calificacion_lote_@LOTE@.json';a.click()};
ver();
</script></body></html>'''

if __name__ == '__main__':
    orden, *resto = sys.argv[1:] or ['']
    if orden not in ('preparar', 'resultado') or len(resto) != 2: raise SystemExit(__doc__)
    {'preparar': preparar, 'resultado': resultado}[orden](*resto)
