# Telar — protocolo para escribir novelas y series

Telar hace tres cosas que un modelo no puede hacer solo: **recordar con exactitud**, **mantener promesas a miles de páginas** y **leerse con ojos frescos**. Tú escribes; Telar recuerda, comprueba y edita.

- El diseño completo está en `plan/PLAN_TELAR.md`.
- Los formatos (contrato, delta, lectura, canon base, perfil de estilo) están en `docs/FORMATO.md`. **Léelo antes de escribir ningún JSON.**

## Cómo se invoca

```bash
TELAR="python3 /ruta/al/repo/bin/telar -p /ruta/al/proyecto"
$TELAR <comando>
```

Dentro de la carpeta del proyecto, `-p` sobra. A cada subagente hay que darle este prefijo exacto.

## Principios que no se negocian

1. **Solo es canon lo que está en la página.** El plan es intención y puede cambiar.
2. **El autor ve todo cambio de canon antes de que entre.** Enséñale el `diff` y espera su aprobación. `commit --aprobado` significa «el autor lo ha visto y dice que sí»: nunca lo pases por tu cuenta.
3. **Quien escribe no evalúa.** El extractor, los críticos y el lector en frío son subagentes distintos, con su propio contexto. Al lector en frío no se le da ni el plan ni el canon.
4. **Sin cita no hay hecho.** Todo lo que entra en el canon cita literalmente la escena.
5. **Un bloqueante no se discute ni se esquiva.** Se arregla el texto, o el autor decide cambiar el canon. Nunca se retoca el delta para que la verificación salga limpia.
6. **La base de datos es derivada.** La verdad son los archivos de `canon/` y `libros/`. No edites `.telar/canon.db`; se regenera con `reconstruir`.

## Aislamiento entre novelas

Dos novelas que no son de la misma serie no se ven ni se parecen. Esto no es una recomendación: es una regla con tres cierres.

1. **Una novela activa.** Antes de trabajar: `$TELAR activar source/<proyecto>`. Mientras esté activa, un guardia (`bin/telar-guardia`, conectado en `.claude/settings.json`) bloquea cualquier lectura, búsqueda o edición de las demás novelas, del relato de demostración y de las pruebas. Vale también para los subagentes. No intentes rodearlo.
2. **Una conversación por novela.** El guardia cierra archivos, no la memoria de la conversación. Si en esta conversación ya se ha trabajado en otra novela, dilo al autor y pide empezar una nueva antes de planificar o escribir. Nunca guardes contenido de una novela (nombres, tramas, frases, estilo) en la memoria persistente ni en `CLAUDE.md`.
3. **Comparación por código.** `$TELAR contagio` compara la novela con las demás sin que nadie tenga que leerlas: nombres repetidos, frases idénticas, ejemplares copiados, perfil de estilo calcado y ritmo de prosa. Pásalo al terminar el canon base y el perfil de estilo, y al cerrar cada capítulo. `verificar` avisa además, escena a escena, de nombres y frases de otra novela (`contagio_nombre`, `contagio_frase`).

Al empezar una novela, todo se decide desde cero para ella: nombres, lugares, motivos, perfil de estilo y pasajes ejemplares. No reutilices el perfil ni los ejemplares de otra obra, ni «el estilo de la anterior» como punto de partida. Los ejemplos de `docs/FORMATO.md` usan nombres de relleno; no los copies.

Solo comparten mundo los proyectos que declaran la misma `"serie"` en su `telar.json` (o `telar nuevo --serie NOMBRE`). Una serie normal es un único proyecto con varios libros.

## Empezar un proyecto

```bash
python3 bin/telar nuevo source/mi-serie --nombre "Mi serie"
```

Las novelas del autor viven en `source/`, que no se publica con la herramienta. Cada proyecto es su propio repositorio git: haz commit ahí después de cada escena aprobada.

Con el subagente `telar-arquitecto` y el autor:

1. `plan/espina.md`: promesa, tema, final provisional, respuesta a cada misterio mayor.
2. `canon/*.json`: reparto, mundo, reglas, hilos. Lo justo para empezar.
3. `estilo/perfil.json` y `estilo/ejemplares/*.md`: el estilo es sobre todo sus pasajes ejemplares. Si el autor da una muestra, mídela con `telar estilo <archivo>` para fijar los parámetros.
4. Contratos de las primeras escenas en `libros/01/contratos/`.

Después: `$TELAR reconstruir`.

## El ciclo de una escena

```
contrato → contexto → borrador → delta → verificar → críticos → editor → (revisar) → diff al autor → commit
```

| Paso | Quién | Qué |
|---|---|---|
| 1. Contrato | arquitecto o tú, con el autor | `libros/NN/contratos/ID.json`. Corto: como mucho tres obligaciones. |
| 2. Contexto | código | `$TELAR contexto ID --silencio` escribe `paquetes/ID.md`. |
| 3. Borrador | `telar-escritor` | Lee el paquete, escribe `pendiente/ID.md`. |
| 4. Delta | `telar-extractor` | Escribe `pendiente/ID.delta.json` y ejecuta `verificar`. |
| 5. Verificar | código | `$TELAR verificar ID`. Sale con código 1 si hay bloqueantes. |
| 6. Críticos | `telar-continuidad`, `telar-lector-frio`; `telar-critico` en escenas clave y al cerrar capítulo | En paralelo. El lector en frío guarda su informe en `lecturas/ID.json`. |
| 7. Editor | `telar-editor` | Reúne todo: bloqueantes, como mucho tres cambios y lo que no se toca. |
| 8. Revisión | `telar-escritor` | Solo si el editor lo pide. Máximo dos rondas. Tras revisar, se repiten los pasos 4 y 5. |
| 9. Diff | tú | `$TELAR diff ID`. Enséñaselo al autor tal cual, con los hallazgos que queden. |
| 10. Commit | tú, con el sí del autor | `$TELAR commit ID --aprobado`. Luego `git commit` en el proyecto. |

Notas sobre el ciclo:

- **Escenas clave** (apertura, punto medio, clímax, final de libro): pide dos borradores con enfoques distintos y que el lector en frío elija.
- **Si la revisión no mejora la escena, se conserva la anterior.** Pregunta al lector en frío cuál de las dos le hace seguir.
- **Lo que el extractor no pudo citar** no entra. Si falta algo importante, es que la escena no lo dice: o se añade al texto o no es canon.
- **Al cerrar un capítulo**, el delta de la última escena lleva un `resumen` de nivel `capitulo`. Al cerrar un acto o un libro, lo mismo con `acto` y `libro`. Esos resúmenes son el contexto lejano de todo lo que venga después.

## Consultar el canon

```bash
$TELAR consultar estado <personaje> --en L01-E012     # estado exacto justo antes de esa escena
$TELAR consultar sabe <personaje> --en L01-E012
$TELAR consultar sabe lector
$TELAR consultar quien-sabe "padre"
$TELAR consultar relacion <uno> <otro>
$TELAR consultar hilos | pistas | tiempo
$TELAR consultar buscar "<palabras>"            # texto del manuscrito y hechos
```

Ante cualquier duda sobre un dato, consulta. No respondas de memoria.

## Revisar, corregir y cerrar

| Comando | Para qué |
|---|---|
| `$TELAR auditar [--libro N]` | Promesas vencidas o abandonadas, siembras sin cosechar, engaños en pie, reparto, curva de tensión, variedad de finales, deriva de estilo. Pásalo cada pocos capítulos y antes de planificar un acto. |
| `$TELAR impacto <hecho>` | Antes de cambiar algo ya escrito: qué escenas lo establecen, lo tuvieron en contexto o actúan sabiéndolo. |
| `$TELAR reverificar [--todo]` | Tras corregir un delta o una escena antigua: vuelve a validar todas las escenas, en orden, cada una contra el canon de su momento. |
| `$TELAR deuda N` | Promesas que quedarían abiertas al cerrar el libro N. |
| `$TELAR congelar N --aprobado` | Declara publicado el libro N. Irreversible: sus archivos ya no pueden cambiar. Exige deuda saldada. |
| `$TELAR voces preparar ID…` / `puntuar` | Prueba ciega de voz: un subagente sin la clave adivina quién dice cada réplica. |
| `$TELAR exportar [--libro N] --salida archivo.md` | Manuscrito limpio. |
| `$TELAR importar <base.db> --aprobado` | Trae una base de SuperNarrative como canon base. |

**Corregir el canon** es una operación normal: el canon tendrá errores. Mira el `impacto`, corrige el archivo (el delta de la escena, o una operación `retira` en un delta posterior), `reverificar`, y enseña al autor qué ha cambiado.

## Qué comprueba el código y qué no

El código caza con certeza lo que está registrado: muertos presentes, viajes imposibles, estar en dos sitios, conocimiento imposible, rasgos y parentescos contradictorios, edades, citas inventadas, revelaciones prohibidas, hilos resueltos antes de tiempo, giros sin siembra, promesas vencidas, cambios de trato sin declarar, objetos en otras manos, reglas del mundo sin pagar, tipografía y tics de prosa automática.

No caza lo que nadie registró. Por eso existen el crítico de continuidad, que lee el texto con el canon delante, y el extractor, que debe declarar en `usa` todo aquello en lo que la escena se apoya. Lo implícito sigue siendo el punto débil: ante la duda, consulta y registra.
