# Reglas del proyecto

## Forma de trabajo

- No tomar iniciativa en nada. Sin un requerimiento directo, no se hace.
- Pedir, planear o comentar una intención no es una orden para ejecutar. Primero se consulta o valida.

## Objetivo

El proceso extrae y ordena la información de las convocatorias, siempre con el texto original que respalda cada dato.

## Reglas

- Un solo modelo de IA: Haiku. Ningún otro modelo interviene.
- Un solo extractor de PDF: pdfplumber.
- Tres fuentes: la tabla general, el PDF de convocatoria y el PDF de resultados.
- Orden: de la convocatoria más reciente a la más antigua.
- Lotes de 25: cada lote se cierra y se añade a la base antes de seguir.
- Sin juicios: se registra lo escrito. No se evalúa a aspirantes ni se destacan casos.

## Espacios de trabajo

1. `1_tabla/`
2. `2_pdf_convocatoria/`
3. `3_pdf_resultados/`
4. `4_base_transcripcion/`
5. `5_base_optimizada/`
