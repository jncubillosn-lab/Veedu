# Especificación del espacio 1_tabla

Extracción de la información de la tabla general (hojas "Convocatorias Abiertas" y "Convocatorias Cerradas") hacia la base de datos del espacio.

Este espacio solo trabaja dentro de `1_tabla/`. Lo que produce lo usan otros espacios.

## 1. Dos capas

**Capa principal (normalizada).** Es la única que se usa para consultar, ordenar y cruzar datos. Fechas en ISO 8601, sede, facultad y carreras con formato único.

**Capa de respaldo (copia original).** Tabla `respaldo`. Guarda el texto tal cual apareció en la celda. Solo sirve para auditoría. Nunca se usa para consultas.

Reglas:

- Si la capa principal y la copia no coinciden, manda la principal. La copia no se corrige ni se borra.
- Un dato que no se puede normalizar queda vacío en la capa principal, y su copia se conserva.
- Cada registro de la capa principal se rastrea a su copia por `tabla_destino`, `registro_id`, `hoja_origen` y `fila_origen`.

## 2. Jerarquía

```
sede  ──<  facultad  ──<  carrera
```

- Una sede contiene facultades. Una facultad contiene carreras.
- Una carrera nunca se guarda como facultad, ni al revés.
- Los valores de nivel ("Nivel central Sede Bogotá", "Nivel Nacional") no son facultades. Se guardan en `convocatorias.nivel_gasto`, separados de la sede y de la facultad.
- Sede por defecto de todos los registros: **Bogotá**.
- La sede de la convocatoria es siempre Bogotá. Si el texto del perfil dice otra sede, esa es la sede del perfil.

## 3. Campos de la tabla general

Los encabezados de la hoja se renombran en la base. Cada copia en `respaldo` usa el nombre de la segunda columna.

| Encabezado en la hoja | Campo en `respaldo` | Tratamiento en la capa principal |
|---|---|---|
| Número de convocatoria | `numero` | ID; se derivan `anio` y `consecutivo` (vacíos si está mal escrito) |
| "Coordinacion Pregrado de Diseno Grafico" (Abiertas, contiene el número y el enlace) | `numero` | igual que el anterior |
| Número de convocatoria (última columna de Abiertas) | `numero_columna_final` | se compara con el número; si difiere, anomalía |
| Tipo de convocatoria / Programa | `tipo` | Pregrado o Posgrado ("Pregado" y "Postgrado" se ajustan). Otro texto: vacío y anomalía |
| Estado de la convocatoria | `estado` | Abierta o Cerrada ("Cerrada (30 Agosto)" queda Cerrada) |
| Correo del responsable | `correo_responsable` | sin espacios sobrantes |
| Fecha de publicación | `fecha_publicacion` | ISO. Se usa el valor de fecha de la hoja; si es texto, se interpreta |
| Fecha y hora de cierre | `fecha_cierre` | ISO, zona America/Bogota |
| Facultad (ordena el gasto) | `facultad_gasto` | facultad conocida (nombre único), o `nivel_gasto` con el texto |
| Programa curricular | `programa_curricular` | perfiles, facultades, carreras y datos adicionales |
| Nombre de la convocatoria | `nombre_convocatoria` | solo copia |
| Archivo PDF de la convocatoria (Cerradas) | `columna_pdf` | enlace y texto visible |
| Resultados | `resultados` | enlace y texto visible |

Los enlaces se copian además como `<campo>_enlace`.

## 4. Reglas fijadas

1. **Sede por defecto:** Bogotá en todos los registros. Un perfil lleva otra sede solo si el texto la dice.
2. **Nivel:** "Nivel central Sede Bogotá" y "Nivel Nacional" van en `nivel_gasto`, no como sede ni facultad.
3. **Número repetido** (en ambas hojas o dos veces en una): una sola convocatoria. Principal: la fila de Cerradas; si ambas están en la misma hoja, la primera. Se guardan las copias de todas las filas y una anomalía con los campos que difieren.
4. **Orden:** de la convocatoria más reciente a la más antigua.
5. **Lotes de 25:** un lote queda `abierto` al cargarse y `cerrado` cuando sus convocatorias tienen perfiles, completos o etiquetados. No se carga otro mientras haya uno abierto.
6. **Sin juicios:** se registra lo escrito.
7. **Fechas:** una fecha inexistente, sin año, o a más de un año del año del número queda vacía, con anomalía. Una fecha de cierre sin hora en la fuente se guarda con la hora `23:59` de ese día, con anomalía `hora_supuesta_fin_de_dia` y el texto original.
8. **Departamentos y unidades** que ordenan gasto sin nombrar una facultad: van en `nivel_gasto`.
9. **Ninguna convocatoria se rechaza.** Si está publicada en la tabla, está en la base, con todo lo disponible y validado.
   - Un dato que el texto no respalda no se carga; queda en la anomalía `dato_descartado`.
   - `informacion_incompleta`: falta un dato básico en la tabla, o el número está mal escrito.
   - `transcripcion_incompleta`: el dato está escrito, pero la lectura no lo recogió o no lo pudo normalizar. Incluye el texto.
   - Las etiquetas no impiden cerrar el lote. Al cerrarlo se informa cuántas hay y cuáles son.
10. **Información básica:** número, tipo (pregrado o posgrado), dependencia responsable, estado, correo del responsable, fecha de publicación y fecha de cierre.
11. **Número mal escrito:** se conserva tal como está, sin corregirlo. Sin número, la convocatoria se identifica por su hoja y fila. Una fila que solo tiene el estado no es una convocatoria: queda en la anomalía `fila_sin_convocatoria`.
12. **Abierta a todos los estudiantes:** si el texto no exige una carrera, el perfil lleva `abierto_a_todos`. No es información incompleta.

## 5. Inferencia de facultad y sede

Fuente: `db/referencia_pregrado.csv`, con las carreras de pregrado de todas las sedes, su facultad y la página oficial de donde sale cada dato.

1. **Sede:** la que diga el texto; si no dice ninguna, Bogotá. Un perfil puede tener varias sedes (`perfil_sedes`).
2. **Carrera:** se busca en cada sede del perfil. Vale la que tenga las mismas palabras, o la única que contenga las escritas ("Mecatrónica", "Ingeniería de Sistemas").
3. **Facultad:** la que la referencia le asigna a esa carrera en esa sede. Queda en `carreras.facultad_id`; las facultades que el texto nombra van aparte, en `perfil_facultades`.
4. **Sin coincidencia o con duda:** la carrera se guarda como está escrita, sin sede ni facultad.
5. **Sedes sin facultades** (La Paz, Amazonía, Caribe, Orinoquía y Tumaco): la carrera queda con su sede y sin facultad.
6. **Posgrado:** no se infiere facultad.

El nombre escrito en la tabla se conserva en `respaldo`.

## 6. Pendiente

- Farmacia de la Sede Palmira: sin fuente oficial que diga su facultad. Queda vacía.
