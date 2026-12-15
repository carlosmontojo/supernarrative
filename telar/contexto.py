"""Compilador de contexto: un paquete de tamaño fijo para escribir una escena.

La selección es determinista (quién está, dónde, cuándo, qué hilos toca) y
cada capa tiene su presupuesto. El paquete no crece con la serie. La parte
estable va primero para aprovechar la caché del modelo.
"""

import json

from . import texto as tx
from .canon import SABE, T_SIEMPRE
from .proyecto import orden_de

CARACTERES_POR_TOKEN = 3.6
CAMPOS_FICHA = ("rol", "deseo", "necesidad", "herida", "mentira", "miedo", "contradiccion", "valores", "voz",
                "gestos", "como_miente", "descripcion", "arco", "dentro")


class Paquete:
    def __init__(self, presupuesto):
        self.presupuesto = presupuesto
        self.secciones = []  # (titulo, cuerpo, es_prosa)
        self.hechos = set()
        self.entidades = set()

    def lista(self, titulo, lineas, capa, prosa=False):
        """Añade líneas hasta agotar el presupuesto de la capa; lo que sobra se cuenta, no se oculta."""
        tope = self.presupuesto.get(capa, 4000)
        cuerpo, usados, omitidas = [], 0, 0
        for l in lineas:
            if usados + len(l) + 1 > tope:
                omitidas += 1
                continue
            cuerpo.append(l)
            usados += len(l) + 1
        if omitidas:
            cuerpo.append(f"_(+{omitidas} entradas de menor prioridad omitidas por presupuesto; consulta el canon si las necesitas)_")
        if cuerpo:
            self.secciones.append((titulo, "\n".join(cuerpo), prosa))

    def prosa(self, titulo, texto, tope):
        if not texto:
            return
        if len(texto) > tope:  # se conserva el final, que es lo que hay que continuar
            texto = "[…]\n\n" + texto[-tope:].split("\n\n", 1)[-1]
        self.secciones.append((titulo, texto, True))

    def render(self):
        return "\n\n".join(f"## {t}\n\n{c}" for t, c, _ in self.secciones) + "\n"


def _hecho(p, h, canon, con_sujeto=False):
    p.hechos.add(h["id"])
    suj = f"{canon.nombre(h['sujeto'])} · " if con_sujeto else ""
    if h["clase"] == "tipado":
        return f"- {suj}{h['atributo']}: {h['valor']}  `{h['id']}`"
    return f"- {suj}{h['valor']}  `{h['id']}`"


def _describir(canon, h):
    if h["clase"] == "tipado":
        return f"{canon.nombre(h['sujeto'])} · {h['atributo']}: {h['valor']}"
    return h["valor"]


def compilar(canon, proyecto, contrato):
    cfg = proyecto.cfg
    pres = cfg["presupuesto"]
    umb = cfg["umbrales"]
    p = Paquete(pres)
    sid = contrato["id"]
    orden = orden_de(sid)
    t = contrato["t"]
    libro = contrato["libro"]
    presentes = list(dict.fromkeys(contrato.get("presentes", [])))
    pov = contrato.get("pov")
    perfil = proyecto.perfil()
    p.entidades.update(presentes)

    # ================= parte estable (cacheable) =============================
    reglas = canon.q("SELECT * FROM reglas_autor WHERE activa=1 ORDER BY prioridad DESC, id")
    p.lista("Reglas del autor", [f"- ({r['prioridad']}) {r['regla']}" for r in reglas], "reglas")

    estilo = []
    for clave in ("nombre", "descripcion", "persona", "tiempo", "distancia"):
        if perfil.get(clave):
            estilo.append(f"- {clave}: {perfil[clave]}")
    for clave, v in (perfil.get("parametros") or {}).items():
        estilo.append(f"- {clave}: entre {v[0]} y {v[1]}" if isinstance(v, list) else f"- {clave}: {v}")
    if perfil.get("negativa"):
        estilo.append("- Este estilo nunca hace: " + "; ".join(perfil["negativa"]))
    modo = contrato.get("estilo_modo")
    if modo and (perfil.get("modos") or {}).get(modo):
        estilo.append(f"- Modo de esta escena ({modo}): {perfil['modos'][modo]}")
    voz = (perfil.get("voces") or {}).get(pov)
    if voz:
        estilo.append(f"- Voz narrativa cuando el punto de vista es {canon.nombre(pov)}: {voz if isinstance(voz, str) else json.dumps(voz, ensure_ascii=False)}")
    p.lista("Estilo", estilo, "estilo")

    ejemplares = proyecto.ejemplares()
    if ejemplares:
        # Rotan con la escena para que el texto no herede siempre las mismas frases.
        k = contrato["num"] % len(ejemplares)
        rotados = ejemplares[k:] + ejemplares[:k]
        tope, cuerpo = pres["ejemplares"], []
        for nombre, ej in rotados:
            if sum(len(c) for c in cuerpo) + len(ej) > tope:
                continue
            cuerpo.append(ej)
        if cuerpo:
            p.secciones.append(("Pasajes ejemplares (el registro, no las frases: no los copies)", "\n\n* * *\n\n".join(cuerpo), True))

    resumen = []
    for r in canon.q("SELECT * FROM resumenes WHERE nivel='libro' AND libro<? ORDER BY libro", libro):
        resumen.append(f"**Libro {r['libro']}.** {r['texto']}")
    for r in canon.q("SELECT * FROM resumenes WHERE nivel IN ('acto','capitulo') AND libro=? AND orden<? ORDER BY orden", libro, orden):
        resumen.append(f"**{r['nivel'].capitalize()} {r['clave']}.** {r['texto']}")
    p.lista("Lo ocurrido hasta ahora", resumen[-40:], "resumenes")

    # ================= parte propia de la escena =============================
    c = [f"- Escena {sid} · capítulo {contrato.get('capitulo', '?')} · tiempo de historia t={t:g}" + (" (aproximado)" if contrato.get("t_incierto") else "")]
    if pov:
        c.append(f"- Punto de vista: {canon.nombre(pov)}")
    if contrato.get("lugar"):
        c.append(f"- Lugar: {canon.nombre(contrato['lugar'])}")
    if presentes:
        c.append("- Presentes: " + ", ".join(canon.nombre(e) for e in presentes))
    for clave, rotulo in (("modo", "Modo"), ("tipo", "Tipo de escena"), ("quiere", "Qué quiere el punto de vista"),
                          ("obstaculo", "Qué se lo impide"), ("giro", "Giro (qué valor cambia)"),
                          ("emocion_lector", "Emoción buscada en el lector"), ("gancho", "Cómo termina"),
                          ("palabras", "Extensión aproximada (palabras)"), ("notas", "Notas")):
        if contrato.get(clave) and not (clave == "modo" and contrato[clave] == "normal"):
            c.append(f"- {rotulo}: {contrato[clave]}")
    obligaciones = contrato.get("obligaciones", [])
    if obligaciones:
        c.append("- **Obligaciones duras** (lo demás es intención y admite libertad):")
        for ob in obligaciones:
            c.append("  - " + (ob.get("descripcion") or json.dumps(ob, ensure_ascii=False)))
    else:
        c.append("- Sin obligaciones duras: lo anterior es intención y admite libertad.")
    p.lista("Contrato de la escena", c, "contrato")

    # ---- presentes: ficha y estado en el instante t -------------------------
    lineas = []
    for e in presentes:
        ent = canon.entidad(e)
        if not ent:
            lineas.append(f"### {e}\n- (entidad nueva, sin canon previo)")
            continue
        alias = f" (alias: {', '.join(ent['alias'])})" if ent["alias"] else ""
        bloque = [f"### {ent['nombre']} `{e}`{alias}" + (" — punto de vista" if e == pov else "")]
        for campo in CAMPOS_FICHA:
            if ent["ficha"].get(campo):
                v = ent["ficha"][campo]
                bloque.append(f"- {campo}: {v if isinstance(v, str) else json.dumps(v, ensure_ascii=False)}")
        for campo, v in ent["ficha"].items():
            if campo not in CAMPOS_FICHA:
                bloque.append(f"- {campo}: {v if isinstance(v, str) else json.dumps(v, ensure_ascii=False)}")
        for h in canon.estado(e, t):
            if h["atributo"] == "nacimiento":
                try:
                    bloque.append(f"- edad: {int((t - float(h['valor'])) // cfg['dias_por_anio'])} años (calculada)")
                    p.hechos.add(h["id"])
                except ValueError:
                    pass
                continue
            if h["atributo"].startswith("ubicacion") and contrato.get("lugar") and h["valor"] != contrato["lugar"]:
                bloque.append(f"- último lugar conocido: {canon.nombre(h['valor'])}  `{h['id']}`")
                p.hechos.add(h["id"])
                continue
            bloque.append(_hecho(p, h, canon))
        for h in canon.libres(e, t)[:12]:
            if h["modo"] == "narrador" and h["clase"] != "evento":
                bloque.append(_hecho(p, h, canon))
        for h in canon.q("SELECT * FROM hechos WHERE atributo='portador' AND valor=? AND clase='tipado' AND estado!='retirado' "
                         "AND desde<=? AND (hasta IS NULL OR hasta>?)", e, t, t):
            obj = canon.entidad(h["sujeto"])
            desc = f" ({obj['ficha']['descripcion']})" if obj and obj["ficha"].get("descripcion") else ""
            bloque.append(f"- lleva: {canon.nombre(h['sujeto'])} `{h['sujeto']}`{desc}  `{h['id']}`")
            p.hechos.add(h["id"])
            p.entidades.add(h["sujeto"])
        lineas.append("\n".join(bloque))
    p.lista("Quién está en la escena (estado exacto en este momento)", lineas, "presentes")

    # ---- relaciones ---------------------------------------------------------
    lineas = []
    for a in presentes:
        for b in presentes:
            if a == b:
                continue
            r = canon.relacion(a, b, t)
            if not r:
                continue
            dims = ", ".join(f"{k} {v:+g}" for k, v in r["dim"].items())
            l = f"- {canon.nombre(a)} → {canon.nombre(b)}: {dims}"
            if r["publica"]:
                l += f" · hacia fuera: {r['publica']}"
            if r["privada"]:
                l += f" · en verdad: {r['privada']}"
            if r["nota"]:
                l += f" · último cambio ({r['escena'] or 'base'}): {r['nota']}"
            lineas.append(l)
            trato = canon.vigente(a, f"trato:{b}", t)
            if trato:
                lineas.append(f"  - {canon.nombre(a)} trata a {canon.nombre(b)} de {trato['valor']}")
                p.hechos.add(trato["id"])
    p.lista("Relaciones entre los presentes", lineas, "relaciones")

    # ---- conocimiento -------------------------------------------------------
    lineas = []
    lector = {k["hecho"]: k for k in canon.conocimiento_de("lector", orden=orden - 1) if k["nivel"] in SABE}
    sabido = {e: {k["hecho"]: k for k in canon.conocimiento_de(e, t=t)} for e in presentes}
    relevantes = {}  # hechos estructurales que alguien presente o el lector sabe
    for fuente in list(sabido.values()) + [lector]:
        for hid, k in fuente.items():
            if k["peso"] == "estructural" and k["nivel"] in SABE:
                relevantes[hid] = k
    for hid in contrato.get("no_revelar", []):
        h = canon.hecho(hid)
        if h:
            relevantes.setdefault(hid, h)
    for e in presentes:
        sabe, duda, falso, ignora = [], [], [], []
        for hid, k in sabido[e].items():
            if k["peso"] != "estructural" or k["clase"] == "evento" and k["orden"] < orden - 500:
                continue
            desc = _describir(canon, k)
            if k["nivel"] == "sabe":
                sabe.append(f"{desc} `{hid}`")
            elif k["nivel"] in ("sospecha", "parcial"):
                duda.append(f"{desc} ({k['nivel']}" + (f": {k['detalle']}" if k["detalle"] else "") + f") `{hid}`")
            elif k["nivel"] == "cree_falso":
                falso.append(f"cree que {k['detalle'] or '(otra cosa)'} — la verdad: {desc} `{hid}`")
            p.hechos.add(hid)
        for hid, k in relevantes.items():
            actual = sabido[e].get(hid)
            if not actual or actual["nivel"] not in SABE:
                h = canon.hecho(hid)
                # Solo secretos: los datos tipados de otros (oficio, salud, dónde están) son de dominio público.
                if h and (h["clase"] != "tipado" or hid in contrato.get("no_revelar", [])):
                    ignora.append(f"{_describir(canon, h)} `{hid}`")
                    p.hechos.add(hid)
        bloque = [f"### {canon.nombre(e)}"]
        if sabe:
            bloque.append("- Sabe: " + " · ".join(sabe[:14]))
        if duda:
            bloque.append("- Sospecha o sabe a medias: " + " · ".join(duda[:8]))
        if falso:
            bloque.append("- Está equivocado: " + " · ".join(falso[:8]))
        if ignora:
            bloque.append("- **NO sabe** (no puede actuar ni hablar como si lo supiera): " + " · ".join(ignora[:12]))
        if len(bloque) > 1:
            lineas.append("\n".join(bloque))
    if pov:
        ironia = [f"{_describir(canon, canon.hecho(hid))} `{hid}`" for hid in lector
                  if lector[hid]["peso"] == "estructural" and (hid not in sabido.get(pov, {}) or sabido[pov][hid]["nivel"] not in SABE)
                  and canon.hecho(hid)["sujeto"] != pov]
        if ironia:
            lineas.append("### Ironía dramática\n- El lector sabe y " + canon.nombre(pov) + " no: " + " · ".join(ironia[:8]))
    oculto = []
    for hid, k in relevantes.items():
        if hid not in lector:
            h = canon.hecho(hid)
            if h["clase"] == "tipado" and hid not in contrato.get("no_revelar", []):
                continue
            oculto.append(f"{_describir(canon, h)} `{hid}`" + (" — **prohibido revelarlo en esta escena**" if hid in contrato.get("no_revelar", []) else ""))
            p.hechos.add(hid)
    if oculto:
        lineas.append("### El lector todavía NO sabe\n- " + "\n- ".join(oculto[:10]))
    p.lista("Quién sabe qué", lineas, "conocimiento")

    # ---- hilos y pistas -----------------------------------------------------
    lineas = []
    del_contrato = contrato.get("hilos", [])
    abiertos = {h["id"]: h for h in canon.q("SELECT * FROM hilos WHERE estado NOT IN ('resuelto','abandonado') ORDER BY (estado='planeado'), intensidad DESC")}
    orden_hilos = [h for h in del_contrato if canon.q1("SELECT 1 FROM hilos WHERE id=?", h)] + [h for h in abiertos if h not in del_contrato]
    escenas_restantes = lambda lim: lim - orden
    for hid in orden_hilos:
        h = canon.q1("SELECT * FROM hilos WHERE id=?", hid)
        marca = "**(de esta escena)** " if hid in del_contrato else ""
        l = f"- {marca}{h['nombre']} [{h['tipo']}, {h['escala']}, {h['estado']}] `{hid}`"
        if h["descripcion"]:
            l += f": {h['descripcion']}"
        if h["limite_orden"] is not None and h["estado"] != "resuelto":
            falta = escenas_restantes(h["limite_orden"])
            if falta < 0:
                l += " — **VENCIDO: tenía que estar resuelto ya**"
            elif falta == 0:
                l += " — **tiene que quedar resuelto en esta escena**"
            elif falta <= 5 and h["limite_orden"] // 100000 == libro:
                l += f" — vence en {falta} escena{'s' if falta != 1 else ''}"
        if h["ultimo_orden"] is not None and h["ultimo_orden"] // 100000 == libro and orden - h["ultimo_orden"] >= umb["hilo_sin_tocar"]:
            l += f" — sin tocar desde hace {orden - h['ultimo_orden']} escenas"
        lineas.append(l)
        if hid in del_contrato:
            for mv in reversed(canon.q("SELECT * FROM movimientos WHERE hilo=? ORDER BY orden DESC, n DESC LIMIT 3", hid)):
                lineas.append(f"  - {mv['escena']} · {mv['tipo']}: {mv['descripcion'] or ''}")
            for dep in canon.q("SELECT d.*, x.nombre, x.estado FROM hilo_dep d JOIN hilos x ON x.id=d.requiere WHERE d.hilo=?", hid):
                lineas.append(f"  - depende de «{dep['nombre']}» ({dep['estado']}; debe estar {dep['estado_requerido']} antes de revelar o resolver)")
            for pi in canon.q("SELECT * FROM pistas WHERE hilo=? AND estado!='cosechada' ORDER BY orden", hid):
                clase = "pista falsa" if pi["tipo"] == "falsa" else "pista"
                lineas.append(f"  - {clase} `{pi['id']}` (sutileza {pi['sutileza']}, {pi['escena']}): {pi['descripcion']}")
    viejas = canon.q("SELECT * FROM pistas WHERE estado IN ('activa','reforzada') AND tipo='verdadera' AND ?-ultimo_orden>=? ORDER BY ultimo_orden LIMIT 5",
                     orden, umb["pista_sin_refuerzo"])
    for pi in viejas:
        lineas.append(f"- Pista sin reforzar desde {pi['escena']}: {pi['descripcion']} `{pi['id']}`")
    p.lista("Hilos y promesas al lector", lineas, "hilos")

    # ---- lugar y mundo ------------------------------------------------------
    lineas = []
    lugar = contrato.get("lugar")
    if lugar:
        ent = canon.entidad(lugar)
        p.entidades.add(lugar)
        if ent:
            lineas.append(f"### {ent['nombre']} `{lugar}`")
            for k, v in ent["ficha"].items():
                lineas.append(f"- {k}: {canon.nombre(v) if k == 'dentro' else v}")
            for h in list(canon.estado(lugar, t)) + list(canon.libres(lugar, t)[:8]):
                lineas.append(_hecho(p, h, canon))
            for d in canon.q("SELECT * FROM distancias WHERE a=? OR b=?", lugar, lugar):
                otro = d["b"] if d["a"] == lugar else d["a"]
                lineas.append(f"- a {canon.nombre(otro)}: {d['dias']:g} días ({d['modo']})")
    for rid in contrato.get("reglas", []):
        r = canon.q1("SELECT * FROM reglas_mundo WHERE id=?", rid)
        if r:
            lineas.append(f"### Regla del mundo: {r['nombre']} `{rid}`\n- {r['descripcion'] or ''}\n- coste: {r['coste'] or 'ninguno'}\n- límite: {r['limite'] or 'no consta'}")
    p.lista("Lugar y reglas del mundo", lineas, "mundo")

    # ---- ecos y búsqueda ----------------------------------------------------
    lineas = []
    for hid in contrato.get("ecos", []):
        h = canon.hecho(hid)
        if h and h["cita"]:
            lineas.append(f"- ({h['escena']}) «{h['cita']}»  `{hid}`")
            p.hechos.add(hid)
    p.lista("Pasajes anteriores a los que hacer eco (cita literal)", lineas, "ecos")
    lineas = []
    for consulta in contrato.get("buscar", []):
        for f in canon.buscar(consulta, 3):
            lineas.append(f"- [{consulta}] ({f['escena']}) {f['texto'][:500]}")
    p.lista("Lo que el manuscrito ya dice sobre…", lineas, "busqueda")

    # ---- continuidad inmediata ---------------------------------------------
    recientes = canon.q("SELECT id, pov, resumen FROM escenas WHERE orden<? ORDER BY orden DESC LIMIT 8", orden)
    if recientes:
        p.lista("Últimas escenas (resumen)", [f"- {r['id']}: {r['resumen'] or '(sin resumen)'}" for r in reversed(recientes)], "resumenes")
    textos = []
    for r in recientes[:5]:
        try:
            textos.append(proyecto.texto(r["id"], pendiente=False))
        except Exception:
            pass
    nombres = [canon.nombre(e) for e in presentes]
    p.lista("Lista de desgaste (evítalo: ya está muy usado)", [f"- {d}" for d in tx.desgaste(textos, nombres)], "desgaste")

    otras = canon.q("SELECT id, nombre, tipo FROM entidades WHERE fusionada_en IS NULL AND importancia>=1 ORDER BY importancia DESC, id LIMIT 80")
    p.lista("Índice de entidades del canon (id · nombre)", [", ".join(f"`{o['id']}` {o['nombre']}" for o in otras)], "mundo")

    usado = sum(len(c) + len(t) + 8 for t, c, _ in p.secciones)
    libre = max(2000, min(pres["continuidad"], pres["total"] - usado - 500))
    anterior = recientes[0] if recientes else None
    mismo_pov = next((r for r in recientes if r["pov"] == pov and (not anterior or r["id"] != anterior["id"])), None) if pov else None
    if mismo_pov:
        p.prosa(f"Última escena con el mismo punto de vista ({mismo_pov['id']})", proyecto.texto(mismo_pov["id"], pendiente=False), libre // 3)
        libre -= min(libre // 3, len(p.secciones[-1][1]))
    if anterior:
        p.prosa(f"Escena anterior ({anterior['id']}): continúa desde aquí", proyecto.texto(anterior["id"], pendiente=False), libre)

    md = f"# Contexto para escribir {sid}\n\n" + p.render()
    total = sum(len(c) for _, c, _ in p.secciones) or 1
    prosa = sum(len(c) for _, c, es in p.secciones if es)
    meta = {
        "escena": sid,
        "hechos": sorted(p.hechos),
        "entidades": sorted(e for e in p.entidades if e),
        "caracteres": len(md),
        "tokens_aprox": int(len(md) / CARACTERES_POR_TOKEN),
        "prosa_ratio": round(prosa / total, 2),
        "secciones": {t: len(c) for t, c, _ in p.secciones},
    }
    return md, meta
