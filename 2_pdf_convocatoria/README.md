# Extractor de información del PDF de publicación de convocatoria

## Entrada

PDF de publicación de cada convocatoria.

## Salida

Transcripción literal de cada cuadro del formato en una base de datos SQLite, con el texto original que respalda cada dato.

## Estado

- `transcripcion_pdf_convocatoria.sqlite`: la única base de este espacio. Guarda la transcripción literal del PDF de convocatoria. Estructura cerrada, **sin datos**. Es independiente de `1_tabla/db/convocatorias.sqlite`.
- Método de lectura: en prueba. Ningún proceso está validado, así que nada entra todavía a la base.

## Por dónde empezar

`DOCUMENTO_DE_MIGRACION.md`: contexto general del proyecto, fin, normas, decisiones vigentes, fuentes, base de datos, método, resultados y trabajo que sigue. La arquitectura de la base está en su sección 6. Las instrucciones para preparar las herramientas y correr las pruebas de rendimiento están en su sección 14. Su sección 13 lista todos los archivos.

## Reglas

Las de `DOCUMENTO_DE_MIGRACION.md`, sección 2. Donde difieran del `CLAUDE.md` de la raíz, mandan en este espacio.
