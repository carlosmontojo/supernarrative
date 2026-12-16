# Formatos de Telar

Tres documentos JSON gobiernan cada escena: el **contrato** (antes de escribir), el **delta** (lo que la escena cambia en el canon) y la **lectura** (informe del lector en frío). El **canon base** usa el mismo formato de operaciones que el delta.

> Los ejemplos de este documento usan nombres de relleno a propósito (`personaje-a`, `lugar-x`). No los copies: los nombres, lugares y objetos de cada novela se inventan para esa novela.

Los identificadores son cortos, en minúsculas y estables: `personaje-a`, `lugar-x`, `h-misterio`. Las escenas se llaman `L01-E003` (libro 1, escena 3).

## Contrato — `libros/NN/contratos/ID.json`

Corto a propósito. Distingue dos o tres obligaciones duras de lo que es solo intención.

```json
{
  "id": "L01-E003",
  "capitulo": 2,
  "pov": "personaje-a",
  "presentes": ["personaje-a", "personaje-b"],
  "lugar": "lugar-x",
  "t": 3.0,
  "t_incierto": false,
  "modo": "normal",
  "despues_de": ["L01-E002"],
  "tipo": "conflicto",
  "quiere": "que PersonajeB admita lo que oculta",
  "obstaculo": "él finge no saber nada",
  "giro": "de confianza a sospecha",
  "emocion_lector": "inquietud",
  "gancho": "pregunta",
  "palabras": 900,
  "estilo_modo": "dialogo",
  "hilos": ["h-misterio"],
  "obligaciones": [
    {"tipo": "movimiento", "hilo": "h-misterio", "mov": "complicar", "descripcion": "El misterio debe complicarse, no aclararse"}
  ],
  "no_revelar": ["f-padre"],
  "reglas": ["r-marea"],
  "ecos": ["L01-E001#2"],
  "buscar": ["palabras clave"],
  "notas": ""
}
```

- `t`: tiempo de historia en días (admite decimales). `t_incierto: true` cuando el texto es vago («unas semanas después»); entonces los problemas de tiempo avisan en vez de bloquear.
- `modo`: `normal`, `recuerdo` o `sueño`. Fuera de `normal` no se comprueban presencia ni viajes.
- `tipo`: `conflicto`, `revelacion`, `accion`, `vinculo`, `respiro`, `atmosfera`… No toda escena lleva giro ni gancho.
- `gancho`: `pregunta`, `revelacion`, `decision`, `peligro`, `inversion`, `llegada`, `promesa` o `ninguno`.
- `obligaciones`: como mucho tres. Tipos: `movimiento` (hilo, mov), `hecho` (sujeto, atributo), `conocimiento` (quien, hecho).
- `no_revelar`: hechos que el lector no debe conocer todavía.
- `ecos`: hechos cuya cita literal conviene tener delante. `buscar`: consultas al texto ya escrito.

## Delta — `libros/NN/pendiente/ID.delta.json`

```json
{
  "escena": "L01-E003",
  "resumen": "Dos o tres frases: qué pasa y qué cambia.",
  "meta": {"tension": 6, "tipo": "conflicto", "gancho": "pregunta", "t_fin": 3.1},
  "presentes": ["personaje-a", "personaje-b"],
  "ops": [],
  "usa": [],
  "dialogos": [{"quien": "personaje-a", "linea": "primeras palabras de la réplica"}]
}
```

### Regla de oro: la cita

Toda operación que afirma algo sobre la historia lleva `cita`: un fragmento **literal** de la escena que lo justifica. Si la cita no aparece en el texto, la escena no se puede aprobar. Para saltar un tramo intermedio se usa `[...]`. Sin cita no hay hecho.

### Operaciones (`ops`)

| `tipo` | Campos | Qué hace |
|---|---|---|
| `entidad` | `id`, `nombre`, `clase_entidad` (personaje, lugar, objeto, faccion, concepto), `alias`, `importancia` 1–5, `ficha` | Crea o amplía una entidad |
| `hecho` | `sujeto`, `atributo`, `valor`, `cita`, y opcionales: `modo`, `peso`, `saben`, `oculto`, `contradice`, `deliberado`, `desde`, `ref` | Afirma algo |
| `evento` | `descripcion`, `participantes`, `testigos`, `lugar`, `causas`, `cita`, `ref` | Algo ocurre; participantes y testigos pasan a saberlo |
| `conocimiento` | `quien` (id o `lector`), `hecho`, `nivel`, `fuente`, `detalle`, `certeza`, `mentira`, `cita` | Alguien se entera, sospecha o se equivoca |
| `relacion` | `de`, `a`, `dim`, `publica`, `privada`, `nota`, `cita` | Cambia una relación (es asimétrica) |
| `hilo` | `id`, `nombre`, `clase_hilo`, `escala` (escena, libro, serie), `estado`, `limite`, `depende_de`, `siembras_requeridas`, `resolucion_viable`, `intensidad` | Abre o ajusta un hilo |
| `movimiento` | `hilo`, `mov`, `descripcion`, `cita` | Mueve un hilo |
| `pista` | `id`, `hilo`, `descripcion`, `sutileza` 1–10, `mecanismo`, `clase_pista` (verdadera, falsa), `cosecha_prevista`, `cita` | Siembra |
| `refuerzo` / `cosecha` | `pista`, `cita` | Refuerza o paga una siembra |
| `aparicion` | `motivo`, `cita` | Reaparece un motivo o símbolo |
| `resumen` | `nivel` (capitulo, acto, libro), `clave`, `texto` | Resumen de nivel superior, al cerrar un tramo |
| `retira` | `hecho`, `motivo` | Corrige el canon: el hecho deja de valer |
| `fusiona` | `de`, `en` | Dos entidades resultan ser la misma |
| `regla_mundo`, `distancia`, `regla_autor`, `motivo` | — | Normalmente en el canon base |

### Hechos tipados y hechos libres

**Tipados**: el atributo pertenece a un vocabulario cerrado y el código los valida.

| Atributo | Valor | Notas |
|---|---|---|
| `ubicacion` | id de lugar | Los presentes en una escena quedan ubicados automáticamente |
| `vital` | `vivo`, `muerto`, `desaparecido` | `muerto` no se revierte sin `deliberado` |
| `portador` | id de quien lo lleva | El sujeto es el objeto |
| `emocion`, `fisico`, `objetivo`, `ocupacion`, `rango`, `arco` | texto breve | Evolucionan libremente |
| `rasgo:<cual>` | texto | Duro: `rasgo:ojos` = `verdes` no puede cambiar sin `deliberado` |
| `parentesco:<quien>` | texto | Duro |
| `nacimiento` | tiempo de historia | Duro; la edad se calcula |
| `edad` | número | Se coteja con `nacimiento` |
| `nombre_real` | texto | Duro |
| `trato:<quien>` | `tú` / `usted` | El cambio debe marcarse `deliberado` |
| `conoce:<quien>` | `sí` | Se conocen en persona |

**Libres**: cualquier otra cosa, en una frase. Se omite `atributo` (o se pone uno descriptivo) y el `valor` es la frase. No los valida el código; los usan el crítico de continuidad y el contexto.

### Campos de un hecho

- `modo`: quién lo afirma. `narrador` (por defecto) es verdad del canon. `personaje:<id>` es algo que alguien **dice en voz alta** (puede mentir o equivocarse): no pasa a ser verdad, y lo oyen los presentes y el lector. `pensamiento:<id>` es lo que alguien piensa o supone: solo lo saben él y el lector. `figurado`, `sueño` y `rumor` tampoco son verdad. Una metáfora nunca es un hecho del narrador.
- `peso`: `estructural` si romperlo se notaría (una muerte, un secreto, un rasgo, una promesa); `ambiental` (por defecto) para el detalle.
- `saben`: personajes que lo presencian y por tanto lo saben.
- `oculto: true`: es verdad pero el lector no lo ha leído (deducción del extractor a partir de subtexto). Úsalo con mucha prudencia.
- `contradice`: id del hecho verdadero que esta mentira o creencia contradice.
- `deliberado: true`: el cambio de algo duro o avisado es intencionado.
- `ref`: nombre local para citarlo después en el mismo delta como `@nombre`.

### Niveles de conocimiento

`sabe`, `sospecha`, `parcial`, `cree_falso` (con `detalle`: qué cree), `olvido`, `ignora`.

Si alguien se entera por otro, `fuente` es quien se lo dice. Si la fuente miente o especula, `mentira: true`.

### Movimientos de hilo

`plantar`, `reforzar`, `complicar`, `escalar`, `giro`, `casi_revelar`, `subvertir`, `revelar`, `resolver`.

### Relaciones

`dim` es un objeto (`{"confianza": 1, "miedo": 2}`) y admite `confianza`, `afecto`, `deseo`, `poder`, `deuda`, `miedo`, de −5 a 5 (valor absoluto, no incremento). `publica` es cómo se ve desde fuera; `privada`, lo que es.

### Lo que la escena da por sabido (`usa`)

Es lo que permite al código cazar los errores más graves. Hay que declarar:

```json
{"tipo": "conocimiento", "quien": "personaje-a", "hecho": "f-secreto", "cita": "frase literal en la que se nota que lo sabe"}
{"tipo": "objeto", "quien": "personaje-a", "objeto": "objeto-x", "cita": "frase literal en la que lo usa"}
{"tipo": "regla", "regla": "r-marea", "coste_pagado": true, "cita": "la fiebre le duró hasta el alba"}
```

- `conocimiento`: cada vez que un personaje **actúa o habla apoyándose en un hecho registrado** del canon. Si en ese momento no lo sabe, la escena queda bloqueada.
- `objeto`: cada vez que alguien usa un objeto con entidad propia.
- `regla`: cada vez que se invoca una regla del mundo, diciendo si se paga su coste.

## Lectura — `libros/NN/lecturas/ID.json`

```json
{
  "pasaria_pagina": true,
  "por_que": "…",
  "preguntas": ["pregunta que el lector se hace ahora"],
  "predicciones": ["lo que el lector cree que va a pasar"],
  "aburrimiento": [],
  "confusion": [],
  "emocion": "inquietud",
  "tension": 6,
  "apego": {"personaje-a": 4}
}
```

## Canon base — `canon/*.json`

`{"ops": [...]}` con las mismas operaciones. Se aplica antes que cualquier escena, en orden alfabético de archivo. Lo que hay aquí es decisión del autor: no lleva cita y el lector **no** lo conoce hasta que una escena se lo cuente. Conviene dar `id` explícito a los hechos importantes (`"id": "f-padre"`) para poder referirse a ellos.

## Perfil de estilo — `estilo/perfil.json`

```json
{
  "nombre": "Costa seca",
  "descripcion": "Tercera persona cercana, frase corta, poca metáfora y siempre física.",
  "persona": "tercera", "tiempo": "pasado", "distancia": "cercana",
  "parametros": {"frase_media": [8, 18], "dialogo_ratio": [0.15, 0.6]},
  "negativa": ["adverbios en -mente encadenados", "cerrar un párrafo con una sentencia"],
  "negativa_literal": ["de repente"],
  "tics": ["\\bsin embargo\\b"],
  "modos": {"dialogo": "réplicas breves, acotación mínima"},
  "voces": {"personaje-a": "cómo habla y en qué se fija este personaje, en una línea"}
}
```

Los pasajes ejemplares van en `estilo/ejemplares/*.md`. `parametros` son alarmas de deriva, no la definición del estilo.

## Dudas frecuentes al extraer

- **¿El lector se entera solo?** Sí: todo hecho del narrador (y todo evento) de una escena pasa al conocimiento del lector, salvo que lleve `oculto: true`. Los personajes no: solo saben lo que se declara en `saben`, lo que presencian como participantes o testigos de un `evento`, o lo que diga una operación `conocimiento`. `saben` no tiene por qué ser exhaustivo; pon a quienes importa.
- **Lo que dice un papel.** El contenido de un documento, un cartel o un rumor escrito se registra como hecho libre del narrador sobre el objeto («El documento dice que…»). Que la carta lo diga no lo convierte en verdad ni revela al lector el hecho de fondo.
- **Hechos libres.** No se sobrescriben entre sí ni se validan: cada uno es una frase suelta. El `atributo` es solo una etiqueta.
- **`usa` objeto.** Solo cuando alguien lo emplea o lo tiene en la mano de forma que importa quién lo lleva. `quien` es quien lo usa. Si el objeto cambia de manos en la escena, además va un hecho `portador`.
- **Obligación `hecho` del contrato.** Se cumple si el delta trae algún hecho con ese `sujeto` (y ese `atributo`, si el contrato lo indica).
- **Ids.** El paquete de contexto muestra el id de cada entidad entre acentos graves y termina con un índice de entidades. `telar consultar entidades [texto]` lista todas; `telar consultar hilos`, todos los hilos.
- **`t_fin`.** Tiempo de historia al acabar la escena, en días: una hora son 0.04.
- **Campos de texto libre.** `mecanismo`, `clase_hilo`, `descripcion` y las claves de `ficha` no tienen vocabulario cerrado.

**¿Y lo que un personaje sabía de antes?** Los datos visibles de alguien (físico, oficio, rasgos, dónde vive, si está vivo) se dan por sabidos por todos y no hace falta declararlos. Un secreto que un personaje ya conocía antes de la escena va al canon base (`saben` en el hecho), no al delta de la escena. Que el lector **sospeche** un hecho de `no_revelar` se registra con `nivel: sospecha` y no bloquea; solo bloquea `sabe`.
