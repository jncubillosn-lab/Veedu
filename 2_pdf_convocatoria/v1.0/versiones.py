"""Lo que cambia entre versiones del formulario U.FT.05.007.013. Lo usan las tres combinaciones; la base no se toca.

Dice cómo escribe otra versión un texto impreso que en la base está con la redacción de la 2.0. Nunca dice qué dato trae un documento.
La 0.0 salió de los 12 documentos del lote 1 que la usan: los 12 traen los mismos textos. Para una versión nueva basta con agregar aquí su redacción;
mientras tanto, las cabeceras se reconocen por parecido y un texto impreso distinto se anota sin frenar el cierre si dos orígenes lo leyeron igual.
"""
CABECERAS = {                                         # otras formas de escribir cada cabecera de la base
    1: ['Número de Convocatoria'],
    2: ['Fecha de diligenciamiento'],                 # en 2024 ocupa el mismo lugar y trae el mismo dato: día, mes y año
    3: ['Nombre de la dependencia'],
    4: ['Nombre de la convocatoria,-proyecto o Proceso'],      # el guion se ve en la hoja aunque el archivo no lo traiga
    6: ['Tipo de convocatoria'],
    8: ['Requisitos generales (Acuerdo CSU 024/2022 Art. 2)'],
    11: ['Modalidad de las actividades a realizar'],
    16: ['Términos para la presentación de documentos y selección'],
    18: ['Documentos Obligatorios'],
    22: ['Fecha de Publicación de Resultados'],
}
DENTRO = {3: ['Nombre del área (Opcional)']}          # cabeceras sin lugar propio en la base: su cuadro va como uno más de esta
TEXTOS = {                                            # otros textos impresos
    'Opción 6.1': ['Apoyo Académico'],
    'Encabezado': ['Macroproceso: Formación\nGestión Administrativa de Apoyo a la Formación\nFormato convocatoria estudiantes auxiliares'],
    'Pie de página': ['Código: U.FT.05.007.013 Versión: 0.0'],
    'Texto impreso 8': ["""a. Tener la calidad de estudiante de la Universidad Nacional de Colombia.
b. Si las actividades a desarrollar están relacionadas con docencia, el estudiante deberá
tener un Promedio Aritmético Ponderado Acumulado P.A.P.A. igual o superior a 3.5.
para estudiantes de pregrado, e igual o superior a 4.0 para estudiantes de posgrado.
c. Si las actividades a desarrollar están relacionadas con investigación, extensión,
bienestar universitario o de gestión administrativa el estudiante deberá tener un
Promedio Aritmético Ponderado Acumulado P.A.P.A. igual o superior a 3.0. para
estudiantes de pregrado, e igual o superior a 4.0 para estudiantes de posgrado.
d. No ostentar la calidad de monitor académico o becario, salvo para aquellos
estudiantes que obtuvieron la beca de posgrado por la distinción de Grado de Honor de
la Universidad Nacional de Colombia.
e. No tener calidad de funcionario público (administrativo o docente de planta) de la
Universidad Nacional de Colombia.
f. Durante el periodo lectivo el Estudiante Auxiliar debe mantener la calidad de
estudiante e inscrita al menos la carga mínima exigida por el Estatuto Estudiantil.
g. No haber tenido sanciones disciplinarias.
Para los estudiantes de posgrado que se encuentren matriculados en el primer periodo
académico de un programa de posgrado cumplir una de las siguientes condiciones, de
acuerdo con el tipo de admisión, así:
1. Admisión regular. Se privilegia a los que hayan obtenido los mayores puntajes de
admisión.
2. Haber sido admitido por admisión automática, según el literal c del artículo 57 del
Acuerdo 008 de 2008 del Consejo Superior Universitario - Estatuto Estudiantil en sus
disposiciones académicas.
3. Admisión mediante tránsito entre programas de posgrado, tener un promedio
académico igual o superior a 4.0 en el programa de posgrado desde el cual se aprobó el
tránsito.
Nota: El estudiante que se postule a la convocatoria, manifiesta conocer la
normatividad relacionada con la convocatoria y autoriza a la universidad para
realizar las verificaciones pertinentes"""],
}
NO_TRAE = {'0.0': ['Cabecera 15', 'Cabecera 22', 'Datos personales, párrafo 1', 'Datos personales, párrafo 2']}      # lo que esa versión puede no traer
