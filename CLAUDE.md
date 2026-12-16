# Telar

Motor para escribir novelas y series con IA. Sustituye a SuperNarrative, que queda archivado en `legacy/supernarrative/` y ya no se usa.

## Instrucciones automáticas

- Siempre lee `SKILL.md` al iniciar: es el protocolo de trabajo.
- Lee `docs/FORMATO.md` antes de escribir cualquier contrato, delta o archivo de canon.
- Las novelas están en `source/<proyecto>/`. Cada proyecto es su propio repositorio git; `source/` no se sube con la herramienta.
- Cada novela está aislada de las demás. Antes de trabajar en una: `python3 bin/telar activar source/<proyecto>`. No abras, busques ni cites archivos de otra novela, del relato de `ejemplos/` ni de `tests/` mientras escribes. Si en esta conversación ya has trabajado en otra novela, avísame y pídeme empezar una conversación nueva. No guardes en memoria nada del contenido o del estilo de una novela.
- Al crear una novela nueva, su estilo, nombres, motivos y pasajes ejemplares se deciden desde cero. Pasa `telar contagio` después de preparar el canon base y el estilo, y al cerrar cada capítulo.
- Antes de hacer nada con una novela, mira su estado real: `python3 bin/telar -p source/<proyecto> auditar` y `consultar hilos`. No respondas de memoria sobre datos de la historia: consulta el canon.
- Antes de escribir una escena, compila su contexto con `telar contexto ID`.
- Después de escribir una escena, pasa el extractor y `telar verificar ID`.
- Nunca apliques cambios al canon sin enseñarme antes el `telar diff ID`. `commit --aprobado` y `congelar --aprobado` solo cuando yo haya dicho que sí.
- La base `.telar/canon.db` es derivada: no se edita a mano, se regenera con `telar reconstruir`.
- Si cambias el código de Telar, ejecuta `python3 -m unittest discover -s tests`.
