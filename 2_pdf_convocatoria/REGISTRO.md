# Registro del trabajo real

Resultados, decisiones y novedades desde el lote 4. El desarrollo (lotes 1 a 3 y lo que se descartó) está en el registro completo, que se conserva en el equipo de trabajo. Los números N- son los de ese registro.

## Lotes 4, 5 y 6

1 de enero de 2027 · 600 PDF, de 2026-C2451 a 2026-C1852.

| | Lote 4 | Lote 5 | Lote 6 | Los tres |
|---|---|---|---|---|
| PDF | 200 | 200 | 200 | 600 |
| Hojas | 710 | 650 | 679 | 2.039 |
| PDF sin leer o sin cerrar | 0 | 0 | 0 | 0 |
| Cuadros que quedaron por aclarar | 37 | 29 | 30 | 96 |
| PDF con algo por aclarar | 21 | 9 | 20 | 50 |
| De principio a fin | 04:36 a 05:18 | 05:21 a 06:04 | 06:07 a 06:54 | 2 h 18 min |
| Lecturas de Haiku rechazadas y repetidas | 1 de 201 | 4 de 204 | 2 de 202 | 7 de 607 |
| Sesiones de Sonnet | 10 | 6 | 13 | 29 |
| Millones de tokens | 38,8 | 38,3 | 38,9 | 116,0 |

- **Escaneados:** ninguno en los 600.
- **Números repetidos:** 2026-C2324, 2026-C2196 y 2026-C2208 traen dos PDF cada uno. Se guardan los dos.
- **Lo que esto no prueba:** que no haya PDF sin leer no mide los errores. Nadie ha calificado estos lotes.

### Cómo se aclaró lo pendiente

Una persona revisó los 50 PDF con la imagen de cada hoja. Se cerraron las 96 notas, con 29 correcciones en 26 PDF.

| Caso | PDF | Correcciones | Novedad |
|---|---|---|---|
| Fecha de cierre vacía (17.1) | 15 | 15 | N-53 |
| Fecha límite de publicación de resultados vacía (22.1) | 2 | 2 | N-53 |
| Casillas de 2026-C2185 (6.2, 6.5, 11.2 y 11.3) | 1 | 4 | N-54 |
| Signo que no está en la hoja (4.1) | 8 | 8 | N-56 |
| Sin cambio de texto: 2026-C1999 y los párrafos de datos personales | 24 | 0 | N-55, N-56 |

El valor corregido está en la tabla `correcciones`. En `transcripcion` sigue lo que salió de la lectura.

## Último ajuste de v1.0

Las correcciones de arriba arreglan la base. Este ajuste arregla la causa en el programa.

| Novedad | Causa | Cambio |
|---|---|---|
| N-53, fechas vacías | El título estaba partido entre dos hojas y el programa no unía las partes: la segunda, "convocatoria", se parece a "Número de Convocatoria" | Se unen si juntas dicen una cabecera y ninguna de las dos la dice sola |
| N-54, casillas corridas | La tabla traía una columna vacía de más | Los cuadros vacíos se apartan solo si así queda una casilla por opción. Queda un aviso |
| N-56, signo al final | En el recorte entraba un pedacito de la línea de la tabla | Lo que asoma al otro lado de la línea, sin letra encima, no entra en el recorte |

Se comprobó con las hojas y lecturas guardadas: los 17 PDF ponen su fecha donde es, 2026-C2185 da sus dos casillas y el pedacito desaparece en los ocho. Entre 680 lecturas de PDF, el cambio de las fechas solo modifica esas 17. **Falta verlo con PDF reales,** en el lote 7.

## Decisiones vigentes

| Fecha | Decisión |
|---|---|
| 30-dic-2026 | La base absorbe las versiones del formulario: la 0.0, la 2.0 y una posible 1.0. No hay archivos aparte. |
| 31-dic-2026 | La "Fecha de diligenciamiento" de la 0.0 se guarda en la cabecera 2, como fecha de publicación. |
| 31-dic-2026 | La primera garantía es preservar la información. Un cuadro que sigue en otra hoja se guarda como viene. |
| 31-dic-2026 | El desempate es solo para el cuadro que se quedaría vacío teniendo lecturas. |
| 31-dic-2026 | La base cierra siempre. Lo que falte por resolver queda como nota y se aclara después. |
| 31-dic-2026 | El proceso se maneja desde el chat. Que funcione sin él no es un requisito. |
| 31-dic-2026 | La lectura de escaneados se revisa cuando aparezca uno. |
| 1-ene-2027 | El método es Haiku como lector y Sonnet para las dudas. Se llama v1.0. |
| 1-ene-2027 | Lotes de prueba: 1 a 3, de 20 PDF. Lotes de trabajo: del 4 en adelante, de 200 PDF, con un máximo de 250 descargados. |
| 1-ene-2027 | El trabajo real tiene su propia base, separada de la de desarrollo. |
| 1-ene-2027 | Lo empezado del lote 7 se descartó. El lote 7 se hará completo. |
| 1-ene-2027 | Último ajuste permitido a v1.0, y queda congelada (reglas versión 2). El párrafo de datos personales no se optimiza. |

## Novedades abiertas

| N.º | Novedad | Qué hay que saber |
|---|---|---|
| N-18 | No ha aparecido un PDF escaneado | Ese camino no se ha probado con uno real |
| N-36 | Las sesiones de lectura reciben copia de los últimos mensajes del chat | En el chat no se escriben textos de los PDF del lote que corre |
| N-42 | La página de calificación repite textos del formulario y trae pocos puntos de conflicto | Una calificación con esa página dice poco de los datos difíciles |
| N-48 | A veces una adenda ocupa el lugar del dato | La transcripción está bien: eso dice el PDF. Quien busque un número puede encontrar una frase |
| N-49 | Las diferencias importantes se pierden entre miles de anotaciones sin valor | Para revisar, sirve la lista de `unir.py aclarar` |
| N-55 | Un párrafo de datos personales partido entre dos hojas deja una nota | No se corrige, por decisión. No indica pérdida de datos |
| N-57 | El visor tarda más con cada lote de una misma ejecución | Solo afecta el tiempo |
| N-58 | El encabezado del visor dice el motivo de la ejecución, no el lote que corre | El avance sí es del lote que corre |
| N-59 | El visor muestra cifras del último lote cerrado mientras corre otro | Los datos guardados no cambian |
