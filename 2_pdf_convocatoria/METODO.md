# Cómo lee v1.0

## Las herramientas

| Herramienta | Versión | Qué hace | Licencia |
|---|---|---|---|
| pypdfium2 | 5.15.2 | Convierte cada hoja en imagen a 300 puntos por pulgada y lee el texto interno | Apache 2.0 / BSD |
| pdfplumber | 0.11.11 | Lee el texto interno y las líneas de la tabla | MIT |
| OpenCV | 5.0.0.93 | Ubica los cuadros y mide las casillas | Apache 2.0 |
| img2table | 2.0.0 | Otra vía para ubicar los cuadros | MIT |
| Tesseract, idioma `spa` | 5.4.0 | Lee la imagen de todos los cuadros | Apache 2.0 |
| RapidOCR, con ONNX Runtime 1.29.0 | 3.10.1 | Juez de dudas en los digitales; lector en los escaneados | Apache 2.0 / MIT |
| Haiku | Plan de Claude | Lee la imagen, en su propia sesión | — |
| Sonnet | Plan de Claude | Resuelve lo que nadie cerró, en otra sesión | — |
| NumPy | 2.5.3 | Cálculos | BSD |
| PyTorch | 2.16.0 | Solo para `calificador_rasch.py` | BSD |

Python 3.13, en Windows. `tesseract_directo.py` usa la librería que trae la instalación de Tesseract para Windows, y `medidor.py` los contadores de Windows.

## Quién lee y quién juzga

| | Leen | Juzga las dudas | Juez final |
|---|---|---|---|
| PDF digital | Tesseract y Haiku, más el texto interno | RapidOCR | Sonnet |
| Hoja escaneada | Tesseract, RapidOCR y Haiku | — | Sonnet |

Cada herramienta pertenece a un **origen**: archivo (pdfplumber y pypdfium2), letra (Tesseract y RapidOCR), visión (Haiku y Sonnet) y trazo (OpenCV). Un texto se acepta cuando lo respaldan dos orígenes distintos. Varias herramientas del mismo origen no se confirman entre ellas.

## Los pasos

1. **Abrir.** Cada hoja pasa a imagen y se toma el texto interno. La letra muy clara se lee con realce de contraste.
2. **Ubicar.** Se encuentran los cuadros por cuatro vías y se asignan a su cabecera por posición y por texto. Un título partido entre dos hojas se une.
3. **Separar lo conocido.** Lo impreso del formulario que ya coincide no se manda a Haiku.
4. **Leer.** Cada recorte va limpio: sin líneas de la tabla ni tinta de otros cuadros.
5. **Decidir.** Se comparan las lecturas. Si solo cambian los espacios, no hay duda.
6. **Dudas.** Un juez se llama solo si su voto puede cambiar la decisión. Lo que sigue abierto va a Sonnet.
7. **Cerrar.** El documento entra a la base con el texto final, lo que leyó cada herramienta y cómo se resolvió cada diferencia. Lo que no se resolvió queda como nota.
8. **Aclarar.** Una persona revisa las notas con la imagen de la hoja. Sus respuestas entran como correcciones.

## Los programas de `v1.0/`

| Archivo | Para qué |
|---|---|
| `v1_0.py` | El lector: ubica, lee, decide y cierra |
| `versiones.py` | Cómo escribe cada versión del formulario sus textos impresos (0.0 y 2.0) |
| `tesseract_directo.py` | Tesseract sin encenderlo en cada lectura |
| `descarga.py` | Arma los lotes y recoge los PDF descargados |
| `conductor.py` | Lleva un lote de principio a fin |
| `ejecucion.py` | Historial de ejecuciones. Impide escribir en una si cambió un programa |
| `unir.py` | Pasa cada lote a la base de trabajo, con las correcciones y aclaraciones |
| `visor.py` | Página para ver los resultados junto a la hoja |
| `revision_a_ciegas.py` | Página para que una persona califique un lote |
| `calificador_rasch.py` | Califica a las herramientas después de esa revisión |
| `medicion.py`, `medidor.py`, `sensores.py` | Miden aciertos, consumo y tiempos. Solo observan |
| `reglas_v1_0.json` | Las reglas con que v1.0 quedó congelada |
| `control/` | 10 recortes del formulario que comprueban si el equipo está igual al empezar y al terminar un lote |

Dentro del código v1.0 se identifica con el número 8, y sus carpetas se llaman `combinacion_8`. Es su nombre de desarrollo.

## Instalar

1. Instala Python 3.13, Git y Tesseract 5.4 para Windows en `C:\Program Files\Tesseract-OCR`.
2. Arma la carpeta del proyecto así. El programa busca cada cosa en ese lugar:

   | Carpeta | De dónde sale |
   |---|---|
   | `repo/` | Este repositorio, en la rama `2-pdf-convocatoria` |
   | `combinaciones/` | Copia de los `.py` de `repo/2_pdf_convocatoria/v1.0/` |
   | `paquete/control/` | Copia de `v1.0/control/` |
   | `paquete/lista_completa.csv` | Un PDF por fila, del más reciente al más antiguo, con las columnas `numero`, `enlace`, `hoja`, `fila` e `id_drive`. Sale de la columna D de la hoja de convocatorias |
   | `paquete/lotes/` | La llena `descarga.py` |
   | `tessdata/` | La carpeta `tessdata` de Tesseract, con `spa.traineddata` de 18.256.019 bytes |

3. Crea el entorno de Python e instala las herramientas de la primera tabla, con esas versiones.
4. Abre una ejecución con `python ejecucion.py nueva "motivo"`. Si no hay una anterior de la que herede, copia `reglas_v1_0.json` como `resultados_combinaciones/ejecuciones/FECHA_HORA/combinacion_8/version.json`. Sin ese archivo, v1.0 empieza sin lo que aprendió.
5. Comprueba con `python v1_0.py comprobar`.

Huella SHA-256 de `v1_0.py`: `2de02bc78bd691c4ee531dfa84c0b6f530e70135e727bad5a5a6ed64f697669a`. Si no coincide, el programa se niega a leer.

## Leer un lote

Con N como número del lote y desde `combinaciones/`:

1. `python descarga.py armar N` escribe la lista de sus 200 PDF.
2. Claude los descarga con el conector de Drive, y `python descarga.py recoger N` los comprueba.
3. `python conductor.py N` avanza hasta que hagan falta Haiku o Sonnet. Ahí se detiene y dice qué carpetas faltan y qué modelo le toca a cada una.
4. Claude abre una sesión por carpeta con el encargo de abajo.
5. `python conductor.py N sesiones todas` revisa las sesiones y rechaza las que no cumplieron. Las rechazadas se repiten.
6. Se repite desde el paso 3 hasta que diga que el lote terminó. Al final borra los PDF y pasa todo a la base de trabajo.
7. `python unir.py aclarar` lista lo que quedó por aclarar.

**Encargo de cada sesión**, igual para Haiku y Sonnet. Solo cambian la carpeta y las hojas:

> Carpeta: CARPETA. Lee ahí instruccion.txt y haz exactamente lo que pide. Las hojas son hoja1.png, hoja2.png. Usa solo Read y Write, y solo dentro de esa carpeta. Pide la instrucción y todas las hojas juntas, en tu primer mensaje, y léelas completas antes de responder. Escribe tú la respuesta en respuesta.json, en esa carpeta, y en ese mismo mensaje entrega tu informe final, que es solo la palabra «listo»: no revises ni abras nada después.

`instruccion.txt` la escribe el programa. Su texto está en `v1_0.py`.

## Límites conocidos

- Ningún PDF escaneado real ha pasado por v1.0.
- Conoce las versiones 0.0 y 2.0 del formulario. Otra versión se reconoce por parecido y deja notas.
- Un párrafo de datos personales partido entre dos hojas deja una nota. Es un texto repetido del formulario y no indica que falte un dato.
