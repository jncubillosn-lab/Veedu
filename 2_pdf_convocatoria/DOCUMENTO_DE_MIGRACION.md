# Documento de migración: espacio `2_pdf_convocatoria`

**Punto de corte:** 30 de diciembre de 2026.
**De:** chat del proyecto "Extractor de información" en claude.ai.
**A:** espacio de trabajo en Claude Code.
**Repositorio:** `https://github.com/jncubillosn-lab/Veedu`, rama `2-pdf-convocatoria`, carpeta `2_pdf_convocatoria/`.

## Cómo usar este documento

Es la referencia para continuar el trabajo sin el chat anterior. Reúne el fin del espacio, las normas, las decisiones vigentes, las fuentes, la base de datos, el método, los resultados y lo que sigue. Los anexos traen el código completo, idéntico al de los archivos del repositorio.

**Qué no se pudo recuperar:** el texto exacto de la instrucción que se le dio a Haiku para leer las hojas en la prueba. Se conservan lo que recibió, lo que respondió y las reglas de esa lectura (sección 7.4), pero la frase literal no quedó guardada en ningún archivo.

## De qué base de datos se habla

En todo este documento, "la base" es **una sola**: la base de transcripción literal del PDF de publicación de convocatoria, archivo `2_pdf_convocatoria/transcripcion_pdf_convocatoria.sqlite`. Tiene una función específica: guardar lo que dice cada PDF de convocatoria, cuadro por cuadro.

No es ninguna de estas:

| Otra base del proyecto | Función | Relación con esta |
|---|---|---|
| `1_tabla/db/convocatorias.sqlite` | Información de la tabla general | Independiente. Solo comparten identificadores |
| La de `3_pdf_resultados/` | PDF de resultados | Es de otro espacio |
| La de `4_base_transcripcion/` | Integrar las transcripciones | Es de otro espacio |
| La de `5_base_optimizada/` | Integrar la base optimizada | Es de otro espacio |
| La carpeta `db/` de la raíz | Esquema del inicio del proyecto | No se usa en este espacio |

## Estado de los datos

| Elemento | Estado |
|---|---|
| Estructura de la base de datos | **Cerrada** |
| Datos en la base | **Ninguno.** No se ha transcrito ninguna convocatoria de forma oficial |
| Método de lectura | **En prueba. Ningún proceso está validado** |
| Pruebas hechas | Sirvieron para desarrollar. Sus lecturas no son datos del proyecto y no están en el repositorio |

Las secciones 8 y 9 resumen resultados de **pruebas**. Hablan de cómo se comportan las herramientas, no de convocatorias, y no deben cargarse a la base.

### Contenido
0. Contexto general del proyecto
1. Fin y alcance de este espacio
2. Normas de cumplimiento obligatorio
3. Decisiones vigentes
4. Fuentes de información
5. Qué se transcribe: el formato base
6. Base de datos de transcripción del PDF de convocatoria
7. Método de lectura
8. Prueba del método con un documento (no oficial)
9. Prueba de motores y consumo de Haiku (no oficial)
10. Estado: qué está hecho, cómo rige hoy cada punto y qué no se ha verificado
11. Trabajo ordenado
12. Cómo arrancar en Claude Code
13. Inventario de archivos
14. Pruebas de rendimiento: preparación y ejecución

Anexo A. Esquema completo de la base de datos
Anexo B. Programas de lectura
Anexo C. Pruebas de la base de datos

---

# 0. Contexto general del proyecto

Esta sección explica el proyecto completo para quien llega sin haber leído los chats. Es contexto: **el trabajo de este espacio sigue siendo solo `2_pdf_convocatoria/`**.

## 0.1 Qué es
Una veeduría de Javier sobre las convocatorias de **Estudiantes Auxiliares** de la Universidad Nacional de Colombia, Sede Bogotá. El proyecto reúne en bases de datos la información que la Universidad publica sobre cada convocatoria, que hoy está repartida entre una hoja de cálculo y miles de PDF.

Principio central: **se extrae y se ordena la información, siempre con el texto original que respalda cada dato.** No se evalúa a aspirantes ni se destacan casos.

## 0.2 Las tres fuentes de cada convocatoria

| Fuente | Qué contiene | Espacio que la extrae |
|---|---|---|
| Tabla general, en Google Sheets, con una hoja de abiertas y otra de cerradas | Una fila por convocatoria: número, tipo, estado, correo del responsable, fechas, facultad que ordena el gasto, programa curricular, nombre y enlaces a los PDF | `1_tabla/` |
| PDF de publicación de convocatoria, enlazado en la tabla | El documento completo: requisitos, perfil, actividades, estímulo, duración, documentación, criterios de evaluación y plazos | **`2_pdf_convocatoria/`** |
| PDF de publicación de resultados, enlazado en la tabla | El resultado del proceso. Puede no existir todavía | `3_pdf_resultados/` |

## 0.3 Los cinco espacios y cómo se conectan

```mermaid
flowchart LR
    T[Tabla general] --> E1[1_tabla]
    C[PDF de convocatoria] --> E2[2_pdf_convocatoria]
    R[PDF de resultados] --> E3[3_pdf_resultados]
    E1 --> E4[4_base_transcripcion]
    E2 --> E4
    E3 --> E4
    E1 --> E5[5_base_optimizada]
    E2 --> E5
    E3 --> E5
```

| Espacio | Recibe | Entrega | Estado al 30 de diciembre de 2026 |
|---|---|---|---|
| `1_tabla/` | Las dos hojas de la tabla general | Su base, con los datos normalizados y una copia original de cada celda | En carga. Iba en el lote 289, en convocatorias de 2024 |
| **`2_pdf_convocatoria/`** | Los PDF de convocatoria | La transcripción literal de cada PDF | Estructura de la base lista y vacía; método en prueba |
| `3_pdf_resultados/` | Los PDF de resultados | La información extraída, con su texto original | Solo tiene su descripción |
| `4_base_transcripcion/` | Las salidas de 1, 2 y 3 | Base integrada con los datos tal como se transcribieron | Solo tiene su descripción |
| `5_base_optimizada/` | Las salidas de 1, 2 y 3 | Base integrada optimizada para el proyecto | Solo tiene su descripción |

Cada espacio lo trabaja un proceso distinto, dentro de su carpeta. Los espacios 4 y 5 usan lo que los otros entreguen.

## 0.4 Qué debe cuidar este espacio para que la integración funcione
- **El número de convocatoria es el punto de unión** entre las tres fuentes. Aquí es la primera parte de `documentos.archivo`; en `1_tabla/` es `convocatorias.numero`.
- **Los números repetidos se tratan distinto.** `1_tabla/` los une en una sola convocatoria y guarda las diferencias. Este espacio conserva un registro por cada PDF. Al integrar, un número puede tener más de un PDF.
- **La transcripción no se normaliza aquí.** `1_tabla/` sí normaliza sus datos y guarda la copia aparte. En este espacio todo es texto literal.
- **La integración no se construye aquí.** No hay cruces con otras bases.

## 0.5 Significado de los términos

| Término | Significado en el proyecto |
|---|---|
| Facultad de una convocatoria | La que **ordena el gasto**. No es la facultad del aspirante |
| Programa curricular | El **perfil de estudiante buscado**. Puede ser de otra carrera, facultad o sede |
| Convocatoria abierta a todos | La que no exige una carrera específica. No es información incompleta |
| Transcripción | Copia literal de lo que dice el documento |
| Normalización | Llevar los datos a un formato único. Es otro trabajo |
| Lote | Grupo de 25 convocatorias que se cierra antes de seguir |

## 0.6 Principios comunes a todos los espacios
1. **Misma rigurosidad en todas las fuentes.** Una menos rigurosa degrada el producto final.
2. **Pensar dos veces para actuar una.** Antes de atacar un problema se piensan el método, la verificación y la integración.
3. **Ninguna convocatoria publicada se rechaza ni se oculta.** Se carga todo lo disponible y validado; lo que falte o no se haya podido transcribir queda señalado. En este espacio, un documento con problemas queda `detenido`, nunca descartado.
4. **De la más reciente a la más antigua,** en lotes de 25.
5. **Sin juicios:** se registra lo escrito.
6. **Se trabaja sobre el archivo actual.** No se buscan cambios posteriores en la tabla; revisar eso sería una labor aparte.

## 0.7 El repositorio
- `https://github.com/jncubillosn-lab/Veedu`. Por ahora es **público**, por decisión de Javier. Todo lo que se sube queda a la vista de cualquiera.
- Debe existir la forma de cerrar el acceso si Javier lo decide, y las bases deben protegerse contra cambios no autorizados.

| Rama | Contenido |
|---|---|
| `main` | Trabajo vigente. `1_tabla/` sube ahí sus lotes |
| `2-pdf-convocatoria` | Este espacio |
| `esqueleto-base-datos` | Inicio del proyecto. Es la que GitHub muestra por defecto, aunque está superada |
| `espacios-de-trabajo` | Configuración inicial de los cinco espacios. Ya está incluida en `main` |

**Documentos de la raíz que están desactualizados:** `README.md`, la carpeta `db/` y `docs/especificacion_base_datos.md` describen la primera versión del proyecto, anterior a los cinco espacios. `CLAUDE.md` es vigente para los demás espacios, con las diferencias de la sección 2.2.

## 0.8 Origen de esta sección

| Contenido | Origen |
|---|---|
| Espacios, entradas y salidas | `README.md` de cada espacio, en `main` |
| Reglas generales | `CLAUDE.md` e instrucciones del proyecto |
| Tratamiento de la tabla y de los números repetidos | `1_tabla/docs/especificacion.md` |
| Veeduría, términos, rigurosidad y condiciones del repositorio | Indicaciones de Javier en los chats |
| Estado de avance | Historial de `main` a las 4:01 a. m. del 30 de diciembre de 2026 |

---

# 1. Fin y alcance de este espacio

## 1.1 Fin
Transcribir de forma **literal, palabra por palabra**, cada PDF de publicación de convocatoria de Estudiantes Auxiliares de la Universidad Nacional de Colombia, Sede Bogotá, y guardarlo en una base de datos estandarizada, ordenado por las cabeceras del propio formato y sin perder información.

El producto es la transcripción. Normalizar, interpretar o cruzar los datos es otro trabajo y no se hace en este espacio.

## 1.2 Lugar dentro del proyecto
Es el segundo de los cinco espacios y extrae la segunda de las tres fuentes. El proyecto completo y su relación con los demás espacios están en la sección 0.

## 1.3 Límites
- Se trabaja solo dentro de `2_pdf_convocatoria/` y en su rama. El detalle está en la sección 1.4.
- La base de este espacio es nueva y propia, independiente de la de `1_tabla/`. Solo comparten identificadores.
- Solo vale lo que se ve en la página. Son PDF de lectura humana: lo que no se ve no es válido.
- Sin costos adicionales al plan de Claude: ninguna API de pago.

## 1.4 Límites en GitHub
Rigen siempre, también durante el trabajo autónomo. Ninguna aprobación general, como "apruebo todo", los levanta: cambiar uno requiere que Javier lo ordene nombrando el archivo, la carpeta o la rama.

| Elemento | Leer | Modificar |
|---|---|---|
| Carpeta `2_pdf_convocatoria/` en la rama `2-pdf-convocatoria` | Sí | Solo con orden directa. Durante las pruebas de la sección 14, no |
| `1_tabla/`, `3_pdf_resultados/`, `4_base_transcripcion/`, `5_base_optimizada/` | Sí | **No** |
| Archivos de la raíz: `CLAUDE.md`, `README.md`, `.gitignore`, `db/`, `docs/`, `.github/` | Sí | **No** |
| Ramas `main`, `espacios-de-trabajo` y `esqueleto-base-datos` | Sí | **No** |
| Otros repositorios de Javier | No | **No** |

**Está prohibido**
1. Crear, editar, mover, renombrar o borrar archivos fuera de `2_pdf_convocatoria/`.
2. Subir cambios a una rama distinta de `2-pdf-convocatoria`.
3. Unir ramas, o abrir, cerrar o aprobar solicitudes de cambio.
4. Reescribir o borrar historial, forzar una subida, y borrar o renombrar ramas.
5. Cambiar la configuración del repositorio: visibilidad, accesos, rama por defecto, automatizaciones y bloqueos.
6. Ejecutar los programas de otros espacios que escriben en sus bases.

**Comprobación obligatoria antes de cada subida.** Se ejecuta en Git Bash, que se instala con Git para Windows. Este comando lista lo que se tocó fuera de la carpeta. Debe responder `Dentro del alcance`:

```bash
git fetch origin
{ git log --name-only --format= origin/main..HEAD; git diff --name-only HEAD; git ls-files --others --exclude-standard --full-name "$(git rev-parse --show-toplevel)"; } | grep . | grep -v '^2_pdf_convocatoria/' || echo "Dentro del alcance"
```

Si aparece cualquier archivo, **no se sube nada**: se detiene y se informa a Javier cuál es y cómo llegó ahí.

---

# 2. Normas de cumplimiento obligatorio

Son las instrucciones vigentes del proyecto en claude.ai, copiadas literalmente.

> NO TOMAS INICIATIVA EN NADA, SI NO SE TIENE EL REQUERIMIENTO DIRECTO NO SE HACE.
>
> PEDIR PLANEAR O COMENTAR UNA INTENCION NO ES UNA ORDEN A EJECUTAR LO QUE QUIERAS SIN CONSUNTAR O VALIDAR PRIMERO
>
> **1. Objetivo y reglas**
>
> El proceso extrae y ordena la información de las convocatorias, siempre con el texto original que respalda cada dato.
>
> Un solo modelo de lenguaje o visión: Haiku, con su consumo de tokens limitado por lote. Se permiten herramientas libres y locales de extracción, OCR y comparación, documentadas en el espacio que las usa.
>
> • Tres fuentes: la tabla general, el PDF de convocatoria y el PDF de resultados.
> • Orden: de la convocatoria más reciente a la más antigua.
> • Lotes de 25: cada lote se cierra y se añade a la base antes de seguir.
> • Sin juicios: se registra lo escrito. No se evalúa a aspirantes ni se destacan casos.
>
> **Normas de cumplimiento obligatorio**
>
> **1. Órdenes**
>
> 1.1. Sin una orden directa no se ejecuta, no se crea y no se modifica nada. Planear, comentar o preguntar no es una orden.
> 1.2. Se trabaja solo en `2_pdf_convocatoria/`.
> 1.3. Se hace exactamente lo pedido. No se agregan tablas, columnas, metadatos, etapas ni herramientas que no se pidieron. Si algo parece necesario, se propone aparte y se espera aprobación.
>
> **2. Decisiones y correcciones**
>
> 2.1. Toda corrección o decisión aprobada es obligatoria en esa respuesta y en todos los entregables posteriores.
> 2.2. Cada entregable parte de las decisiones vigentes, nunca de una versión anterior ya corregida.
> 2.3. Lo ya decidido no se vuelve a preguntar ni se cambia. Si una orden nueva contradice una decisión anterior, se señala antes de actuar.
>
> **3. Entregas completas**
>
> 3.1. Prohibido resumir, recortar o abreviar un entregable, salvo que se pida.
> 3.2. Prohibido reemplazar partes con "...", "etc.", "igual que antes" o ejemplos en lugar del total.
> 3.3. Si el contenido no cabe en el chat, se entrega completo en un archivo y se dice qué está solo en el archivo.
> 3.4. Si algo queda incompleto, se declara al inicio: qué falta y por qué.
>
> **4. Preservación de la información**
>
> 4.1. La transcripción es literal. No se normaliza, corrige, traduce, completa ni interpreta. Todo dato es texto.
> 4.2. El formato base manda: no se elimina ni se fusiona ninguna cabecera o cuadro.
> 4.3. Las cabeceras variables no tienen tope de cuadros. Nunca se sobrescribe.
> 4.4. Nada se descarta en silencio. Lo que no encaje en la estructura detiene ese documento, se reporta y se consulta.
> 4.5. Lo que no se pueda leer se marca como no leído. No se inventa.
>
> **5. Supuestos y dudas**
>
> 5.1. Ningún supuesto queda oculto: se declara antes de usarlo.
> 5.2. Si la duda puede alterar o hacer perder información, se pregunta antes de avanzar.
>
> **6. Verificación antes de entregar**
>
> 6.1. El entregable se compara punto por punto contra las decisiones vigentes.
> 6.2. Se prueban los casos que podrían hacer perder información, no solo los conteos.
> 6.3. Se informa qué se verificó, qué no se verificó y qué incumple todavía.
>
> **7. Errores**
>
> 7.1. Sin disculpas. Se dice qué falló, qué quedó afectado y cómo se corrige.
> 7.2. Corregir un punto no autoriza a cambiar los demás.

## 2.1 Precisiones que Javier dio en el chat
- **Lo que no está dicho no está ordenado.** No se llena, no se interpreta como tarea y no se deja planteado como duda. Se deja como está y se sigue con lo ordenado.
- **Las instrucciones no se sobrepasan.** Un vacío en este documento no autoriza a actuar.
- **"Un solo modelo" se refiere a Claude.** El único modelo de Claude que interviene es Haiku. Las tecnologías de otros desarrolladores que sean gratuitas y corran localmente están permitidas, aunque sean modelos de visión.
- **No complicar con escenarios imaginarios.** Es una transcripción: lo importante es que se preserve la información.
- **No llamar fallo a lo que aún no existe.** Al revisar, se separan los fallos de lo ya construido del trabajo por hacer.
- **Un fallo se presenta con su solución,** no solo enumerado.
- **Acciones amplias o destructivas** sobre la base o el repositorio (reconstruir desde cero, borrar, sobrescribir, revertir commits) requieren autorización expresa.
- **Lo incompleto no se valida.** Si falta algo, la respuesta es "no", no "sí, pero".
- **Trato:** de tú.

## 2.2 Diferencia con el `CLAUDE.md` del repositorio
Claude Code lee automáticamente el `CLAUDE.md` de la raíz, que tiene una versión anterior de las reglas:

| Tema | `CLAUDE.md` de la raíz | Norma vigente en este espacio |
|---|---|---|
| Modelos | "Un solo modelo de IA: Haiku. Ningún otro modelo interviene." | Haiku es el único modelo de Claude; se permiten otras tecnologías libres y locales |
| Extractor | "Un solo extractor de PDF: pdfplumber." | Herramientas libres y locales de extracción, OCR y comparación, documentadas en `HERRAMIENTAS.md`. La capa de texto del PDF no se usa como lectura |
| Normas 1 a 7 | No aparecen | Obligatorias |

No se modificó ese archivo porque está fuera de este espacio y rige también a los demás. **En `2_pdf_convocatoria/` manda este documento.**

---

# 3. Decisiones vigentes

## 3.1 Sobre la transcripción
1. El orden es de la convocatoria más reciente a la más antigua.
2. Todo dato es texto. No hay fechas, números ni valores convertidos.
3. La cabecera de cada dato es la del cuadro de la tabla del formato.
4. Los cuadros vacíos junto a cada cabecera del formato en blanco son el contenido variable: ahí van los datos.
5. Todas las cabeceras están en la base. No se quita ninguna.
6. Los cuadros de una cabecera variable pueden ser muchos más que los de la muestra. Siempre debe haber espacio, sin sobrescribir.
7. La página en la que aparece un dato no importa.
8. El formato base no cambia. Las convocatorias más antiguas pueden tener variaciones; se revisan al llegar a ellas.
9. No se añaden metadatos que nadie pidió.

## 3.2 Sobre los textos conocidos ("piedra de Rosetta")
10. Los textos fijos del formato se usan como referencia, separados en dos mitades: una de **calibración**, que es el patrón para interpretar el texto leído por imagen, y otra de **verificación**, que comprueba que se leyó bien. La mitad de verificación nunca se le entrega al lector.

## 3.3 Sobre el control del proceso
11. La base guarda la marca de lectura y los parámetros de control que retroalimentan el proceso.
12. Una cabecera mal leída no detiene el documento: se identifica con redundancia, por posición y por texto.
13. Las correcciones van en una tabla aparte, con el valor y el motivo. El original se conserva.
14. Un documento cerrado no admite registros nuevos.
15. El documento 26 no se rechaza. Hay procesos de cierre que no bloquean el trabajo ni dejan acumular sin límite.
16. No se añade una regla que impida editar el texto de una incidencia: era complicar con escenarios imaginarios.

## 3.4 Sobre la lectura
17. No se valida nada sobre texto invisible.
18. No se cruza lo leído con la tabla general: nadie lo pidió.
19. Se mide en un piloto cuántas incidencias produce la comparación estricta.
20. EasyOCR reemplazó a la versión anterior de RapidOCR porque esta no tenía ñ ni varias tildes. Javier precisó después que esa imperfección **no descarta** una herramienta: sirve toda la que se pueda ejecutar y aporte en algunos casos.

## 3.5 Sobre los datos
21. La estructura de la base es un proceso cerrado.
22. La base permanece **vacía de datos** hasta que Javier confirme un proceso validado.
23. Al repositorio no se suben lecturas de prueba, simulaciones ni nada que pueda confundirse con datos reales.

## 3.6 Última instrucción sobre el método
Mensaje de Javier del 30 de diciembre de 2026, que orienta lo que sigue:

> "lo que pasa es lo siguiente el metodo actual es muy tonto, pues los archivos que son faciles de leer tienen una carga alta pues tienen una validacion exesiva con herramientas ya especializadas pero para los que son scaneados no tenemos nada diferente a ti con tu gasto en haiku por lo cual quedamos con una unica fuente, por lo que te propongo algo ordena todas las herramientas disponibles no nos importa el tema de las ñ o que no sean perfectas para todos los casos desde que se puedan ejecutar y aporten valor para algunos casos nos sirven ya con ese catalogo de herramientas vamos a generar una rutas de trabajo, entre esas herramientas tambien mide que impacto tienen en tu consumo, si elevan tu consumo o lo reducen"

El catálogo y la medición están en la sección 9. Después de ese mensaje, Javier ordenó hacer las pruebas de la sección 14. Definir rutas no es parte de este trabajo.

## 3.7 Sobre las pruebas de rendimiento
24. Las rutas de trabajo **no se definen** en este trabajo. Se obtienen datos.
25. No se instala todo lo catalogado: solo las herramientas que Javier eligió (sección 14.4).
26. Se prueban por separado y en combinación de configuraciones.
27. Todas trabajan con el mismo paquete de unas 20 convocatorias, elegidas al azar.
28. Los permisos se piden todos al inicio, para aprobarlos en bloque y dejar el trabajo autónomo.

Las instrucciones completas están en la sección 14.

---

# 4. Fuentes de información

## 4.1 Lista de enlaces: fuente de los PDF
- **Hoja de cálculo:** "Convocatorias Estudiantes Auxiliares - Sede Bogotá", Google Sheets, identificador `1CrALPAeLvFuoS3SZAh1sKlMyS3Xv9EBbuREqB9L60iM`, pestaña `gid=351433209`.
- **Dónde están los enlaces:** en la **columna D** de las dos hojas, como vínculos inteligentes a PDF en Google Drive.

| Hoja | Valores en la columna D | Enlaces únicos | Observación |
|---|---|---|---|
| Convocatorias Abiertas | 22 | 22 | De 2026-C2451 a 2026-C2415 |
| Convocatorias Cerradas | 7.639 | 7.637 | 2 valores sin enlace; 13 números de convocatoria repetidos |

- **Total:** unos 7.659 PDF, con un peso estimado de 1,6 GB.
- De esa columna solo importa el contenido de los PDF.
- **Autorización:** la hoja se consultó solo en modo de lectura para ubicar la columna. Javier pidió formar un paquete de 20 convocatorias al azar para las pruebas; su descarga se confirma en el bloque de permisos (sección 14.2). **Descargar cualquier otro PDF sigue sin autorización.**
- **Copia local:** Javier también entregó una copia de la hoja en un archivo.

## 4.2 PDF de convocatoria: fuente de contenido
- **Formato conocido:** U.FT.05.007.013, versión 2.0, de 3 páginas.
- Algunos PDF pueden ser escaneados y no tener texto. No se sabe cuántos.
- Los de años anteriores pueden usar otras versiones del formato. No se sabe cuáles.

## 4.3 Archivos de muestra que entregó Javier

| Archivo | Uso | SHA-256 |
|---|---|---|
| `2026-C2451.pdf` | Muestra digital completa. Es la que se usó en las pruebas | `476191d3bad3a2659a86a2fde89c8aa6aab86acffac4238a317f0c7e030f8801` |
| `2026-C2451_blanco.pdf` (primera entrega) | Formato sin contenido | `c976ea3129df15c6a98f507ebd07e5b8f634e21c82bd4a89a9e26d868f0da0da` |
| `2026-C2451_blanco.pdf` (segunda entrega) | Formato sin contenido; con ella se probó la detección de cuadros | `2b353d0352c2d9e6be82f3e3943ab04e2be0e9a5a6b5678a6efc3f1ae5d6df9c` |
| `2026-C2451_blanco_page-0001.pdf` | Formato en blanco, solo como imagen | `535bcbb214787adead30353b83c77e26ad36be7bc7f16d8f500a2a1fab833280` |
| `Copia_de_Convocatorias_Estudiantes_Auxiliares_-_Sede_Bogot_` | Copia de la hoja de cálculo | `14f15a15227b3da03670299ee494f5a81b4c26c1cc29c65f1c325359f44c759e` |

**Estos archivos no se subieron al repositorio**, que es público. Hay que llevarlos aparte.

También entregó como inspiración, no como fuente de datos, un video (`Claude_Code_The_S-Tier_OCR_AI_Agent_2026_Audit.mp4`) y el enlace `https://www.youtube.com/watch?v=yjEZ6rIeA7c`.

## 4.4 Base de `1_tabla/`: referencia, no fuente
`1_tabla/db/convocatorias.sqlite` guarda en la tabla `convocatorias` el nombre y el enlace de cada PDF (`pdf_convocatoria_nombre`, `pdf_convocatoria_enlace`). En el corte consultado tenía 6.850 convocatorias (22 abiertas y 6.828 cerradas), con 6.849 enlaces, y seguía cargando lotes.

No se usa como fuente por dos razones:
- La carga no estaba completa: faltaban las convocatorias más antiguas.
- Guarda una fila por número de convocatoria. Como hay números repetidos en la hoja, no sirve por sí sola para listar todos los PDF.

La fuente de enlaces es la hoja de cálculo. Esta base no se usa.

## 4.5 Fuentes que usan las pruebas ordenadas

| Fuente | Para qué |
|---|---|
| Columna D de las dos hojas | Sorteo del paquete |
| 20 PDF sorteados | Pruebas de rendimiento. Se descargan al aprobar el bloque de permisos (sección 14.2) |
| `2026-C2451.pdf`, que tiene Javier | Comprobación de una página por herramienta |
| Modelos de PaddleOCR-VL y GLM-OCR | Correr esos dos lectores |

---

# 5. Qué se transcribe: el formato base

El formato tiene 22 cabeceras. Los cuadros fijos y de opciones siempre están; los variables empiezan con 1 y no tienen tope.

| N.º | Cabecera | Tipo | Cuadros base |
|---|---|---|---|
| 1 | Número de la Convocatoria | fijo | 1 |
| 2 | Fecha de publicación de la convocatoria | fijo | 3 (día, mes y año) |
| 3 | Nombre Facultad, dependencia o proyecto que convoca | fijo | 1 |
| 4 | Nombre de la convocatoria | fijo | 1 |
| 5 | Tipo de estudiante | opciones | 2 |
| 6 | Tipo de actividades a desarrollar en la convocatoria | opciones | 5 |
| 7 | No. de estudiantes a vincular | fijo | 1 |
| 8 | Requisitos generales (Art. 2 Acuerdo CSU 024 de 2022) | fijo | 1, con texto impreso |
| 9 | Perfil requerido | variable | sin tope |
| 10 | Actividades a desarrollar | variable | sin tope |
| 11 | Modalidad de las actividades | opciones | 3 |
| 12 | Disponibilidad de tiempo requerida | variable | sin tope |
| 13 | Estímulo económico mensual | variable | sin tope |
| 14 | Duración de la vinculación | variable | sin tope |
| 15 | Forma de Selección | variable | sin tope |
| 16 | Términos para la presentación de documentos | variable | sin tope |
| 17 | Fecha de cierre de la convocatoria | variable | sin tope |
| 18 | Documentación requerida | variable | sin tope |
| 19 | Documentos opcionales (no pueden ser modificatorios) | variable | sin tope |
| 20 | Responsable de la convocatoria | variable | sin tope |
| 21 | Criterios de evaluación | variable | sin tope |
| 22 | Fecha límite de Publicación de Resultados | fijo | 1 |

**Opciones impresas**

| Cabecera | Opciones, en orden |
|---|---|
| 5. Tipo de estudiante | 1 Pregrado · 2 Posgrado |
| 6. Tipo de actividades | 1 Docencia (Apoyo Académico) · 2 Apoyo a proyectos investigación o extensión · 3 Gestión Administrativa · 4 Bienestar universitario · 5 Otro |
| 11. Modalidad | 1 Presencial · 2 Virtual · 3 Mixta |

**Otros textos fijos:** logo, encabezado, pie de página, dos párrafos de datos personales y el texto impreso de la cabecera 8. Su contenido completo está en el Anexo A.

Al abrir un documento se crean **31 cuadros**: 19 de los tipos fijo y opciones, y 12 variables que empiezan en 1.

---

# 6. Base de datos de transcripción del PDF de convocatoria

**Motor:** SQLite. **Esquema:** `esqueleto_base_datos.sql` (Anexo A). **Base creada con ese esquema:** `transcripcion_pdf_convocatoria.sqlite`, sin datos. Tiene 10 tablas, 3 vistas, 1 índice y 39 reglas automáticas.

En **cada conexión** hay que activar:

```sql
PRAGMA foreign_keys = ON;
PRAGMA recursive_triggers = ON;
```

Sin ellas, parte de las protecciones no actúa.

## 6.0 Contenido actual de `transcripcion_pdf_convocatoria.sqlite`

| Tabla | Filas | Qué es |
|---|---|---|
| `cabeceras` | 22 | Estructura: formato base |
| `opciones` | 10 | Estructura: formato base |
| `textos_fijos` | 5 | Estructura: formato base |
| `lotes` | 0 | Datos |
| `documentos` | 0 | Datos |
| `transcripcion` | 0 | Datos |
| `lecturas` | 0 | Control |
| `correcciones` | 0 | Control |
| `validaciones` | 0 | Control |
| `incidencias` | 0 | Control |

## 6.1 Tablas

### Formato base: no cambia entre documentos

**`cabeceras`**: las 22 cabeceras.

| Columna | Contenido |
|---|---|
| `numero_cabecera` | Posición en el formato, de 1 a 22. Clave |
| `cabecera` | Texto literal |
| `tipo_cuadros` | `fijo`, `opciones` o `variable` |
| `cuadros_base` | Cuadros que trae el formato. Vacío en las variables: sin tope |
| `texto_impreso` | Texto que ya viene impreso en el cuadro (solo la cabecera 8) |

**`opciones`**: las 10 opciones con casilla.

| Columna | Contenido |
|---|---|
| `numero_cabecera`, `numero_cuadro` | A qué cabecera y casilla corresponde. Clave |
| `opcion` | Texto literal |

**`textos_fijos`**: logo, encabezado, pie y párrafos de datos personales.

| Columna | Contenido |
|---|---|
| `elemento` | Nombre del elemento. Clave |
| `texto` | Texto literal |

### Datos

**`lotes`**

| Columna | Contenido |
|---|---|
| `numero_lote` | Clave |
| `estado` | `abierto` o `cerrado` |

**`documentos`**: un registro por PDF.

| Columna | Contenido |
|---|---|
| `archivo` | Número de convocatoria + `_` + identificador de Drive. Clave |
| `numero_lote` | Lo asigna la base |
| `estado` | `pendiente`, `en_proceso`, `detenido` o `cerrado` |

**`transcripcion`**: el producto. Una fila por cuadro.

| Columna | Contenido |
|---|---|
| `archivo` | Documento |
| `numero_cabecera`, `cabecera` | Cabecera del cuadro |
| `numero_cuadro` | 1, 2, 3 y siguientes, sin máximo |
| `opcion` | Texto de la opción, si es casilla |
| `contenido` | Texto literal leído |
| `estado_lectura` | `pendiente`, `leido`, `en_blanco` o `no_leido` |

La clave es documento, cabecera y cuadro. Un cuadro solo está `leido` si tiene contenido, y solo tiene contenido si está `leido`.

### Control del proceso

**`lecturas`**: todo lo que leyó cada método, incluso cabeceras desconocidas.

| Columna | Contenido |
|---|---|
| `archivo`, `metodo` | Documento y herramienta que leyó |
| `numero_cabecera_posicion` | Cabecera según su lugar en la página. 0 = no ubicada |
| `cabecera_leida` | Texto de la cabecera tal como lo leyó ese método |
| `numero_cuadro`, `texto` | Cuadro y texto leído |
| `estado_lectura` | `leido`, `en_blanco` o `no_leido` |

**`correcciones`**: cambios posteriores sin tocar el original.

| Columna | Contenido |
|---|---|
| `id` | Clave |
| `archivo`, `numero_cabecera`, `numero_cuadro` | Cuadro corregido. Debe existir |
| `contenido_corregido` | Valor nuevo |
| `motivo` | Obligatorio |

**`validaciones`**: lo que leyó cada método en el lugar de cada texto conocido.

| Columna | Contenido |
|---|---|
| `archivo`, `metodo`, `referencia` | Qué documento, qué método y qué texto conocido. Clave |
| `texto_leido` | Vacío = no lo encontró |

**`incidencias`**: lo que hay que revisar.

| Columna | Contenido |
|---|---|
| `id`, `archivo`, `tipo` | Identificación |
| `cabecera`, `numero_cuadro`, `metodo`, `detalle` | Dónde ocurrió y qué se leyó |
| `resuelta`, `resolucion` | 0 o 1, y qué se decidió. No se puede resolver sin escribir la resolución |

| Tipo de incidencia | Cuándo aparece | Efecto |
|---|---|---|
| `cabecera_desconocida` | Ni la posición ni el texto la identifican | Guarda lo leído y detiene el documento |
| `cabecera_contradictoria` | Posición y texto señalan cabeceras distintas | Guarda lo leído y detiene el documento |
| `cabecera_sin_posicion` | Solo el texto la identifica | Queda registrada como resuelta |
| `cabecera_texto_difiere` | Solo la posición la identifica | Sigue leyendo; se resuelve sola si otro método leyó bien la cabecera |
| `lecturas_distintas` | Dos métodos leyeron distinto el mismo cuadro | Impide cerrar hasta resolverla |
| `texto_conocido_difiere` | Un texto de verificación no coincide | Impide cerrar hasta resolverla |
| `no_leido` | Un cuadro no se pudo leer | Impide cerrar hasta resolverla |
| `cuadro_de_mas` | Una cabecera fija o de opciones trae más cuadros de los del formato | Guarda el dato e impide cerrar hasta resolverla |

## 6.2 Vistas
- **`lecturas_identificadas`**: cada lectura con su cabecera definitiva, por posición y, si no la hay, por texto.
- **`textos_conocidos`**: los 37 textos fijos (`referencia`, `texto`) con su `grupo`, calibración o verificación.
- **`resultado_validaciones`**: compara lo leído con `texto_esperado` y da el `resultado`: coincide, difiere o ausente.

### Reparto de los 37 textos conocidos

| Calibración (18) | Verificación (19) |
|---|---|
| Cabeceras impares: 1, 3, 5, 7, 9, 11, 13, 15, 17, 19 y 21 | Cabeceras pares: 2, 4, 6, 8, 10, 12, 14, 16, 18, 20 y 22 |
| Opciones 5.1, 5.2, 11.1, 11.2 y 11.3 | Opciones 6.1, 6.2, 6.3, 6.4 y 6.5 |
| Texto impreso de la cabecera 8 | Pie de página |
| Encabezado | Datos personales, párrafos 1 y 2 |

## 6.3 Reglas automáticas

| Grupo | Reglas | Qué garantizan |
|---|---|---|
| Preservación | `no_sobrescribir`, `no_borrar_transcripcion`, `no_cambiar_lectura`, `no_borrar_lectura`, `no_borrar_incidencia`, `no_cambiar_correccion`, `no_borrar_correccion` | Nada transcrito se sobrescribe ni se borra |
| Avance | `marca_en_proceso` | El documento pasa a `en_proceso` con su primera lectura |
| Cabeceras | `cabecera_desconocida`, `cabecera_contradictoria`, `cabecera_sin_posicion`, `cabecera_texto_difiere`, `confirma_cabecera`, `confirma_cabecera_posterior` | Identificación por dos vías |
| Diferencias | `lecturas_distintas`, `texto_conocido_difiere`, `no_leido_insert`, `no_leido_update`, `cuadro_de_mas` | Toda diferencia deja incidencia |
| Cierre del documento | `no_nace_cerrado`, `cierre_cabeceras`, `cierre_pendientes`, `cierre_incidencias`, `cierre_tres_lecturas`, `cierre_lectura_sin_cuadro`, `cierre_texto_sin_respaldo`, `cierre_validaciones` | Solo cierra si está completo, sin incidencias abiertas, con tres lecturas por cuadro y con cada texto respaldado por una lectura completa o, palabra por palabra, por dos métodos distintos |
| Documento cerrado | `cerrado_transcripcion_nueva`, `cerrado_transcripcion_cambio`, `cerrado_lecturas`, `cerrado_validaciones_nuevas`, `cerrado_validaciones_cambio`, `cerrado_validaciones_borrado`, `no_se_reabre` | No recibe registros ni se reabre. Los errores posteriores van a `correcciones` |
| Lotes | `asigna_lote`, `cierre_automatico_lote`, `cierre_de_lote`, `lote_en_orden`, `tope_de_detenidos` | Lotes de 25 sin rechazar documentos ni acumular sin límite |

### Las 39 reglas, una por una

| Regla | Tabla | Cuándo actúa | Qué hace |
|---|---|---|---|
| `no_sobrescribir` | `transcripcion` | Antes de cambiar | Rechaza cambiar un cuadro que ya está `leido` o `en_blanco`. Solo se puede escribir sobre `pendiente` o `no_leido` |
| `no_borrar_transcripcion` | `transcripcion` | Antes de borrar | Rechaza borrar un cuadro |
| `no_cambiar_lectura` | `lecturas` | Antes de cambiar | Rechaza cambiar una lectura |
| `no_borrar_lectura` | `lecturas` | Antes de borrar | Rechaza borrar una lectura |
| `no_borrar_incidencia` | `incidencias` | Antes de borrar | Rechaza borrar una incidencia |
| `marca_en_proceso` | `lecturas` | Antes de crear | Pasa el documento de `pendiente` a `en_proceso` con su primera lectura |
| `cabecera_desconocida` | `lecturas` | Después de crear | Si ni la posición ni el texto identifican la cabecera, crea la incidencia y pasa el documento a `detenido` |
| `cabecera_contradictoria` | `lecturas` | Después de crear | Si la posición y el texto señalan cabeceras distintas, crea la incidencia y pasa el documento a `detenido` |
| `cabecera_sin_posicion` | `lecturas` | Después de crear | Si solo el texto identifica la cabecera, crea la incidencia ya resuelta |
| `cabecera_texto_difiere` | `lecturas` | Después de crear | Si solo la posición identifica la cabecera, crea la incidencia abierta |
| `confirma_cabecera` | `incidencias` | Después de crear | Resuelve la incidencia `cabecera_texto_difiere` si otro método ya había leído bien esa cabecera |
| `confirma_cabecera_posterior` | `lecturas` | Después de crear | Resuelve las incidencias `cabecera_texto_difiere` anteriores cuando un método distinto lee bien esa cabecera |
| `lecturas_distintas` | `lecturas` | Después de crear | Crea una incidencia si la lectura nueva difiere de la de otro método en el mismo cuadro |
| `texto_conocido_difiere` | `validaciones` | Después de crear | Crea una incidencia si un texto de verificación no coincide. Los de calibración no generan incidencia |
| `no_leido_insert` | `transcripcion` | Después de crear | Crea una incidencia si un cuadro se registra como `no_leido` |
| `no_leido_update` | `transcripcion` | Después de cambiar | Crea una incidencia si un cuadro pasa a `no_leido` |
| `cuadro_de_mas` | `transcripcion` | Después de crear | Crea una incidencia si una cabecera fija o de opciones recibe más cuadros que los del formato. El dato se guarda |
| `no_nace_cerrado` | `documentos` | Antes de crear | Rechaza crear un documento ya `cerrado` |
| `cierre_cabeceras` | `documentos` | Antes de cambiar el estado | Rechaza cerrar si falta alguna de las 22 cabeceras |
| `cierre_pendientes` | `documentos` | Antes de cambiar el estado | Rechaza cerrar si hay cuadros `pendiente` |
| `cierre_incidencias` | `documentos` | Antes de cambiar el estado | Rechaza cerrar si hay incidencias sin resolver |
| `cierre_tres_lecturas` | `documentos` | Antes de cambiar el estado | Rechaza cerrar si algún cuadro tiene menos de tres lecturas de métodos distintos |
| `cierre_lectura_sin_cuadro` | `documentos` | Antes de cambiar el estado | Rechaza cerrar si alguna lectura no tiene su cuadro en `transcripcion` |
| `cierre_texto_sin_respaldo` | `documentos` | Antes de cambiar el estado | Rechaza cerrar si algún texto transcrito no está respaldado: ni es igual a una lectura completa, ni cada una de sus palabras, junto a una vecina, fue leída igual por al menos dos métodos distintos |
| `cierre_validaciones` | `documentos` | Antes de cambiar el estado | Rechaza cerrar si a algún método le falta registrar un texto de verificación |
| `cerrado_transcripcion_nueva` | `transcripcion` | Antes de crear | Rechaza cuadros nuevos en un documento cerrado |
| `cerrado_transcripcion_cambio` | `transcripcion` | Antes de cambiar | Rechaza cambiar cuadros de un documento cerrado |
| `cerrado_lecturas` | `lecturas` | Antes de crear | Rechaza lecturas nuevas en un documento cerrado |
| `cerrado_validaciones_nuevas` | `validaciones` | Antes de crear | Rechaza validaciones nuevas en un documento cerrado |
| `cerrado_validaciones_cambio` | `validaciones` | Antes de cambiar | Rechaza cambiar validaciones de un documento cerrado |
| `cerrado_validaciones_borrado` | `validaciones` | Antes de borrar | Rechaza borrar validaciones de un documento cerrado |
| `no_se_reabre` | `documentos` | Antes de cambiar el estado | Rechaza que un documento `cerrado` pase a otro estado |
| `no_cambiar_correccion` | `correcciones` | Antes de cambiar | Rechaza cambiar una corrección; se registra otra |
| `no_borrar_correccion` | `correcciones` | Antes de borrar | Rechaza borrar una corrección |
| `asigna_lote` | `documentos` | Después de crear | Pone el documento en el primer lote abierto con espacio; si no hay, crea el siguiente |
| `cierre_automatico_lote` | `documentos` | Después de cambiar el estado | Cierra el lote cuando tiene 25 documentos y todos están `cerrado` o `detenido` |
| `cierre_de_lote` | `lotes` | Antes de cambiar el estado | Rechaza cerrar un lote con documentos `pendiente` o `en_proceso` |
| `lote_en_orden` | `documentos` | Antes de cambiar el estado | Rechaza empezar un documento `pendiente` si un lote anterior sigue abierto |
| `tope_de_detenidos` | `documentos` | Antes de cambiar el estado | Rechaza empezar un documento `pendiente` si ya hay 25 detenidos |

### Funcionamiento de los lotes
1. Al registrar un documento, la base lo pone en el lote abierto con espacio. El número 26 pasa al lote siguiente.
2. Un lote de 25 se cierra solo cuando todos sus documentos están `cerrado` o `detenido`.
3. No se empieza un lote mientras el anterior siga abierto.
4. Un documento `detenido` no bloquea su lote y se puede retomar.
5. Con 25 documentos detenidos no se empieza ninguno nuevo hasta resolver alguno.
6. El último lote, si tiene menos de 25, se cierra a mano con la misma condición.

## 6.4 Supuestos declarados en el esquema
1. Las casillas se transcriben como se ven: ☒ o ☐. El signo ⛝ de la capa de texto equivale a ☒.
2. `archivo` = número de convocatoria + `_` + identificador de Drive, porque hay números repetidos.
3. Una celda de cabecera vacía continúa la cabecera anterior. Es el caso de "Perfil requerido".
4. Los saltos de línea se guardan como se leen. Al **comparar** se ignoran solo saltos, tabulaciones y espacios repetidos.
5. Las cabeceras se guardan y comparan en una sola línea.
6. Del pie de página se valida "Código" y "Versión"; la numeración de página no, porque varía.
7. El logo es imagen: se guarda en `textos_fijos`, pero no se usa para validar.
8. Un documento se cierra solo con tres lecturas de métodos distintos por cuadro.
9. Una cabecera se identifica por posición y por texto. Una vía basta para seguir leyendo. Si el texto difiere y ningún otro método lo confirma, la incidencia queda abierta.
10. Un documento cerrado no se reabre ni recibe registros en `transcripcion`, `lecturas` o `validaciones`.
11. Con 25 documentos detenidos no se empieza ninguno nuevo. El tope es ajustable.
12. Hay 18 textos de calibración y 19 de verificación. El cierre exige solo los de verificación.
13. Un texto armado con partes de varias lecturas vale si cada palabra, junto a una vecina, la leyeron igual al menos dos métodos distintos. Que sean de distinto origen lo exige el programa al resolver las diferencias.

## 6.5 Relaciones entre tablas

```mermaid
erDiagram
    cabeceras ||--o{ opciones : "tiene"
    cabeceras ||--o{ transcripcion : "ordena"
    lotes ||--o{ documentos : "agrupa hasta 25"
    documentos ||--o{ transcripcion : "se transcribe en"
    documentos ||--o{ lecturas : "recibe"
    documentos ||--o{ validaciones : "se comprueba con"
    documentos ||--o{ incidencias : "genera"
    transcripcion ||--o{ correcciones : "se corrige en"
```

| Tabla que depende | Columna | Tabla de la que depende | Consecuencia |
|---|---|---|---|
| `opciones` | `numero_cabecera` | `cabeceras` | No hay opción sin cabecera |
| `documentos` | `numero_lote` | `lotes` | No hay documento en un lote inexistente |
| `transcripcion` | `archivo` | `documentos` | No hay cuadro sin documento |
| `transcripcion` | `numero_cabecera` | `cabeceras` | No hay cuadro fuera de las 22 cabeceras |
| `lecturas` | `archivo` | `documentos` | No hay lectura sin documento |
| `validaciones` | `archivo` | `documentos` | No hay validación sin documento |
| `incidencias` | `archivo` | `documentos` | No hay incidencia sin documento |
| `correcciones` | `archivo`, `numero_cabecera` y `numero_cuadro`, juntas | `transcripcion` | Solo se corrige un cuadro que existe |

Ninguna relación borra en cascada: mientras un registro tenga otros que dependen de él, no se puede borrar.

**Vínculos que no son relación obligatoria, a propósito**
- `lecturas` no exige que la cabecera exista. Así una cabecera desconocida se guarda en lugar de perderse. La vista `lecturas_identificadas` la une con `cabeceras`.
- `validaciones.referencia` se une con la vista `textos_conocidos`. SQLite no permite una relación obligatoria hacia una vista.
- `textos_fijos` no se une con ninguna tabla: alimenta la vista `textos_conocidos`.

**Índice adicional:** `una_lectura_por_posicion` impide que un mismo método guarde dos lecturas del mismo cuadro de una cabecera ubicada. Las cabeceras no ubicadas quedan fuera del índice y se distinguen por su texto.

## 6.6 Tipo y restricciones de cada columna

"Entero" se usa solo para numerar y marcar. Todo dato que viene del PDF es texto.

**`cabeceras`**

| Columna | Tipo | Obligatoria | Valor inicial | Clave | Valores admitidos |
|---|---|---|---|---|---|
| `numero_cabecera` | Entero | Sí | — | Primaria | 1 a 22 en el formato actual |
| `cabecera` | Texto | Sí | — | — | Cualquiera |
| `tipo_cuadros` | Texto | Sí | — | — | `fijo`, `opciones` o `variable` |
| `cuadros_base` | Entero | No | — | — | Vacío = sin tope |
| `texto_impreso` | Texto | No | — | — | Cualquiera |

**`opciones`**

| Columna | Tipo | Obligatoria | Valor inicial | Clave | Valores admitidos |
|---|---|---|---|---|---|
| `numero_cabecera` | Entero | Sí | — | Parte de la primaria; Referencia a `cabeceras` | Uno que exista en `cabeceras` |
| `numero_cuadro` | Entero | Sí | — | Parte de la primaria | Cualquiera |
| `opcion` | Texto | Sí | — | — | Cualquiera |

**`textos_fijos`**

| Columna | Tipo | Obligatoria | Valor inicial | Clave | Valores admitidos |
|---|---|---|---|---|---|
| `elemento` | Texto | No | — | Primaria | Cualquiera |
| `texto` | Texto | Sí | — | — | Cualquiera |

**`lotes`**

| Columna | Tipo | Obligatoria | Valor inicial | Clave | Valores admitidos |
|---|---|---|---|---|---|
| `numero_lote` | Entero | Sí | — | Primaria | Cualquiera |
| `estado` | Texto | Sí | `abierto` | — | `abierto` o `cerrado` |

**`documentos`**

| Columna | Tipo | Obligatoria | Valor inicial | Clave | Valores admitidos |
|---|---|---|---|---|---|
| `archivo` | Texto | No | — | Primaria | Cualquiera |
| `numero_lote` | Entero | No | — | Referencia a `lotes` | Lo escribe la base |
| `estado` | Texto | Sí | `pendiente` | — | `pendiente`, `en_proceso`, `detenido` o `cerrado` |

**`transcripcion`**

| Columna | Tipo | Obligatoria | Valor inicial | Clave | Valores admitidos |
|---|---|---|---|---|---|
| `archivo` | Texto | Sí | — | Parte de la primaria; Referencia a `documentos` | Uno que exista en `documentos` |
| `numero_cabecera` | Entero | Sí | — | Parte de la primaria; Referencia a `cabeceras` | Uno que exista en `cabeceras` |
| `cabecera` | Texto | Sí | — | — | Cualquiera |
| `numero_cuadro` | Entero | Sí | — | Parte de la primaria | 1 o mayor, sin máximo |
| `opcion` | Texto | No | — | — | Cualquiera |
| `contenido` | Texto | Sí | Texto vacío | — | Con texto solo si el estado es `leido` |
| `estado_lectura` | Texto | Sí | `pendiente` | — | `pendiente`, `leido`, `en_blanco` o `no_leido` |

**`lecturas`**

| Columna | Tipo | Obligatoria | Valor inicial | Clave | Valores admitidos |
|---|---|---|---|---|---|
| `archivo` | Texto | Sí | — | Parte de la primaria; Referencia a `documentos` | Uno que exista en `documentos` |
| `metodo` | Texto | Sí | — | Parte de la primaria | Cualquiera |
| `numero_cabecera_posicion` | Entero | Sí | `0` | Parte de la primaria | 0 o mayor. 0 = no ubicada |
| `cabecera_leida` | Texto | Sí | — | Parte de la primaria | Cualquiera |
| `numero_cuadro` | Entero | Sí | — | Parte de la primaria | 1 o mayor |
| `texto` | Texto | Sí | Texto vacío | — | Con texto solo si el estado es `leido` |
| `estado_lectura` | Texto | Sí | — | — | `leido`, `en_blanco` o `no_leido` |

**`correcciones`**

| Columna | Tipo | Obligatoria | Valor inicial | Clave | Valores admitidos |
|---|---|---|---|---|---|
| `id` | Entero | Sí | Automático | Primaria | Cualquiera |
| `archivo` | Texto | Sí | — | Referencia a `transcripcion` | Uno que exista en `transcripcion` |
| `numero_cabecera` | Entero | Sí | — | Referencia a `transcripcion` | Uno que exista en `transcripcion` |
| `numero_cuadro` | Entero | Sí | — | Referencia a `transcripcion` | Uno que exista en `transcripcion` |
| `contenido_corregido` | Texto | Sí | — | — | Cualquiera |
| `motivo` | Texto | Sí | — | — | No puede ser texto vacío |

**`validaciones`**

| Columna | Tipo | Obligatoria | Valor inicial | Clave | Valores admitidos |
|---|---|---|---|---|---|
| `archivo` | Texto | Sí | — | Parte de la primaria; Referencia a `documentos` | Uno que exista en `documentos` |
| `metodo` | Texto | Sí | — | Parte de la primaria | Cualquiera |
| `referencia` | Texto | Sí | — | Parte de la primaria | Cualquiera |
| `texto_leido` | Texto | Sí | — | — | Texto vacío = no lo encontró |

**`incidencias`**

| Columna | Tipo | Obligatoria | Valor inicial | Clave | Valores admitidos |
|---|---|---|---|---|---|
| `id` | Entero | Sí | Automático | Primaria | Cualquiera |
| `archivo` | Texto | Sí | — | Referencia a `documentos` | Uno que exista en `documentos` |
| `tipo` | Texto | Sí | — | — | Uno de los 8 tipos de la sección 6.1 |
| `cabecera` | Texto | No | — | — | Cualquiera |
| `numero_cuadro` | Entero | No | — | — | Cualquiera |
| `metodo` | Texto | No | — | — | Cualquiera |
| `detalle` | Texto | Sí | — | — | Cualquiera |
| `resuelta` | Entero | Sí | `0` | — | 0 o 1 |
| `resolucion` | Texto | Sí | Texto vacío | — | No puede ser texto vacío si `resuelta` es 1 |

## 6.7 Recorrido de la información
1. Se registra el PDF en `documentos`. La base le asigna un lote.
2. Se abren sus 31 cuadros en `transcripcion`, todos `pendiente`.
3. Cada método guarda lo que leyó en `lecturas` y en `validaciones`. Las diferencias crean `incidencias` automáticamente.
4. Se escribe el texto de cada cuadro en `transcripcion`. Si una cabecera variable trae más cuadros, se crean el 2, el 3 y los siguientes.
5. Se revisan las `incidencias` y se escribe su resolución.
6. Se intenta cerrar el documento. Si alguna regla lo rechaza, queda `detenido`.
7. Si después aparece un error, se registra en `correcciones`. El original no cambia.

## 6.8 Ciclo de un documento

```mermaid
stateDiagram-v2
    [*] --> pendiente
    pendiente --> en_proceso : primera lectura
    en_proceso --> detenido : cabecera no identificada o cierre rechazado
    detenido --> en_proceso : se retoma
    en_proceso --> cerrado : cumple todo
    detenido --> cerrado : se resuelve y cumple todo
    cerrado --> [*]
```

| Paso | Quién lo hace | Qué lo controla |
|---|---|---|
| Nace `pendiente` | Quien registra | No puede nacer `cerrado` (`no_nace_cerrado`) |
| `pendiente` a `en_proceso` | La base, con la primera lectura | Se rechaza, junto con esa lectura, si un lote anterior sigue abierto (`lote_en_orden`) o si hay 25 detenidos (`tope_de_detenidos`) |
| `en_proceso` a `detenido` | La base, si no se identifica una cabecera; o el programa, si el cierre se rechaza | Sin restricción |
| `detenido` a `en_proceso` | Quien retoma el documento | Sin restricción, aunque haya 25 detenidos |
| `en_proceso` o `detenido` a `cerrado` | El programa | Las siete reglas de cierre: `cierre_cabeceras`, `cierre_pendientes`, `cierre_incidencias`, `cierre_tres_lecturas`, `cierre_lectura_sin_cuadro`, `cierre_texto_sin_respaldo` y `cierre_validaciones` |
| `cerrado` a cualquier otro | Nadie | Prohibido (`no_se_reabre`) |

Un documento `detenido` sigue aceptando lecturas y cuadros.

### Ciclo de un cuadro de `transcripcion`

| Estado | Significado | Puede cambiar |
|---|---|---|
| `pendiente` | Abierto, sin resolver | Sí, a cualquiera |
| `no_leido` | Se intentó y no se pudo leer | Sí, a cualquiera. La incidencia que creó sigue abierta hasta resolverla |
| `leido` | Tiene texto | No |
| `en_blanco` | El cuadro está vacío en el PDF | No |

### Ciclo de un lote
Nace `abierto`. Pasa a `cerrado` solo, al completar 25 documentos `cerrado` o `detenido`, o a mano si es el último.

## 6.9 Qué no controla la base
Estas acciones se probaron y la base **las permite**. Dependen de quien la use:

| Acción permitida | Efecto |
|---|---|
| Cambiar los textos de `cabeceras`, `opciones` o `textos_fijos`, o borrar opciones y textos fijos | Alteraría el formato base. No hay regla que lo proteja |
| Escribir en `transcripcion.cabecera` un texto distinto al de `cabeceras` | El número manda, pero la copia del texto quedaría mal |
| Devolver un documento a `pendiente` antes de cerrarlo | Vuelve a contar para las reglas de inicio |
| Registrar un documento directamente como `en_proceso` o `detenido` | Se salta el control de inicio |
| Borrar un documento que todavía no tiene cuadros, lecturas, validaciones ni incidencias | Desaparece sin rastro |
| Crear, borrar o reabrir un lote a mano | Puede alterar el orden de los lotes |
| Cambiar o borrar `validaciones` antes de cerrar el documento | Se pierde lo que leyó el método en ese texto conocido |
| Cambiar el detalle de una incidencia o volverla a abrir | Javier decidió no añadir regla para el detalle |
| Cerrar un documento al que le falta un cuadro fijo o una casilla, si no se abrieron antes sus 31 cuadros | **Pérdida de información sin aviso.** La regla de cierre cuenta cabeceras, no cuadros. Se evita ejecutando siempre la sentencia "Abrir sus cuadros" del Anexo A: los cuadros faltantes quedan `pendiente` e impiden cerrar |
| Mover un documento a otro lote que exista | Puede alterar el orden de los lotes |
| Dejar vacío `documentos.archivo` o `textos_fijos.elemento` | SQLite lo admite en claves de texto que no se declaran obligatorias |
| Abrir la base sin `PRAGMA foreign_keys = ON` | Las relaciones de la sección 6.5 dejan de exigirse |
| Abrir la base sin `PRAGMA recursive_triggers = ON` | Un `INSERT OR REPLACE` borra la fila anterior sin que actúen las reglas que prohíben borrar |

Tampoco indica cuál de varias correcciones de un mismo cuadro es la vigente: por orden, la de `id` mayor es la última registrada.

---

# 7. Método de lectura

**En prueba, sin validar.** Este es el método construido hasta ahora. Javier señaló que carga demasiado los documentos fáciles y deja a los escaneados con una sola fuente (sección 3.6). No es el método definitivo.

## 7.1 Pasos
1. **Página a imagen.** `recorte.py` convierte cada página a 300 puntos por pulgada con pypdfium2. Usa solo lo visible.
2. **Limpieza de color.** Los resaltados claros pasan a blanco. El texto de color, como los enlaces azules, se conserva.
3. **Ubicación de cuadros.** OpenCV detecta las líneas de la tabla y separa cada celda. Si queda tinta dentro de la tabla y fuera de todo cuadro, el documento se **detiene**: nada se descarta en silencio.
4. **Asignación a cabeceras.** `lectura.py` asigna cada cuadro a su cabecera por posición. En la primera fila, la tercera celda es la cabecera "Fecha de publicación".
5. **Tres lecturas independientes:** Tesseract, EasyOCR y Haiku.
6. **Carga.** `cargar.py` guarda las tres lecturas y transcribe un cuadro cuando al menos dos coinciden. Si ninguna coincide, queda `pendiente`.
7. **Cierre.** Se intenta cerrar el documento. Si una regla lo impide, queda `detenido`.
8. **Reporte.** Se escribe la comparación completa, cuadro por cuadro.

## 7.2 Calibración
Cada OCR prueba variantes de imagen (tamaño original, ampliada, reducida o en blanco y negro) sobre los 18 textos de calibración y se queda con la que mejor acierta. En empate usa la imagen sin alterar.

## 7.3 Casillas
Las lee un detector propio, no el OCR. Junto a Tesseract se mide la tinta dentro de la casilla; junto a EasyOCR se comprueba si hay dos diagonales; Haiku las lee por su cuenta.

## 7.4 Lectura con Haiku
- **Qué recibe:** hojas con recortes numerados (`hoja1.png` a `hoja6.png` en la muestra). `indice.json` dice a qué cuadro corresponde cada número.
- **Qué no recibe:** ningún texto conocido, ni la lectura de los otros motores.
- **Qué devuelve:** `haiku_crudo.json`, con el número del recorte como clave y el texto literal como valor. Un recorte ilegible se devuelve como `NO_LEIDO`.
- **Casillas:** ☒ o ☐. Si la casilla y la opción están en el mismo recorte, devuelve las dos.
- **Relectura en la prueba:** los recortes 32 (pie de página) y 72 (párrafo 2 de datos personales) se leyeron una segunda vez. 
- **La instrucción literal que recibió no se conserva.** Hay que redactarla de nuevo con estas reglas y dejarla en el espacio.

## 7.5 Órdenes de los programas

```bash
python lectura.py ocr    DOCUMENTO.pdf salida    # Tesseract y EasyOCR
python lectura.py hojas  DOCUMENTO.pdf salida    # hojas para Haiku
# Haiku lee salida/hoja*.png y escribe salida/haiku_crudo.json
python lectura.py cargar DOCUMENTO.pdf salida    # carga la base y escribe comparacion.md
```

**Comportamiento que hay que conocer:** `cargar` crea en la carpeta de salida una base para ese solo documento y, si ya existe una, la reemplaza. Esa base es de prueba y no se sube al repositorio ni se copia a `transcripcion_pdf_convocatoria.sqlite`. Cada ejecución trabaja un solo documento.

## 7.6 Errores encontrados y corregidos
| Qué falló | Qué quedó afectado | Corrección |
|---|---|---|
| La limpieza de color borraba el texto azul | Se perdía un enlace subrayado | Se usa la luminosidad y se conserva el texto de color |
| El recorte del pie incluía la última fila de la tabla | Pie de la página 1 | El pie empieza debajo de la tabla |
| La versión anterior de RapidOCR no tenía ñ, Á, Ú ni Ñ | Toda su lectura | Se cambió por EasyOCR |

---

# 8. Prueba del método con un documento (no oficial)

Se leyó completa una sola muestra para probar los programas. **No es una transcripción oficial**: sus lecturas no están en el repositorio ni en la base.

| Medida | Resultado de la prueba |
|---|---|
| Cabeceras ubicadas | 22 de 22 |
| Cuadros | 38 |
| Coinciden las tres lecturas | 21 |
| Coinciden dos | 14. En los 14, la distinta fue EasyOCR |
| No coincide ninguna | 3 |

**Textos de verificación acertados:** Tesseract 18 de 19, EasyOCR 16 de 19 y Haiku 19 de 19.

**Tiempos:** Tesseract 15,7 segundos y EasyOCR 72,5 segundos, ambos con calibración.

## 8.1 Dónde fallaron las lecturas
Los tres cuadros sin coincidencia fueron el texto largo de requisitos y dos que contienen correos electrónicos. Tesseract y EasyOCR confunden la arroba y los puntos de los correos. En los tres, la lectura de Haiku fue la que coincidió con la capa de texto del PDF, usada solo como comprobación.

## 8.2 Incidencias de la comparación estricta

| Tipo | Cantidad | Estado |
|---|---|---|
| `lecturas_distintas` | 34 | Abiertas |
| `texto_conocido_difiere` | 4 (3 de EasyOCR, 1 de Tesseract) | Abiertas |
| `cabecera_texto_difiere` | 1 | Resuelta sola |

Son 38 incidencias abiertas en un documento limpio. A ese ritmo, un lote de 25 dejaría cerca de 950. Es una proyección a partir de un solo documento.

---

# 9. Prueba de motores y consumo de Haiku (no oficial)

**Los dos escaneos son simulados:** se fabricaron degradando la muestra digital. Las cifras comparan herramientas y no describen ningún PDF escaneado real.

El informe completo es `informe_motores_ocr.md`. Lo esencial para decidir las rutas:

## 9.1 Catálogo

| Motor | Digital | Escaneo bueno simulado | Escaneo malo simulado | Segundos | Dónde aporta |
|---|---|---|---|---|---|
| Tesseract 5.3.4 | 60 de 64 | 60 | 34 | 6,6 | Base para todo |
| RapidOCR 3.10.1 | 57 | 51 | 34 | 127,8 | Correos, enlaces y escaneos |
| CuneiForm 1.1.0 | 48 | 6 | 0 | 2,8 | Segunda lectura muy rápida en páginas limpias |
| EasyOCR 1.7.2 | 43 | 40 | 4 | 42,8 | Segunda lectura actual, superada por RapidOCR |
| Calamari 2.3.1 | 34 | 32 | 5 | 33,7 | Poco: modelo en inglés |
| Ocrad 0.28 | 30 | 4 | 0 | 0,2 | Poco: solo páginas limpias |
| GOCR 0.52 | 27 | 11 | 0 | 0,8 | Poco: solo páginas limpias |
| OnnxTR parseq | 21 | 22 | 10 | 86,9 | Poco: sin á, í, ó, ú ni ñ |
| OnnxTR crnn | 21 | 21 | 8 | 63,4 | Poco: sin á, í, ó, ú ni ñ |
| RapidOCR 1.2.3 | 15 | 21 | 7 | 36,7 | Reemplazado por 3.10.1 |

## 9.2 Cuánto le dejan a Haiku
Recortes, de 64, en los que dos motores no se ponen de acuerdo:

| Pareja | Digital | Escaneo bueno | Escaneo malo |
|---|---|---|---|
| Tesseract y RapidOCR 3.10.1 | 9 | 16 | 34 |
| Tesseract y CuneiForm | 16 | 58 | 64 |
| Tesseract y EasyOCR | 21 | 25 | 61 |

Cuando estas parejas coincidieron, siempre acertaron.

## 9.3 Consumo de Haiku

| Llamada | Tokens |
|---|---|
| 72 recortes de un documento completo | 91.577 |
| Relectura de 2 recortes | 74.664 |

- **Los OCR no gastan tokens.** Bajan el consumo solo si evitan llamadas a Haiku.
- **El costo fijo de cada llamada domina.** Mandar pocos recortes por documento, en una llamada por documento, casi no ahorra. Las pruebas de la sección 14 miden qué pasa al juntar recortes de varios documentos en una llamada.
- **Las cifras son del chat.** En Claude Code el costo fijo puede ser distinto y hay que medirlo de nuevo.

## 9.4 Modelos de visión locales por correr

| Modelo | Licencia | Estado |
|---|---|---|
| PaddleOCR-VL (0,9 mil millones de parámetros) | Apache 2.0 | **Javier ordenó instalarlo y correrlo.** El programa se instaló en el chat; sus pesos estaban bloqueados |
| GLM-OCR (0,9 mil millones) | MIT, con un componente Apache 2.0 | **Javier ordenó instalarlo y correrlo.** La instalación se interrumpió al decidir pasar a Code |

---

# 10. Estado

## 10.1 Cerrado y en prueba
- **Estructura de la base.** El esquema pasa 48 pruebas. Los registros de esas pruebas son inventados, existen solo en memoria mientras corren y no tocan `transcripcion_pdf_convocatoria.sqlite`.

**Desarrollado y en prueba, sin validar:**

- Programas de lectura: leyeron completa una muestra digital.
- Comparación de 10 motores: con esa misma muestra y dos escaneos simulados.

## 10.2 Cómo rige hoy cada punto
1. **Cierre de un documento:** exige tres lecturas por cuadro y ninguna incidencia abierta.
2. **Texto interno del PDF:** solo califica lecturas. No transcribe.
3. **Estructura de la base:** cerrada. No se modifica. Sus límites conocidos están en la sección 6.9.
4. **Datos de la base:** ninguno. No se carga nada.
5. **`CLAUDE.md` de la raíz:** no se modifica.
6. **Descarga de PDF:** solo los 20 del paquete, con el bloque de permisos aprobado.

## 10.3 No verificado
Es un registro de lo que no se ha comprobado. No es una lista de tareas.

- Ningún PDF escaneado real.
- Haiku sobre imágenes degradadas.
- Detección de cuadros en escaneos o páginas inclinadas.
- Formatos anteriores a la versión 2.0.
- Instalación y ejecución en Windows.
- Más de un documento por llamada a Haiku.

## 10.4 Límites conocidos de lo construido
- Los recortes dependen de las líneas del formato U.FT.05.007.013, versión 2.0.
- En el formato en blanco con líneas incompletas, los tres cuadros de la fecha se unieron en uno.
- Los programas trabajan un documento a la vez.

---

# 11. Trabajo ordenado

Hay **una sola tarea ordenada**: preparar las herramientas elegidas y correr las pruebas de rendimiento, con las instrucciones de la sección 14.

Al entregar el informe de la sección 14.9, el trabajo termina. No hay más tareas.

---

# 12. Cómo arrancar en Claude Code

## 12.1 Obtener el trabajo
Los pasos están en la sección 14.3. La rama se pide por su nombre, `2-pdf-convocatoria`, porque GitHub muestra por defecto una versión vieja (`esqueleto-base-datos`).

## 12.2 Equipo de Javier
Windows, Intel i3-10100 (4 núcleos, 8 hilos), 24 GB de memoria, disco NVMe y tarjeta GTX 650 Ti de 2 GB, que no sirve para modelos de visión actuales. Todo corre en el procesador.

## 12.3 Versiones con las que funcionó
Ubuntu 24.04, Python 3.13.18.

| Componente | Versión |
|---|---|
| pypdfium2 | 5.15.2 |
| OpenCV (`opencv-python`) | 5.0.0.93 |
| NumPy | 2.5.3 |
| pytesseract | 0.3.13 |
| Tesseract, con el idioma `spa` | 5.3.4 |
| EasyOCR | 1.7.2 |
| PyTorch | 2.16.0 |
| RapidOCR | 3.10.1 |
| ONNX Runtime | 1.29.0 |
| OnnxTR | 0.10.0 |
| Calamari, en un entorno aparte con Python 3.10 | 2.3.1 |

Esta tabla registra lo que se usó en el chat. **No es la lista de instalación:** solo se instala lo de la sección 14.4.

Estas versiones corrieron en el entorno Linux del chat. **El trabajo nuevo se hace en Windows**, con los pasos de la sección 14.3.

## 12.4 Comprobar que todo llegó bien

```powershell
cd C:\Veedu\2_pdf_convocatoria
py -3.12 pruebas\pruebas_base_datos.py
```

Debe responder `48 pasan; 0 fallan []`. No necesita ningún PDF, motor de OCR ni paquete adicional.

## 12.5 Primer mensaje para la sesión nueva

> Trabajas solo en `2_pdf_convocatoria/`, en la rama `2-pdf-convocatoria`; no toques las otras áreas, la raíz ni las demás ramas. Lee completo `2_pdf_convocatoria/DOCUMENTO_DE_MIGRACION.md`; los límites en GitHub de su sección 1.4 no se levantan con ninguna aprobación general. Donde difiera del `CLAUDE.md` de la raíz, manda ese documento. La base `transcripcion_pdf_convocatoria.sqlite` está vacía y así se queda.
>
> Tu única tarea es la sección 14: preparar las herramientas elegidas y correr las pruebas de rendimiento, individuales y en combinación, con un mismo paquete de 20 convocatorias al azar. No definas rutas.
>
> Tu primera respuesta debe traer, en un solo bloque, todos los permisos de la sección 14.2 y los dos límites que debo fijar. No instales ni descargues nada antes de que lo apruebe. Cuando lo apruebe, trabaja de forma autónoma hasta entregar el informe de la sección 14.9 y detente ahí. No subas nada al repositorio. Lo que no esté escrito en el documento no está ordenado: no lo llenes, no lo propongas y no lo dejes como duda.

---

# 13. Inventario de archivos

Todos están en `2_pdf_convocatoria/`.

| Archivo | Contenido |
|---|---|
| `README.md` | Entrada al espacio |
| `DOCUMENTO_DE_MIGRACION.md` | Este documento |
| `esqueleto_base_datos.sql` | Esquema, formato base y sentencias de carga |
| `transcripcion_pdf_convocatoria.sqlite` | La base de este espacio, creada con ese esquema. Solo estructura, sin datos |
| `recorte.py` | Página a imagen y ubicación de cuadros. En prueba |
| `lectura.py` | Asignación a cabeceras, OCR, calibración, casillas y hojas para Haiku. En prueba |
| `cargar.py` | Comparación de lecturas y reporte. En prueba |
| `HERRAMIENTAS.md` | Herramientas del método en prueba, con licencias y límites |
| `informe_motores_ocr.md` | Resultado de la prueba de motores |
| `.gitignore` | Permite subir `transcripcion_pdf_convocatoria.sqlite` |
| `pruebas/pruebas_base_datos.py` | Las 48 pruebas del esquema. Corren en memoria |

**Qué no está, a propósito:** lecturas y base de la prueba, escaneos simulados y los programas que los fabricaban, los PDF y la hoja de cálculo de Javier (sección 4.3), el video y los pesos de los motores.

---

# 14. Pruebas de rendimiento: preparación y ejecución

**Objetivo:** medir con datos reales cada herramienta por separado y en combinación, para que Javier tenga datos. **Estas pruebas no deciden rutas, no validan el proceso y no cargan datos a la base.**

Cada instrucción indica su origen:

| Marca | Significado |
|---|---|
| **Chat** | Funcionó en el chat, que corre en Linux. En Windows no se ha ejecutado |
| **Oficial** | Sale de la documentación oficial (sección 14.10). No se ha ejecutado en este proyecto |
| **Diseño** | Método fijado en este documento para cumplir la orden. Se sigue como está escrito |

## 14.1 Orden de trabajo
1. Presentar a Javier **todos los permisos en un solo bloque** (14.2) y esperar su respuesta. Antes de eso no se instala ni se descarga nada.
2. Instalar solo las herramientas elegidas (14.4). El equipo ya viene preparado por Javier (14.3).
3. Comprobar cada herramienta con una sola página (14.5).
4. Formar el paquete aleatorio de 20 convocatorias (14.6).
5. Correr las pruebas individuales (14.7).
6. Calcular las combinaciones (14.8).
7. Entregar el informe y detenerse (14.9).

Después del paso 1 el trabajo es autónomo hasta el paso 7.

## 14.2 Permisos que se piden al inicio, en bloque

La sesión nueva copia esta tabla en su primer mensaje. Javier responde una sola vez: "apruebo todo", o los números que no aprueba, más los dos límites.

| N.º | Permiso | Para qué | Alcance |
|---|---|---|---|
| 1 | Usar los programas que Javier instala en 14.3 | Poppler, Tesseract, Python y Git | Solo esos. La sesión no instala programas de Windows |
| 2 | Instalar paquetes de Python | Las demás herramientas | Solo la lista de 14.4, en dos entornos aislados |
| 3 | Usar Ollama, que Javier instala en 14.3 | Correr GLM-OCR | Solo con GLM-OCR |
| 4 | Descargar modelos | EasyOCR, PaddleOCR-VL y GLM-OCR | Solo esos modelos |
| 5 | Conectarse a los sitios de 14.3 | Instalar y descargar | Solo esos sitios |
| 6 | Leer la columna D de la hoja de cálculo | Hacer el sorteo | Solo lectura |
| 7 | Descargar de Drive los PDF sorteados | Formar el paquete | 20 PDF. Si alguno no se puede abrir, su reemplazo según 14.6 |
| 8 | Crear la carpeta `C:\pruebas_pdf_convocatoria\` | Guardar paquete, lecturas y resultados | Fuera del repositorio |
| 9 | Usar Haiku para leer recortes del paquete | Medir su lectura y su consumo | Hasta el límite A |
| 10 | Correr sin pedir más confirmaciones | Trabajo autónomo | Hasta entregar el informe |

**Límites que fija Javier en la misma respuesta**

| Límite | Referencia para decidir |
|---|---|
| **A. Máximo de tokens de Haiku** | En el chat, un documento costó 91.577 tokens. Con una llamada por documento, 20 serían cerca de 1.830.000. Si no se fija límite, Haiku no se corre |
| **B. Máximo de horas por herramienta** | No se sabe cuánto tardan PaddleOCR-VL y GLM-OCR en este procesador. Se mide primero una página y se proyecta. Si no se fija límite, esas dos se detienen en la comprobación de una página |

**Lo que no se autoriza con este bloque**
- Escribir en `transcripcion_pdf_convocatoria.sqlite` o en cualquier otra base.
- Subir algo al repositorio.
- Salir de los límites en GitHub de la sección 1.4.
- Descargar otros PDF o instalar otras herramientas.
- Modificar la hoja de cálculo o los archivos de Drive.

## 14.3 Preparar el equipo

El equipo es **Windows** y todo se instala y corre en Windows. No se usa Ubuntu, WSL, Docker ni ninguna máquina virtual.

**Paso 1. Instalar los programas.** En PowerShell, una línea a la vez. Lo que ya esté instalado se omite.

```powershell
winget install -e --id Git.Git
winget install -e --id Python.Python.3.12
winget install -e --id oschwartz10612.Poppler
winget install -e --id Ollama.Ollama
winget install -e --id UB-Mannheim.TesseractOCR -i
```

El último abre el instalador de Tesseract. En **Additional language data** hay que marcar **Spanish**; sin eso no lee español.

**Paso 2. Dejar listas las variables.** En PowerShell:

```powershell
[Environment]::SetEnvironmentVariable("Path", [Environment]::GetEnvironmentVariable("Path","User") + ";C:\Program Files\Tesseract-OCR", "User")
[Environment]::SetEnvironmentVariable("PYTHONUTF8", "1", "User")
```

La primera permite encontrar Tesseract. La segunda evita errores de Python con tildes, ñ, ☒ y ☐ en Windows.

**Paso 3. Comprobar.** Cerrar PowerShell, abrir uno nuevo y ejecutar:

```powershell
git --version
py -3.12 --version
pdfinfo -v
ollama --version
tesseract --list-langs
```

Los cinco deben responder, y el último debe mostrar `spa`.

**Paso 4. Traer el trabajo.**

```powershell
cd C:\
git clone -b 2-pdf-convocatoria https://github.com/jncubillosn-lab/Veedu
```

**Paso 5. Abrir Claude Code.** En la aplicación de Claude, pestaña **Code**, abrir la carpeta `C:\Veedu` y elegir el modo **Auto** en el selector de modo. Desde una terminal es lo mismo con `claude --permission-mode auto` dentro de esa carpeta. Después se pega el mensaje de la sección 12.5.

**Los cinco pasos los hace Javier antes de empezar.** Si alguno falta al abrir la sesión, se incluye en el primer mensaje con los permisos.

**Modo automático.** Ejecuta sin preguntar, con una revisión de seguridad en segundo plano. Si bloquea tres acciones seguidas o veinte en total, vuelve a preguntar. No se usa el modo que omite todos los permisos.

**La aprobación de 14.2 y el modo automático son cosas distintas.** La primera es la autorización de Javier; el segundo evita que el programa pregunte por cada orden. Se necesitan las dos.

**Origen de los pasos.** Los identificadores de Poppler, Tesseract y Ollama salen del catálogo de WinGet; el uso de Claude Code en Windows, de su documentación oficial. **Nada de esto se ha ejecutado todavía en el equipo de Javier:** en el chat las herramientas corrieron en Linux.

**Sitios a los que se conecta**

| Sitio | Para qué |
|---|---|
| `pypi.org`, `files.pythonhosted.org` | Paquetes de Python |
| `github.com` y su servicio de descargas | Repositorio, Poppler y modelos de EasyOCR |
| `huggingface.co`, `modelscope.cn`, `aistudio.baidu.com`, `paddle-model-ecology.bj.bcebos.com` | Modelos de PaddleOCR-VL |
| `ollama.com` y su registro de modelos | GLM-OCR |
| `docs.google.com`, `drive.google.com` | Hoja de cálculo y PDF |

## 14.4 Herramientas elegidas e instalación

**Solo se instalan estas.** Son las que Javier eligió, menos CuneiForm. Quedan fuera PyMuPDF, unpaper, ImageMagick, Calamari, Ocrad, GOCR, OnnxTR, RapidOCR 1.2.3, Kraken, Surya, DeepSeek-OCR y RapidFuzz.

| Propósito | Herramientas |
|---|---|
| 1. Lectura de metadatos | Poppler (`pdfinfo`, `pdffonts`, `pdfimages`), pypdfium2, pdfplumber |
| 3. Preparación de la imagen y ubicación de cuadros | pypdfium2, OpenCV, img2table |
| 4. Lectura visual con OCR | Tesseract, RapidOCR 3.10.1, EasyOCR |
| 5. Lectura visual con modelos de visión | Haiku, PaddleOCR-VL, GLM-OCR |

**Texto interno del PDF.** Se lee con pypdfium2 y sirve **solo para calificar** las lecturas. No participa como lector ni entra a ninguna combinación. No se instala nada adicional para leerlo.

**CuneiForm no se instala.** Javier lo eligió, pero en Windows no se encontró una descarga oficial vigente: solo un programa antiguo en un sitio de descargas de terceros. No se instala desde ahí ni se busca un reemplazo.

### Entorno 1: metadatos, imagen y OCR

```powershell
py -3.12 -m venv C:\pruebas_pdf_convocatoria\entorno_ocr
C:\pruebas_pdf_convocatoria\entorno_ocr\Scripts\python.exe -m pip install pypdfium2==5.15.2 pdfplumber==0.11.11 opencv-python==5.0.0.93 opencv-contrib-python==5.0.0.93 opencv-python-headless==5.0.0.93 numpy==2.5.3 img2table==2.0.0 pytesseract==0.3.13 rapidocr==3.10.1 onnxruntime==1.29.0 easyocr==1.7.2
```

Origen: Chat, con esas versiones. Se comprobó en PyPI que todas tienen paquete para Windows de 64 bits con Python 3.12 y que son compatibles entre sí. Las tres variantes de OpenCV van con la misma versión porque comparten carpeta y se sobrescriben.

### Entorno 2: PaddleOCR-VL

```powershell
py -3.12 -m venv C:\pruebas_pdf_convocatoria\entorno_paddle
C:\pruebas_pdf_convocatoria\entorno_paddle\Scripts\python.exe -m pip install paddlepaddle==3.3.1 "paddleocr[doc-parser]==3.8.0"
```

Origen: Oficial. Se comprobó en PyPI que tienen paquete para Windows de 64 bits con Python 3.12 y que son compatibles entre sí. Va en un entorno aparte para que sus dependencias no cambien las del entorno 1.

**Riesgo conocido:** la documentación de PaddleOCR 3.3.2 indica que funciona en procesador x64 con PaddlePaddle. Una página de PaddleX 3.3 dice lo contrario, y la de PaddleX 3.7 no lo aclara. La comprobación de una página (14.5) lo resuelve.

### GLM-OCR

```powershell
ollama pull glm-ocr:bf16
ollama pull glm-ocr:q8_0
```

Origen: Oficial. La versión `bf16` ocupa entre 2,2 y 2,7 GB y la `q8_0` entre 1,6 y 1,8 GB, según la página de Ollama que se consulte. Son dos configuraciones del mismo lector.

### Haiku
No se instala. Lee mediante un agente auxiliar configurado con el modelo Haiku, como en el chat. **Ningún otro modelo de Claude lee los recortes.**

## 14.5 Configuración y comprobación de cada herramienta

Antes del paquete, cada herramienta procesa **una página** de `2026-C2451.pdf`. Si ese archivo no está en el equipo, se usa la primera página del primer PDF sorteado. Se registra versión instalada, si funcionó, cuánto tardó y cuánta memoria usó.

### Metadatos

```powershell
pdfinfo documento.pdf
pdffonts documento.pdf
pdfimages -list documento.pdf
```

```python
import pypdfium2, pdfplumber
d = pypdfium2.PdfDocument("documento.pdf"); print(len(d), d.get_metadata_dict())
with pdfplumber.open("documento.pdf") as p: print(len(p.pages), p.metadata)
```

### Imagen y cuadros

| Herramienta | Configuración base | Variantes por medir |
|---|---|---|
| pypdfium2 | 300 puntos por pulgada, como en `recorte.py` | 200 y 400 |
| OpenCV | `recorte.py` tal como está | Ninguna |
| img2table | `implicit_rows=False`, `borderless_tables=False` | `implicit_rows=True` |

```python
from img2table.document import Image
for tabla in Image(src="pagina.png").extract_tables(implicit_rows=False, borderless_tables=False):
    for fila in tabla.content.values():
        for celda in fila: print(celda.bbox.x1, celda.bbox.y1, celda.bbox.x2, celda.bbox.y2)
```

### OCR

| Herramienta | Configuración base | Variantes por medir |
|---|---|---|
| Tesseract | Idioma `spa`; modos de página 6, 7, 10 y 8, en ese orden, hasta obtener texto | Ampliada 1,5 veces; reducida a 0,75; blanco y negro |
| RapidOCR 3.10.1 | Modelos incluidos (PP-OCRv6) | Ampliada 1,5 veces; reducida a 0,75 |
| EasyOCR | `Reader(['es'], gpu=False)` | Reducida a 0,75 y a 0,5 |

**RapidOCR: error que ya ocurrió en el chat.** Si una llamada usa `use_det=False`, el lector queda así para las siguientes y falla. Se indican siempre los tres valores:

```python
from rapidocr import RapidOCR
lector = RapidOCR(params={"Global.log_level": "error"})
r = lector(imagen, use_det=True, use_cls=True, use_rec=True)
if not r.txts: r = lector(imagen, use_det=False, use_cls=False, use_rec=True)
```

**EasyOCR y RapidOCR** devuelven fragmentos con posición. Se ordenan por renglón y luego de izquierda a derecha antes de comparar. `lectura.py` ya lo hace para EasyOCR.

### Modelos de visión

**PaddleOCR-VL**

```python
from paddleocr import PaddleOCRVL
lector = PaddleOCRVL(device="cpu", use_layout_detection=False)
for r in lector.predict("recorte.png", prompt_label="ocr"): print(r.json)
```

Variante: página completa, con `use_layout_detection=True`.

**GLM-OCR**

```python
import base64, json, urllib.request
imagen = base64.b64encode(open("recorte.png", "rb").read()).decode()
datos = {"model": "glm-ocr:bf16", "prompt": "Text Recognition:", "images": [imagen], "stream": False, "options": {"temperature": 0}}
pedido = urllib.request.Request("http://localhost:11434/api/generate", json.dumps(datos).encode(), {"Content-Type": "application/json"})
print(json.load(urllib.request.urlopen(pedido))["response"])
```

Variante: `glm-ocr:q8_0`.

**Haiku.** Sigue las reglas de la sección 7.4. Variantes: un documento por llamada, y recortes de varios documentos en una misma llamada. La segunda mide si agrupar reduce el consumo. La instrucción que se le dé se guarda literal junto a los resultados.

**Regla para los tres:** se pide transcripción literal. Lo que devuelvan se guarda sin corregir, aunque agreguen formato o texto que no está en la imagen. Un texto que ninguna otra herramienta vio se cuenta como posible invención.

## 14.6 Paquete aleatorio de 20 convocatorias

**Todas las herramientas trabajan con el mismo paquete.** Se sortea una sola vez y no se cambia.

1. Leer la columna D de las dos hojas y armar la lista completa: número de convocatoria, enlace, hoja y fila.
2. Quitar solo las filas sin enlace. Los números repetidos se conservan si tienen enlaces distintos. Se esperan unos 7.659 enlaces; si el total es distinto, se anota.
3. Ordenar la lista por hoja y fila, para que el sorteo se pueda repetir.
4. Sortear con la semilla fijada aquí, antes de ver la lista:

```python
import random
def sortear(lista, semilla=20261230):
    orden = list(lista)
    random.Random(semilla).shuffle(orden)
    return orden            # el paquete son los primeros 20 que se puedan abrir
```

5. Descargar en ese orden hasta tener 20 PDF. Si un enlace no abre o no es un PDF, se anota con su motivo y entra el siguiente del sorteo.
6. Guardar `paquete/lista.csv` con: posición en el sorteo, número, enlace, hoja, fila, archivo y huella SHA-256.
7. No se reemplaza ningún documento por ser antiguo, difícil, escaneado o de otro formato. Tampoco se repite el sorteo si el resultado no gusta.

**Qué puede pasar con el azar:** el paquete puede traer pocos escaneados, o ninguno. Se informa cuántos salieron. Si no alcanzan para medir esa ruta, se le dice a Javier; no se agregan escaneados a mano ni se simulan.

## 14.7 Pruebas individuales

Origen: Diseño.

### Qué lee cada herramienta
- **Por cuadro:** en los documentos donde se ubican las 22 cabeceras. Todos los lectores reciben los mismos recortes.
- **Por página completa:** en los 20 documentos, incluidos los de otro formato. `recorte.py` y `lectura.py` están hechos para el formato U.FT.05.007.013, versión 2.0. Si se detienen con otro formato, se registra como resultado y el documento sigue en la prueba por página.

### Contra qué se compara

| Referencia | Dónde sirve | Límite |
|---|---|---|
| Textos conocidos del formato: 18 para ajustar y 19 para comprobar | Documentos con el formato conocido, digitales o escaneados | No mide el contenido variable |
| Texto interno del PDF | Documentos digitales | Puede incluir texto que no se ve. Solo califica |
| Revisión de Javier | Contenido variable de los escaneados | No hay referencia automática. Se le entrega una lista de diferencias con su recorte |

El acuerdo entre dos herramientas no es una referencia: pueden equivocarse igual.

### Qué se mide

| Tipo de herramienta | Medidas |
|---|---|
| Metadatos | Documentos leídos, si distingue digital de escaneado, diferencias entre herramientas y tiempo |
| Imagen y cuadros | Cabeceras y cuadros ubicados, tinta que queda fuera de los cuadros, documentos detenidos y tiempo |
| OCR y modelos de visión | Cuadros exactos; aciertos por tipo de texto (cabeceras, números y fechas, texto corto, texto largo, correos y enlaces); palabras faltantes y palabras inventadas por página; textos de verificación acertados; fallos, tiempo y memoria |
| Haiku | Lo mismo, más tokens por llamada, por documento y por recorte |

"Exacto" ignora solo saltos de línea y espacios repetidos. Los resultados de digitales y escaneados se informan **siempre por separado**.

### Reglas de ejecución
- Cada lectura se guarda completa con herramienta, configuración, documento, página o cuadro, texto y tiempo.
- Las herramientas se corren una a la vez, para que los tiempos se puedan comparar.
- El ajuste de cada herramienta se elige solo con los 18 textos de calibración, nunca con los de verificación.
- El trabajo guarda avance por documento, de modo que una interrupción no obliga a empezar de cero.

## 14.8 Pruebas de combinación

Origen: Diseño. **No requieren volver a leer:** se calculan con las lecturas guardadas de todas las configuraciones.

| Combinación | Qué responde |
|---|---|
| OpenCV o img2table, con cada OCR | Con qué recortes lee mejor cada uno |
| Resolución de 200, 300 o 400, con cada OCR | Cuánta calidad se gana y cuánto tiempo cuesta |
| Dos OCR: las 3 parejas | Cuánto se resuelve sin gastar tokens |
| Un OCR y un modelo de visión local: las 6 parejas | Si dan una segunda fuente a los escaneados |
| Los dos modelos de visión locales | Si se equivocan igual o distinto |
| Tres lectores distintos | Cuánto mejora una tercera lectura y cuánto tiempo agrega |
| Cualquiera de las anteriores más Haiku en los cuadros sin acuerdo | Consumo real de cada camino |

Las variantes que cambian la imagen (resolución o recortes) sí necesitan su propia lectura, y se hacen en las pruebas individuales. Para no multiplicar el tiempo, las resoluciones de 200 y 400 y los recortes de img2table se corren solo con los OCR.

**Medidas de cada combinación**
1. Cuadros en que coinciden y es correcto.
2. **Cuadros en que coinciden y es incorrecto.** Es la más importante: son errores que nadie revisaría.
3. Cuadros sin acuerdo, que pasarían a Haiku o a revisión.
4. Tiempo total por documento.
5. Tokens de Haiku por documento.

## 14.9 Trabajo autónomo y entrega

**Mientras trabaja, la sesión no pregunta.** Aplica estas reglas:

| Situación | Qué hace |
|---|---|
| Una herramienta no instala o falla | Dos intentos. Si sigue fallando, anota el error exacto y continúa con las demás. No la reemplaza por otra |
| Una herramienta supera el límite B | La detiene, conserva lo leído e informa cuántos documentos alcanzó |
| Haiku llega al límite A | Lo detiene e informa cuántos recortes alcanzó |
| Un documento detiene un programa | Lo anota y sigue con el siguiente |
| Hace falta algo que no está en 14.2 | No lo hace. Lo anota en el informe como no realizado y sigue con lo demás |

**Dónde queda todo:** en `C:\pruebas_pdf_convocatoria\`, fuera del repositorio.

```
paquete/       los 20 PDF y lista.csv
lecturas/      lecturas completas por herramienta y configuración
resultados/    tablas de medidas e informe
programas/     programas de la prueba
```

**Informe final para Javier**
1. Al inicio, lo que falló, lo que no se corrió y lo que quedó incompleto.
2. Composición del paquete: años, formatos, digitales y escaneados.
3. Tabla de cada herramienta por separado.
4. Tabla de combinaciones.
5. Consumo de Haiku.
6. Lista de diferencias que Javier debe revisar, con su recorte.

El informe presenta resultados. No propone rutas, tareas ni cambios.

Al entregar el informe, la sesión se detiene. No sube programas ni informe al repositorio, no carga datos y no define rutas.

## 14.10 Fuentes de estas instrucciones

| Tema | Fuente |
|---|---|
| PaddleOCR-VL: procesador, Python, parámetros | `https://www.paddleocr.ai/v3.3.2/en/version3.x/pipeline_usage/PaddleOCR-VL.html` |
| PaddleOCR-VL: versiones recientes | `https://paddlepaddle.github.io/PaddleX/3.7/en/pipeline_usage/tutorials/ocr_pipelines/PaddleOCR-VL.html` |
| PaddleOCR-VL: advertencia sobre el procesador | `https://paddlepaddle.github.io/PaddleX/3.3/en/pipeline_usage/tutorials/ocr_pipelines/PaddleOCR-VL.html` |
| GLM-OCR | `https://github.com/zai-org/GLM-OCR` y `https://ollama.com/library/glm-ocr` |
| Ollama: instalación y lectura de imágenes | `https://docs.ollama.com/windows` y `https://docs.ollama.com/api/generate` |
| img2table | `https://pypi.org/project/img2table` |
| Claude Code en Windows | `https://code.claude.com/docs/en/setup` |
| Tesseract en Windows | `https://github.com/UB-Mannheim/tesseract/wiki` |
| Poppler en Windows | `https://github.com/oschwartz10612/poppler-windows` |
| PaddlePaddle en Windows | `https://pypi.org/project/paddlepaddle/` |
| Claude Code: modo automático | `https://code.claude.com/docs/en/permission-modes` |
| Versiones y errores conocidos de los OCR | Pruebas de este chat |

---

# Anexo A. Esquema completo de la base de datos

Archivo `esqueleto_base_datos.sql`.

```sql
/* SUPUESTOS DECLARADOS
   1. Las casillas se transcriben como se ven: ☒ o ☐. El signo ⛝ de la capa de texto equivale a ☒.
   2. archivo = número de convocatoria + '_' + identificador de Drive (hay números repetidos).
   3. Una celda de cabecera vacía continúa la cabecera anterior (caso de "Perfil requerido").
   4. Los saltos de línea se guardan como se leen. Al COMPARAR se ignoran solo saltos, tabulaciones y espacios repetidos.
   5. Las cabeceras se guardan y se comparan en una sola línea.
   6. Del pie de página se valida "Código ... Versión"; la numeración de página no, porque varía.
   7. El logo es imagen: se guarda en textos_fijos, pero no se usa para validar.
   8. Un documento se cierra solo con tres lecturas de métodos distintos por cuadro.
   9. Una cabecera se identifica por dos vías: su posición en el formato y su texto. Una vía basta para
      seguir leyendo. Si el texto difiere y ningún otro método lo confirma, la incidencia queda abierta.
  10. Un documento cerrado no se reabre ni recibe registros en transcripcion, lecturas o validaciones.
      Los errores que se hallen después van a correcciones.
  11. Con 25 documentos detenidos no se empieza ninguno nuevo hasta resolver alguno (tope ajustable).
  12. Textos conocidos: 18 de calibración y 19 de verificación; el cierre exige solo los de verificación.
  13. Un texto armado con partes de varias lecturas vale si cada palabra, junto a una vecina, la leyeron igual
      al menos dos métodos distintos. Que sean de distinto origen lo exige el programa al resolver las diferencias.
*/
PRAGMA foreign_keys = ON;          -- activar en cada conexión
PRAGMA recursive_triggers = ON;    -- activar en cada conexión

CREATE TABLE cabeceras (
    numero_cabecera INTEGER PRIMARY KEY,
    cabecera        TEXT    NOT NULL,
    tipo_cuadros    TEXT    NOT NULL CHECK (tipo_cuadros IN ('fijo','opciones','variable')),
    cuadros_base    INTEGER,          -- NULL = variable, sin tope
    texto_impreso   TEXT
);

CREATE TABLE opciones (
    numero_cabecera INTEGER NOT NULL REFERENCES cabeceras,
    numero_cuadro   INTEGER NOT NULL,
    opcion          TEXT    NOT NULL,
    PRIMARY KEY (numero_cabecera, numero_cuadro)
);

CREATE TABLE textos_fijos (
    elemento TEXT PRIMARY KEY,
    texto    TEXT NOT NULL
);

-- ===== DATOS =====
CREATE TABLE lotes (
    numero_lote INTEGER PRIMARY KEY,
    estado      TEXT NOT NULL DEFAULT 'abierto' CHECK (estado IN ('abierto','cerrado'))
);

CREATE TABLE documentos (
    archivo     TEXT PRIMARY KEY,
    numero_lote INTEGER REFERENCES lotes,   -- lo asigna la base
    estado      TEXT NOT NULL DEFAULT 'pendiente'
                CHECK (estado IN ('pendiente','en_proceso','detenido','cerrado'))
);

CREATE TABLE transcripcion (
    archivo         TEXT    NOT NULL REFERENCES documentos,
    numero_cabecera INTEGER NOT NULL REFERENCES cabeceras,
    cabecera        TEXT    NOT NULL,
    numero_cuadro   INTEGER NOT NULL CHECK (numero_cuadro >= 1),   -- sin máximo
    opcion          TEXT,
    contenido       TEXT    NOT NULL DEFAULT '',
    estado_lectura  TEXT    NOT NULL DEFAULT 'pendiente'
                    CHECK (estado_lectura IN ('pendiente','leido','en_blanco','no_leido')),
    PRIMARY KEY (archivo, numero_cabecera, numero_cuadro),
    CHECK ((estado_lectura = 'leido') = (contenido <> ''))
);

-- ===== CONTROL DEL PROCESO =====
-- Todo lo que lee cada método entra aquí primero, incluso cabeceras desconocidas
CREATE TABLE lecturas (
    archivo        TEXT    NOT NULL REFERENCES documentos,
    metodo         TEXT    NOT NULL,
    numero_cabecera_posicion INTEGER NOT NULL DEFAULT 0 CHECK (numero_cabecera_posicion >= 0),  -- 0 = no ubicada
    cabecera_leida TEXT    NOT NULL,
    numero_cuadro  INTEGER NOT NULL CHECK (numero_cuadro >= 1),
    texto          TEXT    NOT NULL DEFAULT '',
    estado_lectura TEXT    NOT NULL CHECK (estado_lectura IN ('leido','en_blanco','no_leido')),
    PRIMARY KEY (archivo, metodo, numero_cabecera_posicion, cabecera_leida, numero_cuadro),
    CHECK ((estado_lectura = 'leido') = (texto <> ''))
);
CREATE UNIQUE INDEX una_lectura_por_posicion ON lecturas (archivo, metodo, numero_cabecera_posicion, numero_cuadro)
    WHERE numero_cabecera_posicion > 0;

-- numero_cabecera: por posición y, si no la hay, por texto. 0 = desconocida
CREATE VIEW lecturas_identificadas AS
    SELECT l.*,
           COALESCE((SELECT numero_cabecera FROM cabeceras WHERE numero_cabecera = l.numero_cabecera_posicion),
                    (SELECT numero_cabecera FROM cabeceras WHERE trim(replace(replace(replace(replace(replace(replace(replace(cabecera,'⛝','☒'),char(13),' '),char(10),' '),char(9),' '),' ',char(1)||char(2)),char(2)||char(1),''),char(1)||char(2),' ')) = trim(replace(replace(replace(replace(replace(replace(replace(l.cabecera_leida,'⛝','☒'),char(13),' '),char(10),' '),char(9),' '),' ',char(1)||char(2)),char(2)||char(1),''),char(1)||char(2),' '))),
                    0) AS numero_cabecera
    FROM lecturas l;

-- Correcciones: el original de transcripcion se conserva
CREATE TABLE correcciones (
    id                  INTEGER PRIMARY KEY,
    archivo             TEXT    NOT NULL,
    numero_cabecera     INTEGER NOT NULL,
    numero_cuadro       INTEGER NOT NULL,
    contenido_corregido TEXT    NOT NULL,
    motivo              TEXT    NOT NULL CHECK (motivo <> ''),
    FOREIGN KEY (archivo, numero_cabecera, numero_cuadro)
        REFERENCES transcripcion (archivo, numero_cabecera, numero_cuadro)
);

-- Lo que cada método leyó en el lugar de cada texto conocido
CREATE TABLE validaciones (
    archivo     TEXT NOT NULL REFERENCES documentos,
    metodo      TEXT NOT NULL,
    referencia  TEXT NOT NULL,
    texto_leido TEXT NOT NULL,      -- vacío = no lo encontró
    PRIMARY KEY (archivo, metodo, referencia)
);

CREATE TABLE incidencias (
    id              INTEGER PRIMARY KEY,
    archivo         TEXT NOT NULL REFERENCES documentos,
    tipo            TEXT NOT NULL CHECK (tipo IN ('cabecera_desconocida','cuadro_de_mas','no_leido',
                                                  'lecturas_distintas','texto_conocido_difiere',
                                                  'cabecera_texto_difiere','cabecera_contradictoria',
                                                  'cabecera_sin_posicion')),
    cabecera        TEXT,
    numero_cuadro   INTEGER,
    metodo          TEXT,
    detalle         TEXT NOT NULL,
    resuelta        INTEGER NOT NULL DEFAULT 0 CHECK (resuelta IN (0,1)),
    resolucion      TEXT NOT NULL DEFAULT '',   -- qué se decidió: retroalimenta el proceso
    CHECK (resuelta = 0 OR resolucion <> '')
);

-- grupo 'calibracion': ajusta la lectura. grupo 'verificacion': comprueba; nunca se entrega al lector
CREATE VIEW textos_conocidos (referencia, texto, grupo) AS
    SELECT 'Cabecera ' || numero_cabecera, cabecera,
           CASE WHEN numero_cabecera % 2 = 1 THEN 'calibracion' ELSE 'verificacion' END FROM cabeceras
    UNION ALL SELECT 'Opción ' || numero_cabecera || '.' || numero_cuadro, opcion,
           CASE WHEN numero_cabecera IN (5, 11) THEN 'calibracion' ELSE 'verificacion' END FROM opciones
    UNION ALL SELECT 'Texto impreso ' || numero_cabecera, texto_impreso, 'calibracion'
           FROM cabeceras WHERE texto_impreso IS NOT NULL
    UNION ALL SELECT elemento, texto,
           CASE WHEN elemento = 'Encabezado' THEN 'calibracion' ELSE 'verificacion' END
           FROM textos_fijos WHERE elemento <> 'Logo (es imagen)';

CREATE VIEW resultado_validaciones AS
    SELECT v.archivo, v.metodo, v.referencia,
           CASE WHEN v.texto_leido = '' THEN 'ausente'
                WHEN trim(replace(replace(replace(replace(replace(replace(replace(v.texto_leido,'⛝','☒'),char(13),' '),char(10),' '),char(9),' '),' ',char(1)||char(2)),char(2)||char(1),''),char(1)||char(2),' ')) = trim(replace(replace(replace(replace(replace(replace(replace(k.texto,'⛝','☒'),char(13),' '),char(10),' '),char(9),' '),' ',char(1)||char(2)),char(2)||char(1),''),char(1)||char(2),' ')) THEN 'coincide'
                ELSE 'difiere' END AS resultado,
           v.texto_leido, k.texto AS texto_esperado
    FROM validaciones v LEFT JOIN textos_conocidos k USING (referencia);

-- ===== REGLAS AUTOMÁTICAS =====
CREATE TRIGGER no_sobrescribir BEFORE UPDATE ON transcripcion
WHEN OLD.estado_lectura NOT IN ('pendiente','no_leido')
BEGIN SELECT RAISE(ABORT, 'el cuadro ya fue transcrito'); END;

CREATE TRIGGER no_borrar_transcripcion BEFORE DELETE ON transcripcion
BEGIN SELECT RAISE(ABORT, 'no se borra'); END;
CREATE TRIGGER no_cambiar_lectura BEFORE UPDATE ON lecturas
BEGIN SELECT RAISE(ABORT, 'una lectura no se modifica'); END;
CREATE TRIGGER no_borrar_lectura BEFORE DELETE ON lecturas
BEGIN SELECT RAISE(ABORT, 'no se borra'); END;
CREATE TRIGGER no_borrar_incidencia BEFORE DELETE ON incidencias
BEGIN SELECT RAISE(ABORT, 'no se borra'); END;

CREATE TRIGGER marca_en_proceso BEFORE INSERT ON lecturas
BEGIN UPDATE documentos SET estado = 'en_proceso' WHERE archivo = NEW.archivo AND estado = 'pendiente'; END;

-- Ni la posición ni el texto identifican: se guarda y se detiene el documento
CREATE TRIGGER cabecera_desconocida AFTER INSERT ON lecturas
WHEN (SELECT numero_cabecera FROM cabeceras WHERE numero_cabecera = NEW.numero_cabecera_posicion) IS NULL AND (SELECT numero_cabecera FROM cabeceras WHERE trim(replace(replace(replace(replace(replace(replace(replace(cabecera,'⛝','☒'),char(13),' '),char(10),' '),char(9),' '),' ',char(1)||char(2)),char(2)||char(1),''),char(1)||char(2),' ')) = trim(replace(replace(replace(replace(replace(replace(replace(NEW.cabecera_leida,'⛝','☒'),char(13),' '),char(10),' '),char(9),' '),' ',char(1)||char(2)),char(2)||char(1),''),char(1)||char(2),' '))) IS NULL
BEGIN
    INSERT INTO incidencias (archivo, tipo, cabecera, numero_cuadro, metodo, detalle)
    VALUES (NEW.archivo, 'cabecera_desconocida', NEW.cabecera_leida, NEW.numero_cuadro, NEW.metodo, NEW.texto);
    UPDATE documentos SET estado = 'detenido' WHERE archivo = NEW.archivo;
END;

-- Posición y texto señalan cabeceras distintas: se detiene el documento
CREATE TRIGGER cabecera_contradictoria AFTER INSERT ON lecturas
WHEN (SELECT numero_cabecera FROM cabeceras WHERE numero_cabecera = NEW.numero_cabecera_posicion) <> (SELECT numero_cabecera FROM cabeceras WHERE trim(replace(replace(replace(replace(replace(replace(replace(cabecera,'⛝','☒'),char(13),' '),char(10),' '),char(9),' '),' ',char(1)||char(2)),char(2)||char(1),''),char(1)||char(2),' ')) = trim(replace(replace(replace(replace(replace(replace(replace(NEW.cabecera_leida,'⛝','☒'),char(13),' '),char(10),' '),char(9),' '),' ',char(1)||char(2)),char(2)||char(1),''),char(1)||char(2),' ')))
BEGIN
    INSERT INTO incidencias (archivo, tipo, cabecera, numero_cuadro, metodo, detalle)
    VALUES (NEW.archivo, 'cabecera_contradictoria', NEW.cabecera_leida, NEW.numero_cuadro, NEW.metodo,
            'posición ' || NEW.numero_cabecera_posicion || ': ' || NEW.texto);
    UPDATE documentos SET estado = 'detenido' WHERE archivo = NEW.archivo;
END;

-- Solo el texto identifica: queda registrado, no frena
CREATE TRIGGER cabecera_sin_posicion AFTER INSERT ON lecturas
WHEN (SELECT numero_cabecera FROM cabeceras WHERE numero_cabecera = NEW.numero_cabecera_posicion) IS NULL AND (SELECT numero_cabecera FROM cabeceras WHERE trim(replace(replace(replace(replace(replace(replace(replace(cabecera,'⛝','☒'),char(13),' '),char(10),' '),char(9),' '),' ',char(1)||char(2)),char(2)||char(1),''),char(1)||char(2),' ')) = trim(replace(replace(replace(replace(replace(replace(replace(NEW.cabecera_leida,'⛝','☒'),char(13),' '),char(10),' '),char(9),' '),' ',char(1)||char(2)),char(2)||char(1),''),char(1)||char(2),' '))) IS NOT NULL
BEGIN
    INSERT INTO incidencias (archivo, tipo, cabecera, numero_cuadro, metodo, detalle, resuelta, resolucion)
    VALUES (NEW.archivo, 'cabecera_sin_posicion', NEW.cabecera_leida, NEW.numero_cuadro, NEW.metodo, NEW.texto,
            1, 'identificada por el texto exacto');
END;

-- Solo la posición identifica: se resuelve sola si otro método leyó bien esa cabecera
CREATE TRIGGER cabecera_texto_difiere AFTER INSERT ON lecturas
WHEN (SELECT numero_cabecera FROM cabeceras WHERE numero_cabecera = NEW.numero_cabecera_posicion) IS NOT NULL AND (SELECT numero_cabecera FROM cabeceras WHERE trim(replace(replace(replace(replace(replace(replace(replace(cabecera,'⛝','☒'),char(13),' '),char(10),' '),char(9),' '),' ',char(1)||char(2)),char(2)||char(1),''),char(1)||char(2),' ')) = trim(replace(replace(replace(replace(replace(replace(replace(NEW.cabecera_leida,'⛝','☒'),char(13),' '),char(10),' '),char(9),' '),' ',char(1)||char(2)),char(2)||char(1),''),char(1)||char(2),' '))) IS NULL
BEGIN
    INSERT INTO incidencias (archivo, tipo, cabecera, numero_cuadro, metodo, detalle)
    VALUES (NEW.archivo, 'cabecera_texto_difiere', (SELECT cabecera FROM cabeceras WHERE numero_cabecera = (SELECT numero_cabecera FROM cabeceras WHERE numero_cabecera = NEW.numero_cabecera_posicion)), NEW.numero_cuadro, NEW.metodo, NEW.cabecera_leida);
END;

CREATE TRIGGER confirma_cabecera AFTER INSERT ON incidencias
WHEN NEW.tipo = 'cabecera_texto_difiere' AND EXISTS (SELECT 1 FROM lecturas l, cabeceras c
     WHERE c.cabecera = NEW.cabecera AND l.archivo = NEW.archivo AND l.metodo <> NEW.metodo
     AND trim(replace(replace(replace(replace(replace(replace(replace(l.cabecera_leida,'⛝','☒'),char(13),' '),char(10),' '),char(9),' '),' ',char(1)||char(2)),char(2)||char(1),''),char(1)||char(2),' ')) = trim(replace(replace(replace(replace(replace(replace(replace(c.cabecera,'⛝','☒'),char(13),' '),char(10),' '),char(9),' '),' ',char(1)||char(2)),char(2)||char(1),''),char(1)||char(2),' ')))
BEGIN
    UPDATE incidencias SET resuelta = 1, resolucion = 'cabecera confirmada por otro método' WHERE id = NEW.id;
END;

CREATE TRIGGER confirma_cabecera_posterior AFTER INSERT ON lecturas
WHEN (SELECT numero_cabecera FROM cabeceras WHERE trim(replace(replace(replace(replace(replace(replace(replace(cabecera,'⛝','☒'),char(13),' '),char(10),' '),char(9),' '),' ',char(1)||char(2)),char(2)||char(1),''),char(1)||char(2),' ')) = trim(replace(replace(replace(replace(replace(replace(replace(NEW.cabecera_leida,'⛝','☒'),char(13),' '),char(10),' '),char(9),' '),' ',char(1)||char(2)),char(2)||char(1),''),char(1)||char(2),' '))) IS NOT NULL
BEGIN
    UPDATE incidencias SET resuelta = 1, resolucion = 'cabecera confirmada por el método ' || NEW.metodo
    WHERE archivo = NEW.archivo AND tipo = 'cabecera_texto_difiere' AND resuelta = 0 AND metodo <> NEW.metodo
      AND cabecera = (SELECT cabecera FROM cabeceras WHERE numero_cabecera = (SELECT numero_cabecera FROM cabeceras WHERE trim(replace(replace(replace(replace(replace(replace(replace(cabecera,'⛝','☒'),char(13),' '),char(10),' '),char(9),' '),' ',char(1)||char(2)),char(2)||char(1),''),char(1)||char(2),' ')) = trim(replace(replace(replace(replace(replace(replace(replace(NEW.cabecera_leida,'⛝','☒'),char(13),' '),char(10),' '),char(9),' '),' ',char(1)||char(2)),char(2)||char(1),''),char(1)||char(2),' '))));
END;

CREATE TRIGGER lecturas_distintas AFTER INSERT ON lecturas
WHEN EXISTS (SELECT 1 FROM lecturas_identificadas l WHERE l.archivo = NEW.archivo AND l.numero_cabecera > 0
             AND l.numero_cabecera = (SELECT numero_cabecera FROM lecturas_identificadas WHERE archivo = NEW.archivo AND metodo = NEW.metodo
         AND numero_cabecera_posicion = NEW.numero_cabecera_posicion AND cabecera_leida = NEW.cabecera_leida
         AND numero_cuadro = NEW.numero_cuadro)
             AND l.numero_cuadro = NEW.numero_cuadro AND l.metodo <> NEW.metodo
             AND (l.estado_lectura <> NEW.estado_lectura OR trim(replace(replace(replace(replace(replace(replace(replace(l.texto,'⛝','☒'),char(13),' '),char(10),' '),char(9),' '),' ',char(1)||char(2)),char(2)||char(1),''),char(1)||char(2),' ')) <> trim(replace(replace(replace(replace(replace(replace(replace(NEW.texto,'⛝','☒'),char(13),' '),char(10),' '),char(9),' '),' ',char(1)||char(2)),char(2)||char(1),''),char(1)||char(2),' '))))
BEGIN
    INSERT INTO incidencias (archivo, tipo, cabecera, numero_cuadro, metodo, detalle)
    VALUES (NEW.archivo, 'lecturas_distintas',
            (SELECT cabecera FROM cabeceras WHERE numero_cabecera = (SELECT numero_cabecera FROM lecturas_identificadas WHERE archivo = NEW.archivo AND metodo = NEW.metodo
         AND numero_cabecera_posicion = NEW.numero_cabecera_posicion AND cabecera_leida = NEW.cabecera_leida
         AND numero_cuadro = NEW.numero_cuadro)),
            NEW.numero_cuadro, NEW.metodo, NEW.texto);
END;

CREATE TRIGGER texto_conocido_difiere AFTER INSERT ON validaciones
WHEN COALESCE((SELECT grupo FROM textos_conocidos WHERE referencia = NEW.referencia), 'verificacion') = 'verificacion'
     AND NOT EXISTS (SELECT 1 FROM textos_conocidos k WHERE k.referencia = NEW.referencia
                 AND trim(replace(replace(replace(replace(replace(replace(replace(k.texto,'⛝','☒'),char(13),' '),char(10),' '),char(9),' '),' ',char(1)||char(2)),char(2)||char(1),''),char(1)||char(2),' ')) = trim(replace(replace(replace(replace(replace(replace(replace(NEW.texto_leido,'⛝','☒'),char(13),' '),char(10),' '),char(9),' '),' ',char(1)||char(2)),char(2)||char(1),''),char(1)||char(2),' ')))
BEGIN
    INSERT INTO incidencias (archivo, tipo, metodo, detalle)
    VALUES (NEW.archivo, 'texto_conocido_difiere', NEW.metodo, NEW.referencia || ': ' || NEW.texto_leido);
END;

CREATE TRIGGER no_leido_insert AFTER INSERT ON transcripcion
WHEN NEW.estado_lectura = 'no_leido'
BEGIN
    INSERT INTO incidencias (archivo, tipo, cabecera, numero_cuadro, detalle)
    VALUES (NEW.archivo, 'no_leido', NEW.cabecera, NEW.numero_cuadro, 'cuadro no leído');
END;

CREATE TRIGGER no_leido_update AFTER UPDATE ON transcripcion
WHEN NEW.estado_lectura = 'no_leido'
BEGIN
    INSERT INTO incidencias (archivo, tipo, cabecera, numero_cuadro, detalle)
    VALUES (NEW.archivo, 'no_leido', NEW.cabecera, NEW.numero_cuadro, 'cuadro no leído');
END;

CREATE TRIGGER cuadro_de_mas AFTER INSERT ON transcripcion
WHEN NEW.numero_cuadro > (SELECT cuadros_base FROM cabeceras WHERE numero_cabecera = NEW.numero_cabecera)
BEGIN
    INSERT INTO incidencias (archivo, tipo, cabecera, numero_cuadro, detalle)
    VALUES (NEW.archivo, 'cuadro_de_mas', NEW.cabecera, NEW.numero_cuadro, NEW.contenido);
END;

-- ===== CIERRE DE UN DOCUMENTO =====
CREATE TRIGGER no_nace_cerrado BEFORE INSERT ON documentos WHEN NEW.estado = 'cerrado'
BEGIN SELECT RAISE(ABORT, 'no se crea cerrado'); END;

CREATE TRIGGER cierre_cabeceras BEFORE UPDATE OF estado ON documentos
WHEN NEW.estado = 'cerrado' AND ((SELECT COUNT(DISTINCT numero_cabecera) FROM transcripcion WHERE archivo = NEW.archivo) < (SELECT COUNT(*) FROM cabeceras))
BEGIN SELECT RAISE(ABORT, 'faltan cabeceras'); END;

CREATE TRIGGER cierre_pendientes BEFORE UPDATE OF estado ON documentos
WHEN NEW.estado = 'cerrado' AND (EXISTS (SELECT 1 FROM transcripcion WHERE archivo = NEW.archivo AND estado_lectura = 'pendiente'))
BEGIN SELECT RAISE(ABORT, 'hay cuadros pendientes'); END;

CREATE TRIGGER cierre_incidencias BEFORE UPDATE OF estado ON documentos
WHEN NEW.estado = 'cerrado' AND (EXISTS (SELECT 1 FROM incidencias WHERE archivo = NEW.archivo AND resuelta = 0))
BEGIN SELECT RAISE(ABORT, 'hay incidencias sin resolver'); END;

CREATE TRIGGER cierre_tres_lecturas BEFORE UPDATE OF estado ON documentos
WHEN NEW.estado = 'cerrado' AND (EXISTS (SELECT 1 FROM transcripcion t WHERE t.archivo = NEW.archivo AND
    (SELECT COUNT(DISTINCT metodo) FROM lecturas_identificadas l WHERE l.archivo = t.archivo AND l.numero_cabecera = t.numero_cabecera AND l.numero_cuadro = t.numero_cuadro) < 3))
BEGIN SELECT RAISE(ABORT, 'hay cuadros sin tres lecturas'); END;

CREATE TRIGGER cierre_lectura_sin_cuadro BEFORE UPDATE OF estado ON documentos
WHEN NEW.estado = 'cerrado' AND (EXISTS (SELECT 1 FROM lecturas_identificadas l WHERE l.archivo = NEW.archivo AND NOT EXISTS
    (SELECT 1 FROM transcripcion t WHERE t.archivo = l.archivo AND t.numero_cabecera = l.numero_cabecera AND t.numero_cuadro = l.numero_cuadro)))
BEGIN SELECT RAISE(ABORT, 'hay lecturas que no pasaron a la transcripcion'); END;

-- Respaldado = igual a una lectura completa, o armado con partes: cada palabra, junto a su vecina
-- anterior o siguiente, tal como la leyeron al menos dos métodos distintos en ese mismo cuadro
CREATE TRIGGER cierre_texto_sin_respaldo BEFORE UPDATE OF estado ON documentos
WHEN NEW.estado = 'cerrado' AND (EXISTS (SELECT 1 FROM
    (SELECT archivo, numero_cabecera, numero_cuadro, trim(replace(replace(replace(replace(replace(replace(replace(contenido,'⛝','☒'),char(13),' '),char(10),' '),char(9),' '),' ',char(1)||char(2)),char(2)||char(1),''),char(1)||char(2),' ')) AS final,
            '[' || replace(json_quote(trim(replace(replace(replace(replace(replace(replace(replace(contenido,'⛝','☒'),char(13),' '),char(10),' '),char(9),' '),' ',char(1)||char(2)),char(2)||char(1),''),char(1)||char(2),' '))), ' ', '","') || ']' AS palabras
     FROM transcripcion WHERE archivo = NEW.archivo AND estado_lectura = 'leido') t
    WHERE NOT EXISTS (SELECT 1 FROM lecturas_identificadas l WHERE l.archivo = t.archivo AND l.numero_cabecera = t.numero_cabecera AND l.numero_cuadro = t.numero_cuadro
                      AND trim(replace(replace(replace(replace(replace(replace(replace(l.texto,'⛝','☒'),char(13),' '),char(10),' '),char(9),' '),' ',char(1)||char(2)),char(2)||char(1),''),char(1)||char(2),' ')) = t.final)
      AND EXISTS (SELECT 1 FROM json_each(t.palabras) p WHERE
          (SELECT COUNT(DISTINCT l.metodo) FROM lecturas_identificadas l WHERE l.archivo = t.archivo AND l.numero_cabecera = t.numero_cabecera AND l.numero_cuadro = t.numero_cuadro
           AND (CASE WHEN p.key > 0 THEN instr(' ' || trim(replace(replace(replace(replace(replace(replace(replace(l.texto,'⛝','☒'),char(13),' '),char(10),' '),char(9),' '),' ',char(1)||char(2)),char(2)||char(1),''),char(1)||char(2),' ')) || ' ',
                     ' ' || json_extract(t.palabras, '$[' || (p.key - 1) || ']') || ' ' || p.value || ' ') ELSE 0 END > 0
                OR instr(' ' || trim(replace(replace(replace(replace(replace(replace(replace(l.texto,'⛝','☒'),char(13),' '),char(10),' '),char(9),' '),' ',char(1)||char(2)),char(2)||char(1),''),char(1)||char(2),' ')) || ' ',
                     ' ' || p.value || ' ' || json_extract(t.palabras, '$[' || (p.key + 1) || ']') || ' ') > 0)) < 2)))
BEGIN SELECT RAISE(ABORT, 'hay texto transcrito que ningun metodo leyo'); END;

CREATE TRIGGER cierre_validaciones BEFORE UPDATE OF estado ON documentos
WHEN NEW.estado = 'cerrado' AND (EXISTS (SELECT 1 FROM (SELECT DISTINCT metodo FROM lecturas WHERE archivo = NEW.archivo) m, textos_conocidos k
    WHERE k.grupo = 'verificacion' AND NOT EXISTS (SELECT 1 FROM validaciones v WHERE v.archivo = NEW.archivo AND v.metodo = m.metodo AND v.referencia = k.referencia)))
BEGIN SELECT RAISE(ABORT, 'faltan validaciones de textos conocidos'); END;

-- ===== DOCUMENTO CERRADO =====
CREATE TRIGGER cerrado_transcripcion_nueva BEFORE INSERT ON transcripcion
WHEN (SELECT estado FROM documentos WHERE archivo = NEW.archivo) = 'cerrado'
BEGIN SELECT RAISE(ABORT, 'documento cerrado'); END;
CREATE TRIGGER cerrado_transcripcion_cambio BEFORE UPDATE ON transcripcion
WHEN (SELECT estado FROM documentos WHERE archivo = OLD.archivo) = 'cerrado'
BEGIN SELECT RAISE(ABORT, 'documento cerrado'); END;
CREATE TRIGGER cerrado_lecturas BEFORE INSERT ON lecturas
WHEN (SELECT estado FROM documentos WHERE archivo = NEW.archivo) = 'cerrado'
BEGIN SELECT RAISE(ABORT, 'documento cerrado'); END;
CREATE TRIGGER cerrado_validaciones_nuevas BEFORE INSERT ON validaciones
WHEN (SELECT estado FROM documentos WHERE archivo = NEW.archivo) = 'cerrado'
BEGIN SELECT RAISE(ABORT, 'documento cerrado'); END;
CREATE TRIGGER cerrado_validaciones_cambio BEFORE UPDATE ON validaciones
WHEN (SELECT estado FROM documentos WHERE archivo = OLD.archivo) = 'cerrado'
BEGIN SELECT RAISE(ABORT, 'documento cerrado'); END;
CREATE TRIGGER cerrado_validaciones_borrado BEFORE DELETE ON validaciones
WHEN (SELECT estado FROM documentos WHERE archivo = OLD.archivo) = 'cerrado'
BEGIN SELECT RAISE(ABORT, 'documento cerrado'); END;
CREATE TRIGGER no_se_reabre BEFORE UPDATE OF estado ON documentos
WHEN OLD.estado = 'cerrado' AND NEW.estado <> 'cerrado'
BEGIN SELECT RAISE(ABORT, 'un documento cerrado no se reabre'); END;

CREATE TRIGGER no_cambiar_correccion BEFORE UPDATE ON correcciones
BEGIN SELECT RAISE(ABORT, 'una correccion no se modifica; se registra otra'); END;
CREATE TRIGGER no_borrar_correccion BEFORE DELETE ON correcciones
BEGIN SELECT RAISE(ABORT, 'no se borra'); END;

-- ===== LOTES DE 25 =====
-- Registrar el documento 26 no se rechaza: entra al lote siguiente
CREATE TRIGGER asigna_lote AFTER INSERT ON documentos
BEGIN
    INSERT INTO lotes (numero_lote)
    SELECT n FROM (SELECT COALESCE(MAX(numero_lote), 0) + 1 AS n FROM lotes)
    WHERE NOT EXISTS (SELECT 1 FROM lotes l WHERE l.estado = 'abierto'
                      AND (SELECT COUNT(*) FROM documentos d WHERE d.numero_lote = l.numero_lote) < 25);
    UPDATE documentos SET numero_lote =
        (SELECT MIN(l.numero_lote) FROM lotes l WHERE l.estado = 'abierto'
         AND (SELECT COUNT(*) FROM documentos d WHERE d.numero_lote = l.numero_lote) < 25)
    WHERE archivo = NEW.archivo;
END;

-- El lote se cierra solo cuando sus 25 documentos están cerrados o detenidos
CREATE TRIGGER cierre_automatico_lote AFTER UPDATE OF estado ON documentos
BEGIN
    UPDATE lotes SET estado = 'cerrado'
    WHERE numero_lote = NEW.numero_lote AND estado = 'abierto'
      AND (SELECT COUNT(*) FROM documentos WHERE numero_lote = NEW.numero_lote) = 25
      AND NOT EXISTS (SELECT 1 FROM documentos WHERE numero_lote = NEW.numero_lote
                      AND estado IN ('pendiente','en_proceso'));
END;

-- El último lote (menos de 25) se cierra a mano, con la misma condición
CREATE TRIGGER cierre_de_lote BEFORE UPDATE OF estado ON lotes
WHEN NEW.estado = 'cerrado' AND EXISTS (SELECT 1 FROM documentos WHERE numero_lote = NEW.numero_lote
                                        AND estado IN ('pendiente','en_proceso'))
BEGIN SELECT RAISE(ABORT, 'el lote tiene documentos sin terminar'); END;

CREATE TRIGGER lote_en_orden BEFORE UPDATE OF estado ON documentos
WHEN OLD.estado = 'pendiente' AND NEW.estado = 'en_proceso'
     AND EXISTS (SELECT 1 FROM lotes WHERE estado = 'abierto' AND numero_lote < NEW.numero_lote)
BEGIN SELECT RAISE(ABORT, 'el lote anterior sigue abierto'); END;

CREATE TRIGGER tope_de_detenidos BEFORE UPDATE OF estado ON documentos
WHEN OLD.estado = 'pendiente' AND NEW.estado = 'en_proceso'
     AND (SELECT COUNT(*) FROM documentos WHERE estado = 'detenido') >= 25
BEGIN SELECT RAISE(ABORT, 'hay 25 documentos detenidos: resolver antes de empezar otro'); END;

-- ===== FORMATO BASE =====
INSERT INTO cabeceras (numero_cabecera, cabecera, tipo_cuadros, cuadros_base) VALUES
( 1, 'Número de la Convocatoria',                             'fijo',     1),
( 2, 'Fecha de publicación de la convocatoria',               'fijo',     3),
( 3, 'Nombre Facultad, dependencia o proyecto que convoca',   'fijo',     1),
( 4, 'Nombre de la convocatoria',                             'fijo',     1),
( 5, 'Tipo de estudiante',                                    'opciones', 2),
( 6, 'Tipo de actividades a desarrollar en la convocatoria',  'opciones', 5),
( 7, 'No. de estudiantes a vincular',                         'fijo',     1),
( 8, 'Requisitos generales (Art. 2 Acuerdo CSU 024 de 2022)', 'fijo',     1),
( 9, 'Perfil requerido',                                      'variable', NULL),
(10, 'Actividades a desarrollar',                             'variable', NULL),
(11, 'Modalidad de las actividades',                          'opciones', 3),
(12, 'Disponibilidad de tiempo requerida',                    'variable', NULL),
(13, 'Estímulo económico mensual',                            'variable', NULL),
(14, 'Duración de la vinculación',                            'variable', NULL),
(15, 'Forma de Selección',                                    'variable', NULL),
(16, 'Términos para la presentación de documentos',           'variable', NULL),
(17, 'Fecha de cierre de la convocatoria',                    'variable', NULL),
(18, 'Documentación requerida',                               'variable', NULL),
(19, 'Documentos opcionales (no pueden ser modificatorios)',  'variable', NULL),
(20, 'Responsable de la convocatoria',                        'variable', NULL),
(21, 'Criterios de evaluación',                               'variable', NULL),
(22, 'Fecha límite de Publicación de Resultados',             'fijo',     1);

INSERT INTO opciones (numero_cabecera, numero_cuadro, opcion) VALUES
( 5, 1, 'Pregrado'),
( 5, 2, 'Posgrado'),
( 6, 1, 'Docencia (Apoyo Académico)'),
( 6, 2, 'Apoyo a proyectos investigación o extensión'),
( 6, 3, 'Gestión Administrativa'),
( 6, 4, 'Bienestar universitario'),
( 6, 5, 'Otro'),
(11, 1, 'Presencial'),
(11, 2, 'Virtual'),
(11, 3, 'Mixta');

UPDATE cabeceras SET texto_impreso = 'a. Tener la calidad de estudiante de pregrado o postgrado de la Universidad Nacional de
Colombia.
b. Si las actividades a desarrollar están relacionadas con docencia, el estudiante deberá tener
un Promedio Aritmético Ponderado Acumulado P.A.P.A. igual o superior a 3.5. para
estudiantes de pregrado, e igual o superior a 4.0 para estudiantes de posgrado
c. Si las actividades a desarrollar están relacionadas con investigación, extensión, bienestar
universitario o de gestión administrativa el estudiante deberá tener un Promedio Aritmético
Ponderado Acumulado P.A.P.A. igual o superior a 3.0. para estudiantes de pregrado, e igual o
superior a 4.0 para estudiantes de posgrado
d. No ostentar la calidad de monitor académico o becario, salvo para aquellos estudiantes que
obtuvieron la beca de posgrado por la distinción de Grado de Honor de la Universidad
Nacional de Colombia.
e. No tener calidad de funcionario público (administrativo o docente de planta) de la
Universidad Nacional de Colombia.
f. Durante el periodo lectivo el Estudiante Auxiliar debe mantener la calidad de estudiante e
inscrita al menos la carga mínima exigida por el Estatuto Estudiantil.
g. No haber tenido sanciones disciplinarias.
PARÁGRAFO 1. La figura de Estudiante Auxiliar podrá ser compatible con las modalidades de
apoyo a estudiantes en las cuales no se reciba una retribución económica por la realización de
actividades y que el desempeño como Estudiante Auxiliar no interfiera con el normal
desarrollo de su actividad académica.
PARÁGRAFO 2. Para los estudiantes de posgrado que se encuentren matriculados en el primer
periodo académico de un programa de posgrado cumplir una de las siguientes condiciones, de
acuerdo con el tipo de admisión, así:
1. Admisión regular. Se privilegia a los que hayan obtenido los mayores puntajes de admisión.
2. Haber sido admitido por admisión automática, según el literal c del artículo 57 del Acuerdo
008 de 2008 del Consejo Superior Universitario - Estatuto Estudiantil en sus disposiciones
académicas.
3. Admisión mediante tránsito entre programas de posgrado, tener un promedio académico
igual o superior a 4.0 en el programa de posgrado desde el cual se aprobó el tránsito.'
WHERE numero_cabecera = 8;

INSERT INTO textos_fijos (elemento, texto) VALUES
('Logo (es imagen)', 'UNIVERSIDAD
NACIONAL
DE COLOMBIA'),
('Encabezado', 'Macroproceso: Formación
Proceso: Gestión Administrativa de Apoyo a la Formación
Formato convocatoria estudiantes auxiliares'),
('Pie de página', 'Código: U.FT.05.007.013 Versión: 2.0'),
('Datos personales, párrafo 1', 'Los estudiantes que se postulen para la presente convocatoria aceptan que sus datos personales (nombre completo y/o documento de
identificación, BPM o puntaje de admisión y P.A.P.A) sean publicados al momento de dar a conocer los resultados del proceso de selección por
los canales de divulgación que la Universidad disponga para tal fin.'),
('Datos personales, párrafo 2', 'En el marco normativo de la Ley 1581 de 2012, la Universidad Nacional de Colombia se permite informar que la información personal
recolectada mediante la presente Convocatoria de Estudiantes Auxiliares se rige bajo los principios rectores del Régimen de Protección de
Datos de la Universidad Nacional, Resolución de Rectoría No. 207 de 2021, en especial el de Legalidad y Veracidad o calidad, la cual puede ser
consultada en http://www.legal.unal.edu.co/rlunal/home/doc.jsp?d_i=97992. Sus datos se encuentran bajo medidas que garantizan la
seguridad, confidencialidad e integridad. Puede ejercer sus derechos como titular a conocer, actualizar, rectificar y revocar las autorizaciones
dadas a las finalidades aplicables a través de los canales dispuestos y disponibles en https://unal.edu.co/ o en el e-mail
protecdatos_na@unal.edu.co.');

/* SENTENCIAS DE CARGA

-- Registrar un PDF (en orden: del más reciente al más antiguo)
INSERT INTO documentos (archivo) VALUES (:archivo);

-- Abrir sus cuadros
WITH RECURSIVE espacios(numero_cabecera, numero_cuadro, cuadros_base) AS (
    SELECT numero_cabecera, 1, COALESCE(cuadros_base, 1) FROM cabeceras
    UNION ALL
    SELECT numero_cabecera, numero_cuadro + 1, cuadros_base FROM espacios WHERE numero_cuadro < cuadros_base
)
INSERT INTO transcripcion (archivo, numero_cabecera, cabecera, numero_cuadro, opcion)
SELECT :archivo, e.numero_cabecera, c.cabecera, e.numero_cuadro, o.opcion
FROM espacios e JOIN cabeceras c USING (numero_cabecera)
LEFT JOIN opciones o USING (numero_cabecera, numero_cuadro);

-- Al escribir un cuadro (también crea el cuadro 2, 3, ... en cabeceras variables)
INSERT INTO transcripcion (archivo, numero_cabecera, cabecera, numero_cuadro, contenido, estado_lectura)
VALUES (:archivo, :numero_cabecera, (SELECT cabecera FROM cabeceras WHERE numero_cabecera = :numero_cabecera),
        :numero_cuadro, :contenido, :estado)
ON CONFLICT (archivo, numero_cabecera, numero_cuadro)
DO UPDATE SET contenido = excluded.contenido, estado_lectura = excluded.estado_lectura;

-- Guardar lo que lee un método
INSERT INTO lecturas (archivo, metodo, numero_cabecera_posicion, cabecera_leida, numero_cuadro, texto, estado_lectura)
VALUES (:archivo, :metodo, :posicion, :cabecera_leida, :numero_cuadro, :texto, :estado);

-- Al terminar un documento: intentar cerrarlo; si una regla lo rechaza, marcarlo detenido
UPDATE documentos SET estado = 'cerrado'  WHERE archivo = :archivo;
UPDATE documentos SET estado = 'detenido' WHERE archivo = :archivo;   -- solo si el anterior falló

-- Cerrar el último lote
UPDATE lotes SET estado = 'cerrado' WHERE numero_lote = :numero_lote;
*/
```

---

# Anexo B. Programas de lectura

## `recorte.py`

````python
"""Imagen visible de cada página -> cuadros del formato, en orden de lectura.
No usa la capa de texto del PDF: solo lo que se ve."""
import sys, json
import numpy as np, cv2, pypdfium2 as pdfium

DPI = 300

def paginas(pdf):
    d = pdfium.PdfDocument(pdf)
    for i in range(len(d)):
        rgb = np.array(d[i].render(scale=DPI / 72).to_pil().convert('RGB'))
        luz = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
        luz[(rgb.max(axis=2) >= 200) & (luz >= 90)] = 255   # resaltado de color = fondo; el texto de color se conserva
        yield luz

def lineas(gris):
    tinta = (gris < 128).astype(np.uint8) * 255
    h = cv2.morphologyEx(tinta, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (90, 1)))
    v = cv2.morphologyEx(tinta, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (1, 45)))
    return cv2.dilate(h | v, np.ones((3, 3), np.uint8))

def cuadros(gris):
    rej = lineas(gris)
    cont, _ = cv2.findContours(rej, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    tablas = [cv2.boundingRect(c) for c in cont]
    tablas = [t for t in tablas if t[2] > gris.shape[1] * 0.6 and t[3] > 60]
    salida = []
    for tx, ty, tw, th in sorted(tablas, key=lambda t: t[1]):
        hueco = (rej[ty:ty + th, tx:tx + tw] == 0).astype(np.uint8)
        n, _, st, _ = cv2.connectedComponentsWithStats(hueco, connectivity=4)
        for x, y, w, h, area in st[1:]:
            if w > 30 and h > 25 and area > 0.9 * w * h:
                salida.append((tx + x, ty + y, w, h))
        # nada se descarta en silencio: toda tinta de la tabla debe quedar dentro de algún cuadro
        resto = ((gris[ty:ty + th, tx:tx + tw] < 128) & (rej[ty:ty + th, tx:tx + tw] == 0)).astype(np.uint8)
        for x, y, w, h in salida:
            if x >= tx and ty <= y < ty + th: resto[y - ty:y - ty + h, x - tx:x - tx + w] = 0
        if resto.sum() > 150:
            raise SystemExit(f'DETENIDO: hay tinta fuera de los cuadros en la tabla {(tx, ty, tw, th)}')
    return salida, [(tx, ty, tw, th) for tx, ty, tw, th in tablas]

if __name__ == '__main__':
    for p, g in enumerate(paginas(sys.argv[1]), 1):
        c, t = cuadros(g)
        print('pagina', p, 'tablas', t, 'cuadros', len(c))
        for x, y, w, h in sorted(c, key=lambda r: (r[1], r[0])):
            print('   ', x, y, w, h)
````

## `lectura.py`

````python
"""Lectura de un PDF de convocatoria sobre la imagen visible.
  python lectura.py ocr    PDF SALIDA   -> lecturas de Tesseract y EasyOCR
  python lectura.py hojas  PDF SALIDA   -> hojas de recortes numerados para el lector de visión (Haiku)
  python lectura.py cargar PDF SALIDA   -> carga las tres lecturas en la base y reporta
"""
import sys, os, json, re, time, sqlite3, difflib
import numpy as np, cv2
from recorte import paginas, cuadros

AQUI = os.path.dirname(os.path.abspath(__file__))
ESQUEMA = os.path.join(AQUI, 'esqueleto_base_datos.sql')
OPCIONES = {5: 2, 6: 5, 11: 3}          # cabeceras de opciones del formato base

def una_linea(t): return ' '.join(t.split())
def norm(t): return ' '.join(t.replace('⛝', '☒').split())

def interior(g, r, m=5):
    x, y, w, h = r
    return g[y + m:y + h - m, x + m:x + w - m]

def hay_tinta(c): return int((c < 128).sum()) > 30

def ajustar(c, pad=20):
    ys, xs = np.where(c < 160)
    if len(xs) == 0: return c
    c = c[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
    return cv2.copyMakeBorder(c, pad, pad, pad, pad, cv2.BORDER_CONSTANT, value=255)

# ---------- estructura: qué recorte corresponde a qué cabecera y cuadro (posición) ----------
def estructura(pdf):
    imgs = list(paginas(pdf))
    cab, val, regiones, pos = {}, {}, [], 0
    for p, g in enumerate(imgs):
        celdas, tablas = cuadros(g)
        izq = min(t[0] for t in tablas)
        celdas.sort(key=lambda r: (r[1], r[0]))
        encabezados = []                                   # (celda, numero)
        fila1 = sorted([r for r in celdas if p == 0 and abs(r[1] - celdas[0][1]) < 15], key=lambda r: r[0])
        columna = [r for r in celdas if abs(r[0] - izq) < 25]
        if fila1: columna.insert(1, fila1[2])              # formato base: 3.ª celda de la fila 1 es cabecera
        for r in columna:
            if hay_tinta(interior(g, r)):
                pos += 1
                cab[pos] = (p, r)
            encabezados.append((r, pos))
        usadas = {r for r, _ in encabezados}
        for r in celdas:
            if r in usadas: continue
            cy = r[1] + r[3] / 2
            posibles = [(e, n) for e, n in encabezados if e[0] < r[0] and e[1] - 5 <= cy <= e[1] + e[3] + 5]
            if not posibles: raise SystemExit(f'DETENIDO: cuadro sin cabecera en la página {p+1}: {r}')
            _, n = max(posibles, key=lambda t: t[0][0])
            val.setdefault(n, []).append((p, r))
        H, W = g.shape
        arriba, abajo = min(t[1] for t in tablas), max(t[1] + t[3] for t in tablas)
        regiones.append(('Encabezado', p, (0, 0, int(W * .6), arriba - 10)))
        y_pie = max(int(H * .9), abajo + 8)
        regiones.append(('Pie de página', p, (0, y_pie, int(W * .62), H - y_pie)))
        if p == len(imgs) - 1:
            for i, rr in enumerate(parrafos(g, abajo + 20, int(H * .9)), 1):
                regiones.append((f'Datos personales, párrafo {i}', p, rr))
    return imgs, cab, val, regiones

def parrafos(g, y0, y1):
    zona = g[y0:y1] < 128
    filas, ini = [], None
    for i, hay in enumerate(list(zona.any(axis=1)) + [False]):
        if hay and ini is None: ini = i
        if not hay and ini is not None:
            if i - ini > 8:
                xs = np.where(zona[ini:i].any(axis=0))[0]
                filas.append((ini, i, xs.min(), xs.max()))
            ini = None
    if not filas: return []
    margen = max(f[3] for f in filas)
    grupos, actual = [], []
    for f in filas:
        actual.append(f)
        if f[3] < margen * .9: grupos.append(actual); actual = []   # línea corta = fin de párrafo
    if actual: grupos.append(actual)
    return [(min(f[2] for f in gr) - 10, y0 + gr[0][0] - 10,
             max(f[3] for f in gr) - min(f[2] for f in gr) + 20, gr[-1][1] - gr[0][0] + 20) for gr in grupos]

# ---------- casillas ----------
def casilla(c):
    _, b = cv2.threshold(c, 128, 255, cv2.THRESH_BINARY_INV)
    cont, _ = cv2.findContours(b, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
    cand = [cv2.boundingRect(k) for k in cont]
    cand = [r for r in cand if 24 <= r[2] <= 60 and 24 <= r[3] <= 60 and .85 < r[2] / r[3] < 1.18]
    return max(cand, key=lambda r: r[2] * r[3]) if cand else None

def por_tinta(c, r):
    x, y, w, h = r; m = int(w * .22)
    return '☒' if (c[y + m:y + h - m, x + m:x + w - m] < 128).mean() > .10 else '☐'

def por_diagonales(c, r):
    x, y, w, h = r
    d = cv2.dilate((c < 128).astype(np.uint8), np.ones((3, 3), np.uint8))
    t = np.linspace(.22, .78, 25)
    a = np.mean([d[int(y + v * h), int(x + v * w)] for v in t])
    b = np.mean([d[int(y + v * h), int(x + (1 - v) * w)] for v in t])
    return '☒' if min(a, b) > .6 else '☐'

# ---------- motores de OCR ----------
def preparar(c, escala, binarizar):
    c = ajustar(c)
    if escala != 1: c = cv2.resize(c, None, fx=escala, fy=escala, interpolation=cv2.INTER_CUBIC)
    if binarizar: _, c = cv2.threshold(c, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    return c

def motor_tesseract():
    import pytesseract
    def leer(img):
        for psm in (6, 7, 10, 8):
            t = pytesseract.image_to_string(img, lang='spa', config=f'--psm {psm}').strip()
            if t: return t
        return ''
    return leer

def motor_easyocr():
    import easyocr
    r = easyocr.Reader(['es'], gpu=False, verbose=False)
    def leer(img):
        res = r.readtext(img, detail=1) or r.recognize(img, detail=1)
        cajas = sorted(([np.mean([p[1] for p in b]), min(p[0] for p in b), max(p[1] for p in b) - min(p[1] for p in b), t]
                        for b, t, _ in res), key=lambda c: c[0])
        lineas = []
        for c in cajas:
            if lineas and abs(c[0] - np.mean([k[0] for k in lineas[-1]])) < c[2] * .6: lineas[-1].append(c)
            else: lineas.append([c])
        return '\n'.join(' '.join(k[3] for k in sorted(l, key=lambda k: k[1])) for l in lineas).strip()
    return leer

def conocidos():
    db = sqlite3.connect(':memory:'); db.executescript(open(ESQUEMA, encoding='utf-8').read())
    return {r: (t, g) for r, t, g in db.execute('SELECT referencia, texto, grupo FROM textos_conocidos')}

def recortes_de_calibracion(imgs, cab, val, regiones, K):
    lista = []
    for n, (p, r) in cab.items():
        if K[f'Cabecera {n}'][1] == 'calibracion': lista.append((f'Cabecera {n}', interior(imgs[p], r)))
    for n in (5, 11):
        V, k = val[n], OPCIONES[n]
        for i in range(k):
            p, r = V[i + k] if len(V) == 2 * k else V[i]
            c = interior(imgs[p], r).copy(); q = casilla(c)
            if q: x, y, w, h = q; c[y - 3:y + h + 3, x - 3:x + w + 3] = 255
            lista.append((f'Opción {n}.{i+1}', c))
    p, r = val[8][0]; lista.append(('Texto impreso 8', interior(imgs[p], r)))
    nombre, p, r = next(x for x in regiones if x[0] == 'Encabezado')
    lista.append(('Encabezado', imgs[p][r[1]:r[1] + r[3], r[0]:r[0] + r[2]]))
    return lista

def calibrar(leer, variantes, muestras, K):
    notas = []
    for v in variantes:
        s = [difflib.SequenceMatcher(None, norm(K[ref][0]), norm(leer(preparar(c, *v))), autojunk=False).ratio()
             for ref, c in muestras]
        notas.append((sum(s) / len(s), v))
        print('   variante', v, 'acierto en calibración %.4f' % notas[-1][0], flush=True)
    mejor = max(n for n, _ in notas)
    return next(v for n, v in notas if n >= mejor - .002)   # en empate gana el primero: imagen sin alterar

def leer_documento(leer, detector, v, imgs, cab, val, regiones, K):
    sal = {'cabeceras': {}, 'cuadros': {}, 'validaciones': {}}
    for n, (p, r) in cab.items():
        t = leer(preparar(interior(imgs[p], r), *v))
        sal['cabeceras'][n] = una_linea(t); sal['validaciones'][f'Cabecera {n}'] = t
    def texto(p, r):
        c = interior(imgs[p], r)
        if not hay_tinta(c): return ['', 'en_blanco']
        t = leer(preparar(c, *v))
        return [t, 'leido' if t else 'no_leido']
    for n, V in sorted(val.items()):
        if n not in OPCIONES:
            for k, (p, r) in enumerate(V, 1): sal['cuadros'][f'{n}.{k}'] = texto(p, r)
            continue
        k = OPCIONES[n]
        if len(V) not in (k, 2 * k): raise SystemExit(f'DETENIDO: la cabecera {n} tiene {len(V)} cuadros')
        for i in range(k):
            p, r = V[i]; c = interior(imgs[p], r).copy(); q = casilla(c)
            sal['cuadros'][f'{n}.{i+1}'] = [detector(c, q), 'leido'] if q else ['', 'no_leido']
            if len(V) == 2 * k: p, r = V[i + k]; c = interior(imgs[p], r).copy()
            elif q: x, y, w, h = q; c[y - 3:y + h + 3, x - 3:x + w + 3] = 255
            sal['validaciones'][f'Opción {n}.{i+1}'] = leer(preparar(c, *v))
    sal['validaciones']['Texto impreso 8'] = sal['cuadros']['8.1'][0]
    for nombre, p, (x, y, w, h) in regiones:
        t = leer(preparar(imgs[p][y:y + h, x:x + w], *v))
        if nombre == 'Pie de página': t = re.sub(r'\s*P[áa]gina.*', '', t, flags=re.S)
        previo = sal['validaciones'].get(nombre)
        if previo is None or norm(previo) == norm(K[nombre][0]): sal['validaciones'][nombre] = t
    return sal

def ocr(pdf, out):
    K = conocidos(); E = estructura(pdf)
    muestras = recortes_de_calibracion(*E, K)
    planes = [('tesseract', motor_tesseract, por_tinta, [(1, False), (1.5, False), (1, True), (.75, False)]),
              ('easyocr', motor_easyocr, por_diagonales, [(1, False), (.75, False), (.5, False)])]
    for nombre, motor, det, variantes in planes:
        leer = motor(); print(nombre, flush=True); t0 = time.time()
        v = calibrar(leer, variantes, muestras, K); t1 = time.time()
        sal = leer_documento(leer, det, v, *E, K)
        sal['_ajuste'] = v; sal['_segundos_calibrar'] = round(t1 - t0, 1); sal['_segundos_leer'] = round(time.time() - t1, 1)
        json.dump(sal, open(f'{out}/{nombre}.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
        print('   ajuste elegido', v, 'calibrar', sal['_segundos_calibrar'], 's; leer', sal['_segundos_leer'], 's', flush=True)

# ---------- hojas para el lector de visión ----------
def piezas(pdf):
    imgs, cab, val, regiones = estructura(pdf)
    lista, vistos = [], set()
    for n, (p, r) in cab.items(): lista.append((p, r[1], r[0], ('cab', n), interior(imgs[p], r)))
    for n, V in val.items():
        k = OPCIONES.get(n)
        for i, (p, r) in enumerate(V):
            c = interior(imgs[p], r)
            if not hay_tinta(c): continue
            if not k: rol = ('val', f'{n}.{i+1}')
            elif len(V) == k: rol = ('comb', f'{n}.{i+1}')
            elif i < k: rol = ('cas', f'{n}.{i+1}')
            else: rol = ('eti', f'{n}.{i-k+1}')
            lista.append((p, r[1], r[0], rol, c))
    for nombre, p, (x, y, w, h) in regiones:
        if nombre in vistos: continue
        vistos.add(nombre)
        lista.append((p, y, x, ('reg', nombre), imgs[p][y:y + h, x:x + w]))
    return sorted(lista, key=lambda t: t[:3])

def hojas(pdf, out):
    indice, hoja, alto, num, bloques = {}, 1, 0, 0, []
    ANCHO = 1280
    def cerrar():
        nonlocal bloques, hoja, alto
        cv2.imwrite(f'{out}/hoja{hoja}.png', np.vstack(bloques)); bloques, alto = [], 0; hoja += 1
    for p, y, x, rol, c in piezas(pdf):
        num += 1; ident = f'{num:02d}'; indice[ident] = rol
        c = ajustar(c, 10); f = min(.5, (ANCHO - 100) / c.shape[1])
        c = cv2.resize(c, None, fx=f, fy=f, interpolation=cv2.INTER_AREA)
        b = np.full((max(c.shape[0], 34) + 8, ANCHO), 255, np.uint8)
        b[4:4 + c.shape[0], 90:90 + c.shape[1]] = c
        cv2.putText(b, ident, (10, 28), cv2.FONT_HERSHEY_SIMPLEX, .9, 0, 2)
        b[-2:] = 0; b[:, 78:80] = 0
        if alto + b.shape[0] > 1100 and bloques: cerrar()
        bloques.append(b); alto += b.shape[0]
    cerrar()
    json.dump(indice, open(f'{out}/indice.json', 'w', encoding='utf-8'), ensure_ascii=False)
    print(len(indice), 'recortes en', hoja - 1, 'hojas')

if __name__ == '__main__':
    orden, pdf, out = sys.argv[1:4]
    os.makedirs(out, exist_ok=True)
    if orden == 'ocr': ocr(pdf, out)
    elif orden == 'hojas': hojas(pdf, out)
    else:
        from cargar import cargar; cargar(pdf, out)
````

## `cargar.py`

````python
"""Carga las tres lecturas en la base. Nada se elige por un solo método:
se transcribe solo cuando al menos dos coinciden; si no, el cuadro queda pendiente."""
import json, sqlite3, os, re
from lectura import ESQUEMA, norm, una_linea, OPCIONES

METODOS = ('tesseract', 'easyocr', 'haiku')

def de_haiku(out):
    crudo = json.load(open(f'{out}/haiku_crudo.json', encoding='utf-8'))
    indice = json.load(open(f'{out}/indice.json', encoding='utf-8'))
    s = {'cabeceras': {}, 'cuadros': {}, 'validaciones': {}}
    for ident, (rol, ref) in indice.items():
        t = crudo.get(ident, 'NO_LEIDO')
        if t == 'NO_LEIDO': t = ''
        estado = 'leido' if t else 'no_leido'
        if rol == 'cab':
            s['cabeceras'][str(ref)] = una_linea(t); s['validaciones'][f'Cabecera {ref}'] = t
        elif rol == 'val':
            s['cuadros'][ref] = [t, estado]
            if ref == '8.1': s['validaciones']['Texto impreso 8'] = t
        elif rol == 'cas':
            s['cuadros'][ref] = [t.strip(), estado]
        elif rol == 'eti':
            s['validaciones'][f'Opción {ref}'] = t
        elif rol == 'comb':
            m = re.search('[☒☐]', t)
            s['cuadros'][ref] = [m.group(0), 'leido'] if m else ['', 'no_leido']
            s['validaciones'][f'Opción {ref}'] = re.sub('[☒☐]', '', t).strip()
        elif rol == 'reg':
            if ref == 'Pie de página': t = re.sub(r'\s*P[áa]gina.*', '', t, flags=re.S)
            s['validaciones'][ref] = t
    return s

def cargar(pdf, out):
    lect = {m: json.load(open(f'{out}/{m}.json', encoding='utf-8')) for m in METODOS[:2]}
    lect['haiku'] = de_haiku(out)
    ruta = f'{out}/base.sqlite'
    if os.path.exists(ruta): os.remove(ruta)
    db = sqlite3.connect(ruta, isolation_level=None)
    sql = open(ESQUEMA, encoding='utf-8').read(); db.executescript(sql)
    abrir = sql[sql.index('WITH RECURSIVE'):]; abrir = abrir[:abrir.index(';') + 1]
    arch = os.path.splitext(os.path.basename(pdf))[0]
    db.execute('INSERT INTO documentos (archivo) VALUES (?)', (arch,))
    db.execute(abrir, {'archivo': arch})
    escribir = """INSERT INTO transcripcion (archivo, numero_cabecera, cabecera, numero_cuadro, contenido, estado_lectura)
      VALUES (?, ?, (SELECT cabecera FROM cabeceras WHERE numero_cabecera = ?), ?, ?, ?)
      ON CONFLICT (archivo, numero_cabecera, numero_cuadro)
      DO UPDATE SET contenido = excluded.contenido, estado_lectura = excluded.estado_lectura"""
    for m in METODOS:
        for clave, (t, e) in lect[m]['cuadros'].items():
            n, k = map(int, clave.split('.'))
            db.execute('INSERT INTO lecturas (archivo, metodo, numero_cabecera_posicion, cabecera_leida, numero_cuadro, texto, estado_lectura) VALUES (?,?,?,?,?,?,?)',
                       (arch, m, n, lect[m]['cabeceras'].get(str(n), ''), k, t, e))
        for ref, (in_t) in [(r, x) for r, x in lect[m]['validaciones'].items()]:
            db.execute('INSERT INTO validaciones VALUES (?,?,?,?)', (arch, m, ref, in_t))
        faltan = db.execute("SELECT referencia FROM textos_conocidos WHERE referencia NOT IN (SELECT referencia FROM validaciones WHERE metodo = ?)", (m,)).fetchall()
        for (ref,) in faltan:
            db.execute('INSERT INTO validaciones VALUES (?,?,?,?)', (arch, m, ref, ''))
    claves = sorted({c for m in METODOS for c in lect[m]['cuadros']}, key=lambda c: tuple(map(int, c.split('.'))))
    acuerdo = {3: 0, 2: 0, 1: 0}
    for c in claves:
        n, k = map(int, c.split('.'))
        ls = [lect[m]['cuadros'].get(c) for m in METODOS]
        grupos = {}
        for x in ls:
            if x: grupos.setdefault((norm(x[0]), x[1]), []).append(x)
        llave, mejor = max(grupos.items(), key=lambda g: len(g[1]))
        acuerdo[len(mejor)] += 1
        h = lect['haiku']['cuadros'].get(c)
        if h and h in mejor: mejor = [h] + mejor             # entre iguales, los saltos de línea de Haiku
        if len(mejor) >= 2: db.execute(escribir, (arch, n, n, k, mejor[0][0], mejor[0][1]))
        else: db.execute(escribir, (arch, n, n, k, '', 'pendiente'))
    try:
        db.execute("UPDATE documentos SET estado = 'cerrado' WHERE archivo = ?", (arch,)); cierre = 'cerrado'
    except sqlite3.DatabaseError as e:
        db.execute("UPDATE documentos SET estado = 'detenido' WHERE archivo = ?", (arch,)); cierre = f'detenido: {e}'
    print('cuadros:', len(claves), '| coinciden los 3:', acuerdo[3], '| coinciden 2:', acuerdo[2], '| ninguno:', acuerdo[1])
    print('estado:', cierre)
    print('validaciones de verificación:')
    for m in METODOS:
        r = db.execute("""SELECT SUM(resultado='coincide'), COUNT(*) FROM resultado_validaciones v JOIN textos_conocidos k USING (referencia)
                          WHERE k.grupo='verificacion' AND v.metodo=?""", (m,)).fetchone()
        print('  ', m, f'{r[0]} de {r[1]}')
    print('incidencias:', db.execute('SELECT tipo, resuelta, COUNT(*) FROM incidencias GROUP BY 1,2').fetchall())
    # informe completo: cada cuadro con sus tres lecturas
    with open(f'{out}/comparacion.md', 'w', encoding='utf-8') as f:
        f.write(f'# Comparación de lecturas: {arch}\n\nEstado en la base: {cierre}\n\n## Cuadros\n')
        for c in claves:
            n, k = map(int, c.split('.'))
            cab, t, e = db.execute('SELECT cabecera, contenido, estado_lectura FROM transcripcion WHERE archivo=? AND numero_cabecera=? AND numero_cuadro=?', (arch, n, k)).fetchone()
            v = [lect[m]['cuadros'].get(c, ['', 'sin lectura']) for m in METODOS]
            iguales = len({(norm(x[0]), x[1]) for x in v}) == 1
            f.write(f'\n### {n}. {cab} · cuadro {k} — {"coinciden los tres" if iguales else "DIFIEREN"}\n')
            f.write(f'\nTranscrito ({e}):\n```\n{t}\n```\n')
            if not iguales:
                for m, x in zip(METODOS, v): f.write(f'\n{m} ({x[1]}):\n```\n{x[0]}\n```\n')
        f.write('\n## Textos conocidos que difieren (verificación y calibración)\n')
        for m, ref, res, leido, g in db.execute("""SELECT v.metodo, v.referencia, v.resultado, v.texto_leido, k.grupo
                FROM resultado_validaciones v JOIN textos_conocidos k USING (referencia) WHERE resultado<>'coincide' ORDER BY 1,2"""):
            f.write(f'\n### {m} · {ref} ({g}) — {res}\n```\n{leido}\n```\n')
````

---

# Anexo C. Pruebas de la base de datos

Archivo `pruebas/pruebas_base_datos.py`.

````python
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
check('mal leida por los tres: sigue leyendo, no cierra',state(c,'D')=='en_proceso' and no(c,close,('D',))=='hay incidencias sin resolver')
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
````
