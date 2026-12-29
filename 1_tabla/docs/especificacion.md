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
- Si un texto menciona otra sede, se registra como dato aparte, sin reasignar la sede del registro.

## 3. Campos de la tabla general

Los encabezados de la hoja se renombran en la base. Cada copia en `respaldo` usa el nombre de la segunda columna.

| Encabezado en la hoja | Campo en `respaldo` | Tratamiento en la capa principal |
|---|---|---|
| Número de convocatoria | `numero` | ID; se derivan `anio` y `consecutivo` |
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
5. **Lotes de 25:** un lote queda `abierto` al cargarse y `cerrado` cuando sus convocatorias tienen perfiles. No se carga otro mientras haya uno abierto.
6. **Sin juicios:** se registra lo escrito.
7. **Lo cargado no se sobrescribe:** si la hoja cambia, queda la anomalía `cambio_en_fuente`.
8. **Fechas:** una fecha inexistente, sin año, o a más de un año del año del número queda vacía, con anomalía.

## 5. Pendiente de decisión

- Aplicar o no los cambios de la hoja sobre lo ya cargado (hoy solo se registran).
- Qué hacer con los valores de facultad que son departamentos, áreas o unidades (hoy quedan en `nivel_gasto`).
- Asignar facultad a cada carrera (hoy `carreras.facultad_id` queda vacío).
- Cómo reciben la base los demás procesos: los `.sqlite` no se suben al repositorio.
