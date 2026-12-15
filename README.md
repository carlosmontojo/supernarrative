# Telar

Motor para escribir novelas y series largas con una IA sin que pierda el hilo.

La idea central: la novela vive en archivos de texto (una escena por archivo) y cada escena aprobada deja un registro de lo que cambió en la historia. Con eso Telar reconstruye una base de datos que sabe, para cualquier momento de la historia, dónde está cada personaje, qué sabe cada uno, qué sabe el lector, qué promesas hay abiertas y qué pistas están sembradas. Antes de escribir una escena compila un paquete de contexto de tamaño fijo; después de escribirla, comprueba por código que no contradice nada.

Python 3 y SQLite, sin dependencias.

## Empezar

```bash
python3 bin/telar nuevo source/mi-novela --titulo "Mi novela"
python3 bin/telar -p source/mi-novela auditar
```

El ciclo de una escena:

```bash
telar contexto L01-E001     # compila el paquete que lee el escritor
# … el escritor redacta libros/01/pendiente/L01-E001.md
# … el extractor redacta libros/01/pendiente/L01-E001.delta.json
telar verificar L01-E001    # validadores de continuidad, conocimiento, hilos y estilo
telar diff L01-E001         # qué cambiaría en el canon, ordenado por riesgo
telar commit L01-E001 --aprobado   # solo con el visto bueno del autor
```

## Dónde está cada cosa

| Ruta | Qué es |
|---|---|
| `SKILL.md` | Protocolo de trabajo completo |
| `docs/FORMATO.md` | Formato de contratos, deltas y canon |
| `.claude/agents/` | Los siete papeles: escritor, extractor, continuidad, lector frío, crítico, editor, arquitecto |
| `telar/` | El código |
| `tests/` | Pruebas (`python3 -m unittest discover -s tests`) |
| `ejemplos/faro/` | Un relato corto escrito con el ciclo completo, como demostración |
| `plan/` | Diseño, premortem y comparación con SuperNarrative |
| `legacy/supernarrative/` | La herramienta anterior, archivada |

Las novelas van en `source/<proyecto>/`, cada una en su propio repositorio git. `source/` no se sube con la herramienta.
