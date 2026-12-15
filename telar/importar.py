"""Importa una base de SuperNarrative como canon base de Telar.

SuperNarrative solo guardaba el estado presente, así que lo importado entra
como canon base (sin historia). La historia se recupera reextrayendo los
capítulos con el ciclo normal de Telar.
"""

import json
import re
import sqlite3
import unicodedata


def _slug(s):
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-") or "x"


NIVEL = {"knows": "sabe", "suspects": "sospecha", "partial": "parcial", "wrong_belief": "cree_falso",
         "forgot": "olvido", "unaware": "ignora"}
ESTADO_HILO = {"planned": "planeado", "planted": "abierto", "developing": "desarrollo", "climax": "climax",
               "resolved": "resuelto", "abandoned": "abandonado"}
VITAL = {"alive": "vivo", "dead": "muerto", "missing": "desaparecido", "presumed_dead": "desaparecido", "unknown": "desconocido"}
IMPORTANCIA = {"protagonist": 5, "antagonist": 5, "secondary": 3, "tertiary": 2, "mentioned": 1}


def importar_supernarrative(ruta_db):
    conn = sqlite3.connect(str(ruta_db))
    conn.row_factory = sqlite3.Row
    ops, ids, usados = [], {}, set()

    def nuevo_id(prefijo, nombre, viejo):
        base = _slug(nombre)
        cand, n = base, 2
        while cand in usados:
            cand, n = f"{base}-{n}", n + 1
        usados.add(cand)
        ids[viejo] = cand
        return cand

    for l in conn.execute("SELECT * FROM locations"):
        eid = nuevo_id("lugar", l["name"], l["id"])
        ops.append({"tipo": "entidad", "id": eid, "clase_entidad": "lugar", "nombre": l["name"],
                    "ficha": {k: v for k, v in {"descripcion": l["description"], "_padre": l["parent_location_id"]}.items() if v}})
    for op in ops:
        padre = op["ficha"].pop("_padre", None)
        if padre in ids:
            op["ficha"]["dentro"] = ids[padre]

    for c in conn.execute("SELECT * FROM characters"):
        eid = nuevo_id("p", c["name"], c["id"])
        ficha = {"rol": c["role"], "descripcion": c["description_psychological"], "fisico": c["description_physical"],
                 "historia": c["backstory"], "deseo": c["motivation"], "secreto": c["secret"], "defecto": c["flaw"],
                 "arco": c["arc_summary"], "voz": c["voice_notes"], "ejemplos_de_voz": c["speech_patterns"]}
        try:
            alias = json.loads(c["aliases"] or "[]")
        except ValueError:
            alias = []
        if c["full_name"] and c["full_name"] != c["name"]:
            alias.append(c["full_name"])
        ops.append({"tipo": "entidad", "id": eid, "clase_entidad": "personaje", "nombre": c["name"], "alias": alias,
                    "importancia": IMPORTANCIA.get(c["role"], 2), "ficha": {k: v for k, v in ficha.items() if v}})
        ops.append({"tipo": "hecho", "sujeto": eid, "atributo": "vital", "valor": VITAL.get(c["status"], "vivo"), "peso": "estructural"})
        if c["current_location_id"] in ids:
            ops.append({"tipo": "hecho", "sujeto": eid, "atributo": "ubicacion", "valor": ids[c["current_location_id"]]})
        if c["emotional_state"]:
            ops.append({"tipo": "hecho", "sujeto": eid, "atributo": "emocion", "valor": c["emotional_state"]})

    for o in conn.execute("SELECT * FROM objects"):
        eid = nuevo_id("obj", o["name"], o["id"])
        ops.append({"tipo": "entidad", "id": eid, "clase_entidad": "objeto", "nombre": o["name"],
                    "ficha": {k: v for k, v in {"descripcion": o["description"], "importancia_narrativa": o["significance"], "estado": o["status"]}.items() if v}})
        if o["current_holder_id"] in ids:
            ops.append({"tipo": "hecho", "sujeto": eid, "atributo": "portador", "valor": ids[o["current_holder_id"]]})
        elif o["current_location_id"] in ids:
            ops.append({"tipo": "hecho", "sujeto": eid, "atributo": "ubicacion", "valor": ids[o["current_location_id"]]})

    hechos = {}
    for f in conn.execute("SELECT * FROM story_facts ORDER BY is_true DESC"):
        hid = f"sn:{f['id']}"
        hechos[f["id"]] = hid
        op = {"tipo": "hecho", "id": hid, "sujeto": "mundo", "clase": "libre", "atributo": f["category"] or "nota",
              "valor": f["description"], "peso": "estructural" if (f["significance"] or 5) >= 6 else "ambiental"}
        if not f["is_true"]:
            op["modo"] = "rumor"
            if f["contradiction_of"] in hechos:
                op["contradice"] = hechos[f["contradiction_of"]]
        ops.append(op)
        if f["revealed_to_reader_in"]:
            ops.append({"tipo": "conocimiento", "quien": "lector", "hecho": hid, "nivel": "sabe"})
    ops.insert(0, {"tipo": "entidad", "id": "mundo", "clase_entidad": "concepto", "nombre": "El mundo"})

    for k in conn.execute("SELECT * FROM knowledge_states"):
        if k["fact_id"] not in hechos:
            continue
        quien = "lector" if k["knower_id"] == "__reader__" else ids.get(k["knower_id"])
        if not quien:
            continue
        como = k["how_learned"] or ""
        op = {"tipo": "conocimiento", "quien": quien, "hecho": hechos[k["fact_id"]], "nivel": NIVEL.get(k["knowledge_level"], "sabe"),
              "certeza": k["confidence"], "como": como}
        if como.startswith("told_by:") and como.split(":", 1)[1] in ids:
            op["fuente"] = ids[como.split(":", 1)[1]]
            op["mentira"] = True  # no consta si la fuente lo sabía; no se valida al importar
        if k["wrong_belief_detail"]:
            op["detalle"] = k["wrong_belief_detail"]
        ops.append(op)

    for r in conn.execute("SELECT * FROM character_relationships"):
        if r["character_a_id"] in ids and r["character_b_id"] in ids:
            for de, a in ((r["character_a_id"], r["character_b_id"]), (r["character_b_id"], r["character_a_id"])):
                ops.append({"tipo": "relacion", "de": ids[de], "a": ids[a], "publica": r["public_perception"],
                            "privada": r["private_reality"], "nota": " · ".join(x for x in (r["relationship_type"], r["description"]) if x)})

    hilos = {}
    for h in conn.execute("SELECT * FROM plot_threads"):
        hid = "h-" + _slug(h["name"])
        hilos[h["id"]] = hid
        ops.append({"tipo": "hilo", "id": hid, "nombre": h["name"], "descripcion": h["description"], "clase_hilo": h["thread_type"],
                    "estado": ESTADO_HILO.get(h["status"], "abierto"), "intensidad": h["priority"] or 5})
    for d in conn.execute("SELECT * FROM thread_dependencies"):
        if d["dependent_thread_id"] in hilos and d["required_thread_id"] in hilos:
            ops.append({"tipo": "hilo", "id": hilos[d["dependent_thread_id"]],
                        "depende_de": [{"hilo": hilos[d["required_thread_id"]], "estado": ESTADO_HILO.get(d["required_status"], "resuelto")}]})
    for c in conn.execute("SELECT * FROM clues"):
        ops.append({"tipo": "pista", "id": f"sn-pista:{c['id']}", "hilo": hilos.get(c["thread_id"]), "descripcion": c["description"],
                    "sutileza": c["subtlety"], "mecanismo": c["mechanism"], "cosecha_prevista": c["intended_resolution"],
                    "clase_pista": "falsa" if c["status"] == "red_herring" else "verdadera"})
    for i, r in enumerate(conn.execute("SELECT * FROM narrative_rules")):
        ops.append({"tipo": "regla_autor", "id": f"sn-regla-{i + 1}", "categoria": r["category"], "regla": r["rule"],
                    "prioridad": r["priority"], "activa": bool(r["active"])})
    conn.close()
    return {"origen": "SuperNarrative", "ops": ops}
