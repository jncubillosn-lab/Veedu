# Informe: prueba de motores de lectura de PDF por imagen

> **Resultado de pruebas, no oficial.** Compara herramientas sobre una sola muestra. Los dos escaneos son **simulados**: se fabricaron degradando la página digital. Ninguna cifra describe un PDF escaneado real, y ninguna lectura de esta prueba está en la base ni en el repositorio.

Versión corregida el 30 de diciembre de 2026. Las correcciones frente a la primera versión están al final.

## 1. Qué se probó

- **Muestra:** convocatoria 2026-C2451 (3 páginas, formato U.FT.05.007.013 versión 2.0). De sus 72 recortes, 64 contienen texto y son los que se calificaron. Los otros 8 son casillas (cabeceras 6 y 11) y no las lee un OCR sino un detector propio.
- **Tres versiones de la misma muestra:**
  - *Digital:* la página convertida en imagen a 300 puntos por pulgada.
  - *Escaneo bueno simulado:* 200 puntos por pulgada, desenfoque leve, ruido y compresión JPEG de calidad 70.
  - *Escaneo malo simulado:* 130 puntos por pulgada, más desenfoque, más ruido y JPEG de calidad 40.
- **Calificación:** el recorte cuenta como acierto solo si el texto es exacto, ignorando únicamente saltos de línea y espacios repetidos. La referencia es la capa de texto del PDF, usada solo para calificar.
- **Supuesto que simplifica la prueba:** los recortes se ubicaron en la página digital y se aplicaron a las versiones degradadas. Por eso no se midió si la detección de cuadros funciona en un escaneo, ni qué pasa con una página inclinada.
- **Tiempos:** en el entorno del chat, con 2 núcleos y sin tarjeta gráfica. Solo cuentan la lectura de los 64 recortes.

## 2. Resultados

| Motor | Digital | Escaneo bueno simulado | Escaneo malo simulado | Segundos (digital) |
|---|---|---|---|---|
| Tesseract 5.3.4, español | 60 de 64 | 60 de 64 | 34 de 64 | 6,6 |
| RapidOCR 3.10.1 (modelos PP-OCRv6) | 57 | 51 | 34 | 127,8 |
| CuneiForm 1.1.0, español | 48 | 6 | 0 | 2,8 |
| EasyOCR 1.7.2, latin_g2 | 43 | 40 | 4 | 42,8 |
| Calamari 2.3.1, modelo uw3-modern-english | 34 | 32 | 5 | 33,7 |
| Ocrad 0.28 | 30 | 4 | 0 | 0,2 |
| GOCR 0.52 | 27 | 11 | 0 | 0,8 |
| OnnxTR 0.10.0, parseq | 21 | 22 | 10 | 86,9 |
| OnnxTR 0.10.0, crnn_vgg16_bn | 21 | 21 | 8 | 63,4 |
| RapidOCR 1.2.3 (anterior) | 15 | 21 | 7 | 36,7 |

Recortes que acierta al menos un motor: 62 en digital, 63 en escaneo bueno y 38 en escaneo malo.

### Aciertos por tipo de texto, versión digital

| Motor | Cabeceras y opciones (32) | Números y fechas (11) | Texto corto (7) | Texto largo (10) | Correos y enlaces (4) |
|---|---|---|---|---|---|
| Tesseract | 32 | 11 | 7 | 9 | 1 |
| RapidOCR 3.10.1 | 30 | 10 | 5 | 9 | 3 |
| CuneiForm | 31 | 7 | 4 | 6 | 0 |
| EasyOCR | 30 | 7 | 5 | 1 | 0 |
| Calamari | 20 | 10 | 4 | 0 | 0 |
| GOCR | 20 | 6 | 1 | 0 | 0 |
| Ocrad | 23 | 6 | 1 | 0 | 0 |
| OnnxTR, parseq | 12 | 6 | 3 | 0 | 0 |
| OnnxTR, crnn_vgg16_bn | 12 | 6 | 3 | 0 | 0 |
| RapidOCR 1.2.3 | 9 | 5 | 1 | 0 | 0 |

### Lo que dice cada motor
- **Tesseract** es el más preciso y rápido del conjunto. Su punto débil son los correos y enlaces.
- **RapidOCR 3.10.1** es el que mejor lee correos y enlaces (3 de 4 en digital y en escaneo bueno) e iguala a Tesseract en el escaneo malo. Es unas 19 veces más lento.
- **CuneiForm** sirve en páginas limpias y deja de servir con ruido.
- **EasyOCR**, que hoy es la segunda lectura, queda por debajo de Tesseract y de RapidOCR 3.10.1 en las tres versiones.
- **OnnxTR** no puede leer á, í, ó, ú ni ñ: sus modelos no tienen esas letras.
- **Calamari** se probó con un modelo entrenado en inglés.

## 3. Coincidencia entre dos motores

| Pareja | Versión | Coinciden | De ellos, correctos | Quedan sin acuerdo |
|---|---|---|---|---|
| Tesseract y RapidOCR 3.10.1 | Digital | 55 | 55 | 9 |
| Tesseract y RapidOCR 3.10.1 | Escaneo bueno simulado | 48 | 48 | 16 |
| Tesseract y RapidOCR 3.10.1 | Escaneo malo simulado | 30 | 30 | 34 |
| Tesseract y EasyOCR | Digital | 43 | 43 | 21 |
| Tesseract y EasyOCR | Escaneo bueno simulado | 39 | 39 | 25 |
| Tesseract y EasyOCR | Escaneo malo simulado | 3 | 3 | 61 |
| Tesseract y CuneiForm | Digital | 48 | 48 | 16 |
| Tesseract y CuneiForm | Escaneo bueno simulado | 6 | 6 | 58 |
| Tesseract y CuneiForm | Escaneo malo simulado | 0 | 0 | 64 |

En estas tres parejas no hubo ningún acuerdo equivocado. Es un solo documento: apoya la idea, no la demuestra. Las dos variantes de OnnxTR sí coinciden en errores (21 veces en escaneo bueno y 24 en escaneo malo), porque comparten la misma carencia de letras. Tesseract y OnnxTR parseq coincidieron en un error en escaneo malo.

## 4. Efecto en el consumo de Haiku

Medido en la prueba del método, con Haiku ejecutado como agente auxiliar del chat:

| Llamada | Recortes | Tokens |
|---|---|---|
| Documento completo | 72 en 6 hojas | 91.577 |
| Relectura | 2 | 74.664 |

La relectura de 2 recortes costó el 82 % de lo que costó leer los 72. Casi todo el gasto es el arranque de cada llamada, no la lectura.

| Herramienta | Efecto en el consumo |
|---|---|
| Todos los motores de OCR | No gastan tokens: corren en el equipo |
| Tesseract con RapidOCR 3.10.1 | Es la pareja que menos recortes le deja a Haiku: 9, 16 y 34 de 64 |
| Tesseract con EasyOCR | Le deja 21, 25 y 61 de 64 |
| Tesseract con CuneiForm | Le deja 16, 58 y 64 de 64 |
| Llamar a Haiku una vez por documento con pocos recortes | Casi no ahorra, por el costo fijo de arranque |
| Juntar en una sola llamada los recortes dudosos de muchos documentos | Es donde estaría el ahorro. Es una deducción de las dos cifras de arriba; no se ha medido |

## 5. Proyección de tiempo para 7.659 PDF

Es una extrapolación de un solo documento, con lectura continua en 2 núcleos y sin contar descarga ni conversión de páginas.

| Motor | Tiempo |
|---|---|
| CuneiForm | 6 horas |
| Tesseract | 14 horas |
| EasyOCR | 3,8 días |
| RapidOCR 3.10.1 | 11,3 días |

## 6. Motores disponibles que no se han probado

| Motor | Estado |
|---|---|
| PaddleOCR-VL (0,9 mil millones de parámetros) | Apache 2.0. Javier ordenó correrlo. En el chat se instaló el programa PaddleOCR 3.4.1, pero sus pesos están en servidores bloqueados allí |
| GLM-OCR (0,9 mil millones) | MIT; su análisis de página usa PP-DocLayoutV3, Apache 2.0. Javier ordenó correrlo. La instalación se interrumpió y no quedó instalado |
| DeepSeek-OCR (3 mil millones) | MIT. Por tamaño, poco viable en el equipo de Javier |
| Surya 2 (650 millones) | Código Apache 2.0. Pesos con licencia Open RAIL-M modificada: gratis para investigación, uso personal y empresas nacientes con menos de 5 millones de dólares de ingresos o financiación |
| Kraken 7.3 | Se instaló, pero su modelo está en Zenodo, bloqueado en el chat. Su documentación solo menciona Linux y macOS |

La tarjeta GTX 650 Ti de 2 GB no sirve para estos modelos, así que correrían en el procesador. Su velocidad ahí no se ha medido.

## 7. Qué no se ha verificado
- Ningún escaneo real.
- Haiku sobre las versiones degradadas: solo ha leído la muestra digital.
- Detección de cuadros en páginas escaneadas o inclinadas.
- Documentos distintos de 2026-C2451.
- Funcionamiento en Windows.

## 8. Correcciones frente a la primera versión
1. Decía que Surya, PaddleOCR-VL, GLM-OCR y DeepSeek-OCR incumplían la regla de un solo modelo. Es falso: esa regla se refiere a los modelos de Claude.
2. Decía que no se habían medido los tokens de Haiku. Sí estaban medidos en la prueba del método.
3. Decía que RapidOCR 3.10.1 leía las 32 cabeceras y opciones en digital. Lee 30.
4. Describía mal los 8 recortes no calificados: son casillas.
5. Decía que Calamari usó el modelo 1.0. Usó el de la entrega 2.1 de `calamari_models`.
6. No aclaraba que los recortes de las versiones degradadas se ubicaron con la página digital.
