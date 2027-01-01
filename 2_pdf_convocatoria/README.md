# Transcripción del PDF de convocatoria

Este espacio toma el PDF de publicación de cada convocatoria de Estudiantes Auxiliares de la Universidad Nacional de Colombia, Sede Bogotá, y guarda en una base SQLite lo que dice cada cuadro del formulario, palabra por palabra. Normalizar, interpretar o cruzar esos datos es otro trabajo.

## Estado al 1 de enero de 2027

- **Programa:** v1.0, congelado. Es el estándar del trabajo.
- **Trabajo hecho:** lotes 4, 5 y 6, con 600 PDF, de 2026-C2451 a 2026-C1852. Los 600 están cerrados y no queda nada por aclarar.
- **Sigue:** el lote 7, cuando se ordene. La lista completa tiene 7.660 PDF.
- **Sin comprobar:** ninguna persona ha calificado los 600 PDF uno por uno; se revisaron los 50 que dejaron notas. Tampoco ha aparecido un PDF escaneado real.

## Qué hay aquí

| Archivo | Contenido |
|---|---|
| `CLAUDE.md` | Normas vigentes de este espacio |
| `METODO.md` | Cómo lee v1.0, herramientas, instalación y uso |
| `BASE_DE_DATOS.md` | El formulario y la estructura de la base |
| `REGISTRO.md` | Resultados del trabajo real, decisiones y novedades abiertas |
| `v1.0/` | El programa, las reglas con que quedó congelado y los 10 recortes de control |
| `esqueleto_base_datos.sql` | La estructura que crea la base |
| `transcripcion_pdf_convocatoria.sqlite` | La base vacía, creada con esa estructura |
| `pruebas/pruebas_base_datos.py` | 48 pruebas de la estructura. Corren en memoria, con datos inventados |

## Qué no está

- **La base con las convocatorias leídas, las lecturas y las imágenes:** traen nombres, correos y teléfonos, y este repositorio es público.
- **Los PDF y las listas de los lotes:** están en el equipo de trabajo.
- **Lo que se probó y se descartó:** queda en el historial de Git y en el equipo.
