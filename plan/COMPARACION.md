# SuperNarrative frente a Telar

Comparación hecha después de cerrar el plan de Telar (`PLAN_TELAR.md`, versión 2). SuperNarrative se ha leído entero: `SKILL.md`, `db/schema.sql`, los tres prompts y los scripts. En el repositorio no hay base de datos ni manuscrito (están en `.gitignore`), así que se compara el software, no una novela concreta.

## Resumen

Son dos cosas de distinta naturaleza. **SuperNarrative es una memoria narrativa que funciona hoy**: unas 2.500 líneas, sin dependencias, con una idea central muy buena (la matriz epistémica) y varios detalles de oficio que a Telar le faltaban. **Telar es un plan más amplio que todavía no existe**: cubre escritura, estilo, emoción, enganche y escala de serie, que SuperNarrative no aborda.

La conclusión es quedarse con el modelo de datos y el ciclo de Telar, incorporar siete ideas de SuperNarrative que lo mejoran, y conservar de SuperNarrative la filosofía de simplicidad. El núcleo de datos no se puede reutilizar tal cual por una razón de fondo (el estado no tiene historia), explicada abajo.

## Qué hace mejor SuperNarrative

Estas siete cosas no estaban en Telar, o estaban peor, y se incorporan:

| Idea de SuperNarrative | Qué tenía Telar | Qué se adopta |
|---|---|---|
| **Niveles de conocimiento**: sabe, sospecha, parcial, creencia errónea, olvidó; con cómo lo supo y grado de certeza | Solo sabe / no sabe / cree algo falso | Los seis niveles y la certeza. «Sospecha» y «parcial» son donde vive el suspense |
| **Mentira enlazada con su verdad** (`is_true` + `contradiction_of`) | Creencias falsas sueltas | Toda mentira o creencia errónea apunta al hecho verdadero que contradice. Permite listar qué engaños siguen en pie |
| **Relación pública frente a realidad privada** | Dimensiones numéricas (confianza, poder…) pero sin esta distinción | Cada relación guarda cómo se ve desde fuera y qué es en verdad |
| **Pistas con sutileza 1–10, mecanismo, refuerzos y pistas falsas** | Siembras y cosechas, sin graduar | Sutileza, historial de refuerzos y pista falsa deliberada como tipo propio |
| **Dependencias entre hilos** («este no puede resolverse antes que aquel») | Causalidad entre eventos, no entre hilos | Dependencias entre hilos como comprobación de código |
| **Vocabulario de movimientos de hilo**: plantar, reforzar, complicar, giro, escalar, casi-revelar, revelar, resolver, subvertir | «Abre / avanza / cierra» | Este vocabulario, más rico y ya probado |
| **Reglas narrativas del autor** con prioridad, activables y editables | Solo lista negativa de estilo | Tabla de reglas del proyecto, inyectadas en el contexto y comprobadas por los críticos |

Además, tres rasgos generales que Telar debe respetar:

- **Sencillez.** Python y SQLite, nada más. Telar proponía búsqueda vectorial y un servidor MCP; pasan a ser opcionales y posteriores.
- **Independencia del modelo.** Los scripts no llaman a ningún modelo: reciben y devuelven JSON. Telar conserva esa frontera.
- **Reglas de oficio por defecto** que son buenas y se heredan: la información se gana y no se regala, nada de coincidencias convenientes, la pista debe ser invisible en primera lectura y evidente en la segunda.

## Qué hace mejor Telar

| Área | SuperNarrative | Telar |
|---|---|---|
| **Historia del estado** | Guarda solo el presente: ubicación, estado emocional y conocimiento se sobrescriben | Todo cambio es una fila con vigencia; se puede preguntar el estado en cualquier punto |
| **Evidencia** | Los hechos no citan el texto | Cada hecho lleva la cita que lo justifica |
| **Identidad de hechos y personajes** | Se emparejan por texto idéntico | Hechos tipados con vocabulario cerrado; fusión de entidades |
| **Contexto para escribir** | Vuelca toda la matriz epistémica de todos los personajes; no incluye prosa anterior ni resúmenes | Paquete de tamaño fijo, mayoría de prosa, filtrado por quién está en la escena |
| **Verificación** | `verify.py` no lee el capítulo: cruza la base consigo misma. La lectura del texto se delega en un prompt | Validadores de código sobre el texto más críticos separados y cotejo tras el borrador |
| **Unidad de trabajo** | Capítulo | Escena con contrato |
| **Estilo** | Tabla de referencias descritas con palabras | Perfil con parámetros, pasajes ejemplares, lista negativa y control de deriva |
| **Personaje y emoción** | Motivación, secreto, defecto y estado emocional como texto | Deseo/necesidad/herida/mentira, contradicción, arco, estado emocional en el tiempo |
| **Enganche** | Tensión 1–10 y tipo de escena por capítulo; regla de gancho obligatorio | Modelo de lector, lector en frío, cartera de preguntas, perfil por género |
| **Planificación** | Sin plan almacenado más allá del estado «planned» del capítulo | Serie → libro → acto → escena, con replanificación |
| **Mundo** | Lugares y objetos | Reglas con coste, geografía con tiempos de viaje, calendario, iceberg |
| **Serie** | Un proyecto = una novela | Instantáneas por libro, congelación, hilos de serie |
| **Seguridad de datos** | Copias del binario con fecha | Deltas de texto en git; la base se reconstruye |
| **Medición** | Sin tests | Errores sembrados, línea base, ablación |

## Por qué no basta con ampliar SuperNarrative

La limitación de fondo es que **el estado no tiene historia**. `characters.current_location_id` y `emotional_state` guardan un único valor, y `knowledge_states` tiene una fila por personaje y hecho que se actualiza encima. Consecuencias:

- `context.py --chapter N` recibe el número de capítulo pero no lo usa para personajes ni conocimiento: siempre devuelve el estado más reciente. Si se reescribe el capítulo 5 con veinte ya escritos, el contexto dice lo que los personajes saben en el 20.
- No se puede verificar un capítulo antiguo contra el estado de su momento.
- El contexto crece sin límite: toda la matriz, cada vez.

Añadir vigencia temporal a esas tablas es, en la práctica, cambiar el esquema entero y todos los scripts que lo leen. Por eso el núcleo se rehace, conservando los conceptos.

## Fallos encontrados en SuperNarrative

Leyendo el código aparecieron varios puntos que hoy no funcionan como dice la documentación. Importan aunque se migre a Telar, porque si hay una novela en curso con este sistema, varias protecciones no están actuando:

| Dónde | Qué pasa |
|---|---|
| `verify.py`, dependencias de hilos | La condición compara un valor consigo mismo (`required_status != required_status`), así que nunca avisa |
| `verify.py`, muertos que reaparecen y personajes ausentes | Dependen de la tabla `scenes`, que ningún script rellena. El primero nunca salta; el segundo marca a todos como ausentes |
| `update.py`, muertes | Nunca pone a un personaje como `dead`, y los eventos guardan nombres donde la comprobación busca identificadores |
| `update.py`, personajes y hilos | Si el nombre que da el análisis no coincide exactamente con el de la base, el cambio se descarta sin avisar |
| `update.py`, hechos | Se emparejan por descripción idéntica: la misma idea con otra redacción crea un hecho duplicado y el conocimiento queda repartido |
| `context.py`, pistas antiguas | Convierte a número un identificador de capítulo que no es numérico; el filtro no funciona |
| `update.py`, recuento de palabras | Suma un campo que nadie escribe; siempre da 0 |
| Documentación | `SKILL.md` llama a `analyze.py --file`, pero el script espera `--analysis-json`; los capítulos van a `exports/chapters/` según `SKILL.md` y a `source/` según `CLAUDE.md`; la base se llama `narratium.db` en un sitio y `supernarrative.db` en otro |

Los dos primeros encajan con lo que anticipó el premortem de Telar: validadores que parecen proteger y no protegen. Refuerza la decisión de medirlos con errores sembrados.

## Propuesta

1. **Base**: el modelo de datos y el ciclo de escena de Telar.
2. **Incorporado de SuperNarrative**: las siete ideas de la primera tabla, las reglas de oficio por defecto y el principio de cero dependencias.
3. **SuperNarrative como segunda línea base.** La fase 0 de Telar comparaba contra el modelo a solas. Ahora la comparación es a tres: modelo solo, SuperNarrative actual y corte vertical de Telar, sobre la misma novela corta. Si Telar no gana a SuperNarrative, lo sensato es arreglar SuperNarrative.
4. **Nombre y repositorio**: se mantiene el repositorio y el nombre público; «Telar» es solo el nombre en clave del núcleo nuevo. De paso se resuelve la mezcla actual entre «Narratium» y «SuperNarrative».
5. **Migración**: un importador lee una base de SuperNarrative y genera los deltas iniciales de Telar (personajes, relaciones, hechos, conocimiento, hilos, pistas, reglas). El estado histórico que SuperNarrative no guardó se reconstruye reextrayendo los capítulos.
