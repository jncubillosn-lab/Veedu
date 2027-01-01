import sqlite3, os
S=open(os.path.join(os.path.dirname(os.path.abspath(__file__)),'..','esqueleto_base_datos.sql'),encoding='utf-8').read()
L=S[S.index('WITH RECURSIVE'):]; OPEN=L[:L.index(';')+1]
W=L[L.index('INSERT INTO transcripcion (archivo, numero_cabecera, cabecera, numero_cuadro, contenido'):]; W=W[:W.index(';')+1]
M=('a','b','c'); ok=[];bad=[]
def check(n,c): (ok if c else bad).append(n)
def db():
    c=sqlite3.connect(':memory:',isolation_level=None); c.executescript(S); return c
def no(c,sql,p=()):
    try: c.execute(sql,p); return None
    except sqlite3.DatabaseError as e: return str(e)
def v(c,q,p=()): return c.execute(q,p).fetchone()[0]
def doc(c,a): c.execute("INSERT INTO documentos (archivo) VALUES (?)",(a,)); c.execute(OPEN,{'archivo':a})
def lec(c,a,m,pos,cab,cu,txt,est='leido'):
    c.execute("INSERT INTO lecturas (archivo,metodo,numero_cabecera_posicion,cabecera_leida,numero_cuadro,texto,estado_lectura) VALUES (?,?,?,?,?,?,?)",(a,m,pos,cab,cu,txt,est))
def fill(c,a,methods=M,alter=None):
    rows=c.execute("SELECT numero_cabecera,cabecera,numero_cuadro FROM transcripcion WHERE archivo=? ORDER BY 1,3",(a,)).fetchall()
    for m in methods:
        for n,cab,cu in rows:
            pos,h=(n,cab)
            if alter: pos,h=alter(m,n,pos,h)
            lec(c,a,m,pos,h,cu,f'v{n}.{cu}')
    for n,cab,cu in rows:
        c.execute(W,{'archivo':a,'numero_cabecera':n,'numero_cuadro':cu,'contenido':f'v{n}.{cu}','estado':'leido'})
    for m in methods:
        c.execute("INSERT INTO validaciones SELECT ?,?,referencia,texto FROM textos_conocidos",(a,m))
close="UPDATE documentos SET estado='cerrado' WHERE archivo=?"
state=lambda c,a: v(c,"SELECT estado FROM documentos WHERE archivo=?",(a,))

c=db(); check('37 textos conocidos',v(c,"SELECT COUNT(*) FROM textos_conocidos")==37)
doc(c,'D'); check('31 espacios',v(c,"SELECT COUNT(*) FROM transcripcion")==31); fill(c,'D')
check('cierra completo',no(c,close,('D',)) is None and v(c,"SELECT COUNT(*) FROM incidencias")==0)
# cerrado
check('cerrado: lectura',no(c,"INSERT INTO lecturas (archivo,metodo,cabecera_leida,numero_cuadro,texto,estado_lectura) VALUES ('D','d','x',1,'x','leido')")=='documento cerrado')
check('cerrado: cuadro nuevo',no(c,W,{'archivo':'D','numero_cabecera':9,'numero_cuadro':2,'contenido':'x','estado':'leido'})=='documento cerrado')
check('cerrado: cambio',no(c,"UPDATE transcripcion SET contenido='x' WHERE archivo='D' AND numero_cabecera=1") is not None)
check('cerrado: validacion',no(c,"UPDATE validaciones SET texto_leido='x' WHERE archivo='D'")=='documento cerrado')
check('cerrado: borrar validacion',no(c,"DELETE FROM validaciones WHERE archivo='D'")=='documento cerrado')
check('cerrado: reabrir',no(c,"UPDATE documentos SET estado='en_proceso' WHERE archivo='D'")=='un documento cerrado no se reabre')
# texto armado con partes de varias lecturas
def armado(lecturas,final):
    c=db(); doc(c,'D'); rows=c.execute("SELECT numero_cabecera,cabecera,numero_cuadro FROM transcripcion WHERE archivo='D'").fetchall()
    for m,x in lecturas.items():
        for n,cab,cu in rows: lec(c,'D',m,n,cab,cu,x if n==4 else f'v{n}.{cu}')
        c.execute("INSERT INTO validaciones SELECT 'D',?,referencia,texto FROM textos_conocidos",(m,))
    for n,cab,cu in rows: c.execute(W,{'archivo':'D','numero_cabecera':n,'numero_cuadro':cu,'contenido':final if n==4 else f'v{n}.{cu}','estado':'leido'})
    c.execute("UPDATE incidencias SET resuelta=1, resolucion='x'"); return no(c,close,('D',))
sin='hay texto transcrito que ningun metodo leyo'
R={'a':'Apoyo "a" la gestion de 2026 datos','b':'Apoyo "a" la gestión de 2O26 datos','c':'Apoya "a" la gestión de  2026\ndatos'}
check('armado: cada palabra con dos lecturas, cierra',armado(R,'Apoyo "a" la gestión de 2026 datos') is None)
check('armado: palabra de una sola lectura, no cierra',armado(R,'Apoyo "a" la gestión de 2O26 datos y') == sin and armado(R,'Apoya "a" la gestion de 2026 datos') == sin)
check('armado: palabra que nadie leyo, no cierra',armado(R,'Apoyo "a" la gestión de 2027 datos')==sin)
check('armado: palabras en otro orden, no cierra',armado(R,'datos 2026 de gestión la "a" Apoyo')==sin)
check('igual a una lectura completa, cierra',armado(R,R['b']) is None)
# correcciones
cor="INSERT INTO correcciones (archivo,numero_cabecera,numero_cuadro,contenido_corregido,motivo) VALUES ('D',?,1,'nuevo',?)"
check('correccion en cerrado',no(c,cor,(1,'error de lectura')) is None)
check('original intacto',v(c,"SELECT contenido FROM transcripcion WHERE archivo='D' AND numero_cabecera=1")=='v1.1')
check('correccion sin motivo',no(c,cor,(1,'')) is not None)
check('correccion de cuadro inexistente',no(c,cor,(99,'x')) is not None)
check('correccion no se cambia',no(c,"UPDATE correcciones SET motivo='z'") is not None)
check('correccion no se borra',no(c,"DELETE FROM correcciones") is not None)
# cabeceras: redundancia
for who in M:
    c=db(); doc(c,'D'); fill(c,'D',alter=lambda m,n,p,h:(p,'Numero de la Convocatoria') if (m==who and n==1) else (p,h))
    check(f'cabecera mal leida por {who}: no detiene y cierra',state(c,'D')=='en_proceso' and no(c,close,('D',)) is None)
c=db(); doc(c,'D'); fill(c,'D',alter=lambda m,n,p,h:(p,'Numero mal') if n==1 else (p,h))
check('mal leida por los tres: cierra y la nota queda abierta',state(c,'D')=='en_proceso' and no(c,close,('D',)) is None and v(c,"SELECT COUNT(*) FROM incidencias WHERE tipo='cabecera_texto_difiere' AND resuelta=0")>0)
c=db(); doc(c,'D'); fill(c,'D',alter=lambda m,n,p,h:(0,h) if (m=='a' and n==4) else (p,h))
check('sin posicion, texto exacto: cierra',no(c,close,('D',)) is None and v(c,"SELECT COUNT(*) FROM incidencias WHERE tipo='cabecera_sin_posicion'")==1)
c=db(); doc(c,'D'); lec(c,'D','a',0,'Cabecera nueva',1,'dato')
check('desconocida: guarda y detiene',state(c,'D')=='detenido' and v(c,"SELECT detalle FROM incidencias")=='dato')
c=db(); doc(c,'D'); lec(c,'D','a',9,'Actividades a desarrollar',1,'dato')
check('contradictoria: detiene',state(c,'D')=='detenido' and v(c,"SELECT tipo FROM incidencias")=='cabecera_contradictoria')
c=db(); doc(c,'D'); lec(c,'D','a',9,'',1,'uno'); lec(c,'D','a',10,'',1,'dos')
check('dos cabeceras ilegibles no chocan',v(c,"SELECT COUNT(*) FROM lecturas")==2)
# regresiones
c=db(); doc(c,'D'); lec(c,'D','a',1,'Número de la Convocatoria',1,'2026  C\n1'); lec(c,'D','b',1,'Número de la Convocatoria',1,'2026 C 1')
check('solo espacios: sin incidencia',v(c,"SELECT COUNT(*) FROM incidencias")==0)
lec(c,'D','c',1,'Número de la Convocatoria',1,'2026 C1'); check('diferencia real: incidencia',v(c,"SELECT COUNT(*) FROM incidencias WHERE tipo='lecturas_distintas'")==1)
c.execute("INSERT INTO validaciones VALUES ('D','a','Cabecera 2','Fecha de publicacion')"); check('validador',v(c,"SELECT COUNT(*) FROM incidencias WHERE tipo='texto_conocido_difiere'")==1)
c.execute("INSERT INTO validaciones VALUES ('D','a','Cabecera 1','x')"); check('calibracion no crea incidencia',v(c,"SELECT COUNT(*) FROM incidencias WHERE tipo='texto_conocido_difiere'")==1)
w=lambda n,cu,t,e: c.execute(W,{'archivo':'D','numero_cabecera':n,'numero_cuadro':cu,'contenido':t,'estado':e})
w(3,1,'','en_blanco'); check('en blanco sin incidencia',v(c,"SELECT COUNT(*) FROM incidencias WHERE tipo='no_leido'")==0)
w(4,1,'','no_leido'); check('no leido con incidencia',v(c,"SELECT COUNT(*) FROM incidencias WHERE tipo='no_leido'")==1)
w(1,2,'x','leido'); check('cuadro de mas',v(c,"SELECT COUNT(*) FROM incidencias WHERE tipo='cuadro_de_mas'")==1)
check('no sobrescribe',no(c,W,{'archivo':'D','numero_cabecera':1,'numero_cuadro':2,'contenido':'y','estado':'leido'})=='el cuadro ya fue transcrito')
for i in range(1,51): w(9,i,f'p{i}','leido')
check('50 cuadros',v(c,"SELECT COUNT(*) FROM transcripcion WHERE numero_cabecera=9")==50)
# lotes
c=db()
for i in range(1,61): doc(c,f'D{i:02}')
check('26 no se rechaza; lotes 25/25/10',[r[0] for r in c.execute("SELECT COUNT(*) FROM documentos GROUP BY numero_lote ORDER BY numero_lote")]==[25,25,10])
est=lambda a,e: no(c,"UPDATE documentos SET estado=? WHERE archivo=?",(e,a))
check('lote 2 espera al 1',est('D26','en_proceso')=='el lote anterior sigue abierto')
check('no cierra lote con pendientes',no(c,"UPDATE lotes SET estado='cerrado' WHERE numero_lote=1") is not None)
for i in range(1,26): est(f'D{i:02}','detenido')
check('lote 1 se cierra solo con detenidos',v(c,"SELECT estado FROM lotes WHERE numero_lote=1")=='cerrado')
check('tope 25 detenidos',(est('D26','en_proceso') or '').startswith('hay 25'))
check('detenido se puede retomar',est('D01','en_proceso') is None)
check('bajo el tope continua',est('D26','en_proceso') is None)
c=db(); 
for i in range(1,31): doc(c,f'D{i:02}')
for i in range(1,26): doc_i=f'D{i:02}'; c.execute("UPDATE documentos SET estado='detenido' WHERE archivo=?",(doc_i,))
for i in range(26,31): c.execute("UPDATE documentos SET estado='detenido' WHERE archivo=?",(f'D{i:02}',))
check('ultimo lote se cierra a mano',v(c,"SELECT estado FROM lotes WHERE numero_lote=2")=='abierto' and no(c,"UPDATE lotes SET estado='cerrado' WHERE numero_lote=2") is None)
doc(c,'D31'); check('tras cierre manual abre lote 3',v(c,"SELECT numero_lote FROM documentos WHERE archivo='D31'")==3)
# cierre tras cierre de lote, documento completo en lote 2
c=db()
for i in range(1,27): doc(c,f'D{i:02}')
for i in range(1,26): fill(c,f'D{i:02}'); c.execute(close,(f'D{i:02}',))
check('25 cerrados cierran el lote',v(c,"SELECT estado FROM lotes WHERE numero_lote=1")=='cerrado')
fill(c,'D26'); check('documento 26 se procesa y cierra',no(c,close,('D26',)) is None)
print(len(ok),'pasan;',len(bad),'fallan',bad)
