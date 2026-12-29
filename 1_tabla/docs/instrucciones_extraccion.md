# Instrucciones de extracción de perfiles (espacio 1_tabla)

Este documento describe el paso en el que Haiku extrae los perfiles buscados de cada lote. El resto del proceso lo hacen los scripts de `1_tabla/db/`.

## 0. Obtener la tabla (con enlaces)

La fuente es la respuesta JSON de la API de Google Sheets (conector de Google Sheets, `get_spreadsheet`), no una exportación CSV: el CSV pierde los enlaces.

- Campos (`fields`): `sheets.properties.title`, `sheets.data.startRow`, `sheets.data.rowData.values.formattedValue`, `...values.effectiveValue`, `...values.hyperlink`, `...values.chipRuns`, `...values.textFormatRuns`.
- Con `includeGridData`, pidiendo las dos hojas completas, en uno o varios tramos (`ranges`).
- Guardar los archivos en `1_tabla/data/` (no se sube al repositorio) y pasarlos **todos juntos** a los scripts.

## Orden de trabajo, por lote

1. `python 1_tabla/db/cargar_tabla.py 1_tabla/data/*.json` carga el siguiente lote, que queda abierto.
2. Haiku escribe `1_tabla/lotes_json/lote_NNN.json` (sección 2).
3. `python 1_tabla/db/ingerir_perfiles.py` ingiere y cierra el lote si está completo.
4. `python 1_tabla/db/validar.py --fuente 1_tabla/data/*.json`
5. Solo entonces se carga el siguiente.

## 1. Qué recibe Haiku

Para cada convocatoria del lote: su número y el texto de la celda "Programa curricular" (campo `programa_curricular` en `respaldo`; hay una copia por fila si el número se repite).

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
          "abierto_a_todos": null,
          "sedes": [],
          "facultades": [],
          "carreras": ["<nombre completo de la carrera>"],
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
- `abierto_a_todos`: si el texto no exige una carrera ("cualquier programa de pregrado", "todos los estudiantes"), el fragmento literal que lo dice. Si no, `null`. Los límites que ponga el texto van en `sedes` y `facultades`.
- `sedes`: las sedes que el texto nombra explícitamente. Si no nombra ninguna, lista vacía.
- `facultades`: las facultades que el texto nombra. Si no nombra ninguna, lista vacía.
- `carreras`: las carreras que el texto menciona, con su **nombre completo**. Si una enumeración comparte la primera palabra, se repite en cada una: "ingeniería agrícola, civil, química" se escribe `["Ingeniería agrícola", "Ingeniería civil", "Ingeniería química"]`. Escribir solo "química" sería otra carrera. En posgrado, incluir "Maestría en" o "Doctorado en" cuando el texto lo diga.
- `datos_adicionales`: avance mínimo, número de estudiantes (`cupos`), habilidades (`habilidad`), y cualquier otro dato del texto (`otro`). Cada uno con su `texto_original`, y con un `valor` formado por palabras de ese texto. No hay otros tipos.

## 3. Reglas

- **Copiar, no reescribir.** Todo `texto_original` debe aparecer en la celda, y las carreras, facultades, sedes y valores deben usar palabras del texto. Lo que no cumpla se descarta y queda anotado; el resto de la convocatoria se carga. El script comprueba las palabras, no la interpretación.
- **Recoger todo.** Cada parte de la celda debe quedar en algún campo. Lo que no sea carrera, facultad, sede, avance, cupos o habilidad va en `otro`. Si falta algo, la convocatoria se carga con la etiqueta `transcripcion_incompleta` y el trozo que falta.
- **Ninguna convocatoria se omite.** Todas las del lote deben estar en el JSON, aunque la lectura sea parcial.
- **Posgrado.** Si el texto nombra un programa específico ("Maestría en Geología", "Doctorado en Ciencias - Biología"), se copia completo en `carreras`; `ingerir_perfiles.py` lo guarda como carrera de posgrado y la reutiliza por nombre. Si solo dice "posgrado", "maestría o doctorado" o "matriculado" sin programa, `carreras` queda vacío: el nivel general lo da la columna de tipo (pregrado o posgrado).
- **Haiku no infiere.** Si el texto no dice la sede, la facultad o un dato, el campo queda vacío. La facultad de cada carrera de pregrado la infiere `ingerir_perfiles.py` con `db/referencia_pregrado.csv`.
- **No evaluar.** Se registra lo escrito. No se juzga a aspirantes ni se destacan casos.
- **Sede por defecto.** Todo registro queda en Bogotá, salvo que el texto diga otra sede explícitamente.
- **Un solo modelo.** Solo Haiku.
- **Número.** Se copia igual que en la base, aunque esté mal escrito ("2024-CO125").
- **Celda vacía.** No se envían perfiles para esa convocatoria.
- **Orden.** Se procesa de la convocatoria más reciente a la más antigua, como lo hace `cargar_tabla.py`.
