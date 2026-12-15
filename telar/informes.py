"""Informes para el autor: diff de canon por riesgo, auditoría, impacto de un cambio, deuda de promesas."""

import json
from collections import Counter

from . import texto as tx
from .canon import T_INF, T_SIEMPRE, es_tipado, modo_de
from .proyecto import huella, orden_de

ROTULO = {"bloqueante": "BLOQUEANTE", "importante": "Importante", "nota": "Nota"}


def _cita(op):
    return f" — «{op['cita']}»" if op.get("cita") else ""


def describir_op(canon, op, locales=None):
    t = op["tipo"]
    n = canon.nombre
    if t == "hecho":
        modo, dicho = modo_de(op)
        prefijo = "" if modo == "narrador" else (f"[dicho por {n(dicho)}] " if modo == "personaje" else
                                                 f"[piensa {n(dicho)}] " if modo == "pensamiento" else f"[{modo}] ")
        if es_tipado(op):
            return f"{prefijo}{n(op['sujeto'])} · {op['atributo']} = {op['valor']}"
        return f"{prefijo}{n(op['sujeto'])}: {op['valor']}"
    if t == "evento":
        return f"Evento: {op['descripcion']} (participan: {', '.join(n(x) for x in op.get('participantes', [])) or '—'})"
    if t == "conocimiento":
        quien = "El lector" if op["quien"] == "lector" else n(op["quien"])
        h = canon.hecho(op["hecho"]) if not op["hecho"].startswith("@") else None
        local = (locales or {}).get(op["hecho"])
        if local:
            que = local.get("descripcion") or str(local.get("valor"))
        else:
            que = (f"{n(h['sujeto'])} · {h['atributo']}: {h['valor']}" if h and h["clase"] == "tipado" else h["valor"]) if h else op["hecho"]
        extra = f" (cree: {op['detalle']})" if op.get("detalle") else ""
        via = f", por {n(op['fuente'])}" if op.get("fuente") else ""
        return f"{quien} → {op.get('nivel', 'sabe')}: «{que}»{extra}{via}"
    if t == "relacion":
        previa = canon.relacion(canon.resolver(op["de"]) or op["de"], canon.resolver(op["a"]) or op["a"])
        antes = (previa or {}).get("dim", {})
        dims = ", ".join(f"{k} {antes[k]:g} → {v:g}" if k in antes else f"{k} {v:g}" for k, v in op.get("dim", {}).items())
        return f"Relación {n(op['de'])} → {n(op['a'])}: {dims} {op.get('nota') or ''}".strip()
    if t == "hilo":
        return f"Hilo nuevo o actualizado «{op.get('nombre', op['id'])}» ({op.get('escala', 'libro')})"
    if t == "movimiento":
        return f"Hilo «{op['hilo']}» · {op['mov']}: {op.get('descripcion') or ''}"
    if t == "pista":
        return f"Pista {'falsa ' if op.get('clase_pista') == 'falsa' else ''}(sutileza {op.get('sutileza', 5)}): {op['descripcion']}"
    if t in ("refuerzo", "cosecha"):
        return f"{t.capitalize()} de la pista «{op['pista']}»"
    if t == "entidad":
        return f"Entidad nueva o actualizada: {op.get('nombre', op['id'])} ({op.get('clase_entidad', 'personaje')})"
    if t == "retira":
        return f"Se retira el hecho «{op['hecho']}»: {op.get('motivo', '')}"
    if t == "fusiona":
        return f"Se fusiona «{op['de']}» en «{op['en']}»"
    if t == "resumen":
        return f"Resumen de {op['nivel']} {op.get('clave', '')}"
    return f"{t}: {json.dumps({k: v for k, v in op.items() if k != 'tipo'}, ensure_ascii=False)[:160]}"


def es_estructural(op):
    t = op["tipo"]
    if t in ("evento", "conocimiento", "movimiento", "hilo", "pista", "cosecha", "retira", "fusiona", "relacion"):
        return True
    if t == "hecho":
        return op.get("peso") == "estructural" or op.get("atributo") in ("vital",) or op.get("contradice") or modo_de(op)[0] != "narrador"
    return False


def diff(canon, contrato, delta, informe):
    """Diff de canon ordenado por riesgo: primero lo que choca, luego lo estructural, al final lo ambiental."""
    ops = delta.get("ops", [])
    locales = {"@" + o["ref"]: o for o in ops if o.get("ref")}
    con_hallazgo = {}
    for h in informe:
        if "op" in h:
            con_hallazgo.setdefault(h["op"], []).append(h)
    sueltos = [h for h in informe.ordenado() if "op" not in h]
    out = [f"# Cambios de canon propuestos por {contrato['id']}", ""]
    if delta.get("resumen"):
        out += [f"> {delta['resumen']}", ""]
    nb = len(informe.bloqueantes())
    out.append(f"**{len(ops)} operaciones · {nb} bloqueantes · "
               f"{sum(1 for h in informe if h['grav'] == 'importante')} importantes · {sum(1 for h in informe if h['grav'] == 'nota')} notas**")
    out.append("")

    if con_hallazgo or [h for h in sueltos if h["grav"] != "nota"]:
        out.append("## 1. Requiere tu atención")
        out.append("")
        for i in sorted(con_hallazgo):
            out.append(f"- **{describir_op(canon, ops[i], locales)}**{_cita(ops[i])}")
            for h in con_hallazgo[i]:
                out.append(f"  - {ROTULO[h['grav']]} · {h['mensaje']}" + (f" Canon: «{h['evidencia']}»" if h.get("evidencia") else ""))
        for h in sueltos:
            if h["grav"] != "nota":
                out.append(f"- {ROTULO[h['grav']]} · {h['mensaje']}" + (f" — «{h['cita']}»" if h.get("cita") else ""))
        out.append("")

    estructurales = [(i, o) for i, o in enumerate(ops) if es_estructural(o) and i not in con_hallazgo]
    ambientales = [(i, o) for i, o in enumerate(ops) if not es_estructural(o) and i not in con_hallazgo]
    if estructurales:
        out += ["## 2. Cambios estructurales", ""]
        for i, o in estructurales:
            cierre = ""
            if o["tipo"] == "hecho" and es_tipado(o) and modo_de(o)[0] == "narrador":
                previo = canon.vigente(o["sujeto"], o["atributo"], o.get("desde", contrato["t"]))
                if previo and previo["valor"] != str(o["valor"]):
                    cierre = f" (antes: {previo['valor']})"
            out.append(f"- {describir_op(canon, o, locales)}{cierre}{_cita(o)}")
        out.append("")
    if ambientales:
        out += [f"## 3. Detalle ambiental ({len(ambientales)})", ""]
        for i, o in ambientales:
            out.append(f"- {describir_op(canon, o, locales)}{_cita(o)}")
        out.append("")
    notas = [h for h in sueltos if h["grav"] == "nota"]
    if notas:
        out += ["## Notas", ""] + [f"- {h['mensaje']}" for h in notas] + [""]
    usa = delta.get("usa", [])
    if usa:
        out += ["## Lo que la escena da por sabido o usa", ""]
        for u in usa:
            if u["tipo"] == "conocimiento":
                out.append(f"- {canon.nombre(u['quien'])} actúa sabiendo `{u['hecho']}`{_cita(u)}")
            elif u["tipo"] == "objeto":
                out.append(f"- {canon.nombre(u['quien'])} usa {canon.nombre(u['objeto'])}{_cita(u)}")
            else:
                out.append(f"- Regla `{u.get('regla')}`" + (" (coste pagado)" if u.get("coste_pagado") else "") + _cita(u))
        out.append("")
    return "\n".join(out)


def informe_md(informe, titulo):
    out = [f"# {titulo}", ""]
    if not informe:
        return "\n".join(out + ["Sin hallazgos.", ""])
    for grav in ("bloqueante", "importante", "nota"):
        hs = [h for h in informe if h["grav"] == grav]
        if not hs:
            continue
        out += [f"## {ROTULO[grav]} ({len(hs)})", ""]
        for h in hs:
            l = f"- `{h['codigo']}` {h['mensaje']}"
            if h.get("cita"):
                l += f"\n  - en el texto: «{h['cita']}»"
            if h.get("evidencia"):
                l += f"\n  - en el canon: «{h['evidencia']}»"
            out.append(l)
        out.append("")
    return "\n".join(out)


# ------------------------------------------------------------------ impacto
def impacto(canon, hid):
    h = canon.hecho(hid)
    if not h:
        return None
    return {
        "hecho": dict(h),
        "lo_establece": h["escena"],
        "lo_usaron": [r["escena"] for r in canon.q(
            "SELECT d.escena FROM dependencias d JOIN escenas e ON e.id=d.escena WHERE d.hecho=? ORDER BY e.orden", hid)],
        "lo_saben": [dict(r) for r in canon.q("SELECT quien, nivel, escena FROM conocimiento WHERE hecho=? ORDER BY orden", hid)],
        "lo_contradicen": [r["id"] for r in canon.q("SELECT id FROM hechos WHERE contradice=?", hid)],
        "efectos": [r["evento"] for r in canon.q("SELECT evento FROM evento_causa WHERE causa=?", hid)],
        "actuan_sabiendolo": [r["escena"] for r in canon.q("SELECT escena FROM usos WHERE tipo='conocimiento' AND datos LIKE ?", f'%"{hid}"%')],
    }


def impacto_md(canon, datos):
    h = datos["hecho"]
    desc = f"{canon.nombre(h['sujeto'])} · {h['atributo']}: {h['valor']}" if h["clase"] == "tipado" else h["valor"]
    out = [f"# Impacto de cambiar `{h['id']}`", "", f"> {desc}", "",
           f"- Lo establece: {datos['lo_establece'] or 'canon base'}" + (f" — «{h['cita']}»" if h["cita"] else "")]
    afectadas = sorted(set(datos["lo_usaron"]) | set(datos["actuan_sabiendolo"]) | {k["escena"] for k in datos["lo_saben"] if k["escena"]},
                       key=orden_de)
    afectadas = [e for e in afectadas if e != datos["lo_establece"]]
    out.append(f"- Escenas que hay que revisar ({len(afectadas)}): {', '.join(afectadas) or 'ninguna'}")
    if datos["lo_usaron"]:
        out.append(f"  - lo tenían en el contexto al escribirse: {', '.join(datos['lo_usaron'])}")
    if datos["actuan_sabiendolo"]:
        out.append(f"  - alguien actúa sabiéndolo: {', '.join(datos['actuan_sabiendolo'])}")
    if datos["lo_saben"]:
        out.append("- Conocimiento que depende de él: " + "; ".join(
            f"{'lector' if k['quien'] == 'lector' else canon.nombre(k['quien'])} ({k['nivel']}, {k['escena'] or 'base'})" for k in datos["lo_saben"]))
    if datos["lo_contradicen"]:
        out.append(f"- Mentiras o creencias que lo contradicen: {', '.join(datos['lo_contradicen'])}")
    if datos["efectos"]:
        out.append(f"- Eventos causados por él: {', '.join(datos['efectos'])}")
    return "\n".join(out) + "\n"


# ----------------------------------------------------------------- auditoría
def deuda(canon, libro):
    """Hilos que seguirían abiertos al cerrar el libro. Cada uno necesita una resolución viable escrita."""
    limite = (libro + 1) * 100000
    pendientes = []
    for h in canon.q("SELECT * FROM hilos WHERE estado NOT IN ('resuelto','abandonado','planeado') AND abierto_orden<?", limite):
        problema = None
        if h["escala"] != "serie":
            problema = "es un hilo de este libro y sigue abierto"
        elif not (h["resolucion_viable"] or "").strip():
            problema = "es un hilo de serie sin resolución viable escrita"
        pendientes.append({"hilo": h["id"], "nombre": h["nombre"], "escala": h["escala"], "estado": h["estado"], "problema": problema})
    pistas = [dict(p) for p in canon.q(
        "SELECT p.id, p.descripcion, p.escena, h.escala FROM pistas p LEFT JOIN hilos h ON h.id=p.hilo "
        "WHERE p.estado!='cosechada' AND p.tipo='verdadera' AND p.orden<? AND COALESCE(h.escala,'libro')!='serie'", limite)]
    return pendientes, pistas


def auditar(canon, proyecto, libro=None):
    """Auditoría global: promesas, reparto, ritmo, engaños en pie y deriva de estilo."""
    umb = proyecto.cfg["umbrales"]
    out = ["# Auditoría" + (f" del libro {libro}" if libro else ""), ""]
    cond, args = ("WHERE libro=?", (libro,)) if libro else ("", ())
    escenas = canon.q(f"SELECT * FROM escenas {cond} ORDER BY orden", *args)
    if not escenas:
        return "\n".join(out + ["No hay escenas aprobadas.", ""])
    ultimo = escenas[-1]["orden"]
    palabras = sum(e["palabras"] or 0 for e in escenas)
    out += [f"{len(escenas)} escenas · {palabras} palabras · última: {escenas[-1]['id']}", ""]

    out += ["## Hilos y promesas", ""]
    for h in canon.q("SELECT * FROM hilos ORDER BY (estado='resuelto'), intensidad DESC"):
        l = f"- {h['nombre']} [{h['escala']}] — {h['estado']}"
        if h["estado"] not in ("resuelto", "abandonado", "planeado"):
            if h["limite_orden"] is not None and h["limite_orden"] <= ultimo:
                l += " — **VENCIDO**"
            if h["ultimo_orden"] is not None and ultimo - h["ultimo_orden"] >= umb["hilo_sin_tocar"] and ultimo // 100000 == h["ultimo_orden"] // 100000:
                l += f" — sin tocar hace {ultimo - h['ultimo_orden']} escenas"
            for dep in canon.q("SELECT x.nombre, x.estado, d.estado_requerido FROM hilo_dep d JOIN hilos x ON x.id=d.requiere WHERE d.hilo=?", h["id"]):
                l += f" — espera a «{dep['nombre']}» ({dep['estado']})"
        out.append(l)
    sin_cosecha = canon.q("SELECT * FROM pistas WHERE estado!='cosechada' ORDER BY orden")
    if sin_cosecha:
        out += ["", "### Siembras sin cosechar", ""]
        for p in sin_cosecha:
            viejo = " — **sin reforzar hace mucho**" if ultimo - p["ultimo_orden"] >= umb["pista_sin_refuerzo"] and p["tipo"] == "verdadera" else ""
            out.append(f"- {'(falsa) ' if p['tipo'] == 'falsa' else ''}{p['descripcion']} ({p['escena']}, sutileza {p['sutileza']}){viejo}")
    giros = canon.q("SELECT h.nombre, h.siembras_requeridas r, (SELECT COUNT(*) FROM pistas p WHERE p.hilo=h.id AND p.tipo='verdadera') n "
                    "FROM hilos h WHERE h.siembras_requeridas>0 AND h.estado NOT IN ('resuelto','abandonado')")
    faltan = [g for g in giros if g["n"] < g["r"]]
    if faltan:
        out += ["", "### Giros que aún no tienen siembras suficientes", ""]
        out += [f"- {g['nombre']}: {g['n']} de {g['r']}" for g in faltan]

    out += ["", "## Engaños en pie", ""]
    engaños = canon.q(
        "SELECT k.quien, k.detalle, h.sujeto, h.atributo, h.valor, h.clase FROM conocimiento k JOIN hechos h ON h.id=k.hecho "
        "WHERE k.nivel='cree_falso' AND k.n=(SELECT n FROM conocimiento k2 WHERE k2.quien=k.quien AND k2.hecho=k.hecho ORDER BY k2.t DESC, k2.orden DESC, k2.n DESC LIMIT 1)")
    for k in engaños:
        verdad = f"{canon.nombre(k['sujeto'])} · {k['atributo']}: {k['valor']}" if k["clase"] == "tipado" else k["valor"]
        out.append(f"- {'El lector' if k['quien'] == 'lector' else canon.nombre(k['quien'])} cree que {k['detalle'] or '…'} — la verdad: {verdad}")
    for m in canon.q("SELECT m.*, v.valor verdad FROM hechos m JOIN hechos v ON v.id=m.contradice WHERE m.modo='personaje' AND m.estado!='retirado'"):
        out.append(f"- Mentira de {canon.nombre(m['dicho_por'])} ({m['escena']}): «{m['valor']}» — la verdad: {m['verdad']}")
    if not engaños and out[-1] == "":
        out.append("- Ninguno registrado.")

    out += ["", "## Reparto", ""]
    for p in canon.q("SELECT id, nombre, importancia FROM entidades WHERE tipo='personaje' AND importancia>=2 AND fusionada_en IS NULL ORDER BY importancia DESC"):
        f = canon.q1("SELECT MAX(e.orden) o, COUNT(*) n FROM presencia pr JOIN escenas e ON e.id=pr.escena WHERE pr.entidad=?", p["id"])
        vital = canon.vigente(p["id"], "vital", T_INF / 2)
        if vital and vital["valor"] == "muerto":
            continue
        if not f["n"]:
            out.append(f"- {p['nombre']}: todavía no ha aparecido")
        elif ultimo - f["o"] >= umb["personaje_ausente"] and ultimo // 100000 == f["o"] // 100000:
            out.append(f"- {p['nombre']}: ausente hace {ultimo - f['o']} escenas ({f['n']} apariciones)")
        else:
            out.append(f"- {p['nombre']}: {f['n']} apariciones")

    out += ["", "## Ritmo", ""]
    tensiones = [(e["id"], e["tension"]) for e in escenas if e["tension"] is not None]
    if tensiones:
        out.append("```")
        for sid, tn in tensiones[-40:]:
            out.append(f"{sid}  {'█' * int(tn)}{'·' * (10 - int(tn))} {tn}")
        out.append("```")
        ult = [tn for _, tn in tensiones[-6:]]
        if len(ult) >= 5 and max(ult) - min(ult) <= 1:
            out.append(f"- Tensión plana en las últimas {len(ult)} escenas (entre {min(ult)} y {max(ult)}). Falta un pico o un valle deliberado.")
        if len(ult) >= 4 and min(ult) >= 8:
            out.append("- Tensión máxima sostenida: sin un respiro el lector se agota y deja de sentirla.")
    tipos = [e["tipo"] for e in escenas if e["tipo"]]
    for i in range(len(tipos) - 2):
        if tipos[i] == tipos[i + 1] == tipos[i + 2]:
            out.append(f"- Tres escenas seguidas de tipo «{tipos[i]}» a partir de {escenas[i]['id']}.")
            break
    ganchos = Counter(e["gancho"] for e in escenas if e["gancho"])
    if ganchos:
        out.append("- Finales de escena: " + ", ".join(f"{g} ×{n}" for g, n in ganchos.most_common()))
        g, n = ganchos.most_common(1)[0]
        if len(escenas) >= 6 and n / sum(ganchos.values()) > 0.6 and g != "ninguno":
            out.append(f"  - Más del 60 % terminan con «{g}»: el recurso deja de funcionar por repetición.")
    pagos = canon.q1("SELECT MAX(orden) o FROM movimientos WHERE tipo IN ('revelar','resolver')")
    if pagos["o"] is not None and ultimo - pagos["o"] >= 12:
        out.append(f"- Hace {ultimo - pagos['o']} escenas que no se paga ninguna promesa (revelar o resolver).")

    lecturas = canon.q("SELECT escena, datos FROM lecturas ORDER BY escena")
    if lecturas:
        out += ["", "## Lector en frío", ""]
        si = 0
        for l in lecturas:
            d = json.loads(l["datos"])
            si += 1 if d.get("pasaria_pagina") else 0
        out.append(f"- Pasaría la página en {si} de {len(lecturas)} escenas leídas.")
        ultima = json.loads(lecturas[-1]["datos"])
        if ultima.get("preguntas"):
            out.append("- Preguntas que tiene ahora: " + "; ".join(ultima["preguntas"][:6]))

    perfil = proyecto.perfil()
    if perfil.get("parametros"):
        out += ["", "## Deriva de estilo", ""]
        fuera = Counter()
        for e in escenas[-12:]:
            try:
                m = tx.metricas(proyecto.texto(e["id"], pendiente=False))
            except Exception:
                continue
            for k, v in perfil["parametros"].items():
                if k in m and isinstance(v, list) and not v[0] <= m[k] <= v[1]:
                    fuera[k] += 1
        if fuera:
            out += [f"- {k}: fuera del perfil en {n} de las últimas {min(12, len(escenas))} escenas" for k, n in fuera.items()]
        else:
            out.append("- Dentro del perfil.")
    return "\n".join(out) + "\n"


def sello_congelado(proyecto, libro):
    d = proyecto.dir_libro(libro)
    huellas = {}
    for sub in ("contratos", "escenas", "deltas"):
        for f in sorted((d / sub).glob("*")):
            huellas[str(f.relative_to(proyecto.raiz))] = huella(f)
    return {"libro": libro, "huellas": huellas}
