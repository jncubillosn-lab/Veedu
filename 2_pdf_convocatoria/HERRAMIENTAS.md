# Herramientas de 2_pdf_convocatoria

**Método en prueba, sin validar.** Lo que producen estos programas no es dato oficial y no se carga a `transcripcion_pdf_convocatoria.sqlite`.

Todas son libres y corren en el equipo, salvo la lectura de visión con Haiku, que usa el plan de Claude.

| Herramienta | Para qué | Licencia |
|---|---|---|
| pypdfium2 | Convertir cada página en imagen (solo lo visible) | Apache 2.0 / BSD |
| OpenCV | Ubicar los cuadros por sus líneas y leer casillas | Apache 2.0 |
| Tesseract, idioma spa | Lectura 1 | Apache 2.0 |
| EasyOCR, modelo latin_g2 | Lectura 2 (descarga sus modelos de GitHub la primera vez) | Apache 2.0 |
| Haiku | Lectura 3, por hojas de recortes numerados | Plan de Claude |
| SQLite | Base de datos (esqueleto_base_datos.sql) | Dominio público |

## Orden de uso
1. `python lectura.py ocr    DOCUMENTO.pdf salida`
2. `python lectura.py hojas  DOCUMENTO.pdf salida`
3. En el chat, Haiku lee las hojas y escribe `salida/haiku_crudo.json` (clave = número del recorte). No recibe textos conocidos.
4. `python lectura.py cargar DOCUMENTO.pdf salida`

## Reglas de lectura
- Solo vale lo que se ve en la página. La capa de texto del PDF no se usa.
- Calibración: cada OCR prueba varios ajustes de imagen y se elige con los textos de calibración. En empate se usa la imagen sin alterar.
- Un cuadro se transcribe cuando al menos dos lecturas coinciden. Si ninguna coincide, queda pendiente.
- Casillas: cada OCR usa un detector distinto (tinta interior y diagonales); Haiku las lee por su cuenta.
- Toda tinta dentro de una tabla debe caer en algún cuadro; si no, el documento se detiene.

## Límites
- Los recortes se basan en el formato U.FT.05.007.013 versión 2.0.
- Probado con un solo documento (2026-C2451).
