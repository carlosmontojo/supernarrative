"""Interfaz de línea de comandos de Telar. Uso: python3 -m telar <comando> [opciones]"""

import argparse
import json
import random
import shutil
import subprocess
import sys
from pathlib import Path

from . import ErrorTelar, __version__
from . import aislamiento
from . import texto as tx
from .canon import SABE, T_INF, Canon, canon_para, construir, reconstruir
from .contexto import compilar
from .importar import importar_supernarrative
from .informes import auditar, deuda, diff, impacto, impacto_md, informe_md, sello_congelado
from .proyecto import CFG_DEFECTO, Proyecto, escribir_json, leer_json, orden_de, partir_id
from .validar import validar

REGLAS_POR_DEFECTO = [
    ("oficio-exposicion", "Nunca forzar la exposición: nadie revela información clave a un desconocido sin un motivo fuerte.", 10),
    ("oficio-ganar", "La información se gana con investigación, observación o deducción; no se regala.", 10),
    ("oficio-coincidencias", "Las coincidencias pueden meter a los personajes en problemas, nunca sacarlos de ellos.", 9),
    ("oficio-pistas", "Una pista debe ser invisible en la primera lectura y evidente en la segunda.", 9),
    ("oficio-verosimilitud", "Antes de cada réplica: ¿esta persona diría esto, a esta otra, en este momento?", 9),
    ("oficio-subtexto", "En las escenas cargadas, nadie enuncia lo que siente; se nota en lo que hace y en lo que calla.", 8),
    ("oficio-especifico", "El detalle concreto que solo este personaje notaría vale más que cualquier adjetivo.", 8),
    ("oficio-consecuencias", "Lo grave deja residuo: el duelo, la culpa y el miedo duran más de una escena.", 7),
]


def _p(args):
    return Proyecto(args.proyecto) if args.proyecto else Proyecto.buscar()


def _cargar(proy, sid):
    """Contrato, delta y texto de una escena: el borrador pendiente si existe, si no lo aprobado."""
    contrato = proy.contrato(sid)
    dp, d = proy.ruta(sid, "delta_pendiente"), proy.ruta(sid, "delta")
    pendiente = proy.ruta(sid, "borrador").exists()
    ruta_delta = dp if pendiente else d
    if not ruta_delta.exists():
        raise ErrorTelar(f"No hay delta para {sid}: se esperaba {dp}")
    pm = proy.ruta(sid, "paquete_meta")
    return contrato, leer_json(ruta_delta), proy.texto(sid, pendiente=pendiente), (leer_json(pm) if pm.exists() else None), pendiente


def cmd_nuevo(args):
    raiz = Path(args.ruta)
    if (raiz / "telar.json").exists():
        raise ErrorTelar(f"Ya existe un proyecto en {raiz}")
    for sub in ("canon", "estilo/ejemplares", "plan", "libros/01/contratos", "libros/01/pendiente", "libros/01/escenas",
                "libros/01/deltas", "libros/01/paquetes", "libros/01/lecturas"):
        (raiz / sub).mkdir(parents=True, exist_ok=True)
    escribir_json(raiz / "telar.json", {"nombre": args.nombre or raiz.name, "idioma": args.idioma, "serie": args.serie or "",
                                         "dias_por_anio": 365, "umbrales": CFG_DEFECTO["umbrales"]})
    escribir_json(raiz / "canon" / "00-reglas.json", {"ops": [
        {"tipo": "regla_autor", "id": i, "categoria": "oficio", "regla": r, "prioridad": pr} for i, r, pr in REGLAS_POR_DEFECTO]})
    escribir_json(raiz / "estilo" / "perfil.json", {
        "nombre": "", "descripcion": "", "persona": "tercera", "tiempo": "pasado", "distancia": "cercana",
        "parametros": {}, "negativa": [], "negativa_literal": [], "tics": [], "modos": {}, "voces": {}})
    (raiz / "plan" / "espina.md").write_text(
        "# Espina de la serie\n\nFinal provisional, respuesta a cada misterio mayor y destino de cada protagonista.\n"
        "Puede cambiar, pero debe existir antes de congelar el primer libro.\n", "utf-8")
    (raiz / ".gitignore").write_text(".telar/\n", "utf-8")
    if args.git and not (raiz / ".git").exists():
        subprocess.run(["git", "init", "-q", str(raiz)], check=False)
    print(f"Proyecto creado en {raiz}. Siguiente paso: «telar activar {raiz}», y después el canon base en canon/ y el perfil en estilo/.\n"
          "Esta novela está aislada de las demás: su estilo, sus nombres y sus ejemplares se deciden aquí, sin mirar otras obras.")


def cmd_activar(args):
    if args.ninguna:
        aislamiento.desactivar()
        print("Ninguna novela activa: el guardia de aislamiento queda apagado.")
        return 0
    if not args.ruta:
        act = aislamiento.activa()
        print(f"Novela activa: {act}" if act else "Ninguna novela activa.")
        return 0
    proy = Proyecto(args.ruta)
    aislamiento.activar(proy.raiz)
    otras = [aislamiento.titulo(v) for v in aislamiento.vecinos(proy)]
    print(f"Novela activa: {proy.cfg.get('nombre')} ({proy.raiz}).")
    print("Quedan fuera de alcance: " + (", ".join(otras) if otras else "no hay otras novelas") + ".")
    print("Si vienes de trabajar en otra novela en esta misma conversación, empieza una conversación nueva: "
          "el guardia cierra los archivos, no lo que ya se ha leído.")


def cmd_contagio(args):
    proy = _p(args)
    md, graves = aislamiento.informe(proy)
    print(md)
    return 1 if graves else 0


def cmd_reconstruir(args):
    proy = _p(args)
    canon = reconstruir(proy)
    n = canon.q1("SELECT COUNT(*) n FROM escenas")["n"]
    h = canon.q1("SELECT COUNT(*) n FROM hechos")["n"]
    print(f"Canon reconstruido: {n} escenas, {h} hechos, {len(proy.bases())} archivos de canon base.")


def cmd_contexto(args):
    proy = _p(args)
    contrato = proy.contrato(args.escena)
    canon = canon_para(proy, args.escena)
    md, meta = compilar(canon, proy, contrato)
    proy.ruta(args.escena, "paquete").parent.mkdir(parents=True, exist_ok=True)
    proy.ruta(args.escena, "paquete").write_text(md, "utf-8")
    escribir_json(proy.ruta(args.escena, "paquete_meta"), meta)
    if args.json:
        print(json.dumps(meta, ensure_ascii=False, indent=2))
    elif args.silencio:
        print(f"{proy.ruta(args.escena, 'paquete')} · ~{meta['tokens_aprox']} tokens · prosa {meta['prosa_ratio']:.0%} · {len(meta['hechos'])} hechos")
    else:
        print(md)


def _verificar(proy, sid):
    contrato, delta, texto, pm, pendiente = _cargar(proy, sid)
    canon = canon_para(proy, sid)
    inf = validar(canon, proy, contrato, delta, texto, pm)
    if not any(h["codigo"] in ("delta_ajeno", "op_desconocida", "campo_ausente") for h in inf):
        for grav, codigo, mensaje in aislamiento.hallazgos_escena(proy, canon, texto):
            inf.add(grav, codigo, mensaje)
    return canon, contrato, delta, texto, inf, pendiente


def cmd_verificar(args):
    proy = _p(args)
    canon, contrato, delta, texto, inf, _ = _verificar(proy, args.escena)
    if args.json:
        print(json.dumps({"escena": args.escena, "bloqueantes": len(inf.bloqueantes()), "hallazgos": inf.ordenado()}, ensure_ascii=False, indent=2))
    else:
        print(informe_md(inf.ordenado(), f"Verificación de {args.escena}"))
    return 1 if inf.bloqueantes() else 0


def cmd_diff(args):
    proy = _p(args)
    canon, contrato, delta, texto, inf, _ = _verificar(proy, args.escena)
    print(diff(canon, contrato, delta, inf))
    return 1 if inf.bloqueantes() else 0


def cmd_commit(args):
    proy = _p(args)
    sid = args.escena
    libro, _ = partir_id(sid)
    if proy.congelado(libro):
        raise ErrorTelar(f"El libro {libro} está congelado: no admite cambios.")
    canon, contrato, delta, texto, inf, pendiente = _verificar(proy, sid)
    if not pendiente:
        raise ErrorTelar(f"{sid} no tiene borrador pendiente (ya está aprobada o aún no se ha escrito).")
    if inf.bloqueantes():
        print(diff(canon, contrato, delta, inf))
        raise ErrorTelar(f"{sid} tiene {len(inf.bloqueantes())} hallazgos bloqueantes: no se puede aprobar.")
    if not args.aprobado:
        print(diff(canon, contrato, delta, inf))
        print("Nada se ha escrito en el canon. Cuando el autor haya visto estos cambios, repite con --aprobado.")
        return 2
    if not proy.ruta(sid, "paquete_meta").exists():
        md, meta = compilar(canon, proy, contrato)
        proy.ruta(sid, "paquete").parent.mkdir(parents=True, exist_ok=True)
        proy.ruta(sid, "paquete").write_text(md, "utf-8")
        escribir_json(proy.ruta(sid, "paquete_meta"), meta)
    canon.c.close()
    for sub in ("escenas", "deltas"):
        (proy.dir_libro(libro) / sub).mkdir(parents=True, exist_ok=True)
    shutil.move(str(proy.ruta(sid, "borrador")), str(proy.ruta(sid, "escena")))
    shutil.move(str(proy.ruta(sid, "delta_pendiente")), str(proy.ruta(sid, "delta")))
    reconstruir(proy)
    print(f"{sid} aprobada: {len(delta.get('ops', []))} operaciones aplicadas al canon.")


def cmd_reverificar(args):
    """Reproduce el canon escena a escena y valida cada una contra lo que había antes de ella."""
    proy = _p(args)
    from .canon import _cargar_escena, comprobar_congelados
    comprobar_congelados(proy)
    canon = Canon.nuevo()
    for base in proy.bases():
        canon.aplicar(leer_json(base), estado="base", origen=f"base/{base.stem}")
    total, malas = 0, 0
    for sid in proy.escenas_aprobadas():
        contrato, delta, texto, pm, lec = _cargar_escena(proy, sid)
        inf = validar(canon, proy, contrato, delta, texto, pm)
        graves = [h for h in inf if h["grav"] == "bloqueante" or (args.todo and h["grav"] == "importante")]
        total += 1
        if graves:
            malas += 1
            print(informe_md(sorted(graves, key=lambda h: h["grav"]), f"{sid}"))
        canon.aplicar_escena(contrato, delta, texto, pm, lec)
    print(f"{total} escenas reverificadas, {malas} con problemas.")
    return 1 if malas else 0


def _fmt_hecho(canon, h):
    vig = "" if h["hasta"] is None else f" (hasta t={h['hasta']:g})"
    return f"- {h['atributo']}: {h['valor']}{vig}  `{h['id']}`" + (f" — «{h['cita']}»" if h["cita"] else "")


def cmd_consultar(args):
    proy = _p(args)
    canon = canon_para(proy, args.en) if args.en else canon_para(proy, "L99-E9999")
    t = args.t
    if t is None and args.en:
        t = proy.contrato(args.en)["t"]
    if t is None:
        t = T_INF / 2
    orden = orden_de(args.en) if args.en else None
    q, arg = args.que, " ".join(args.argumento)

    def ent(nombre):
        e = canon.resolver(nombre)
        if not e:
            raise ErrorTelar(f"No conozco a «{nombre}». Prueba con «telar consultar buscar {nombre}».")
        return e

    if q == "estado":
        e = ent(arg)
        d = canon.entidad(e)
        print(f"# {d['nombre']} ({d['tipo']})" + (f" — alias: {', '.join(d['alias'])}" if d["alias"] else ""))
        for k, v in d["ficha"].items():
            print(f"- {k}: {v}")
        print("\n## Estado")
        for h in canon.estado(e, t):
            print(_fmt_hecho(canon, h))
        libres = canon.libres(e, t)
        if libres:
            print("\n## Otros hechos")
            for h in libres[:30]:
                print(f"- {'[' + h['modo'] + '] ' if h['modo'] != 'narrador' else ''}{h['valor']}  `{h['id']}`")
    elif q == "sabe":
        e = "lector" if arg.lower() == "lector" else ent(arg)
        print(f"# Lo que sabe {arg}")
        for k in canon.conocimiento_de(e, t=t, orden=orden):
            if k["nivel"] == "ignora":
                continue
            desc = f"{canon.nombre(k['sujeto'])} · {k['atributo']}: {k['valor']}" if k["clase"] == "tipado" else k["valor"]
            extra = f" — cree: {k['detalle']}" if k["detalle"] else ""
            print(f"- [{k['nivel']}] {desc}{extra}  `{k['hecho']}` ({k['escena'] or 'base'})")
    elif q == "quien-sabe":
        hs = [canon.hecho(arg)] if canon.hecho(arg) else canon.q("SELECT * FROM hechos WHERE valor LIKE ? AND estado!='retirado' LIMIT 5", f"%{arg}%")
        for h in hs:
            print(f"# {h['valor']}  `{h['id']}`")
            for k in canon.quien_sabe(h["id"], t):
                print(f"- {'lector' if k['quien'] == 'lector' else canon.nombre(k['quien'])}: {k['nivel']} ({k['escena'] or 'base'}; {k['como'] or '—'})")
    elif q == "hilos":
        for h in canon.q("SELECT * FROM hilos ORDER BY (estado='resuelto'), intensidad DESC"):
            print(f"- {h['nombre']} [{h['tipo']}, {h['escala']}] — {h['estado']}  `{h['id']}`")
            for m in canon.q("SELECT * FROM movimientos WHERE hilo=? ORDER BY orden", h["id"]):
                print(f"  - {m['escena']} · {m['tipo']}: {m['descripcion'] or ''}")
    elif q == "pistas":
        for p in canon.q("SELECT * FROM pistas ORDER BY orden"):
            print(f"- [{p['estado']}{', falsa' if p['tipo'] == 'falsa' else ''}] {p['descripcion']} (sutileza {p['sutileza']}, {p['escena'] or 'base'})  `{p['id']}`")
    elif q == "buscar":
        for f in canon.buscar(arg, 10):
            print(f"- ({f['escena']}) {f['texto'][:300]}")
        for h in canon.q("SELECT * FROM hechos WHERE valor LIKE ? AND estado!='retirado' LIMIT 10", f"%{arg}%"):
            print(f"- hecho `{h['id']}`: {canon.nombre(h['sujeto'])} · {h['atributo']}: {h['valor']}")
    elif q == "tiempo":
        for e in canon.q("SELECT * FROM escenas ORDER BY t, orden"):
            print(f"- t={e['t']:g}  {e['id']}  {canon.nombre(e['lugar']) if e['lugar'] else '—'}: {e['resumen'] or ''}")
    elif q == "relacion":
        a, b = (ent(x) for x in args.argumento[:2])
        for de, hacia in ((a, b), (b, a)):
            r = canon.relacion(de, hacia, t)
            if r:
                print(f"- {canon.nombre(de)} → {canon.nombre(hacia)}: {r['dim']} · pública: {r['publica'] or '—'} · privada: {r['privada'] or '—'} · {r['nota'] or ''}")
    elif q == "entidades":
        for e in canon.q("SELECT * FROM entidades WHERE fusionada_en IS NULL ORDER BY tipo, importancia DESC, id"):
            if not arg or arg.lower() in (e["nombre"] + e["id"] + e["tipo"]).lower():
                print(f"- `{e['id']}` {e['nombre']} ({e['tipo']})")
    elif q == "hecho":
        h = canon.hecho(arg)
        if not h:
            raise ErrorTelar(f"No existe el hecho {arg}")
        print(json.dumps(dict(h), ensure_ascii=False, indent=2))


def cmd_impacto(args):
    proy = _p(args)
    canon = reconstruir(proy)
    datos = impacto(canon, args.hecho)
    if not datos:
        raise ErrorTelar(f"No existe el hecho {args.hecho}")
    print(impacto_md(canon, datos))


def cmd_auditar(args):
    proy = _p(args)
    print(auditar(reconstruir(proy), proy, args.libro))


def cmd_deuda(args):
    proy = _p(args)
    pendientes, pistas = deuda(reconstruir(proy), args.libro)
    malos = [x for x in pendientes if x["problema"]]
    print(f"# Deuda de promesas al cerrar el libro {args.libro}\n")
    for x in pendientes:
        print(f"- {x['nombre']} [{x['escala']}, {x['estado']}]" + (f" — **{x['problema']}**" if x["problema"] else " — de serie, con resolución viable escrita"))
    for p in pistas:
        print(f"- Siembra sin cosechar ({p['escena']}): {p['descripcion']}")
    if not pendientes and not pistas:
        print("Sin deuda.")
    return 1 if malos else 0


def cmd_congelar(args):
    proy = _p(args)
    if proy.congelado(args.libro):
        raise ErrorTelar(f"El libro {args.libro} ya está congelado.")
    pendientes, _ = deuda(reconstruir(proy), args.libro)
    malos = [x for x in pendientes if x["problema"]]
    if malos:
        for x in malos:
            print(f"- {x['nombre']}: {x['problema']}")
        raise ErrorTelar("No se puede congelar: hay promesas abiertas sin resolución viable. Ciérralas, o escribe cómo se pagarán.")
    if not args.aprobado:
        print("Congelar es irreversible: lo publicado no podrá cambiarse. Repite con --aprobado cuando el autor lo confirme.")
        return 2
    escribir_json(proy.dir_libro(args.libro) / "CONGELADO.json", sello_congelado(proy, args.libro))
    print(f"Libro {args.libro} congelado.")


def cmd_estilo(args):
    texto = Path(args.archivo).read_text("utf-8")
    m = tx.metricas(texto)
    m["tics"] = tx.tics(texto)
    m["gestos"] = tx.gestos(texto)
    print(json.dumps(m, ensure_ascii=False, indent=2))


def cmd_voces(args):
    """Prueba ciega de voz: ¿se distingue quién habla sin las acotaciones?"""
    proy = _p(args)
    d = proy.raiz / ".telar" / "voces"
    d.mkdir(parents=True, exist_ok=True)
    if args.accion == "preparar":
        lineas = []
        for sid in args.escenas:
            delta = leer_json(proy.ruta(sid, "delta") if proy.ruta(sid, "delta").exists() else proy.ruta(sid, "delta_pendiente"))
            lineas += [(x["quien"], x["linea"]) for x in delta.get("dialogos", [])]
        if len({q for q, _ in lineas}) < 2:
            raise ErrorTelar("Hacen falta diálogos atribuidos («dialogos» en el delta) de al menos dos personajes.")
        random.Random(7).shuffle(lineas)
        escribir_json(d / "clave.json", [q for q, _ in lineas])
        escribir_json(d / "prueba.json", {"personajes": sorted({q for q, _ in lineas}), "lineas": [l for _, l in lineas]})
        print(f"Prueba preparada en {d / 'prueba.json'} ({len(lineas)} líneas). Un agente sin acceso a la clave debe escribir {d / 'respuestas.json'} (lista de ids).")
    else:
        clave, resp = leer_json(d / "clave.json"), leer_json(d / "respuestas.json")
        if len(clave) != len(resp):
            raise ErrorTelar("El número de respuestas no coincide con el de líneas.")
        ok = sum(1 for a, b in zip(clave, resp) if a == b)
        azar = 1 / len(set(clave))
        print(f"Aciertos: {ok}/{len(clave)} ({ok / len(clave):.0%}); por azar sería {azar:.0%}.")
        return 0 if ok / len(clave) >= max(0.6, azar + 0.25) else 1


def cmd_importar(args):
    proy = _p(args)
    doc = importar_supernarrative(args.db)
    destino = proy.raiz / "canon" / "10-importado-supernarrative.json"
    if args.aprobado:
        escribir_json(destino, doc)
        reconstruir(proy)
        print(f"Importadas {len(doc['ops'])} operaciones en {destino}.")
    else:
        tipos = {}
        for op in doc["ops"]:
            tipos[op["tipo"]] = tipos.get(op["tipo"], 0) + 1
        print("Se importaría: " + ", ".join(f"{n} {t}" for t, n in tipos.items()) + ". Repite con --aprobado para escribirlo.")


def cmd_exportar(args):
    proy = _p(args)
    partes, cap = [f"# {proy.cfg.get('nombre') or 'Manuscrito'}\n"], None
    for sid in proy.escenas_aprobadas(args.libro):
        c = proy.contrato(sid)
        if c.get("capitulo") != cap:
            cap = c.get("capitulo")
            partes.append(f"\n## Capítulo {cap}\n")
        else:
            partes.append("\n* * *\n")
        partes.append(proy.texto(sid, pendiente=False).strip() + "\n")
    salida = "\n".join(partes)
    if args.salida:
        Path(args.salida).write_text(salida, "utf-8")
        print(f"Manuscrito exportado a {args.salida} ({len(salida.split())} palabras).")
    else:
        print(salida)


def main(argv=None):
    ap = argparse.ArgumentParser(prog="telar", description="Telar: memoria, disciplina y edición para escribir novelas con IA.")
    ap.add_argument("--version", action="version", version=__version__)
    ap.add_argument("-p", "--proyecto", help="Carpeta del proyecto (por defecto, la actual o TELAR_PROYECTO)")
    sub = ap.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("nuevo", help="Crear un proyecto")
    s.add_argument("ruta"); s.add_argument("--nombre"); s.add_argument("--idioma", default="es")
    s.add_argument("--serie", help="Nombre de la serie, si esta obra comparte mundo con otros proyectos")
    s.add_argument("--sin-git", dest="git", action="store_false"); s.set_defaults(f=cmd_nuevo)

    s = sub.add_parser("activar", help="Marcar la novela en la que se trabaja y aislarla de las demás")
    s.add_argument("ruta", nargs="?"); s.add_argument("--ninguna", action="store_true"); s.set_defaults(f=cmd_activar)
    sub.add_parser("contagio", help="Comparar esta novela con las demás: nombres, frases y estilo").set_defaults(f=cmd_contagio)
    sub.add_parser("reconstruir", help="Regenerar la base desde los archivos").set_defaults(f=cmd_reconstruir)

    s = sub.add_parser("contexto", help="Compilar el paquete de contexto de una escena")
    s.add_argument("escena"); s.add_argument("--json", action="store_true"); s.add_argument("--silencio", action="store_true")
    s.set_defaults(f=cmd_contexto)

    for nombre, f, ayuda in (("verificar", cmd_verificar, "Validar el borrador y su delta contra el canon"),
                             ("diff", cmd_diff, "Mostrar al autor los cambios de canon, por riesgo")):
        s = sub.add_parser(nombre, help=ayuda); s.add_argument("escena"); s.add_argument("--json", action="store_true"); s.set_defaults(f=f)

    s = sub.add_parser("commit", help="Aprobar una escena y aplicar su delta al canon")
    s.add_argument("escena"); s.add_argument("--aprobado", action="store_true", help="El autor ha visto el diff y lo aprueba")
    s.set_defaults(f=cmd_commit)

    s = sub.add_parser("reverificar", help="Volver a validar todas las escenas aprobadas, en orden")
    s.add_argument("--todo", action="store_true", help="Incluir también los hallazgos importantes"); s.set_defaults(f=cmd_reverificar)

    s = sub.add_parser("consultar", help="Preguntar al canon")
    s.add_argument("que", choices=["estado", "sabe", "quien-sabe", "hilos", "pistas", "buscar", "tiempo", "relacion", "hecho", "entidades"])
    s.add_argument("argumento", nargs="*"); s.add_argument("--en", help="Estado justo antes de esta escena")
    s.add_argument("--t", type=float, help="Tiempo de historia"); s.set_defaults(f=cmd_consultar)

    s = sub.add_parser("impacto", help="Qué escenas dependen de un hecho"); s.add_argument("hecho"); s.set_defaults(f=cmd_impacto)
    s = sub.add_parser("auditar", help="Auditoría de promesas, reparto, ritmo y estilo"); s.add_argument("--libro", type=int); s.set_defaults(f=cmd_auditar)
    s = sub.add_parser("deuda", help="Promesas abiertas al cerrar un libro"); s.add_argument("libro", type=int); s.set_defaults(f=cmd_deuda)
    s = sub.add_parser("congelar", help="Declarar publicado un libro (irreversible)")
    s.add_argument("libro", type=int); s.add_argument("--aprobado", action="store_true"); s.set_defaults(f=cmd_congelar)
    s = sub.add_parser("estilo", help="Medir un texto"); s.add_argument("archivo"); s.set_defaults(f=cmd_estilo)
    s = sub.add_parser("voces", help="Prueba ciega de voz")
    s.add_argument("accion", choices=["preparar", "puntuar"]); s.add_argument("escenas", nargs="*"); s.set_defaults(f=cmd_voces)
    s = sub.add_parser("importar", help="Importar una base de SuperNarrative como canon base")
    s.add_argument("db"); s.add_argument("--aprobado", action="store_true"); s.set_defaults(f=cmd_importar)
    s = sub.add_parser("exportar", help="Unir el manuscrito aprobado")
    s.add_argument("--libro", type=int); s.add_argument("--salida"); s.set_defaults(f=cmd_exportar)

    args = ap.parse_args(argv)
    try:
        return args.f(args) or 0
    except ErrorTelar as e:
        print(f"telar: {e}", file=sys.stderr)
        return 3


if __name__ == "__main__":
    sys.exit(main())
