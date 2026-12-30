# Especificación de la base de datos

Base de datos de las convocatorias de estudiantes auxiliares (Sede Bogotá), construida a partir de la tabla general.

## 1. Fuentes

- Hoja "Convocatorias Abiertas" y hoja "Convocatorias Cerradas" de la tabla general.
- De la tabla se registran el nombre y el enlace de cada PDF, cuando existan. El contenido de los PDF se extrae en `2_pdf_convocatoria/` y `3_pdf_resultados/`.

## 2. Dos capas

**Capa principal (normalizada).** Es la única que se usa para consultar, ordenar, filtrar y cruzar datos. Contiene fechas en formato ISO, sedes, facultades, carreras y estados con un formato único.

**Capa de respaldo (copia original).** Guarda el texto tal cual apareció en la celda, en la tabla `respaldo`. Sirve para auditoría y trazabilidad. Nunca se usa para consultas ni cálculos.

Reglas:

- Si la capa principal y la copia no coinciden, manda la principal. La copia no se corrige ni se borra.
- Un dato que no se puede normalizar queda vacío en la capa principal y su copia se conserva.
- Cada registro de la capa principal se puede rastrear a su copia por `tabla_destino` y `registro_id`, y por `hoja_origen` y `fila_origen`.

## 3. Jerarquía

```
sede  ──<  facultad  ──<  carrera
```

- Una **sede** contiene facultades. Una **facultad** contiene carreras.
- Una carrera nunca se guarda como facultad, ni una facultad como carrera.
- Valores como "Nivel central Sede Bogotá" o "Nivel Nacional" no son facultades. Se registran aparte (`facultad_gasto_nivel`) hasta que se defina su tratamiento.
- Los datos de la tabla son mayoritariamente de Sede Bogotá. Cualquier texto que mencione otra sede se registra como dato aparte, sin reasignarlo a la jerarquía.

## 4. Campos de la tabla general

| Campo de origen | Tipo | Tratamiento |
|---|---|---|
| Número de convocatoria | limpio | `convocatorias.numero`; de él se derivan `anio` y `consecutivo` |
| Tipo (Pregrado / Posgrado) | limpio | `convocatorias.tipo` + copia en `respaldo` |
| Estado | limpio | `convocatorias.estado` + copia |
| Correo del responsable | limpio | `convocatorias.correo_responsable` + copia |
| Fecha de publicación | limpio | `fecha_publicacion` (ISO) + copia |
| Fecha y hora de cierre | limpio | `fecha_cierre` (ISO, zona America/Bogota) + copia |
| Facultad (ordena el gasto) | limpio | `facultad_gasto_id` si es facultad; si no, `facultad_gasto_nivel` + copia |
| Programa curricular (perfil buscado) | sucio | copia completa en `respaldo`; cada perfil en `perfiles`, sus carreras en `perfil_carreras` y sus datos extra en `perfil_datos_adicionales` (con copia de cada fragmento) |
| Nombre de la convocatoria | sucio | solo copia en `respaldo` |
| Adendas | sucio | tabla `adendas`, texto tal cual |
| Archivo PDF de la convocatoria | enlace | `pdf_convocatoria_nombre`, `pdf_convocatoria_enlace` + copia de la celda |
| Resultados | enlace o texto | `resultados_nombre`, `resultados_enlace` + copia de la celda |

## 5. Decisiones pendientes

1. Sede por defecto: asignar Sede Bogotá a todos los registros, o solo cuando el texto lo diga.
2. "Nivel central Sede Bogotá" y "Nivel Nacional": tratarlos como sede o como nivel aparte.
3. Convocatoria presente en ambas hojas: una sola fila, con estado Cerrada y la fila de la hoja de cerradas como origen.
4. Lotes de 25: cada lote se cierra y se añade a la base antes del siguiente.
