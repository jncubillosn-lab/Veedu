# La base de datos de transcripción

Describe el formulario y la estructura de la base. La estructura está **cerrada**: no se modifica sin una orden directa. El archivo que la crea es `esqueleto_base_datos.sql`.

# 1. Qué se transcribe: el formato base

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

**Otros textos fijos:** logo, encabezado, pie de página, dos párrafos de datos personales y el texto impreso de la cabecera 8. Su contenido completo está en `esqueleto_base_datos.sql`.

**Versiones:** esta tabla es la 2.0 del formulario U.FT.05.007.013. La 0.0 también se lee: `v1.0/versiones.py` lleva sus cabeceras a este mismo orden. Los textos de otra versión se agregan ahí, sin cambiar la base.

Al abrir un documento se crean **31 cuadros**: 19 de los tipos fijo y opciones, y 12 variables que empiezan en 1.

# 2. Estructura de la base

**Motor:** SQLite. **Esquema:** `esqueleto_base_datos.sql`. **Base creada con ese esquema:** `transcripcion_pdf_convocatoria.sqlite`, sin datos. Tiene 10 tablas, 3 vistas, 1 índice y 38 reglas automáticas. La base de trabajo, con las convocatorias ya leídas, usa esta misma estructura y no se sube porque trae nombres, correos y teléfonos.

En **cada conexión** hay que activar:

```sql
PRAGMA foreign_keys = ON;
PRAGMA recursive_triggers = ON;
```

Sin ellas, parte de las protecciones no actúa.

## 2.0 Contenido actual de `transcripcion_pdf_convocatoria.sqlite`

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

## 2.1 Tablas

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
| `cabecera_desconocida` | Ni la posición ni el texto la identifican | Guarda lo leído y pasa el documento a `detenido`. Después puede cerrarse, con su nota |
| `cabecera_contradictoria` | Posición y texto señalan cabeceras distintas | Guarda lo leído y pasa el documento a `detenido`. Después puede cerrarse, con su nota |
| `cabecera_sin_posicion` | Solo el texto la identifica | Queda registrada como resuelta |
| `cabecera_texto_difiere` | Solo la posición la identifica | Sigue leyendo; se resuelve sola si otro método leyó bien la cabecera |
| `lecturas_distintas` | Dos métodos leyeron distinto el mismo cuadro | Queda abierta hasta que se aclara. No impide cerrar |
| `texto_conocido_difiere` | Un texto de verificación no coincide | Queda abierta hasta que se aclara. No impide cerrar |
| `no_leido` | Un cuadro no se pudo leer | Queda abierta hasta que se aclara. No impide cerrar |
| `cuadro_de_mas` | Una cabecera fija o de opciones trae más cuadros de los del formato | Guarda el dato. Queda abierta hasta que se aclara y no impide cerrar |

## 2.2 Vistas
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

## 2.3 Reglas automáticas

| Grupo | Reglas | Qué garantizan |
|---|---|---|
| Preservación | `no_sobrescribir`, `no_borrar_transcripcion`, `no_cambiar_lectura`, `no_borrar_lectura`, `no_borrar_incidencia`, `no_cambiar_correccion`, `no_borrar_correccion` | Nada transcrito se sobrescribe ni se borra |
| Avance | `marca_en_proceso` | El documento pasa a `en_proceso` con su primera lectura |
| Cabeceras | `cabecera_desconocida`, `cabecera_contradictoria`, `cabecera_sin_posicion`, `cabecera_texto_difiere`, `confirma_cabecera`, `confirma_cabecera_posterior` | Identificación por dos vías |
| Diferencias | `lecturas_distintas`, `texto_conocido_difiere`, `no_leido_insert`, `no_leido_update`, `cuadro_de_mas` | Toda diferencia deja incidencia |
| Cierre del documento | `no_nace_cerrado`, `cierre_cabeceras`, `cierre_pendientes`, `cierre_tres_lecturas`, `cierre_lectura_sin_cuadro`, `cierre_texto_sin_respaldo`, `cierre_validaciones` | Solo cierra si está completo, con tres lecturas por cuadro como mínimo y con cada texto respaldado por una lectura completa o, palabra por palabra, por dos métodos distintos |
| Documento cerrado | `cerrado_transcripcion_nueva`, `cerrado_transcripcion_cambio`, `cerrado_lecturas`, `cerrado_validaciones_nuevas`, `cerrado_validaciones_cambio`, `cerrado_validaciones_borrado`, `no_se_reabre` | No recibe registros ni se reabre. Los errores posteriores van a `correcciones` |
| Lotes | `asigna_lote`, `cierre_automatico_lote`, `cierre_de_lote`, `lote_en_orden`, `tope_de_detenidos` | Lotes de 25 sin rechazar documentos ni acumular sin límite |

### Las 38 reglas, una por una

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
| `cierre_tres_lecturas` | `documentos` | Antes de cambiar el estado | Rechaza cerrar si algún cuadro tiene menos de tres lecturas de métodos distintos |
| `cierre_lectura_sin_cuadro` | `documentos` | Antes de cambiar el estado | Rechaza cerrar si alguna lectura no tiene su cuadro en `transcripcion`, salvo que ya tenga su incidencia `cabecera_desconocida` |
| `cierre_texto_sin_respaldo` | `documentos` | Antes de cambiar el estado | Rechaza cerrar si algún texto transcrito no está respaldado: ni es igual a una lectura completa, ni cada una de sus palabras, junto a una vecina, fue leída igual por al menos dos métodos distintos. No aplica al cuadro que tiene una incidencia abierta |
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
Estos lotes de 25 son **internos de la base** y los maneja ella sola. No son los lotes de trabajo, que son de 200 PDF.

1. Al registrar un documento, la base lo pone en el lote abierto con espacio. El número 26 pasa al lote siguiente.
2. Un lote de 25 se cierra solo cuando todos sus documentos están `cerrado` o `detenido`.
3. No se empieza un lote mientras el anterior siga abierto.
4. Un documento `detenido` no bloquea su lote y se puede retomar.
5. Con 25 documentos detenidos no se empieza ninguno nuevo hasta resolver alguno.
6. El último lote, si tiene menos de 25, se cierra a mano con la misma condición.

## 2.4 Supuestos declarados en el esquema
1. Las casillas se transcriben como se ven: ☒ o ☐. El signo ⛝ de la capa de texto equivale a ☒.
2. `archivo` = número de convocatoria + `_` + identificador de Drive, porque hay números repetidos.
3. Una celda de cabecera vacía continúa la cabecera anterior. Es el caso de "Perfil requerido".
4. Los saltos de línea se guardan como se leen. Al **comparar** se ignoran solo saltos, tabulaciones y espacios repetidos.
5. Las cabeceras se guardan y comparan en una sola línea.
6. Del pie de página se valida "Código" y "Versión"; la numeración de página no, porque varía.
7. El logo es imagen: se guarda en `textos_fijos`, pero no se usa para validar.
8. Un documento se cierra solo con tres lecturas de métodos distintos por cuadro. Es un mínimo, no un tope: hoy la mayoría tiene cuatro.
9. Una cabecera se identifica por posición y por texto. Una vía basta para seguir leyendo. Si el texto difiere y ningún otro método lo confirma, la incidencia queda abierta. Una incidencia abierta no impide cerrar: es la nota de lo que falta aclarar.
10. Un documento cerrado no se reabre ni recibe registros en `transcripcion`, `lecturas` o `validaciones`.
11. Con 25 documentos detenidos no se empieza ninguno nuevo. El tope es ajustable.
12. Hay 18 textos de calibración y 19 de verificación. El cierre exige solo los de verificación.
13. Un texto armado con partes de varias lecturas vale si cada palabra, junto a una vecina, la leyeron igual al menos dos métodos distintos. Que sean de distinto origen lo exige el programa al resolver las diferencias.

## 2.5 Relaciones entre tablas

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

## 2.6 Tipo y restricciones de cada columna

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
| `tipo` | Texto | Sí | — | — | Uno de los 8 tipos de la sección 2.1 |
| `cabecera` | Texto | No | — | — | Cualquiera |
| `numero_cuadro` | Entero | No | — | — | Cualquiera |
| `metodo` | Texto | No | — | — | Cualquiera |
| `detalle` | Texto | Sí | — | — | Cualquiera |
| `resuelta` | Entero | Sí | `0` | — | 0 o 1 |
| `resolucion` | Texto | Sí | Texto vacío | — | No puede ser texto vacío si `resuelta` es 1 |

## 2.7 Recorrido de la información
1. Se registra el PDF en `documentos`. La base le asigna un lote.
2. Se abren sus 31 cuadros en `transcripcion`, todos `pendiente`.
3. Cada método guarda lo que leyó en `lecturas` y en `validaciones`. Las diferencias crean `incidencias` automáticamente.
4. Se escribe el texto de cada cuadro en `transcripcion`. Si una cabecera variable trae más cuadros, se crean el 2, el 3 y los siguientes.
5. El programa escribe cómo se resolvió cada incidencia. Lo que no pudo resolver queda abierto.
6. Se cierra el documento. Si alguna regla lo rechaza, queda `detenido`.
7. Una persona aclara lo que quedó abierto. Lo que corrige va a `correcciones`, y el original no cambia.

**Para consultar la base** hay que mirar primero `correcciones`: ahí está el valor bueno de los cuadros que corrigió una persona.

## 2.8 Ciclo de un documento

```mermaid
stateDiagram-v2
    [*] --> pendiente
    pendiente --> en_proceso : primera lectura
    en_proceso --> detenido : cabecera no identificada o cierre rechazado
    detenido --> en_proceso : se retoma
    en_proceso --> cerrado : cumple todo
    detenido --> cerrado : cumple todo
    cerrado --> [*]
```

| Paso | Quién lo hace | Qué lo controla |
|---|---|---|
| Nace `pendiente` | Quien registra | No puede nacer `cerrado` (`no_nace_cerrado`) |
| `pendiente` a `en_proceso` | La base, con la primera lectura | Se rechaza, junto con esa lectura, si un lote anterior sigue abierto (`lote_en_orden`) o si hay 25 detenidos (`tope_de_detenidos`) |
| `en_proceso` a `detenido` | La base, si no se identifica una cabecera; o el programa, si el cierre se rechaza | Sin restricción |
| `detenido` a `en_proceso` | Quien retoma el documento | Sin restricción, aunque haya 25 detenidos |
| `en_proceso` o `detenido` a `cerrado` | El programa | Las seis reglas de cierre: `cierre_cabeceras`, `cierre_pendientes`, `cierre_tres_lecturas`, `cierre_lectura_sin_cuadro`, `cierre_texto_sin_respaldo` y `cierre_validaciones` |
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

## 2.9 Qué no controla la base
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
| Cambiar el detalle de una incidencia o volverla a abrir | Se decidió no añadir una regla para el detalle |
| Cerrar un documento al que le falta un cuadro fijo o una casilla, si no se abrieron antes sus 31 cuadros | **Pérdida de información sin aviso.** La regla de cierre cuenta cabeceras, no cuadros. Se evita ejecutando siempre la sentencia "Abrir sus cuadros" de `esqueleto_base_datos.sql`: los cuadros faltantes quedan `pendiente` e impiden cerrar |
| Mover un documento a otro lote que exista | Puede alterar el orden de los lotes |
| Dejar vacío `documentos.archivo` o `textos_fijos.elemento` | SQLite lo admite en claves de texto que no se declaran obligatorias |
| Abrir la base sin `PRAGMA foreign_keys = ON` | Las relaciones de la sección 2.5 dejan de exigirse |
| Abrir la base sin `PRAGMA recursive_triggers = ON` | Un `INSERT OR REPLACE` borra la fila anterior sin que actúen las reglas que prohíben borrar |

Tampoco indica cuál de varias correcciones de un mismo cuadro es la vigente: vale la de `id` mayor, que es la última registrada.
