# Instrucciones de extracción de perfiles (espacio 1_tabla)

Este documento describe el paso en el que Haiku extrae los perfiles buscados de cada lote. El resto del proceso lo hacen los scripts de `1_tabla/db/`.

## Orden de trabajo, por lote

1. **Cargar el lote** con los datos deterministas:
   ```bash
   python 1_tabla/db/cargar_tabla.py RUTA_CSV --lote N
   ```
   Esto crea las convocatorias del lote, sus copias originales, adendas, anomalías y el registro del lote. Al final, el lote queda `cerrado`.
2. **Extraer los perfiles con Haiku** de las convocatorias del lote. Se escribe un archivo `1_tabla/lotes_json/lote_NNN.json` con el formato de la sección 2.
3. **Ingerir los perfiles** (rechaza lo que no esté en la tabla):
   ```bash
   python 1_tabla/db/ingerir_perfiles.py
   ```
4. **Validar** antes de seguir:
   ```bash
   python 1_tabla/db/validar.py --csv RUTA_CSV
   ```
5. Solo entonces se pasa al lote N+1.

## 1. Qué recibe Haiku

Para cada convocatoria del lote: su número y el texto original de la celda "Programa curricular" (campo `programa_curricular` en `respaldo`).

## 2. Qué debe devolver Haiku

Un JSON con esta forma, en `1_tabla/lotes_json/lote_NNN.json`:

```json
{
  "convocatorias": [
    {
      "numero": "2026-C2417",
      "perfiles": [
        {
          "orden": 1,
          "texto_original": "<fragmento copiado literalmente de la celda>",
          "sede": null,
          "facultad": null,
          "carreras": ["<nombre de carrera tal como aparece>"],
          "datos_adicionales": [
            {"tipo": "cupos", "valor": "9", "texto_original": "<fragmento literal>"}
          ]
        }
      ]
    }
  ]
}
```

Campos:

- `orden`: número del perfil dentro de la convocatoria (Perfil 1º = 1, Perfil 2º = 2...). Si la celda no tiene perfiles numerados, usar 1.
- `texto_original`: el fragmento de la celda que describe ese perfil, copiado sin cambios. Debe aparecer literalmente en la celda.
- `sede`: solo si el texto la nombra explícitamente. Si no, `null`.
- `facultad`: solo si el texto nombra una facultad. Si no, `null`.
- `carreras`: los nombres de carrera que el texto menciona, tal como aparecen.
- `datos_adicionales`: avance mínimo, número de estudiantes (`cupos`), habilidades (`habilidad`), y cualquier otro dato del texto (`otro`). Cada uno con su `texto_original`.

## 3. Reglas

- **Copiar, no reescribir.** Todo `texto_original` debe aparecer en la celda. Si el script no lo encuentra, la convocatoria se rechaza.
- **No inferir.** Si el texto no dice la sede, la facultad o un dato, el campo va en `null` o no se agrega.
- **No evaluar.** Se registra lo escrito. No se juzga a aspirantes ni se destacan casos.
- **Sede por defecto.** Todo registro queda en Bogotá, salvo que el texto diga otra sede explícitamente.
- **Un solo modelo.** Solo Haiku.
- **Orden.** Se procesa de la convocatoria más reciente a la más antigua, como lo hace `cargar_tabla.py`.
