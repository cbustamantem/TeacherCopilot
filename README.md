# Classroom Copilot

MVP local para acompañar una clase: micrófono → archivos de audio periódicos → transcripción OpenAI → análisis contextual → sugerencia → preview de actividad. Python 3.12+, FastAPI y JavaScript sin framework.

## Ejecutar

Desde esta carpeta:

```sh
python3 --version  # Debe ser 3.12 o superior
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# Editar .env y colocar OPENAI_API_KEY
uvicorn app.main:app --reload
```

Abrir http://localhost:8000. Ingresar materia y tema, pulsar **Start class** y, si se quiere transcribir, **Iniciar transcripción**, permitir el micrófono y hablar. La transcripción es opcional: **Finalizar transcripción** apaga el micrófono sin cerrar la clase y puede volver a iniciarse; las instrucciones escritas funcionan sin él. La primera transcripción aparece tras 5 segundos más la latencia del proveedor. El análisis se solicita cada 60 segundos. Cuando haya una sugerencia, **Generate Quiz** muestra tres preguntas con respuestas desplegables. También se pueden generar preguntas conceptuales o ejercicios de código si se sugieren. **Dismiss** descarta la tarjeta y aplica un intervalo de espera. **Stop class** finaliza el último archivo, envía lo pendiente y cierra la sesión.

## Configuración

| Variable | Valor predeterminado | Uso |
| --- | --- | --- |
| `OPENAI_API_KEY` | vacío | Clave de un proyecto OpenAI con acceso y saldo para la API |
| `OPENAI_TRANSCRIPTION_MODEL` | `gpt-4o-mini-transcribe` | Modelo de transcripción |
| `OPENAI_ANALYSIS_MODEL` | `gpt-4o-mini` | Modelo compatible con Responses y Structured Outputs |
| `AUDIO_CHUNK_SECONDS` | `5` | Entre 5 y 30 segundos |
| `ANALYSIS_INTERVAL_SECONDS` | `60` | Entre 10 y 600 segundos |

Los modelos deben estar disponibles para tu proyecto. No dejar vacíos los nombres: conservar los valores del ejemplo o reemplazarlos. La clave nunca se entrega al navegador. `.env` está excluido de Git. Reiniciar el servidor al cambiar la configuración.

## Arquitectura

- `app/main.py`: composición de servicios, aplicación y archivos estáticos.
- `app/config.py`: configuración validada desde `.env`.
- `app/models/schemas.py`: sesiones, chunks y resultados estructurados.
- `app/api/`: rutas de sesiones, audio, análisis y actividades.
- `app/services/`: almacenamiento en memoria, gateway OpenAI, transcripción, análisis y generación desacoplados.
- `app/static/`: dashboard responsive, grabación, cola de envío y preview.
- `tests/test_app.py`: flujo HTTP y errores con servicios simulados, sin consumir API.

El contexto incluye materia, tema, resumen acumulado, últimos cinco minutos y fragmentos aún no resumidos. El resumen se actualiza en cada análisis exitoso. Un lock por sesión evita duplicados y cambios simultáneos durante llamadas al proveedor. Los chunks tienen identificador idempotente, timestamp con zona horaria y transcripción. El servidor limita cada audio a 20 MB. Las sugerencias no reemplazan una tarjeta pendiente y tienen un cooldown de dos intervalos tras mostrarse, descartarse o generar una actividad.

## API

Ver contratos interactivos en http://localhost:8000/docs.

- `POST /api/sessions`: JSON `{ "subject": "Java", "planned_topic": "Herencia" }`.
- `POST /api/sessions/{id}/audio`: multipart `audio`, `chunk_id`, `timestamp` (ISO 8601 con zona horaria).
- `GET /api/sessions/{id}`: estado completo.
- `POST /api/sessions/{id}/analyze`: analiza si hay contenido nuevo y venció el intervalo.
- `POST /api/sessions/{id}/activities`: JSON `{ "type": "quiz" }`, `conceptual_question` o `coding_exercise`.
- `POST /api/sessions/{id}/dismiss-suggestion`.
- `POST /api/sessions/{id}/stop`.
- `GET /api/config`: intervalos y disponibilidad de clave, sin secretos.

## Verificaciones

```sh
python -m pytest -q
python -m compileall -q app
node --check app/static/app.js
node --test tests/frontend.test.cjs
```

Prueba manual con API real: iniciar clase, explicar un concepto durante 1–2 minutos, comprobar transcripción, tema y conceptos, esperar una oportunidad pedagógica y generar el quiz. La sugerencia depende del contenido; no se fuerza en cada análisis. Rechazar permisos del micrófono debe mostrar un error. Cortar la conexión debe conservar los chunks pendientes y permitir **Reintentar envío**. Al detener, se debe procesar el fragmento final.

## Límites de esta fase

Usar un solo proceso/worker: los datos viven en memoria y se pierden al reiniciar, incluso por `--reload`. Abrir mediante localhost (o HTTPS) para habilitar el micrófono. Se admiten WebM/Opus y MP4 según el navegador. Cada fragmento finaliza y reinicia MediaRecorder para contener sus propias cabeceras; puede haber una pausa muy breve entre archivos, y palabras cortadas en sus límites. No es streaming palabra por palabra.

La cola conserva los audios fallidos en la memoria de la pestaña y reintenta con los siguientes envíos o el botón de reintento; cerrar o recargar pierde esa cola. No hay persistencia ni recuperación de sesión tras recargar. No se guardan archivos de audio en disco. El audio y el contexto salen a OpenAI durante el uso real. No incluye autenticación, base de datos, Docker, encuestas, publicación externa ni Ambiguous.ai. La validación estructural no garantiza que todo contenido generado sea correcto; el preview permite revisarlo.

Referencias de implementación: [transcripción oficial](https://developers.openai.com/api/docs/guides/speech-to-text) y [Structured Outputs](https://developers.openai.com/api/docs/guides/structured-outputs).

Verificado en Python 3.13.5: 10 pruebas pytest y una prueba de flujo frontend con DOM, MediaRecorder y servidor simulados. Esta última cubre captura, reintento, último fragmento y render del quiz. Falta la comprobación manual de micrófono y llamadas reales con tu clave.

## Comandos de voz

Durante una clase, decir **«Agente, genera un quiz de Herencia y polimorfismo»** ejecuta directamente un quiz de tres preguntas. **«Agente, muestra información acerca de Herencia y polimorfismo»** muestra una explicación, conceptos y ejemplo en la sección **Comandos de voz**. Esta explicación puede complementar la clase con conocimiento general del modelo; no realiza búsquedas web.

La transcripción aparece primero y después se procesa el comando. La captura continúa mientras se genera el resultado, aunque el envío puede acumularse durante esa generación. Los comandos procesados no se repiten al reenviar un chunk. Los errores muestran un botón para reintentar la acción sin retranscribir. Las sugerencias anteriores siguen disponibles como opción manual.

`POST /api/sessions/{id}/commands` detecta y ejecuta comandos nuevos; `POST /api/sessions/{id}/commands/{command_id}/retry` reintenta uno fallido. La detección admite mayúsculas, puntuación tras Agente e información con o sin tilde. Une fragmentos cuando la acción está incompleta o el tema termina en «y»/«de». Un tema cortado en otro punto puede interpretarse como completo; conviene pronunciar la orden seguida y revisar el tema reconocido en pantalla.

## Profesor y alumnos

El profesor usa `/` e inicia una clase. La sección **Sala de la clase** muestra un QR y enlace `/join/{codigo}`. Cada alumno ingresa su nombre y espera: las actividades generadas por voz o por botón se publican automáticamente. Se permite una respuesta por participante y evento. El navegador del alumno recuerda su ingreso mediante un token local. No hay cuentas; este mecanismo identifica un navegador, no verifica identidades ni impide que una persona se inscriba varias veces.

**«Agente, finalizar evento»** (también **«finalizar evento»**) cierra la actividad actual, conserva la clase abierta y muestra resultados al profesor. Existe el botón equivalente. Los insights se calculan a partir de las respuestas: participación, aciertos promedio, distribución por opción y pregunta a reforzar. Las respuestas abiertas quedan para revisión manual. No se inventan conclusiones si nadie respondió. Publicar otra actividad cierra la anterior y conserva su informe. Stop class cierra el evento y la sala.

Las vistas de alumnos se actualizan cada 2,5 segundos y no reciben soluciones, transcripciones, identificador privado de sesión ni informes del profesor. Los resultados permanecen en memoria, igual que la clase. No compartir la URL privada de las APIs del profesor: en este MVP no hay autenticación de cuentas.

Para usar teléfonos en la misma red Wi-Fi:

```sh
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Configurar `PUBLIC_BASE_URL=http://IP-DE-LA-COMPUTADORA:8000` en `.env` y reiniciar. El QR utiliza esta URL; localhost en un teléfono apuntaría al teléfono, no al servidor. Si cambia la IP, actualizar la variable. El profesor puede seguir usando `http://localhost:8000` para el micrófono. Los alumnos no necesitan micrófono. La red debe permitir conexiones entre dispositivos y el firewall debe permitir el puerto. No se publicó en internet.

## Ejemplos de código y navegación de eventos

Decir **«Agente, generame un ejemplo en Java de Herencia y polimorfismo»** genera un ejemplo completo con explicación y salida esperada. También admite «genérame» y «genera». Se publica en la sala de alumnos. El código se muestra con colores de sintaxis y no se ejecuta. Cuando hay varias clases o interfaces Java, se dibuja localmente un SVG de sus declaraciones y relaciones explícitas `extends` / `implements`. Es una ayuda visual simplificada, no un analizador completo de Java ni un servicio PlantUML.

La palabra **«Agente» puede llegar sola en un chunk**: el detector conserva la orden incompleta y toma la instrucción de los siguientes chunks, sin volver a ejecutarla en reintentos. También puede dividirse «generame un ejemplo en Java de» / «Herencia y polimorfismo».

El profesor navega las actividades y sus resultados en un **carrusel de eventos**, con Anterior/Siguiente y flechas del teclado cuando el panel tiene foco. Un nuevo evento se abre automáticamente; la llegada de respuestas conserva el evento que estaba consultando. El botón Finalizar evento cierra la actividad más reciente en curso, aunque se esté revisando una anterior.

## Informes al terminar la clase

**Stop class** cierra toda la sala y habilita el informe personal del alumno: respuestas correctas/incorrectas, preguntas sin responder, solución, explicación y ayuda para repasar. Solo se entrega al navegador que conserva su token de ingreso, no a otros alumnos ni a visitantes sin token. El porcentaje de aciertos usa únicamente preguntas respondidas; las no respondidas se indican aparte.

El profesor ve un resumen final por alumno con actividades respondidas, participación y aciertos, además de los resultados de cada evento del carrusel. Las ayudas se basan en las explicaciones de las preguntas; no se infieren diagnósticos personales. **Finalizar evento** mantiene la clase abierta y conserva su comportamiento anterior.

También se admite **«Agente, genera un quiz de verdadero o falso sobre Herencia»**: genera tres afirmaciones con opciones Falso/Verdadero y sus explicaciones. Tanto quizzes de opciones como verdadero/falso aparecen en los informes. Las respuestas abiertas continúan requiriendo revisión del profesor.

## Acceso de alumnos con ngrok

Se agregó `app/student_gateway.py`: un acceso público separado con una lista cerrada de rutas de alumnos. El servidor principal queda en localhost:8000; el gateway corre en localhost:8001 y solo reenvía las páginas de alumnos, sus assets, ingreso a sala, actividades y envío de respuestas. No reenvía dashboard del profesor, APIs de sesiones, transcripciones ni documentación OpenAPI. Su raíz solicita el enlace/QR de una sala.

El túnel debe apuntar al puerto **8001**, no al 8000. Cuando esté autorizado y activo, copiar su URL HTTPS en `PUBLIC_BASE_URL` y reiniciar el servidor principal para que el QR use esa dirección. El profesor sigue entrando por localhost:8000. El servidor, gateway y túnel deben permanecer ejecutándose.

El usuario autorizó la publicación mediante ngrok. El túnel de alumnos apunta al puerto 8001 y PUBLIC_BASE_URL contiene su URL HTTPS. Si se reinicia ngrok, verificar la URL asignada y actualizar esta variable; el enlace puede cambiar.

Comprobaciones actuales: 20 tests Python y 4 tests JavaScript, incluidos comandos en chunks separados, ejemplos de código, SVG, navegación del carrusel, verdadero/falso, informes personales y bloqueo de rutas del profesor en el gateway. La prueba real desde un teléfono vía ngrok está pendiente de la publicación.

## Botón para activar la escucha

Con la clase y la transcripción activas, pulsar **Instruccionar Agente** activa la próxima instrucción transcrita, sin necesidad de decir «Agente». Por ejemplo, pulsar el botón y decir «generame un ejemplo en Java de Herencia». La escucha de la orden continúa entre chunks y vuelve al modo normal después de reconocerla. Decir «Agente, …» sigue funcionando sin pulsar el botón. El botón no envía una instrucción escrita ni solicita un segundo micrófono: utiliza la misma transcripción de la clase.

La escucha permanece activa desde Iniciar transcripción hasta Finalizar transcripción o Stop class. Instruccionar Agente no inicia, pausa ni reinicia el micrófono: marca la siguiente transcripción como orden. Si la instrucción queda incompleta por el corte, se completa con el fragmento siguiente.

## Diagrama dictado en varios fragmentos

Se admite «Agente, genera un diagrama de clases de un ejemplo de herencia». La orden espera un fragmento adicional antes de ejecutarse para incorporar continuaciones como «polimorfismo», incluso si el transcriptor agregó un punto al fragmento anterior. Esa espera añade aproximadamente 5 segundos más la latencia de transcripción. Un fragmento vacío o el cierre de clase también permite completar la orden. El dashboard indica que reconoció Agente y que está completando el tema.

La acción genera un ejemplo Java con varias clases y relaciones explícitas, a partir del cual la interfaz dibuja el SVG. El caso exacto `agente` / `Genera un diagrama de clases de un ejemplo de herencia.` / `polimorfismo` tiene una prueba de regresión y se ejecuta una sola vez.

## Instrucciones escritas cuando hay ruido

El campo **O escribí una instrucción** permite enviar la misma orden por texto, con o sin «Agente», usando Enter o **Enviar instrucción**. Por ejemplo: «Genera un diagrama de clases de herencia y polimorfismo». La instrucción se ejecuta directamente, sin esperar otro chunk de audio. No se agrega a la transcripción ni consume una orden de voz incompleta. Los reintentos de envío conservan un identificador para evitar actividades duplicadas. Disponible solo en el dashboard del profesor durante una clase activa; el gateway público no expone esta API.

## Evento con implementación, PlantUML y resumen

«Genera un evento de Falso y Verdadero mostrando un ejemplo de implementacion en Java de Herencia y Polimorfismo usando animales» ahora requiere un único evento con `example` (código Java, explicación y salida esperada) y tres afirmaciones basadas en ese mismo ejemplo. El modelo estructurado exige el ejemplo cuando se pide código/implementación.

Los diagramas se generan localmente con **PlantUML** (`.tools/plantuml.jar`), Java y Graphviz. El backend extrae declaraciones y relaciones `extends`/`implements`, construye la fuente PlantUML y produce SVG. No ejecuta directivas PlantUML recibidas del modelo ni envía el código a un servidor externo. Se muestra el diagrama incluso con una sola clase. El gráfico es una vista simplificada de declaraciones y relaciones, no un análisis semántico completo de Java. Si falta el renderizador, el código se conserva y aparece un error explicativo.

Para reinstalar PlantUML, descargar `plantuml.jar` de https://github.com/plantuml/plantuml/releases a `.tools/plantuml.jar`; instalar Java y Graphviz. El JAR local no se versiona. Documentación: https://plantuml.com/command-line.

También se admite «Generame un resumen de herencia y polimorfismo», con explicación, conceptos definidos y ejemplo en una actividad de repaso. Si se incluye código Java, `example_code` contiene el ejemplo y su diagrama PlantUML. Se ve en el carrusel del profesor y en la sala de alumnos.

## Confirmar una corrección

Si una instrucción escrita recibe un error de reconocimiento (422), el dashboard muestra una propuesta editable debajo del campo con **OK** y **Cancelar**. Por ejemplo, «Genera un ejemplo diagrama de Herencia y Polimorfismo» propone «Genera un diagrama de clases de Herencia y Polimorfismo». No se ejecuta automáticamente: OK envía la versión corregida. Para órdenes sin una corrección conocida, se permite editar la original. Los errores de conexión o del proveedor no se confunden con errores de redacción.

## Contexto de la clase en todas las instrucciones

Cada pedido al modelo incluye `subject`, `class_title` (el tema planificado configurado al iniciar), `planned_topic` y `programming_language`. El lenguaje se obtiene de la materia y el tema; una clase de Java mantiene Java aunque se solicite solo «genera un resumen de herencia y polimorfismo». Un lenguaje explícitamente pedido en un ejemplo tiene prioridad. La misma regla se comparte entre comandos, actividades y análisis. El contexto de transcripciones se envía como un objeto estructurado dentro de los comandos, no como una cadena JSON anidada.

### Publicación en Ambiguous.ai

Configurá `AMBIGUOUS_API_KEY` en `.env` con una clave de tu workspace que pueda crear documentos (https://app.ambiguous.ai/admin), y reiniciá el backend. La clave solo se usa en el servidor.

Al finalizar la clase se publican automáticamente las actividades y resúmenes, un documento por evento, mediante `POST https://app.ambiguous.ai/api/documents`. Se incluye materia, título de clase, conceptos, ejemplos y preguntas. Los ejemplos incluyen código y fuente PlantUML como texto; esta integración no promete renderizado del diagrama en Ambiguous. Los documentos individuales de actividades omiten soluciones y datos de alumnos. Además se guarda un documento «Clase completa» que incluye la transcripción, los contenidos, las soluciones, las respuestas identificadas por alumno y los informes individuales y del grupo. El enlace y los reintentos del informe completo aparecen en el resumen final del profesor. No se exportan claves ni tokens de acceso.

El dashboard muestra el enlace de cada documento o el error y permite publicar/reintentar por evento. Una publicación ya confirmada no se repite durante la sesión. Si una conexión se corta después de crear el documento, revisá Ambiguous antes de reintentar: la API documentada no garantiza idempotencia remota. Los estados y tareas de publicación viven en memoria, igual que las clases; no reinicies durante una publicación. Los fallos externos no impiden cerrar la clase ni consultar resultados locales.

Referencia: https://www.ambiguous.ai/agents/api
