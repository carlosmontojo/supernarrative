# Telar — plan de un motor de escritura de novelas con IA

> Nombre en clave: **Telar** (porque su trabajo es que ningún hilo se suelte).
> Este plan está diseñado desde cero, sin leer el código, el SKILL.md ni la base de datos de SuperNarrative. La comparación entre ambos es el paso siguiente (§20).

---

## 0. Tesis: qué tiene que hacer el software y qué no

El modelo ya sabe escribir. Lo que no puede hacer por sí solo es **recordar con exactitud 1,5 millones de palabras**, **mantener promesas a 3.000 páginas de distancia** ni **leerse a sí mismo con ojos frescos**. El software existe para esas tres cosas. Todo lo demás es estorbo.

De ahí salen las nueve decisiones que gobiernan el diseño:

1. **El canon es un libro de registro de hechos, no un resumen.** Los resúmenes derivan y se contradicen; un hecho con fecha, fuente y vigencia no. Los resúmenes existen, pero se *derivan* del registro y se pueden regenerar.
2. **Solo es canon lo que está en la página.** El plan es intención y puede cambiar; el texto aprobado es ley. Son dos capas separadas y el sistema detecta cuándo divergen.
3. **Todo hecho lleva tiempo de historia y dueño de conocimiento.** No basta saber *qué* es verdad: hay que saber *desde cuándo*, *quién lo sabe* y *si el lector lo sabe*. De esto salen gratis la ironía dramática, los secretos y la mitad de los errores de continuidad.
4. **La unidad de trabajo es la escena, no el capítulo.** Cada escena tiene un contrato (qué cambia) antes de escribirse.
5. **El contexto se compila, no se busca.** Para cada escena se construye un paquete de tamaño fijo con selección determinista (quién está, dónde, cuándo, qué hilos toca). La búsqueda semántica es un complemento, nunca la base.
6. **Código para lo exacto, modelo para el juicio.** Fechas, distancias, quién está vivo, quién sabe qué: código. Si un diálogo suena falso o un giro es tramposo: modelo. Nunca regex para juzgar prosa, nunca el modelo para sumar días.
7. **Quien escribe no evalúa.** Los evaluadores trabajan con contextos separados. El más importante es el **lector en frío**: solo conoce lo que un lector real conocería en ese punto.
8. **Cada escena registra en qué hechos se apoyó.** Eso da un grafo de dependencias: si cambias algo del capítulo 3, sabes exactamente qué escenas se rompen.
9. **El autor aprueba todo cambio de canon.** El sistema propone un diff con citas del texto como evidencia; nada entra sin verse.

Un límite honesto desde el principio: ningún sistema garantiza «100 %» por decreto. Lo que Telar garantiza es que **toda contradicción contra un hecho registrado es detectable por código**, y que la tasa de hechos que se escapan del registro **se mide** (§17) en lugar de suponerse.

---

## 1. Arquitectura

```
┌────────────────────────────────────────────────────────────────┐
│  AUTOR  — decide, aprueba diffs, marca gustos                  │
└───────────────┬────────────────────────────────────────────────┘
                │
┌───────────────▼────────────────────────────────────────────────┐
│  ORQUESTADOR (skill + comandos)                                │
│  planificar · escribir · verificar · revisar · consultar       │
└──┬──────────┬───────────┬───────────┬───────────┬──────────────┘
   │          │           │           │           │
 Arquitecto  Escritor   Extractor   Críticos    Lector en frío
 (plan)      (prosa)    (deltas)    (continuidad, (solo sabe lo
                                    estilo, emoción) que el lector)
   │          │           │           │           │
┌──▼──────────▼───────────▼───────────▼───────────▼──────────────┐
│  NÚCLEO DETERMINISTA (Python)                                  │
│  compilador de contexto · validadores · métricas · diffs       │
└───────────────┬────────────────────────────────────────────────┘
                │
┌───────────────▼────────────────────────────────────────────────┐
│  CANON (SQLite, un archivo por serie)   +   MANUSCRITO (.md)   │
│  registro de hechos con tiempo, conocimiento, hilos, estilo    │
└────────────────────────────────────────────────────────────────┘
```

Tres capas con responsabilidades que no se mezclan: **datos** (canon + manuscrito), **código exacto** (núcleo) y **agentes con juicio** (cada uno con su propio contexto).

---

## 2. El canon

### 2.1 Entidades
Personajes, lugares, objetos, facciones, criaturas, conceptos, reglas del mundo. Cada una con id estable, nombre canónico, alias (con *quién* usa cada alias y desde cuándo) y nivel de importancia.

### 2.2 Hechos (el corazón)
Un hecho es una afirmación atómica:

| Campo | Ejemplo |
|---|---|
| sujeto · predicado · valor | `Irene · ojo_izquierdo · ciego` |
| vigencia en tiempo de historia | desde día 412, sin fin |
| fuente | libro 2, escena 14, cita literal del pasaje |
| estado | `escrito` / `planeado` / `implícito` / `retirado` |
| rigidez | `duro` (no puede cambiar) / `blando` (puede evolucionar) |
| visibilidad | el lector lo sabe desde L2-E14 |

Los hechos nunca se sobrescriben: se **cierran** (fin de vigencia) y se abre otro. Así se puede preguntar «¿cómo era X en el capítulo 7 del libro 3?» y obtener una respuesta exacta.

### 2.3 Eventos y causalidad
Cada cosa que ocurre: cuándo (tiempo de historia), dónde, participantes, testigos, y **enlaces causales** (`causa → efecto`). El grafo causal permite auditar que la trama avanza por «por lo tanto» y «pero», no por «y entonces».

### 2.4 Conocimiento
Tabla `quién sabe qué desde cuándo y cómo se enteró`, incluyendo creencias **falsas** (un personaje puede creer algo que el canon desmiente) y al **lector** como un conocedor más. Validador asociado: nadie puede actuar ni hablar sobre lo que no sabe.

### 2.5 Estado de personaje (series temporales)
Ubicación, estado físico (heridas, cansancio, lo que lleva encima), estado emocional, objetivo inmediato, posición en su arco. Una fila por cambio, no una ficha estática.

### 2.6 Relaciones
Cada par relevante tiene una serie temporal con dimensiones separadas: confianza, afecto, deseo, poder, deuda, miedo; además de secretos entre ellos y asuntos sin resolver. Las relaciones son **asimétricas** (A→B ≠ B→A) y cada cambio apunta a la escena que lo causó.

### 2.7 Hilos y promesas
Todo lo que el texto le promete al lector: misterios, objetivos, amenazas, tensiones románticas, pistolas de Chéjov, profecías, preguntas temáticas. Cada hilo tiene: escena en que se abrió, intensidad, última vez que se tocó, payoff planeado, **fecha límite** y estado. Los hilos viven a tres escalas: escena, libro, serie.

### 2.8 Siembras y cosechas
Subtipo de hilo para giros: cada giro planeado exige N siembras previas registradas (con cita). Un giro sin siembras es trampa; una siembra sin cosecha es ruido. Ambos casos saltan en verificación.

### 2.9 Mundo
Reglas (magia, tecnología, leyes) con **coste, límite y excepciones**; geografía con distancias y tiempos de viaje por medio de transporte; calendario propio; culturas, lenguas y reglas de formación de nombres; economía básica; historia anterior a la novela. Y para cada pieza: **qué parte se ha mostrado ya al lector** (principio del iceberg).

### 2.10 Motivos, temas y símbolos
Imágenes recurrentes, frases eco, objetos simbólicos, con todas sus apariciones. Sirve para hacer ecos deliberados a 2.000 páginas y para no gastar un símbolo por repetición.

### 2.11 Manuscrito
Archivos markdown, uno por escena, con cabecera (id, POV, tiempo, lugar). El texto es la fuente de verdad; la base de datos lo indexa (texto completo) y guarda versiones.

### 2.12 Dependencias
Por cada escena: lista de hechos que se le dieron en el contexto y hechos que estableció. Es la tabla que hace posibles los retcons seguros (§13).

---

## 3. Compilador de contexto

El problema de escala se resuelve aquí: una serie de 10 libros son ~2 millones de tokens; el escritor recibe siempre **un paquete de tamaño fijo (~30–40k tokens)**, pese lo que pese la serie.

El paquete se arma por capas, con presupuesto por capa y prioridad fija:

| # | Capa | Selección |
|---|---|---|
| 1 | Carta de estilo + voz del POV | fija por libro/POV, con pasajes ejemplares |
| 2 | Contrato de la escena | del plan |
| 3 | Estado de los presentes en el instante T | consulta exacta al registro |
| 4 | Relaciones entre los presentes | estado actual + último incidente entre ellos |
| 5 | Mapa de conocimiento | qué sabe cada uno, y **lista explícita de lo que NO sabe** |
| 6 | Hilos activos relevantes y cosechas que vencen | por hilos del contrato + fechas límite |
| 7 | Lugar y reglas del mundo aplicables | por lugar y por reglas que la escena invoca |
| 8 | Continuidad inmediata | final literal de la escena anterior + última escena del mismo POV + última del mismo hilo |
| 9 | Pasajes a los que hacer eco | citas literales antiguas (promesas, frases, imágenes) |
| 10 | Lista de desgaste | palabras, gestos, imágenes y estructuras sobreusadas recientemente |
| 11 | Resúmenes multiescala | serie → libro → acto → capítulo, cada vez más detallados hacia el presente |

Reglas del compilador:

- **Determinista primero**: las capas 3–7 son consultas, no búsquedas. Si Irene está en la escena, su estado entra; no depende de que un embedding acierte.
- **Semántico después**: una pasada de búsqueda (texto completo + embeddings) añade lo que el plan no previó, con el presupuesto sobrante.
- **Literal donde importa**: cualquier cosa que el texto vaya a citar o contradecir se entrega como cita, no como paráfrasis.
- **Reproducible**: el paquete se guarda junto a la escena. Si algo sale mal, se puede ver exactamente qué sabía el escritor.
- **Herramienta de consulta**: además del paquete, el escritor y los críticos pueden preguntar al canon en mitad del trabajo («¿de qué color era el coche de Marcos?») y recibir hecho + cita.

---

## 4. Ciclo de una escena

```
contrato → compilar contexto → borrador → extraer deltas → verificar
                                  ▲                            │
                                  └──── revisión dirigida ◄────┤
                                                               ▼
                                              diff al autor → commit
```

1. **Contrato.** POV, lugar, momento; qué quiere el POV y qué se lo impide; el **giro** (qué valor cambia: de esperanza a miedo, de confianza a sospecha); hilos que abre/avanza/cierra; hechos que debe establecer; qué se revela y a quién; emoción buscada en el lector; cómo termina (tipo de gancho); extensión; modo de prosa.
2. **Compilación** (§3).
3. **Borrador.** Para escenas ordinarias, uno. Para escenas clave (apertura, punto medio, clímax, finales de libro): varios borradores con enfoques distintos y un juez que elige o combina.
4. **Extracción.** Un agente distinto lee la escena y propone deltas: hechos nuevos, cambios de estado, transferencias de conocimiento, movimientos de relación, hilos tocados, siembras. **Cada delta lleva la cita que lo justifica**; sin cita no se acepta.
5. **Verificación** (§12): validadores de código + críticos + lector en frío.
6. **Revisión dirigida.** No se reescribe todo: cada problema lleva ubicación y propuesta; se corrige solo eso y se vuelve a verificar lo afectado.
7. **Commit.** El autor ve el diff de canon (qué hechos entran, cuáles se cierran, qué hilos se mueven) y lo aprueba. Se regeneran los resúmenes derivados.

---

## 5. Planificación

**Escalas:** serie → libro → acto → secuencia → capítulo → escena. Cada nivel tiene su propia promesa, su pregunta dramática y sus hilos.

**Fases de creación de una novela nueva:**

1. *Semilla*: premisa, género, lector objetivo, promesa del libro («qué experiencia compra quien lo abre»), tono, libros de referencia.
2. *Núcleo*: tema como pregunta (no como mensaje), protagonista y su contradicción, antagonismo, final provisional.
3. *Mundo y reparto*: solo lo necesario para empezar; el resto se genera cuando una escena lo pide y se registra en el momento.
4. *Estructura*: arcos, giros mayores, siembras obligatorias, curva de tensión objetivo.
5. *Desglose en escenas* con contratos, por actos (nunca el libro entero de golpe: se planifica en detalle lo próximo y a grandes rasgos lo lejano).

**Agnóstico de estructura.** Tres actos, viaje del héroe, Save the Cat, kishōtenketsu, estructura de romance, misterio de juego limpio, novela coral, no lineal: son **plantillas opcionales** que generan contratos y comprobaciones, no un molde único.

**Planificador o brújula.** Modo *arquitecto* (plan primero) y modo *descubrimiento* (se escribe y el sistema extrae el plan a posteriori, avisando de hilos abiertos y promesas contraídas). En ambos el canon se construye igual.

**Replanificación.** Cuando lo escrito se desvía del plan (suele ser buena señal), el arquitecto recalcula lo que queda: qué escenas futuras dependen de lo que cambió y qué siembras faltan.

---

## 6. Personajes y emoción humana

La emoción no sale de adjetivos; sale de **deseo contra obstáculo, con algo que perder, contado con detalle específico**. El modelo de personaje está construido para eso.

**Ficha profunda** (para principales):
- *Deseo* (lo que persigue) y *necesidad* (lo que le falta sin saberlo).
- *Herida* (qué le pasó), *mentira* (qué cree por ello), *miedo* (qué evita a toda costa).
- **Contradicción central**: dos rasgos verdaderos que chocan. Es lo que hace que parezca una persona.
- Valores en orden de prioridad: predicen qué elige bajo presión.
- Cómo miente, cómo se enfada, cómo pide perdón, qué hace cuando nadie mira.
- Cuerpo: repertorio **propio** de gestos y reacciones físicas (para no caer en el suspiro y el nudo en la garganta de siempre).
- Historia previa como hechos del canon, con marca de cuáles conoce el lector.

**Arco** como secuencia de estados con escenas ancla: dónde se pone a prueba la mentira, dónde recae, dónde elige.

**Estado emocional** como serie temporal (§2.5): la emoción de una escena hereda de la anterior. Nadie llora en el capítulo 12 y está como nuevo en el 13 sin que el texto lo justifique.

**Técnicas que el sistema exige y comprueba:**
- *Subtexto*: en escenas cargadas, el contrato fija qué quiere cada uno, qué dice y qué calla. El crítico marca el diálogo donde alguien enuncia su sentimiento en voz alta sin motivo.
- *Emoción ganada*: una escena de gran carga requiere preparación registrada (momentos previos de vínculo). El sistema cuenta esa preparación antes de permitir el golpe.
- *Especificidad*: el crítico de emoción señala abstracciones («sintió una tristeza inmensa») y pide el detalle concreto que solo este personaje notaría.
- *Contraste*: humor antes del golpe, calma antes de la violencia. La curva emocional se planifica con valles a propósito.
- *Consecuencia*: los hechos graves dejan residuo (duelo, culpa, trauma) que el registro arrastra durante capítulos o libros.

**Secundarios**: ficha ligera con un deseo propio y un rasgo memorable. Nadie existe solo para servir a la trama.

---

## 7. Relaciones

- Serie temporal por par y dimensión (§2.6), con la escena causante de cada cambio.
- **Dinámica**: quién persigue y quién huye, qué no se dicen, qué se deben. Entra en el contexto de toda escena donde coincidan.
- **Arcos de relación** planificados igual que los de personaje (romance lento, amistad que se pudre, rivalidad que se vuelve respeto), con sus hitos y siembras.
- Validadores: saltos de confianza o afecto sin escena que los justifique; relaciones importantes sin tocar durante demasiado tiempo.
- Vista de red del reparto para detectar personajes aislados y pares nunca explotados.

---

## 8. Diálogo

**Huella de voz** por personaje: léxico propio y vetado, longitud y ritmo de frase, registro, muletillas (dosificadas), cómo evita responder, cómo insulta, qué referencias usa, cómo cambia según con quién habla. Con líneas de ejemplo reales del manuscrito que se van acumulando.

**Comprobaciones:**
- **Prueba ciega de voz**: se quitan las acotaciones y un modelo intenta adivinar quién dice cada línea. Si no acierta, las voces no se distinguen. Es la mejor métrica objetiva de diálogo que existe.
- Diálogo «ping-pong» sin fricción, exposición disfrazada («como bien sabes, hermano…»), todos igual de ingeniosos, acotaciones redundantes.
- Coherencia con el mapa de conocimiento: nadie menciona lo que no sabe.
- Convenciones tipográficas por idioma (raya en español, comillas en inglés, etc.) validadas por código.

---

## 9. Mundo y lore

- **Reglas con coste.** Toda capacidad (magia, tecnología, poder político) declara qué cuesta, qué no puede hacer y qué pasa si se abusa. El validador avisa cuando una escena resuelve un problema con una regla nueva o ignorando un coste.
- **Geografía y viaje.** Distancias y velocidades por medio de transporte: el código comprueba que nadie cruza el continente en una tarde.
- **Calendario y edades.** Calendario propio si hace falta; edades, embarazos, estaciones, fases lunares y plazos calculados, no recordados.
- **Culturas y nombres.** Reglas fonéticas por cultura para generar nombres coherentes; comprobación de nombres demasiado parecidos entre personajes.
- **Iceberg.** El mundo se registra completo, pero se lleva la cuenta de qué ha visto el lector. **Presupuesto de exposición** por escena: el crítico marca los volcados de información.
- **Crecimiento bajo demanda.** Si una escena necesita una taberna, se inventa, se registra y ya es canon. El mundo crece con la novela en vez de exigir una enciclopedia previa.
- **Lore con narrador no fiable.** Leyendas, religiones y versiones oficiales se registran como *creencias* de quien las sostiene, separadas de la verdad del canon.

---

## 10. Estilo: «miles de estilos»

Un estilo no es una etiqueta («estilo noir»); es un objeto con tres partes:

1. **Parámetros.** Persona y tiempo verbal, distancia narrativa, distribución de longitud de frase y párrafo, registro léxico, densidad de figuras retóricas, proporción diálogo/narración/interioridad, paleta sensorial, uso del humor, ritmo de escena, puntuación característica, tratamiento de la violencia y el sexo.
2. **Pasajes ejemplares.** 5–15 fragmentos que *son* el estilo. Son lo que de verdad guía al escritor: un modelo imita ejemplos mucho mejor de lo que obedece descripciones.
3. **Lista negativa.** Lo que este estilo nunca hace.

**De dónde salen los estilos:**
- *Destilación*: se le da un texto de muestra del autor (o una descripción) y el sistema extrae parámetros medibles y propone pasajes ejemplares originales en ese registro. Para autores reales se captura el *registro y la técnica*, no su texto.
- *Composición*: los estilos se combinan y se modulan («este, pero más seco y con frases más cortas en acción»).
- *Biblioteca de género*: paquetes con convenciones y expectativas del lector (thriller, romance, fantasía épica, terror, literaria, juvenil, humor, histórica, ciencia ficción dura…).
- *Capas*: estilo del libro → modulación por POV → modo de escena (acción, introspección, diálogo, descripción). Una novela coral puede tener siete voces narrativas sin mezclarlas.

**Control de deriva.** Código que mide los parámetros de cada escena contra el perfil y avisa cuando el libro se va desplazando poco a poco hacia la prosa promedio del modelo, que es el fallo típico en textos largos.

**Anti-prosa de IA.** Lista viva de tics de modelo (tríadas, «no era X, era Y», cierres sentenciosos, corazones que laten con fuerza, «algo cambió en su mirada», párrafos todos del mismo tamaño) más la lista de desgaste del propio manuscrito. El autor puede añadir sus propias manías y los pasajes que le han gustado se convierten en nuevos ejemplares: el estilo **aprende de sus correcciones**.

**Idioma.** Cada idioma es un paquete (tipografía, convenciones de diálogo, tics propios del idioma). El español es ciudadano de primera, no una traducción del inglés.

---

## 11. Motor de adicción

Una novela engancha cuando el lector tiene **preguntas que necesita responder y personas por las que teme**. Eso se puede modelar.

**Modelo de lector.** Estado que se actualiza escena a escena:
- *Preguntas abiertas*, con intensidad y antigüedad.
- *Predicciones*: qué cree que va a pasar.
- *Apego* a cada personaje.
- *Tensión* y *fatiga* acumuladas.

**Mecánicas que el sistema gestiona:**

| Mecánica | Cómo |
|---|---|
| Cartera de preguntas | Siempre abiertas varias de distinto plazo (escena, capítulo, libro, serie). Regla: no se cierra una grande sin haber abierto otra antes. |
| Brecha de curiosidad | Qué se muestra y qué se retiene en cada escena, apoyado en el mapa de conocimiento del lector. |
| Ironía dramática | El lector sabe algo que el personaje no: el sistema las detecta en el mapa de conocimiento y las programa. |
| Escalada | Escalera de lo que está en juego por hilo; no puede repetirse el mismo peldaño. |
| Ritmo de recompensa | Pequeños payoffs frecuentes entre los grandes; alarma si pasan demasiadas páginas sin ninguno. |
| Finales de capítulo | Tipología de ganchos (revelación, decisión, peligro, pregunta, inversión, llegada, promesa) con control de variedad: si todos son cliffhangers de peligro, dejan de funcionar. |
| Aperturas | La primera página de cada capítulo debe plantear algo antes de 200 palabras. |
| Microtensión | En cada página algo no resuelto: un desacuerdo, una duda, un deseo aplazado. Lo evalúa el lector en frío. |
| Giros | Sorpresa + inevitabilidad: el giro debe contradecir la predicción del lector **y** tener siembras registradas. |
| Curva de tensión | Curva objetivo por género contra curva medida; con valles de descanso deliberados. |
| Final de libro | Cierra la pregunta del libro, paga lo prometido y deja viva la de la serie. |

**Lector en frío.** Agente que lee el capítulo sabiendo solo lo que sabría un lector (resumen de lo leído, nunca el plan). Devuelve: qué preguntas tiene, qué predice, dónde se aburrió, dónde se confundió, qué sintió, y **si pasaría la página y por qué**. Sus respuestas alimentan el modelo de lector. Variantes: lector del género, lector impaciente, lector que odia los tópicos.

Engancha de forma honesta: se paga lo que se promete. El registro de promesas existe precisamente para que no haya cebos sin recompensa.

---

## 12. Verificación

**Validadores de código** (rápidos, exactos, siempre):
- Línea temporal: orden, duraciones, edades, viajes.
- Presencia: un personaje no está en dos sitios; los muertos no hablan; los ausentes no intervienen.
- Conocimiento: nadie usa lo que no sabe.
- Hechos duros: rasgos físicos, nombres, parentescos, números.
- Objetos: quién tiene qué.
- Reglas del mundo: costes y límites.
- Hilos: fechas límite vencidas, siembras sin cosecha y viceversa.
- Estilo: métricas contra perfil, lista de desgaste, tipografía.

**Críticos con juicio** (contexto propio cada uno):
- *Continuidad*: contradicciones implícitas que el código no ve; puede consultar el canon.
- *Personaje*: «¿haría esto esta persona, en este estado, con lo que sabe?».
- *Emoción y subtexto*.
- *Diálogo*, con prueba ciega de voz.
- *Estilo*.
- *Lector en frío* (§11).

**Gravedad:** bloqueante (contradice el canon) / importante (debilita) / nota. Los bloqueantes impiden el commit.

**Contra los falsos positivos:** cada hallazgo de un crítico debe citar el texto y el hecho del canon que choca; un segundo paso intenta refutarlo antes de enseñárselo al autor.

---

## 13. Revisión global y retcons

- **Análisis de impacto.** Cambiar un hecho ya escrito lista todas las escenas que lo establecieron, lo usaron o dependen causalmente de él, y propone la corrección de cada una.
- **Lectura editorial completa** al terminar un borrador: auditoría de arcos, de hilos, de ritmo (gráfica real contra objetivo), de reparto (quién desaparece), de tema, de repetición.
- **Pasadas especializadas** en orden: estructura → escena → línea → corrección. Nunca pulir frases de una escena que puede caer.
- **Versiones.** Todo en git: cada commit de canon corresponde a un estado del manuscrito; se puede ramificar un «¿y si…?» y descartarlo.
- **Libros publicados = congelados.** Sus hechos pasan a inmutables. Lo que no se puede cambiar se resuelve hacia delante, y el sistema lo sabe.

---

## 14. Escala: 10 libros de 500 páginas

- El paquete de contexto es de tamaño constante; el coste por escena no crece con la serie.
- **Instantáneas** al final de cada libro: estado completo de mundo, reparto, relaciones y hilos. El libro N+1 arranca desde ahí.
- **Hilos de serie** con calendario de siembras repartido entre libros.
- **Envejecimiento del lector**: el modelo de lector sabe qué se contó hace 2.000 páginas y sugiere cuándo recordar algo sin repetirlo como recapitulación torpe.
- **Rendimiento**: SQLite con índices por entidad y tiempo maneja cientos de miles de hechos en milisegundos.
- **Importación**: un manuscrito existente se ingiere escena a escena con el mismo extractor, reconstruyendo el canon con citas; las contradicciones que ya contenga afloran durante la ingesta.

---

## 15. Trabajo con el autor

- **Niveles de autonomía**: desde «propón cada escena y espero» hasta «escribe el acto y enséñame solo los bloqueantes y el diff».
- **Diffs legibles** antes de tocar el canon, siempre.
- **Canon fijado por el autor**: cualquier hecho puede marcarse como intocable.
- **Aprendizaje de gusto**: correcciones y pasajes marcados alimentan el perfil de estilo y la lista negativa.
- **Consulta en lenguaje natural**: «¿quién sabe que Marcos mintió?», «¿qué hilos llevan más de diez capítulos sin tocarse?».
- **Tablero**: estado de la novela, hilos, curva de tensión, salud de continuidad.
- **Exportación**: manuscrito limpio, biblia de la serie generada desde el canon, EPUB/DOCX.

---

## 16. Tecnología

| Pieza | Elección | Por qué |
|---|---|---|
| Canon | SQLite, un archivo por serie | Portátil, transaccional, consultas temporales exactas, sin servidor |
| Texto completo | FTS5 | Búsqueda literal de citas |
| Semántica | sqlite-vec (opcional) | Complemento, no base |
| Manuscrito | Markdown por escena + git | Legible, versionable, editable a mano |
| Núcleo | Python, CLI única (`telar …`) | Determinista y probado con tests |
| Interfaz para el modelo | Skill + subagentes + servidor MCP con herramientas de consulta | El modelo consulta el canon con herramientas en vez de leer volcados |
| Agentes | Arquitecto, escritor, extractor, críticos, lector en frío | Contextos separados; modelo más capaz para escribir y juzgar, más barato para extraer |
| Salidas de agentes | JSON con esquema validado | Nada entra al canon sin pasar validación |
| Hooks | Verificación obligatoria tras escribir; bloqueo de escritura directa al canon | Las reglas las hace cumplir el entorno, no la buena memoria del modelo |

Comandos principales: `nuevo`, `planificar`, `contrato`, `contexto`, `escribir`, `extraer`, `verificar`, `commit`, `consultar`, `impacto`, `auditar`, `importar`, `exportar`.

---

## 17. Cómo sabremos que funciona

No se declara «no se pierde nunca»; se mide.

- **Errores sembrados.** Se inyectan contradicciones a propósito en escenas (color de ojos, muerto que reaparece, conocimiento imposible, viaje imposible) y se mide qué porcentaje se detecta. Objetivo: 100 % en hechos registrados, >90 % en implícitos.
- **Cobertura del extractor.** Sobre capítulos anotados a mano, qué fracción de hechos captura. Es el número que limita todo lo demás.
- **Examen de canon.** Preguntas de memoria sobre la serie («¿dónde estaba X en el libro 3, capítulo 12?») respondidas vía canon.
- **Prueba de estrés.** Generar una serie sintética larga y ejecutar los validadores de principio a fin.
- **Calidad de prosa.** Comparación ciega A/B por el autor entre versiones del sistema; prueba ciega de voz; tasa de tics de IA por mil palabras.
- **Enganche.** Tasa de «pasaría la página» del lector en frío, calibrada contra capítulos de novelas reconocidamente adictivas y contra capítulos flojos.
- **Regresión.** Todo lo anterior como batería que se ejecuta con cada cambio del sistema.

---

## 18. Hoja de ruta

| Fase | Entrega | Criterio de hecho |
|---|---|---|
| 1 · Canon | Esquema, registro temporal, consultas, diffs, importador | Examen de canon aprobado sobre un libro importado |
| 2 · Contexto y ciclo | Compilador, contrato, escritor, extractor con citas, commit | Escribir 10 escenas seguidas sin intervención manual en el canon |
| 3 · Verificación | Validadores de código, crítico de continuidad, batería de errores sembrados | Detección según objetivos de §17 |
| 4 · Estilo | Perfiles, destilación, deriva, anti-prosa de IA, paquete de español | El autor distingue a ciegas tres estilos distintos sobre la misma escena |
| 5 · Personaje, emoción y diálogo | Fichas profundas, estado emocional, relaciones, huellas de voz, prueba ciega | Prueba ciega de voz superada en reparto de 6+ |
| 6 · Adicción | Hilos y promesas, modelo de lector, lector en frío, curva de tensión | Calibración contra capítulos de referencia |
| 7 · Planificación y revisión | Arquitecto, plantillas, replanificación, análisis de impacto, lectura editorial | Retcon de un hecho del cap. 3 propagado sin restos |
| 8 · Serie | Instantáneas, hilos de serie, congelación, prueba de estrés | Serie sintética de 10 libros sin degradación |

Las fases 1–3 son los cimientos y no se negocian; a partir de ahí cada fase aporta valor por separado.

---

## 19. Riesgos

- **El extractor es el eslabón débil.** Un hecho que no se registra no se puede proteger. Mitigación: citas obligatorias, medición de cobertura, crítico de continuidad con acceso al texto completo como segunda red.
- **Burocracia.** Demasiado proceso mata la prosa. Mitigación: contratos cortos, verificación proporcional a la importancia de la escena, niveles de autonomía.
- **Prosa optimizada para métricas.** Si se escribe para pasar comprobaciones, sale plana. Mitigación: las métricas avisan, no puntúan; el juicio final es del lector en frío y del autor.
- **Coste.** Varios agentes por escena. Mitigación: modelos baratos para extracción, críticos en paralelo, multi-borrador solo en escenas clave.
- **Sobreplanificación.** El plan no puede asfixiar lo que la escritura descubre. Mitigación: el plan es mutable por diseño y la replanificación es barata.

---

## 20. Siguiente paso: comparación con SuperNarrative

Con este plan cerrado, el siguiente paso es leer SuperNarrative (SKILL.md, scripts, esquema de la base de datos) y hacer una tabla por área —canon, contexto, ciclo, estilo, personajes, adicción, verificación, escala— con tres columnas: qué hace mejor SuperNarrative, qué hace mejor Telar y qué se queda en la versión final. De ahí sale el plan de migración, incluyendo cómo llevar la novela actual de `source/` y `db/narratium.db` al nuevo canon sin perder nada.
