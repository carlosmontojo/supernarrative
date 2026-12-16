"""Validadores exactos: lo que comprueba el código y no el modelo.

Reciben el canon tal como estaba antes de la escena, el contrato, el delta
propuesto y el texto. Devuelven hallazgos con gravedad:

    bloqueante  contradice el canon o no tiene evidencia: impide el commit
    importante  debilita o incumple algo acordado
    nota        aviso
"""

import math

from . import texto as tx
from .canon import (ATRIBUTOS, DIMENSIONES, MODOS, MOVIMIENTOS, NIVELES, RANGO_HILO, SABE, T_SIEMPRE, TIPOS_OP,
                    base_atributo, entidades_referidas, es_tipado, modo_de, param_atributo)
from .proyecto import orden_de

EPS = 1e-6
ORDEN_GRAV = {"bloqueante": 0, "importante": 1, "nota": 2}
OPS_CON_CITA = ("hecho", "evento", "conocimiento", "relacion", "movimiento", "pista", "refuerzo", "cosecha", "aparicion")
TIPOS_USO = ("conocimiento", "objeto", "regla")


class Informe(list):
    def add(self, grav, codigo, mensaje, **extra):
        self.append({"grav": grav, "codigo": codigo, "mensaje": mensaje, **extra})

    def bloqueantes(self):
        return [h for h in self if h["grav"] == "bloqueante"]

    def ordenado(self):
        return sorted(self, key=lambda h: ORDEN_GRAV[h["grav"]])


def validar(canon, proyecto, contrato, delta, texto, paquete_meta=None):
    inf = Informe()
    sid = contrato["id"]
    orden = orden_de(sid)
    t = contrato["t"]
    incierto = bool(contrato.get("t_incierto"))
    ops = delta.get("ops", [])
    usa = delta.get("usa", [])
    umb = proyecto.cfg["umbrales"]
    blando = "importante" if incierto else "bloqueante"  # con tiempo incierto, lo temporal no bloquea

    if delta.get("escena") != sid:
        inf.add("bloqueante", "delta_ajeno", f"El delta dice ser de {delta.get('escena')!r}, no de {sid}.")
    if not delta.get("resumen"):
        inf.add("importante", "sin_resumen", "El delta no trae resumen de la escena; los resúmenes alimentan el contexto futuro.")

    # ---- estructura de las operaciones -------------------------------------
    locales, hilos_nuevos, entidades_nuevas, pistas_nuevas = set(), set(), set(), set()
    for i, op in enumerate(ops):
        tipo = op.get("tipo")
        if tipo not in TIPOS_OP:
            inf.add("bloqueante", "op_desconocida", f"Operación {i}: tipo desconocido {tipo!r}.", op=i)
            continue
        if op.get("ref"):
            locales.add(op["ref"])
        if tipo == "entidad" and op.get("id"):
            entidades_nuevas.add(op["id"])
        if tipo == "hilo" and op.get("id"):
            hilos_nuevos.add(op["id"])
        if tipo == "pista" and op.get("id"):
            pistas_nuevas.add(op["id"])
        if tipo == "hecho":
            for campo in ("sujeto", "valor"):
                if op.get(campo) in (None, ""):
                    inf.add("bloqueante", "campo_ausente", f"Operación {i} (hecho): falta «{campo}».", op=i)
            modo, dicho_por = modo_de(op)
            if modo not in MODOS:
                inf.add("bloqueante", "modo_desconocido", f"Operación {i}: modo {op.get('modo')!r} no reconocido.", op=i)
            if modo in ("personaje", "pensamiento") and not dicho_por:
                inf.add("importante", "dicho_sin_autor", f"Operación {i}: un dicho de personaje debe indicar quién lo dice (modo «personaje:<id>»).", op=i)
            a = op.get("atributo", "nota")
            if op.get("clase") == "tipado" and base_atributo(a) not in ATRIBUTOS:
                inf.add("bloqueante", "atributo_desconocido",
                        f"Operación {i}: «{a}» no está en el vocabulario tipado ({', '.join(sorted(ATRIBUTOS))}). "
                        "Usa un atributo del vocabulario o regístralo como hecho libre.", op=i)
            if es_tipado(op) and ATRIBUTOS.get(base_atributo(a), {}).get("param") and not param_atributo(a):
                inf.add("bloqueante", "atributo_sin_destinatario", f"Operación {i}: «{a}» necesita destinatario, p. ej. «{a}:ojos».", op=i)
        if tipo == "conocimiento" and op.get("nivel", "sabe") not in NIVELES:
            inf.add("bloqueante", "nivel_desconocido", f"Operación {i}: nivel de conocimiento {op.get('nivel')!r} no reconocido.", op=i)
        if tipo == "movimiento" and op.get("mov") not in MOVIMIENTOS:
            inf.add("bloqueante", "movimiento_desconocido", f"Operación {i}: movimiento {op.get('mov')!r} no reconocido ({', '.join(MOVIMIENTOS)}).", op=i)
        if tipo == "relacion":
            for d, v in op.get("dim", {}).items():
                if d not in DIMENSIONES or not isinstance(v, (int, float)) or not -5 <= v <= 5:
                    inf.add("bloqueante", "dimension_invalida", f"Operación {i}: dimensión de relación «{d}={v}» no válida (−5 a 5 en {', '.join(DIMENSIONES)}).", op=i)
    for j, u in enumerate(usa):
        if u.get("tipo") not in TIPOS_USO:
            inf.add("bloqueante", "uso_desconocido", f"Uso {j}: tipo {u.get('tipo')!r} no reconocido.")
    if inf.bloqueantes():
        return inf  # con la estructura rota no tiene sentido seguir

    # ---- evidencia: toda afirmación cita el texto --------------------------
    tn = tx.normalizar(texto)
    for i, op in enumerate(ops):
        if op["tipo"] not in OPS_CON_CITA:
            continue
        cita = op.get("cita")
        if not cita:
            grav = "bloqueante" if op.get("peso") == "estructural" or op["tipo"] in ("evento", "conocimiento", "movimiento") else "importante"
            inf.add(grav, "sin_cita", f"Operación {i} ({op['tipo']}) no cita el texto que la justifica.", op=i)
        elif not tx.contiene_cita(tn, cita):
            inf.add("bloqueante", "cita_inexistente", f"Operación {i} ({op['tipo']}): la cita no aparece en la escena.", op=i, cita=cita)
    for j, u in enumerate(usa):
        if not u.get("cita") or not tx.contiene_cita(tn, u["cita"]):
            inf.add("bloqueante", "cita_inexistente", f"Uso {j} ({u.get('tipo')}): la cita falta o no aparece en la escena.", cita=u.get("cita"))

    # ---- referencias --------------------------------------------------------
    def existe(e):
        return e in entidades_nuevas or canon.existe(e)

    presentes = list(dict.fromkeys(delta.get("presentes") or contrato.get("presentes", [])))
    for e in presentes + [contrato.get("pov"), contrato.get("lugar")]:
        if e and not existe(e):
            inf.add("bloqueante", "entidad_desconocida", f"«{e}» no existe en el canon. Créala con una operación «entidad» o corrige el id.")
    for i, op in enumerate(ops):
        for e in entidades_referidas(op):
            if not e.startswith("@") and not existe(e):
                inf.add("bloqueante", "entidad_desconocida", f"Operación {i} ({op['tipo']}): «{e}» no existe en el canon.", op=i)

    def hecho_ref(valor):
        """Devuelve el id canónico, '@local' si es de este delta, o None si no existe."""
        if isinstance(valor, str) and valor.startswith("@"):
            return valor if valor[1:] in locales else None
        return valor if canon.hecho(valor) else None

    for i, op in enumerate(ops):
        for campo in ("hecho", "contradice"):
            if op["tipo"] in ("conocimiento", "retira", "hecho") and op.get(campo) and hecho_ref(op[campo]) is None:
                inf.add("bloqueante", "hecho_desconocido", f"Operación {i} ({op['tipo']}): el hecho «{op[campo]}» no existe.", op=i)
    if inf.bloqueantes():
        return inf

    # ---- presencia y vida ---------------------------------------------------
    normal = contrato.get("modo", "normal") == "normal"
    for e in presentes:
        v = canon.vigente(e, "vital", t)
        if v and v["valor"] == "muerto" and normal:
            inf.add("bloqueante", "muerto_presente",
                    f"{canon.nombre(e)} consta como muerto desde {v['escena'] or 'el canon base'} y aparece presente en la escena. "
                    "Si es un recuerdo o un sueño, márcalo en el contrato («modo»).", evidencia=v["cita"])
    for e in contrato.get("presentes", []):
        if e not in presentes:
            inf.add("nota", "ausente_del_contrato", f"El contrato preveía a {canon.nombre(e)} en la escena y el delta no lo da por presente.")

    for e in presentes:
        if contrato.get("presentes") and e not in contrato["presentes"] and canon.existe(e):
            est = canon.vigente(e, "fisico", t)
            inf.add("importante", "presente_no_previsto",
                    f"{canon.nombre(e)} aparece en la escena y el contrato no lo preveía."
                    + (f" Su estado según el canon: «{est['valor']}». Coteja que pueda estar ahí." if est else ""))

    # ---- lugar y viaje ------------------------------------------------------
    lugar = contrato.get("lugar")
    if lugar and normal:
        for e in presentes:
            if e in entidades_nuevas and not canon.existe(e):
                continue
            vistos = canon.avistamientos(e, excluir=sid)
            antes = [v for v in vistos if v[0] <= t + EPS]
            despues = [v for v in vistos if v[0] > t + EPS]
            for tv, lv, origen in antes[-1:] + despues[:1]:
                if canon.mismo_lugar(lv, lugar):
                    continue
                hueco = abs(t - tv)
                dias = canon.distancia(lv, lugar)
                if dias is not None and hueco + EPS < dias:
                    inf.add(blando, "viaje_imposible",
                            f"{canon.nombre(e)} estaba en {canon.nombre(lv)} ({origen}) y esta escena lo sitúa en {canon.nombre(lugar)} "
                            f"con {hueco:g} días de diferencia; el viaje exige al menos {dias:g}.")
                elif dias is None and hueco < EPS:
                    inf.add(blando, "ubicuidad",
                            f"{canon.nombre(e)} consta a la vez en {canon.nombre(lv)} ({origen}) y en {canon.nombre(lugar)}.")

    # ---- orden temporal -----------------------------------------------------
    for previa in contrato.get("despues_de", []):
        f = canon.q1("SELECT t_fin FROM escenas WHERE id=?", previa)
        if f and t + EPS < f["t_fin"]:
            inf.add(blando, "orden_temporal", f"La escena debe ocurrir después de {previa} (t={f['t_fin']:g}) y su tiempo es t={t:g}.")
    t_fin = delta.get("meta", {}).get("t_fin")
    if t_fin is not None and t_fin + EPS < t:
        inf.add("bloqueante", "orden_temporal", f"La escena termina (t={t_fin:g}) antes de empezar (t={t:g}).")

    # ---- hechos tipados -----------------------------------------------------
    anio = proyecto.cfg.get("dias_por_anio", 365)
    for i, op in enumerate(ops):
        if op["tipo"] != "hecho" or not es_tipado(op) or modo_de(op)[0] != "narrador":
            continue
        a = op["atributo"]
        base = base_atributo(a)
        valor = op["valor"] if isinstance(op["valor"], str) else str(op["valor"])
        t_op = op.get("desde", t)
        previo = canon.vigente(op["sujeto"], a, t_op)
        quien = canon.nombre(op["sujeto"])
        if base == "vital" and previo and previo["valor"] == "muerto" and valor != "muerto" and not op.get("deliberado"):
            inf.add("bloqueante", "resurreccion", f"{quien} consta como muerto ({previo['escena'] or 'canon base'}) y el delta lo da por «{valor}».",
                    op=i, evidencia=previo["cita"])
        elif previo and previo["valor"] != valor and not op.get("deliberado"):
            rig = previo["rigidez"]
            origen = previo["escena"] or "canon base"
            if rig == "duro":
                inf.add("bloqueante", "contradiccion_dura",
                        f"{quien} · {a}: el canon dice «{previo['valor']}» ({origen}) y la escena dice «{valor}».",
                        op=i, evidencia=previo["cita"], hecho=previo["id"])
            elif ATRIBUTOS.get(base, {}).get("avisado"):
                inf.add("importante", "cambio_no_declarado",
                        f"{quien} · {a} pasa de «{previo['valor']}» a «{valor}». Si es deliberado, márcalo con «deliberado»: true.", op=i, hecho=previo["id"])
        if base == "edad":
            nac = canon.vigente(op["sujeto"], "nacimiento", t)
            try:
                if nac and math.floor((t - float(nac["valor"])) / anio) != int(float(valor)):
                    real = math.floor((t - float(nac["valor"])) / anio)
                    inf.add("bloqueante", "edad_incoherente", f"{quien} tendría {real} años según su nacimiento, y la escena dice {valor}.", op=i)
            except ValueError:
                pass

    PUBLICOS = ("fisico", "ocupacion", "rango", "rasgo", "vital", "trato", "edad", "ubicacion")
    # ---- conocimiento -------------------------------------------------------
    aprende = set()  # (quien, hecho) adquiridos en esta misma escena
    hechos_locales = {}
    for i, op in enumerate(ops):
        if op["tipo"] in ("hecho", "evento"):
            if op.get("ref"):
                hechos_locales["@" + op["ref"]] = op
            for q in op.get("saben", []) + op.get("participantes", []) + op.get("testigos", []):
                if op.get("ref"):
                    aprende.add((q, "@" + op["ref"]))
        if op["tipo"] == "conocimiento" and op.get("nivel", "sabe") in SABE:
            aprende.add((op["quien"], op["hecho"]))

    def sabe(quien, hecho):
        if (quien, hecho) in aprende:
            return True
        return (not hecho.startswith("@")) and canon.sabe(quien, hecho, t=t, orden=orden)

    for j, u in enumerate(usa):
        if u["tipo"] != "conocimiento":
            continue
        if hecho_ref(u.get("hecho")) is None:
            inf.add("bloqueante", "hecho_desconocido", f"Uso {j}: el hecho «{u.get('hecho')}» no existe.")
        elif not sabe(u["quien"], u["hecho"]):
            h = canon.hecho(u["hecho"])
            if h and h["clase"] == "tipado" and h["modo"] == "narrador" and h["atributo"].split(":")[0] in PUBLICOS:
                continue  # lo que cualquiera ve o sabe de un vecino no es un secreto
            desc = f"{canon.nombre(h['sujeto'])} · {h['atributo']}: {h['valor']}" if h else u["hecho"]
            inf.add("bloqueante", "conocimiento_imposible",
                    f"{canon.nombre(u['quien'])} actúa o habla sabiendo algo que no sabe en este momento: «{desc}».", cita=u.get("cita"))
    for i, op in enumerate(ops):
        if op["tipo"] != "conocimiento":
            continue
        fuente = op.get("fuente")
        local = hechos_locales.get(op["hecho"])
        suyo = bool(local and fuente) and (str(local.get("modo", "")).endswith(":" + fuente) or local.get("dicho_por") == fuente)
        if fuente and fuente != "lector" and not op.get("mentira") and not suyo and not sabe(fuente, op["hecho"]):
            inf.add("importante", "fuente_no_sabe",
                    f"Operación {i}: {canon.nombre(op['quien'])} se entera por {canon.nombre(fuente)}, que no consta que lo sepa. "
                    "Si miente o especula, márcalo con «mentira»: true.", op=i)
    prohibidos = set(contrato.get("no_revelar", []))
    for i, op in enumerate(ops):
        if op["tipo"] == "conocimiento" and op["quien"] == "lector" and op.get("nivel", "sabe") == "sabe" and op["hecho"] in prohibidos:
            inf.add("bloqueante", "revelacion_prohibida", f"Operación {i}: la escena revela al lector «{op['hecho']}», que el contrato prohíbe revelar todavía.", op=i)

    # ---- objetos y reglas del mundo ----------------------------------------
    for j, u in enumerate(usa):
        if u["tipo"] == "objeto":
            cambia = any(o["tipo"] == "hecho" and o.get("sujeto") == u.get("objeto") and o.get("atributo") == "portador"
                         and o.get("valor") == u.get("quien") for o in ops)
            p = canon.vigente(u.get("objeto"), "portador", t)
            if not cambia and p and p["valor"] != u.get("quien"):
                inf.add("importante", "objeto_no_poseido",
                        f"{canon.nombre(u['quien'])} usa «{canon.nombre(u['objeto'])}», que según el canon tiene {canon.nombre(p['valor'])}.", cita=u.get("cita"))
        if u["tipo"] == "regla":
            r = canon.q1("SELECT * FROM reglas_mundo WHERE id=?", u.get("regla"))
            if not r:
                inf.add("bloqueante", "regla_desconocida", f"Uso {j}: la regla del mundo «{u.get('regla')}» no existe.")
            elif r["coste"] and not u.get("coste_pagado"):
                inf.add("importante", "coste_no_pagado", f"Se usa «{r['nombre']}» sin pagar su coste ({r['coste']}).", cita=u.get("cita"))

    # ---- hilos, pistas y promesas ------------------------------------------
    tocados = set()
    for i, op in enumerate(ops):
        if op["tipo"] == "movimiento":
            hid = op["hilo"]
            tocados.add(hid)
            hilo = canon.q1("SELECT * FROM hilos WHERE id=?", hid)
            if not hilo and hid not in hilos_nuevos:
                inf.add("bloqueante", "hilo_desconocido", f"Operación {i}: el hilo «{hid}» no existe.", op=i)
                continue
            if not hilo:
                continue
            if hilo["estado"] in ("resuelto", "abandonado"):
                inf.add("importante", "hilo_cerrado", f"Operación {i}: el hilo «{hilo['nombre']}» ya está {hilo['estado']} y la escena lo mueve.", op=i)
            if op["mov"] in ("revelar", "resolver"):
                for dep in canon.q("SELECT d.*, h.estado, h.nombre FROM hilo_dep d JOIN hilos h ON h.id=d.requiere WHERE d.hilo=?", hid):
                    resuelto_aqui = any(o["tipo"] == "movimiento" and o["hilo"] == dep["requiere"]
                                        and RANGO_HILO[MOVIMIENTOS[o["mov"]]] >= RANGO_HILO.get(dep["estado_requerido"], 4) for o in ops[:i])
                    if RANGO_HILO.get(dep["estado"], 0) < RANGO_HILO.get(dep["estado_requerido"], 4) and not resuelto_aqui:
                        inf.add("bloqueante", "dependencia_hilo",
                                f"«{hilo['nombre']}» no puede {op['mov']}se: antes «{dep['nombre']}» debe estar {dep['estado_requerido']} (está {dep['estado']}).", op=i)
            if op["mov"] in ("giro", "revelar", "resolver") and hilo["siembras_requeridas"]:
                n = canon.q1("SELECT COUNT(*) n FROM pistas WHERE hilo=? AND tipo='verdadera'", hid)["n"]
                if n < hilo["siembras_requeridas"]:
                    inf.add("importante", "giro_sin_siembras",
                            f"«{hilo['nombre']}» llega a «{op['mov']}» con {n} siembras y exige {hilo['siembras_requeridas']}. Un giro sin preparar es trampa.", op=i)
        if op["tipo"] in ("refuerzo", "cosecha"):
            pid = op["pista"]
            if not (pid.startswith("@") and pid[1:] in locales) and pid not in pistas_nuevas and not canon.q1("SELECT 1 FROM pistas WHERE id=?", pid):
                inf.add("bloqueante", "pista_desconocida", f"Operación {i}: la pista «{pid}» no existe.", op=i)
    for hid in contrato.get("hilos", []):
        if hid not in tocados:
            inf.add("nota", "hilo_no_tocado", f"El contrato preveía tocar el hilo «{hid}» y el delta no registra ningún movimiento.")
    resueltos = {o["hilo"] for o in ops if o["tipo"] == "movimiento" and o["mov"] == "resolver"}
    for h in canon.hilos_abiertos():
        if h["limite_orden"] is not None and h["limite_orden"] <= orden and h["id"] not in resueltos:
            inf.add("importante", "hilo_vencido", f"El hilo «{h['nombre']}» tenía que estar resuelto para este punto y sigue abierto.")

    # ---- obligaciones del contrato -----------------------------------------
    obligaciones = contrato.get("obligaciones", [])
    if len(obligaciones) > umb["obligaciones_max"]:
        inf.add("nota", "contrato_recargado", f"El contrato impone {len(obligaciones)} obligaciones; con más de {umb['obligaciones_max']} la escena se escribe como un formulario.")
    for ob in obligaciones:
        if ob.get("tipo") == "movimiento":
            ok = any(o["tipo"] == "movimiento" and o["hilo"] == ob["hilo"] and (not ob.get("mov") or o["mov"] == ob["mov"]) for o in ops)
            desc = f"mover el hilo «{ob['hilo']}»" + (f" ({ob['mov']})" if ob.get("mov") else "")
        elif ob.get("tipo") == "hecho":
            ok = any(o["tipo"] == "hecho" and o.get("sujeto") == ob.get("sujeto") and (not ob.get("atributo") or o.get("atributo") == ob["atributo"]) for o in ops)
            desc = f"establecer un hecho sobre «{ob.get('sujeto')}»" + (f" ({ob['atributo']})" if ob.get("atributo") else "")
        elif ob.get("tipo") == "conocimiento":
            ok = any(o["tipo"] == "conocimiento" and o["quien"] == ob.get("quien") and (not ob.get("hecho") or o["hecho"] == ob["hecho"]) for o in ops) or \
                any(ob.get("quien") in o.get("saben", []) for o in ops if o["tipo"] == "hecho")
            desc = f"que «{ob.get('quien')}» se entere de algo"
        else:
            ok, desc = True, ""
        if not ok:
            inf.add("importante", "obligacion_incumplida", f"El contrato exigía {desc} y el delta no lo recoge.")

    # ---- relaciones ---------------------------------------------------------
    for i, op in enumerate(ops):
        if op["tipo"] != "relacion":
            continue
        previa = canon.relacion(op["de"], op["a"], t)
        if previa:
            for d, v in op.get("dim", {}).items():
                if d in previa["dim"] and abs(v - previa["dim"][d]) >= 4:
                    inf.add("nota", "salto_relacion",
                            f"{canon.nombre(op['de'])}→{canon.nombre(op['a'])}: «{d}» salta de {previa['dim'][d]} a {v} en una sola escena. Comprueba que la escena lo gana.", op=i)

    # ---- texto --------------------------------------------------------------
    validar_texto(inf, canon, proyecto, contrato, delta, texto, presentes, paquete_meta)
    return inf


def validar_texto(inf, canon, proyecto, contrato, delta, texto, presentes, paquete_meta=None):
    umb = proyecto.cfg["umbrales"]
    perfil = proyecto.perfil()
    t = contrato["t"]
    m = tx.metricas(texto)

    objetivo = contrato.get("palabras")
    if objetivo and not 0.6 * objetivo <= m["palabras"] <= 1.5 * objetivo:
        inf.add("nota", "extension", f"La escena tiene {m['palabras']} palabras y el contrato pedía unas {objetivo}.")

    if proyecto.cfg.get("idioma", "es") == "es":
        for linea, problema, muestra in tx.tipografia_es(texto)[:5]:
            inf.add("importante", "tipografia", f"Línea {linea}: {problema}.", cita=muestra)

    hallados = tx.tics(texto, perfil.get("tics", []))
    por_mil = len(hallados) / m["palabras"] * 1000
    if hallados and por_mil > umb["tics_por_mil"]:
        inf.add("importante", "tics", f"{len(hallados)} tics de prosa automática ({por_mil:.1f} por mil palabras): " + "; ".join(f"«{h}»" for h in hallados[:6]))
    elif hallados:
        inf.add("nota", "tics", "Tics de prosa automática: " + "; ".join(f"«{h}»" for h in hallados[:6]))
    for frase in perfil.get("negativa_literal", []):
        if frase.lower() in texto.lower():
            inf.add("importante", "lista_negativa", f"El texto usa «{frase}», vetado en el perfil de estilo.")
    for g, n in tx.gestos(texto).items():
        if n >= 3:
            inf.add("nota", "gesto_repetido", f"«{g}» aparece {n} veces en la escena.")

    comunes = tx.solapamiento(texto, proyecto.ejemplares())
    if len(comunes) >= umb["solapamiento_ejemplares"]:
        inf.add("importante", "copia_de_ejemplar", "El texto repite secuencias de los pasajes ejemplares: " + "; ".join(f"«{c}» ({n})" for n, c in comunes[:4]))

    for clave, valor in (perfil.get("parametros") or {}).items():
        if clave in m and isinstance(valor, list) and len(valor) == 2 and not valor[0] <= m[clave] <= valor[1]:
            inf.add("nota", "deriva_estilo", f"{clave} = {m[clave]} y el perfil de estilo pide entre {valor[0]} y {valor[1]}.")

    # Recuperación después del borrador: todo lo que el texto menciona se coteja con el canon.
    alias = {}
    for e in canon.q("SELECT id, nombre FROM entidades WHERE fusionada_en IS NULL"):
        alias[e["id"]] = [e["nombre"]]
    for a in canon.q("SELECT entidad, alias FROM alias"):
        alias.setdefault(a["entidad"], []).append(a["alias"])
    nuevas = {o["id"]: [o.get("nombre", o["id"])] + [x if isinstance(x, str) else x["alias"] for x in o.get("alias", [])]
              for o in delta.get("ops", []) if o.get("tipo") == "entidad" and o.get("id")}
    for k, v in nuevas.items():
        alias.setdefault(k, []).extend(v)
    mencionadas = tx.menciones(texto, alias)
    en_paquete = set((paquete_meta or {}).get("entidades", []))
    conocidas = set(presentes) | en_paquete | {contrato.get("lugar"), contrato.get("pov")} | set(nuevas)
    for e, nombre in mencionadas.items():
        if e in conocidas:
            continue
        ent = canon.entidad(e)
        if not ent or ent["tipo"] != "personaje":
            continue
        estado = "; ".join(f"{h['atributo']}: {h['valor']}" for h in canon.estado(e, t) if h["atributo"] in ("vital", "ubicacion"))
        inf.add("nota", "mencion_sin_contexto",
                f"El texto menciona a {ent['nombre']} («{nombre}»), que no estaba en el contexto del escritor. Canon en este momento: {estado or 'sin datos'}. Coteja lo que se dice.")
    desconocidos = tx.nombres_desconocidos(texto, [n for ns in alias.values() for n in ns])
    if desconocidos:
        inf.add("nota", "nombre_desconocido", "Nombres propios que no están en el canon: " + ", ".join(desconocidos) + ". Si son personajes o lugares nuevos, regístralos.")

    # Rasgos físicos duros frente a lo que dice el texto.
    for e in presentes:
        nombres = alias.get(e, [])
        for h in canon.estado(e, t):
            if base_atributo(h["atributo"]) != "rasgo":
                continue
            for frase, color in tx.rasgos_dudosos(texto, nombres, param_atributo(h["atributo"]), h["valor"]):
                inf.add("importante", "rasgo_dudoso",
                        f"Posible contradicción: el canon dice que {canon.nombre(e)} tiene {param_atributo(h['atributo'])} «{h['valor']}» y el texto dice «{color}».", cita=frase)
