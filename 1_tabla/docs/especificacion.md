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

| Campo de origen | Tipo | Tratamiento |
|---|---|---|
| Número de convocatoria | limpio | `numero` (ID). De él se derivan `anio` y `consecutivo` |
| Tipo (Pregrado / Posgrado) | limpio | `tipo` + copia en `respaldo` |
| Estado | limpio | `estado` + copia |
| Correo del responsable | limpio | `correo_responsable` + copia |
| Fecha de publicación | limpio | `fecha_publicacion` (ISO) + copia |
| Fecha y hora de cierre | limpio | `fecha_cierre` (ISO, zona America/Bogota) + copia |
| Facultad (ordena el gasto) | limpio | `facultad_gasto_id` si es facultad; si es nivel, `nivel_gasto` + copia |
| Programa curricular (perfil buscado) | sucio | copia completa en `respaldo`. Cada perfil en `perfiles`, sus carreras en `perfil_carreras`, sus datos extra en `perfil_datos_adicionales`. Cada fragmento con su copia |
| Nombre de la convocatoria | sucio | solo copia en `respaldo` |
| Adendas | sucio | tabla `adendas`, texto tal cual |
| Archivo PDF de la convocatoria | enlace | `pdf_convocatoria_nombre`, `pdf_convocatoria_enlace` + copia de la celda |
| Resultados | enlace o texto | `resultados_nombre`, `resultados_enlace` + copia de la celda |

## 4. Reglas fijadas

1. **Sede por defecto:** Bogotá en todos los registros.
2. **Nivel:** "Nivel central Sede Bogotá" y "Nivel Nacional" se guardan como nivel separado (`nivel_gasto`), no como sede ni como facultad.
3. **Convocatoria en ambas hojas:** una sola fila, con `estado` = Cerrada y `hoja_origen` = "Convocatorias Cerradas". Además se registra una fila en `anomalias` con tipo `aparece_en_ambas_hojas`, indicando las dos filas de origen.
4. **Orden de procesamiento:** de la convocatoria más reciente a la más antigua.
5. **Lotes de 25:** cada lote se registra en `lotes` y se cierra (`estado` = cerrado) antes de iniciar el siguiente.
6. **Sin juicios:** se registra lo escrito. No se evalúa a aspirantes ni se destacan casos.

## 5. Pendiente

- Dónde vivirá la copia original en el futuro (esta base o el espacio 4). Por ahora queda en `respaldo` de esta base.
