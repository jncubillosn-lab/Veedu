"""Arma los lotes de trabajo y recoge los PDF que el conector de Drive deja en el disco.

  python descarga.py armar LOTE     escribe lote_N.csv con los siguientes PDF del lote (20 en los de prueba, 200 desde el de trabajo real), del más reciente al más antiguo, sin repetir los de otros lotes
  python descarga.py recoger LOTE   lleva a lote_N_pdf los ya descargados, los comprueba y dice cuáles faltan

El orden es el de la hoja de convocatorias, que va de la más nueva a la más vieja. Los PDF los pide el chat con el conector; aquí solo se recogen.
Nunca hay más de 250 PDF guardados a la vez: el conductor borra los de cada lote cuando termina.
"""
import os, re, sys, csv, glob, json, shutil, hashlib
import pypdfium2

PRIMER_LOTE_DE_TRABAJO = 4                       # lotes 1 a 3: prueba, de 20 PDF; desde este número: trabajo real, de 200
MAXIMO = 250                                     # PDF en el disco a la vez
def tamano(lote): return 200 if int(lote) >= PRIMER_LOTE_DE_TRABAJO else 20
def clase(lote): return 'trabajo real' if int(lote) >= PRIMER_LOTE_DE_TRABAJO else 'prueba'
PAQUETE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'paquete'); LOTES = os.path.join(PAQUETE, 'lotes')
CHATS = os.path.join(os.path.expanduser('~'), '.claude', 'projects')
SELLO = re.compile(r'googledrive://file/([\w-]+)\] Binary content \([^)]*\) saved to (.+?\.pdf)')

def filas(r): return list(csv.DictReader(open(r, encoding='utf-8-sig')))
def guardar(r, L):
    with open(r, 'w', newline='', encoding='utf-8') as f: w = csv.DictWriter(f, list(L[0])); w.writeheader(); w.writerows(L)

def armar(lote):
    r = os.path.join(LOTES, f'lote_{lote}.csv')
    if os.path.exists(r): raise SystemExit(f'el lote {lote} ya está armado')
    usados = {x['id_drive'] for f in glob.glob(os.path.join(LOTES, 'lote_*.csv')) if re.fullmatch(r'lote_\d+\.csv', os.path.basename(f)) for x in filas(f)}
    L = [{'posicion': i, **x, 'lote': lote} for i, x in enumerate(filas(os.path.join(PAQUETE, 'lista_completa.csv')), 1) if x['id_drive'] not in usados][:tamano(lote)]
    guardar(r, L); print(f'lote {lote} ({clase(lote)}): {len(L)} PDF, de {L[0]["numero"]} a {L[-1]["numero"]}')

def recoger(lote):
    L = filas(os.path.join(LOTES, f'lote_{lote}.csv')); D = os.path.join(LOTES, f'lote_{lote}_pdf'); os.makedirs(D, exist_ok=True); quiero = {x['id_drive'] for x in L}; B = {}
    for f in glob.glob(os.path.join(CHATS, '*', '*.jsonl')):
        for l in open(f, encoding='utf-8', errors='replace'):
            if 'googledrive://file/' in l: B.update({i: p for i, p in SELLO.findall(l.replace('\\\\', '\\')) if i in quiero and os.path.exists(p)})
    bien, falta = [], []
    for x in L:
        nombre = f'{x["numero"].replace(".pdf", "")}_{x["id_drive"]}.pdf'; ruta = os.path.join(D, nombre)
        if not os.path.exists(ruta) and x['id_drive'] in B:
            if len(glob.glob(os.path.join(LOTES, 'lote_*_pdf', '*.pdf'))) >= MAXIMO: raise SystemExit(f'ya hay {MAXIMO} PDF en el disco: termina el lote anterior')
            shutil.move(B[x['id_drive']], ruta)
        if not os.path.exists(ruta): falta.append(x); continue
        datos = open(ruta, 'rb').read(); pdf = pypdfium2.PdfDocument(ruta); paginas = len(pdf); pdf.close()
        bien.append({**x, 'archivo': nombre, 'bytes': len(datos), 'paginas': paginas, 'sha256': hashlib.sha256(datos).hexdigest()})
    if bien: guardar(os.path.join(LOTES, f'lote_{lote}_descargados.csv'), bien)
    print(f'lote {lote}: {len(bien)} PDF listos, {sum(x["paginas"] for x in bien)} hojas, {sum(x["bytes"] for x in bien) / 1e6:.1f} MB | faltan {len(falta)}')
    for x in falta: print(x['id_drive'], x['numero'])

if __name__ == '__main__':
    a = sys.argv[1:]
    if len(a) != 2 or a[0] not in ('armar', 'recoger'): raise SystemExit(__doc__)
    {'armar': armar, 'recoger': recoger}[a[0]](a[1])
