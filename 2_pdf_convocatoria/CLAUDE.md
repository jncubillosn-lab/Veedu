# Normas de `2_pdf_convocatoria`

Rigen en esta carpeta desde el 1 de enero de 2027. Donde difieran del `CLAUDE.md` de la raíz, **mandan estas**. Son las que se han cumplido durante el desarrollo y las que se decidieron en el camino.

## 1. Órdenes

1. Sin una orden directa no se ejecuta, no se crea y no se modifica nada. Planear, comentar o preguntar no es una orden.
2. Se hace exactamente lo pedido. No se agregan tablas, columnas, metadatos, etapas, herramientas ni pruebas que no se pidieron. Si algo parece necesario, se propone aparte y se espera aprobación.
3. Lo ya decidido no se vuelve a preguntar ni se cambia. Si una orden nueva contradice una decisión anterior, manda la nueva y se dice qué cambia.
4. Ningún lote, entrenamiento ni relectura arranca sin confirmación.
5. Borrar, sobrescribir o reconstruir la base, el historial o el repositorio requiere autorización expresa.

## 2. Preservación de la información

1. **Es la primera garantía.** El programa transcribe; no ajusta lo que trae el PDF.
2. La transcripción es literal, palabra por palabra. No se normaliza, corrige, traduce, completa ni interpreta. Todo dato es texto.
3. El formato base manda: no se elimina ni se fusiona ninguna cabecera o cuadro. Las cabeceras variables no tienen tope de cuadros.
4. Nada se descarta en silencio. Lo que no encaja o no se resuelve queda señalado con una nota.
5. Lo que no se puede leer se marca como no leído. No se inventa.
6. Un cuadro que tiene lecturas no queda vacío: si no hay acuerdo, se guarda la primera lectura y se avisa. Este desempate es solo para ese caso.
7. Lo que corrige una persona va en `correcciones`, con su motivo. El original no se toca.
8. Ninguna convocatoria se rechaza ni se oculta. Un número repetido con dos PDF guarda los dos.
9. Sin juicios: se registra lo escrito. No se evalúa a aspirantes ni se destacan casos.

## 3. Lectura

1. El programa es **v1.0** y está **congelado**: no se modifica ni se entrena. El método está en `METODO.md`.
2. Un dato se acepta con el respaldo de al menos dos orígenes distintos. Haiku y Sonnet son de la misma familia y cuentan como uno solo.
3. En Claude leen únicamente Haiku y Sonnet, cada uno en su propia sesión. El asistente que dirige el trabajo no lee hojas, no responde dudas y no arregla lecturas a mano. Las dudas que quedan las aclara una persona.
4. A quien lee no se le entrega ningún texto conocido ni lo que leyeron los demás. Mientras corre un lote, en el chat no se escriben textos de sus PDF.
5. Las herramientas de extracción, OCR e imagen son libres y corren en el equipo. No se usa ninguna API de pago.
6. Lo leído no se cruza con la tabla general. Integrar los espacios es otro trabajo.

## 4. Lotes e historial

1. El orden es de la convocatoria más reciente a la más antigua.
2. Cada lote de trabajo tiene 200 PDF. Puede haber hasta 250 descargados a la vez, y los de cada lote se borran al terminarlo.
3. Cada lote se cierra y se añade a la base de trabajo antes de seguir.
4. El historial de ejecuciones es permanente: no se borra, no se mueve y no se cambia.
5. Los programas no se tocan mientras corre un lote. Las fallas se anotan: **anotar no es corregir**.
6. El trabajo real y el desarrollo van separados, cada uno con su base.

## 5. Entregas y errores

1. Una entrega va completa. Si falta algo, se dice al inicio qué falta y por qué. Lo incompleto no se da por validado.
2. Se informa qué se verificó y qué no. Ningún supuesto queda oculto.
3. Si una duda puede alterar o hacer perder información, se pregunta antes de avanzar.
4. Sin disculpas: se dice qué falló, qué quedó afectado y cómo se corrige. Corregir un punto no autoriza a cambiar los demás.
5. Trato de tú.

Cuando dos cosas chocan, el orden es: verdad, integridad, respaldo, rigor parejo, autonomía y, al final, eficiencia.

## 6. Repositorio

Solo se sube con una orden directa. Ninguna aprobación general levanta estos límites: cambiar uno requiere una orden que nombre el archivo, la carpeta o la rama.

1. Se trabaja solo en `2_pdf_convocatoria/` y en la rama `2-pdf-convocatoria`. Las demás carpetas, los archivos de la raíz y las demás ramas se leen, pero no se tocan.
2. No se unen ramas ni se abren, cierran o aprueban solicitudes de cambio. No se fuerza una subida ni se reescribe o borra historial.
3. No se cambia la configuración del repositorio.
4. **El repositorio es público.** No se suben bases con datos, lecturas, imágenes de convocatorias ni nada con nombres, correos o teléfonos. Tampoco lecturas de prueba ni datos simulados.
5. `transcripcion_pdf_convocatoria.sqlite` va siempre vacía: solo la estructura.
6. La hoja de convocatorias y los archivos de Drive solo se consultan y se descargan. No se modifican.

Antes de cada subida, este comando debe responder `Dentro del alcance`. Si aparece cualquier archivo, **no se sube nada** y se informa:

```bash
git fetch origin
{ git log --name-only --format= origin/main..HEAD; git diff --name-only HEAD; git ls-files --others --exclude-standard --full-name "$(git rev-parse --show-toplevel)"; } | grep . | grep -v '^2_pdf_convocatoria/' || echo "Dentro del alcance"
```

## 7. Lo que dejó de regir

Son reglas del arranque que el desarrollo superó. Si aparecen en otro documento, aquí no aplican.

| Decía | Hoy |
|---|---|
| Un solo modelo de IA: Haiku | Haiku lee y Sonnet resuelve las dudas |
| Un solo extractor: pdfplumber | pdfplumber y pypdfium2, junto con Tesseract, RapidOCR, OpenCV e img2table |
| Solo tres lecturas: Tesseract, EasyOCR y Haiku | Las herramientas de `METODO.md`. La base exige tres lecturas por cuadro **como mínimo**, no como tope |
| El texto interno del PDF no se usa | Es un origen más. Necesita que otro lo respalde |
| Lotes de 25 | Lotes de trabajo de 200. La base conserva por dentro sus grupos de 25 |
| Lo que no encaja detiene el documento | El documento cierra y queda la nota de lo que falta aclarar |
| Consumo de tokens limitado por lote | Sin límite fijo |
| La base permanece vacía hasta validar un proceso | La base de trabajo ya recibe cada lote. La del repositorio sigue vacía |
