"""El canon: registro de hechos con vigencia en tiempo de historia.

La base de datos es un producto derivado. Se construye reproduciendo, en orden
narrativo, el canon base y el delta aprobado de cada escena. Nada se
sobrescribe: los hechos se cierran y se abre otro, de modo que se puede
preguntar el estado del mundo en cualquier instante.
"""

import hashlib
import json
import sqlite3

from . import ErrorTelar
from .proyecto import huella, leer_json, orden_de, partir_id

T_INF = 1e18
T_SIEMPRE = -1e18

SABE = ("sabe", "sospecha", "parcial", "cree_falso")
NIVELES = SABE + ("olvido", "ignora")
MODOS_VERDAD = ("narrador",)
PROPIOS = ("fisico", "ocupacion", "rango", "edad", "emocion", "objetivo", "ubicacion", "nombre_real")
MODOS = ("narrador", "personaje", "pensamiento", "figurado", "sueño", "rumor")

# Vocabulario cerrado de atributos que valida el código.
#   param:   el atributo lleva destinatario («trato:marcos», «rasgo:ojos»)
#   rigidez: duro = no puede cambiar sin declararlo deliberado
#   avisado: cambia, pero el cambio debe declararse (p. ej. pasar de usted a tú)
#   ref:     el valor es el id de una entidad
ATRIBUTOS = {
    "ubicacion": {"ref": True},
    "vital": {},
    "portador": {"ref": True},
    "emocion": {},
    "fisico": {},
    "objetivo": {},
    "ocupacion": {},
    "rango": {},
    "arco": {},
    "nombre_real": {"rigidez": "duro"},
    "nacimiento": {"rigidez": "duro"},
    "edad": {},
    "rasgo": {"param": True, "rigidez": "duro"},
    "parentesco": {"param": True, "rigidez": "duro"},
    "trato": {"param": True, "avisado": True},
    "conoce": {"param": True},
}

MOVIMIENTOS = {
    "plantar": "abierto",
    "reforzar": "desarrollo",
    "complicar": "desarrollo",
    "escalar": "desarrollo",
    "giro": "desarrollo",
    "casi_revelar": "desarrollo",
    "subvertir": "desarrollo",
    "revelar": "climax",
    "resolver": "resuelto",
}
RANGO_HILO = {"planeado": 0, "abierto": 1, "desarrollo": 2, "climax": 3, "resuelto": 4, "abandonado": 4}
DIMENSIONES = ("confianza", "afecto", "deseo", "poder", "deuda", "miedo")
TIPOS_OP = (
    "entidad", "hecho", "evento", "conocimiento", "relacion", "hilo", "movimiento",
    "pista", "refuerzo", "cosecha", "regla_mundo", "distancia", "regla_autor",
    "motivo", "aparicion", "resumen", "retira", "fusiona",
)

ESQUEMA = """
CREATE TABLE entidades(id TEXT PRIMARY KEY, tipo TEXT, nombre TEXT, importancia INTEGER DEFAULT 2,
    ficha TEXT DEFAULT '{}', origen TEXT, fusionada_en TEXT);
CREATE TABLE alias(entidad TEXT, alias TEXT, usado_por TEXT, PRIMARY KEY(entidad, alias));
CREATE TABLE escenas(id TEXT PRIMARY KEY, libro INT, num INT, orden INT, capitulo INT, pov TEXT, lugar TEXT,
    t REAL, t_fin REAL, t_incierto INT, modo TEXT, tipo TEXT, resumen TEXT, tension INT, gancho TEXT,
    palabras INT, giro TEXT);
CREATE INDEX i_esc_orden ON escenas(orden);
CREATE TABLE presencia(escena TEXT, entidad TEXT, PRIMARY KEY(escena, entidad));
CREATE INDEX i_pres_ent ON presencia(entidad);
CREATE TABLE hechos(id TEXT PRIMARY KEY, sujeto TEXT, atributo TEXT, valor TEXT, clase TEXT, modo TEXT,
    dicho_por TEXT, peso TEXT, rigidez TEXT, desde REAL, hasta REAL, escena TEXT, orden INT, cita TEXT,
    estado TEXT, contradice TEXT, lector_orden INT);
CREATE INDEX i_hechos_sa ON hechos(sujeto, atributo, desde);
CREATE INDEX i_hechos_esc ON hechos(escena);
CREATE TABLE eventos(id TEXT PRIMARY KEY, escena TEXT, t REAL, lugar TEXT, descripcion TEXT, cita TEXT);
CREATE TABLE evento_part(evento TEXT, entidad TEXT, rol TEXT);
CREATE TABLE evento_causa(evento TEXT, causa TEXT);
CREATE TABLE conocimiento(n INTEGER PRIMARY KEY, quien TEXT, hecho TEXT, nivel TEXT, como TEXT, fuente TEXT,
    certeza TEXT, detalle TEXT, t REAL, escena TEXT, orden INT, cita TEXT);
CREATE INDEX i_con_qh ON conocimiento(quien, hecho, t);
CREATE INDEX i_con_h ON conocimiento(hecho);
CREATE TABLE relaciones(n INTEGER PRIMARY KEY, de TEXT, a TEXT, dim TEXT, publica TEXT, privada TEXT,
    nota TEXT, t REAL, escena TEXT, orden INT, cita TEXT);
CREATE INDEX i_rel ON relaciones(de, a, t);
CREATE TABLE hilos(id TEXT PRIMARY KEY, nombre TEXT, tipo TEXT, escala TEXT, estado TEXT, descripcion TEXT,
    abierto_orden INT, limite_orden INT, siembras_requeridas INT DEFAULT 0, resolucion_viable TEXT,
    intensidad INT DEFAULT 5, ultimo_orden INT, origen TEXT);
CREATE TABLE hilo_dep(hilo TEXT, requiere TEXT, estado_requerido TEXT, PRIMARY KEY(hilo, requiere));
CREATE TABLE movimientos(n INTEGER PRIMARY KEY, hilo TEXT, tipo TEXT, descripcion TEXT, escena TEXT,
    orden INT, cita TEXT);
CREATE INDEX i_mov_hilo ON movimientos(hilo, orden);
CREATE TABLE pistas(id TEXT PRIMARY KEY, hilo TEXT, descripcion TEXT, sutileza INT, mecanismo TEXT,
    tipo TEXT, estado TEXT, escena TEXT, orden INT, cosecha_prevista TEXT, cita TEXT, ultimo_orden INT);
CREATE TABLE pista_mov(pista TEXT, tipo TEXT, escena TEXT, orden INT, cita TEXT);
CREATE TABLE reglas_mundo(id TEXT PRIMARY KEY, nombre TEXT, descripcion TEXT, coste TEXT, limite TEXT);
CREATE TABLE distancias(a TEXT, b TEXT, modo TEXT, dias REAL, PRIMARY KEY(a, b, modo));
CREATE TABLE reglas_autor(id TEXT PRIMARY KEY, categoria TEXT, regla TEXT, prioridad INT, activa INT);
CREATE TABLE motivos(id TEXT PRIMARY KEY, descripcion TEXT);
CREATE TABLE motivo_ap(motivo TEXT, escena TEXT, orden INT, cita TEXT);
CREATE TABLE resumenes(nivel TEXT, libro INT, clave TEXT, texto TEXT, orden INT, PRIMARY KEY(nivel, libro, clave));
CREATE TABLE dependencias(escena TEXT, hecho TEXT, PRIMARY KEY(escena, hecho));
CREATE INDEX i_dep_h ON dependencias(hecho);
CREATE TABLE usos(escena TEXT, tipo TEXT, datos TEXT);
CREATE TABLE lecturas(escena TEXT PRIMARY KEY, datos TEXT);
CREATE TABLE meta(k TEXT PRIMARY KEY, v TEXT);
"""


def base_atributo(atributo):
    return (atributo or "").split(":", 1)[0]


def param_atributo(atributo):
    return atributo.split(":", 1)[1] if ":" in (atributo or "") else None


def es_tipado(op):
    return op.get("clase", "tipado" if base_atributo(op.get("atributo")) in ATRIBUTOS else "libre") == "tipado"


def modo_de(op):
    """Devuelve (modo, dicho_por). «personaje:irene» → ('personaje', 'irene')."""
    m = op.get("modo", "narrador")
    for clase in ("personaje", "pensamiento"):
        if m.startswith(clase):
            return clase, (m.split(":", 1)[1] if ":" in m else op.get("dicho_por"))
    return m, None


def entidades_referidas(op):
    """Ids de entidades que una operación menciona (para validar y fusionar)."""
    t = op.get("tipo")
    r = []
    if t == "hecho":
        r.append(op.get("sujeto"))
        r += op.get("saben", [])
        _, dp = modo_de(op)
        r.append(dp)
        a = op.get("atributo", "")
        b = base_atributo(a)
        if b in ("trato", "conoce", "parentesco"):
            r.append(param_atributo(a))
        if es_tipado(op) and ATRIBUTOS.get(b, {}).get("ref") and op.get("valor") not in (None, "nadie", "desconocido"):
            r.append(op.get("valor"))
    elif t == "evento":
        r += op.get("participantes", []) + op.get("testigos", [])
        r.append(op.get("lugar"))
    elif t == "conocimiento":
        r += [op.get("quien"), op.get("fuente")]
    elif t == "relacion":
        r += [op.get("de"), op.get("a")]
    elif t == "fusiona":
        r += [op.get("de"), op.get("en")]
    return [x for x in r if x and x not in ("lector", "mundo")]


class Canon:
    def __init__(self, conn):
        self.c = conn
        self.c.row_factory = sqlite3.Row
        self.fts = bool(self.c.execute("SELECT v FROM meta WHERE k='fts'").fetchone()["v"] == "1")

    # ------------------------------------------------------------------ alta
    @classmethod
    def nuevo(cls, ruta=":memory:"):
        conn = sqlite3.connect(str(ruta))
        conn.executescript(ESQUEMA)
        try:
            conn.execute(
                "CREATE VIRTUAL TABLE pasajes USING fts5(escena UNINDEXED, n UNINDEXED, texto, "
                "tokenize='unicode61 remove_diacritics 2')"
            )
            fts = "1"
        except sqlite3.OperationalError:
            conn.execute("CREATE TABLE pasajes(escena TEXT, n INT, texto TEXT)")
            fts = "0"
        conn.execute("INSERT INTO meta VALUES('fts', ?)", (fts,))
        return cls(conn)

    @classmethod
    def abrir(cls, ruta):
        return cls(sqlite3.connect(str(ruta)))

    def q(self, sql, *args):
        return self.c.execute(sql, args).fetchall()

    def q1(self, sql, *args):
        return self.c.execute(sql, args).fetchone()

    # -------------------------------------------------------------- aplicar
    def aplicar(self, doc, *, escena=None, orden=0, t=None, estado="escrito", origen=None, presentes=()):
        ctx = {"escena": escena, "orden": orden, "t": t, "estado": estado, "origen": origen or escena, "refs": {},
               "presentes": list(presentes)}
        for i, op in enumerate(doc.get("ops", [])):
            tipo = op.get("tipo")
            if tipo not in TIPOS_OP:
                raise ErrorTelar(f"{ctx['origen']}: operación {i} de tipo desconocido {tipo!r}")
            try:
                getattr(self, "_op_" + tipo)(op, i, ctx)
            except KeyError as e:
                raise ErrorTelar(f"{ctx['origen']}: a la operación {i} ({tipo}) le falta el campo {e}") from e

    def _ref(self, valor, ctx):
        if isinstance(valor, str) and valor.startswith("@"):
            if valor[1:] not in ctx["refs"]:
                raise ErrorTelar(f"{ctx['origen']}: referencia local {valor} no definida antes de usarse")
            return ctx["refs"][valor[1:]]
        return valor

    def _id(self, op, i, ctx):
        return op.get("id") or f"{ctx['origen']}#{i}"

    def _t(self, op, ctx):
        if op.get("t") is not None:
            return op["t"]
        return ctx["t"] if ctx["t"] is not None else T_SIEMPRE

    def _op_entidad(self, op, i, ctx):
        eid = op["id"]
        fila = self.q1("SELECT ficha FROM entidades WHERE id=?", eid)
        if fila:
            ficha = json.loads(fila["ficha"])
            ficha.update(op.get("ficha", {}))
            self.c.execute("UPDATE entidades SET ficha=? WHERE id=?", (json.dumps(ficha, ensure_ascii=False), eid))
            for campo in ("nombre", "tipo", "importancia"):
                if campo in op:
                    self.c.execute(f"UPDATE entidades SET {campo}=? WHERE id=?", (op[campo], eid))
        else:
            self.c.execute(
                "INSERT INTO entidades(id, tipo, nombre, importancia, ficha, origen) VALUES(?,?,?,?,?,?)",
                (eid, op.get("clase_entidad", op.get("tipo_entidad", "personaje")), op.get("nombre", eid),
                 op.get("importancia", 2), json.dumps(op.get("ficha", {}), ensure_ascii=False), ctx["origen"]),
            )
        for a in op.get("alias", []):
            if isinstance(a, dict):
                self.c.execute("INSERT OR IGNORE INTO alias VALUES(?,?,?)", (eid, a["alias"], a.get("usado_por")))
            else:
                self.c.execute("INSERT OR IGNORE INTO alias VALUES(?,?,NULL)", (eid, a))

    def _op_hecho(self, op, i, ctx):
        hid = self._id(op, i, ctx)
        modo, dicho_por = modo_de(op)
        verdad = modo in MODOS_VERDAD
        atributo = op.get("atributo", "nota")
        base = base_atributo(atributo)
        tipado = es_tipado(op)
        rig = op.get("rigidez") or (ATRIBUTOS.get(base, {}).get("rigidez", "blando") if tipado else "blando")
        desde = op.get("desde")
        if desde is None:
            eterno = ctx["t"] is None or (rig == "duro" and not op.get("deliberado"))
            desde = T_SIEMPRE if eterno else ctx["t"]
        hasta = op.get("hasta")
        valor = op["valor"]
        valor = valor if isinstance(valor, str) else json.dumps(valor, ensure_ascii=False)
        sujeto = op["sujeto"]
        if tipado and verdad:
            previo = self.q1(
                "SELECT id, valor, desde FROM hechos WHERE sujeto=? AND atributo=? AND clase='tipado' "
                "AND modo='narrador' AND estado!='retirado' AND desde<=? AND (hasta IS NULL OR hasta>?) "
                "ORDER BY desde DESC LIMIT 1", sujeto, atributo, desde, desde)
            if previo and previo["valor"] == valor:
                hid = previo["id"]  # ya consta: no se duplica
                self._saben(op, hid, ctx)
                if op.get("ref"):
                    ctx["refs"][op["ref"]] = hid
                return
            if previo:
                self.c.execute("UPDATE hechos SET hasta=? WHERE id=?", (desde, previo["id"]))
            posterior = self.q1(
                "SELECT MIN(desde) d FROM hechos WHERE sujeto=? AND atributo=? AND clase='tipado' "
                "AND modo='narrador' AND estado!='retirado' AND desde>?", sujeto, atributo, desde)
            if posterior and posterior["d"] is not None and hasta is None:
                hasta = posterior["d"]
        visible = verdad and ctx["estado"] == "escrito" and not op.get("oculto")
        self.c.execute(
            "INSERT INTO hechos VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (hid, sujeto, atributo, valor, "tipado" if tipado else op.get("clase", "libre"), modo, dicho_por,
             op.get("peso", "ambiental"), rig, desde, hasta, ctx["escena"], ctx["orden"], op.get("cita"),
             ctx["estado"], self._ref(op.get("contradice"), ctx), ctx["orden"] if visible else None),
        )
        if visible:
            self._conoce("lector", hid, "sabe", ctx, como="narrado", cita=op.get("cita"))
        if ctx["estado"] == "escrito" and not op.get("oculto"):
            # Lo dicho en voz alta lo oyen los presentes y el lector; lo pensado, solo quien lo piensa y el lector.
            oyentes = []
            if modo == "personaje":
                oyentes = ["lector"] + [q for q in dict.fromkeys(ctx["presentes"] + ([dicho_por] if dicho_por else []))]
            elif modo == "pensamiento":
                oyentes = ["lector"] + ([dicho_por] if dicho_por else [])
            for q in oyentes:
                self._conoce(q, hid, "sabe", ctx, como="oído" if modo == "personaje" else "pensado", cita=op.get("cita"))
        if tipado and verdad and atributo == "portador" and valor not in ("nadie", "desconocido"):
            self._conoce(valor, hid, "sabe", ctx, como="lo lleva")  # quien lleva algo sabe que lo lleva
        if tipado and verdad and not op.get("oculto") and (
                atributo in PROPIOS or atributo.startswith("rasgo:")):
            self._conoce(sujeto, hid, "sabe", ctx, como="propio")  # cada cual conoce lo suyo
        self._saben(op, hid, ctx)
        if op.get("ref"):
            ctx["refs"][op["ref"]] = hid

    def _saben(self, op, hid, ctx):
        for quien in op.get("saben", []):
            self._conoce(quien, hid, "sabe", ctx, como="presenció", cita=op.get("cita"))

    def _conoce(self, quien, hecho, nivel, ctx, como=None, fuente=None, certeza=None, detalle=None, cita=None, t=None):
        if t is None:
            t = ctx["t"] if ctx["t"] is not None else T_SIEMPRE
        self.c.execute(
            "INSERT INTO conocimiento(quien, hecho, nivel, como, fuente, certeza, detalle, t, escena, orden, cita) "
            "VALUES(?,?,?,?,?,?,?,?,?,?,?)",
            (quien, hecho, nivel, como, fuente, certeza, detalle, t, ctx["escena"], ctx["orden"], cita),
        )
        if quien == "lector" and nivel in SABE:
            self.c.execute("UPDATE hechos SET lector_orden=? WHERE id=? AND lector_orden IS NULL", (ctx["orden"], hecho))

    def _op_evento(self, op, i, ctx):
        eid = self._id(op, i, ctx)
        t = self._t(op, ctx)
        self.c.execute("INSERT INTO eventos VALUES(?,?,?,?,?,?)",
                       (eid, ctx["escena"], t, op.get("lugar"), op["descripcion"], op.get("cita")))
        for p in op.get("participantes", []):
            self.c.execute("INSERT INTO evento_part VALUES(?,?,'participante')", (eid, p))
        for p in op.get("testigos", []):
            self.c.execute("INSERT INTO evento_part VALUES(?,?,'testigo')", (eid, p))
        for causa in op.get("causas", []):
            self.c.execute("INSERT INTO evento_causa VALUES(?,?)", (eid, self._ref(causa, ctx)))
        sujeto = (op.get("participantes") or ["mundo"])[0]
        visible = ctx["estado"] == "escrito" and not op.get("oculto")
        self.c.execute(
            "INSERT INTO hechos VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (eid, sujeto, "evento", op["descripcion"], "evento", "narrador", None, op.get("peso", "estructural"),
             "blando", t, None, ctx["escena"], ctx["orden"], op.get("cita"), ctx["estado"], None,
             ctx["orden"] if visible else None),
        )
        if visible:
            self._conoce("lector", eid, "sabe", ctx, como="narrado", cita=op.get("cita"))
        for p in op.get("participantes", []) + op.get("testigos", []):
            self._conoce(p, eid, "sabe", ctx, como="presenció", cita=op.get("cita"), t=t)
        if op.get("ref"):
            ctx["refs"][op["ref"]] = eid

    def _op_conocimiento(self, op, i, ctx):
        nivel = op.get("nivel", "sabe")
        if nivel not in NIVELES:
            raise ErrorTelar(f"{ctx['origen']}: nivel de conocimiento desconocido {nivel!r}")
        self._conoce(op["quien"], self._ref(op["hecho"], ctx), nivel, ctx, como=op.get("como"),
                     fuente=op.get("fuente"), certeza=op.get("certeza"), detalle=op.get("detalle"),
                     cita=op.get("cita"), t=op.get("t"))

    def _op_relacion(self, op, i, ctx):
        t = self._t(op, ctx)
        previa = self.relacion(op["de"], op["a"], t)
        dim = dict(previa["dim"]) if previa else {}
        dim.update(op.get("dim", {}))
        self.c.execute(
            "INSERT INTO relaciones(de, a, dim, publica, privada, nota, t, escena, orden, cita) VALUES(?,?,?,?,?,?,?,?,?,?)",
            (op["de"], op["a"], json.dumps(dim), op.get("publica", previa["publica"] if previa else None),
             op.get("privada", previa["privada"] if previa else None), op.get("nota"), t, ctx["escena"],
             ctx["orden"], op.get("cita")),
        )

    def _op_hilo(self, op, i, ctx):
        hid = op["id"]
        limite = op.get("limite")
        limite_orden = (limite["libro"] * 100000 + limite.get("num", 99999)) if limite else None
        if self.q1("SELECT 1 FROM hilos WHERE id=?", hid):
            for campo in ("nombre", "tipo", "escala", "estado", "descripcion", "siembras_requeridas",
                          "resolucion_viable", "intensidad"):
                if campo in op and campo != "tipo":
                    self.c.execute(f"UPDATE hilos SET {campo}=? WHERE id=?", (op[campo], hid))
            if "clase_hilo" in op:
                self.c.execute("UPDATE hilos SET tipo=? WHERE id=?", (op["clase_hilo"], hid))
            if limite:
                self.c.execute("UPDATE hilos SET limite_orden=? WHERE id=?", (limite_orden, hid))
        else:
            estado = op.get("estado", "planeado" if ctx["estado"] == "base" else "abierto")
            self.c.execute(
                "INSERT INTO hilos VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (hid, op.get("nombre", hid), op.get("clase_hilo", "trama"), op.get("escala", "libro"), estado,
                 op.get("descripcion"), ctx["orden"] if estado != "planeado" else None, limite_orden,
                 op.get("siembras_requeridas", 0), op.get("resolucion_viable"), op.get("intensidad", 5),
                 ctx["orden"] if estado != "planeado" else None, ctx["origen"]),
            )
        for dep in op.get("depende_de", []):
            self.c.execute("INSERT OR REPLACE INTO hilo_dep VALUES(?,?,?)",
                           (hid, dep["hilo"], dep.get("estado", "resuelto")))

    def _op_movimiento(self, op, i, ctx):
        tipo = op["mov"]
        if tipo not in MOVIMIENTOS:
            raise ErrorTelar(f"{ctx['origen']}: movimiento de hilo desconocido {tipo!r}")
        hilo = self.q1("SELECT estado, abierto_orden FROM hilos WHERE id=?", op["hilo"])
        if not hilo:
            raise ErrorTelar(f"{ctx['origen']}: movimiento sobre un hilo inexistente: {op['hilo']}")
        self.c.execute("INSERT INTO movimientos(hilo, tipo, descripcion, escena, orden, cita) VALUES(?,?,?,?,?,?)",
                       (op["hilo"], tipo, op.get("descripcion"), ctx["escena"], ctx["orden"], op.get("cita")))
        nuevo = MOVIMIENTOS[tipo]
        if RANGO_HILO.get(nuevo, 0) < RANGO_HILO.get(hilo["estado"], 0):
            nuevo = hilo["estado"]
        self.c.execute("UPDATE hilos SET estado=?, ultimo_orden=?, abierto_orden=COALESCE(abierto_orden, ?) WHERE id=?",
                       (nuevo, ctx["orden"], ctx["orden"], op["hilo"]))

    def _op_pista(self, op, i, ctx):
        pid = op.get("id") or self._id(op, i, ctx)
        self.c.execute(
            "INSERT INTO pistas VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
            (pid, op.get("hilo"), op["descripcion"], op.get("sutileza", 5), op.get("mecanismo"),
             op.get("clase_pista", "verdadera"), "activa", ctx["escena"], ctx["orden"],
             op.get("cosecha_prevista"), op.get("cita"), ctx["orden"]),
        )
        if op.get("ref"):
            ctx["refs"][op["ref"]] = pid

    def _op_refuerzo(self, op, i, ctx):
        pid = self._ref(op["pista"], ctx)
        self.c.execute("INSERT INTO pista_mov VALUES(?,?,?,?,?)", (pid, "refuerzo", ctx["escena"], ctx["orden"], op.get("cita")))
        self.c.execute("UPDATE pistas SET estado='reforzada', ultimo_orden=? WHERE id=? AND estado!='cosechada'", (ctx["orden"], pid))

    def _op_cosecha(self, op, i, ctx):
        pid = self._ref(op["pista"], ctx)
        self.c.execute("INSERT INTO pista_mov VALUES(?,?,?,?,?)", (pid, "cosecha", ctx["escena"], ctx["orden"], op.get("cita")))
        self.c.execute("UPDATE pistas SET estado='cosechada', ultimo_orden=? WHERE id=?", (ctx["orden"], pid))

    def _op_regla_mundo(self, op, i, ctx):
        self.c.execute("INSERT OR REPLACE INTO reglas_mundo VALUES(?,?,?,?,?)",
                       (op["id"], op.get("nombre", op["id"]), op.get("descripcion"), op.get("coste"), op.get("limite")))

    def _op_distancia(self, op, i, ctx):
        for modo, dias in op["dias"].items():
            self.c.execute("INSERT OR REPLACE INTO distancias VALUES(?,?,?,?)", (op["a"], op["b"], modo, dias))

    def _op_regla_autor(self, op, i, ctx):
        self.c.execute("INSERT OR REPLACE INTO reglas_autor VALUES(?,?,?,?,?)",
                       (op["id"], op.get("categoria", "oficio"), op["regla"], op.get("prioridad", 5),
                        1 if op.get("activa", True) else 0))

    def _op_motivo(self, op, i, ctx):
        self.c.execute("INSERT OR REPLACE INTO motivos VALUES(?,?)", (op["id"], op.get("descripcion")))

    def _op_aparicion(self, op, i, ctx):
        self.c.execute("INSERT INTO motivo_ap VALUES(?,?,?,?)", (op["motivo"], ctx["escena"], ctx["orden"], op.get("cita")))

    def _op_resumen(self, op, i, ctx):
        libro = op.get("libro", ctx["orden"] // 100000)
        self.c.execute("INSERT OR REPLACE INTO resumenes VALUES(?,?,?,?,?)",
                       (op["nivel"], libro, str(op.get("clave", "")), op["texto"], ctx["orden"]))

    def _op_retira(self, op, i, ctx):
        hid = self._ref(op["hecho"], ctx)
        h = self.q1("SELECT * FROM hechos WHERE id=?", hid)
        if not h:
            raise ErrorTelar(f"{ctx['origen']}: se intenta retirar un hecho inexistente: {hid}")
        self.c.execute("UPDATE hechos SET estado='retirado' WHERE id=?", (hid,))
        if h["clase"] == "tipado":  # el hecho anterior recupera su vigencia
            self.c.execute("UPDATE hechos SET hasta=? WHERE sujeto=? AND atributo=? AND hasta=? AND estado!='retirado'",
                           (h["hasta"], h["sujeto"], h["atributo"], h["desde"]))

    def _op_fusiona(self, op, i, ctx):
        de, en = op["de"], op["en"]
        if not self.q1("SELECT 1 FROM entidades WHERE id=?", en):
            raise ErrorTelar(f"{ctx['origen']}: fusión hacia una entidad inexistente: {en}")
        vieja = self.q1("SELECT nombre FROM entidades WHERE id=?", de)
        for tabla, col in (("hechos", "sujeto"), ("hechos", "valor"), ("hechos", "dicho_por"), ("conocimiento", "quien"),
                           ("conocimiento", "fuente"), ("relaciones", "de"), ("relaciones", "a"),
                           ("evento_part", "entidad"), ("eventos", "lugar"), ("escenas", "pov"), ("escenas", "lugar")):
            self.c.execute(f"UPDATE {tabla} SET {col}=? WHERE {col}=?", (en, de))
        self.c.execute("UPDATE OR IGNORE presencia SET entidad=? WHERE entidad=?", (en, de))
        self.c.execute("DELETE FROM presencia WHERE entidad=?", (de,))
        self.c.execute("UPDATE OR IGNORE alias SET entidad=? WHERE entidad=?", (en, de))
        if vieja:
            self.c.execute("INSERT OR IGNORE INTO alias VALUES(?,?,NULL)", (en, vieja["nombre"]))
        self.c.execute("UPDATE entidades SET fusionada_en=? WHERE id=?", (en, de))

    # --------------------------------------------------------------- escenas
    def aplicar_escena(self, contrato, delta, texto, paquete_meta=None, lectura=None):
        sid = contrato["id"]
        libro, num = partir_id(sid)
        orden = orden_de(sid)
        meta = delta.get("meta", {})
        presentes = delta.get("presentes") or contrato.get("presentes", [])
        self.c.execute(
            "INSERT INTO escenas VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (sid, libro, num, orden, contrato.get("capitulo"), contrato.get("pov"), contrato.get("lugar"),
             contrato["t"], meta.get("t_fin", contrato.get("t_fin", contrato["t"])),
             1 if contrato.get("t_incierto") else 0, contrato.get("modo", "normal"),
             meta.get("tipo", contrato.get("tipo")), delta.get("resumen"), meta.get("tension"),
             meta.get("gancho", contrato.get("gancho")), len(texto.split()), contrato.get("giro")),
        )
        for e in presentes:
            self.c.execute("INSERT OR IGNORE INTO presencia VALUES(?,?)", (sid, e))
        if contrato.get("lugar") and contrato.get("modo", "normal") == "normal":
            auto = {"ops": [{"tipo": "hecho", "sujeto": e, "atributo": "ubicacion", "valor": contrato["lugar"],
                             "id": f"{sid}@ubi:{e}", "oculto": True} for e in presentes]}
            self.aplicar(auto, escena=sid, orden=orden, t=contrato["t"])
        self.aplicar(delta, escena=sid, orden=orden, t=contrato["t"], presentes=presentes)
        for u in delta.get("usa", []):
            self.c.execute("INSERT INTO usos VALUES(?,?,?)", (sid, u.get("tipo"), json.dumps(u, ensure_ascii=False)))
        for h in (paquete_meta or {}).get("hechos", []):
            self.c.execute("INSERT OR IGNORE INTO dependencias VALUES(?,?)", (sid, h))
        for n, parrafo in enumerate(p for p in texto.split("\n\n") if p.strip()):
            self.c.execute("INSERT INTO pasajes(escena, n, texto) VALUES(?,?,?)", (sid, n, parrafo.strip()))
        if lectura:
            self.c.execute("INSERT OR REPLACE INTO lecturas VALUES(?,?)", (sid, json.dumps(lectura, ensure_ascii=False)))

    # -------------------------------------------------------------- consultas
    def entidad(self, eid):
        f = self.q1("SELECT * FROM entidades WHERE id=?", eid)
        if not f:
            return None
        d = dict(f)
        d["ficha"] = json.loads(d["ficha"])
        d["alias"] = [a["alias"] for a in self.q("SELECT alias FROM alias WHERE entidad=?", eid)]
        return d

    def existe(self, eid):
        return self.q1("SELECT 1 FROM entidades WHERE id=? AND fusionada_en IS NULL", eid) is not None

    def resolver(self, nombre):
        """Encuentra una entidad por id, nombre o alias (sin distinguir mayúsculas)."""
        f = self.q1("SELECT id, fusionada_en FROM entidades WHERE id=? OR lower(nombre)=lower(?) ORDER BY fusionada_en IS NOT NULL",
                    nombre, nombre)
        if f:
            return f["fusionada_en"] or f["id"]
        f = self.q1("SELECT entidad id FROM alias WHERE lower(alias)=lower(?)", nombre)
        return f["id"] if f else None

    def nombre(self, eid):
        f = self.q1("SELECT nombre FROM entidades WHERE id=?", eid)
        return f["nombre"] if f else eid

    def vigente(self, sujeto, atributo, t):
        return self.q1(
            "SELECT * FROM hechos WHERE sujeto=? AND atributo=? AND clase='tipado' AND modo='narrador' "
            "AND estado!='retirado' AND desde<=? AND (hasta IS NULL OR hasta>?) ORDER BY desde DESC LIMIT 1",
            sujeto, atributo, t, t)

    def estado(self, sujeto, t):
        return self.q(
            "SELECT * FROM hechos WHERE sujeto=? AND clase='tipado' AND modo='narrador' AND estado!='retirado' "
            "AND desde<=? AND (hasta IS NULL OR hasta>?) ORDER BY atributo", sujeto, t, t)

    def libres(self, sujeto, t, solo_estructural=False):
        sql = ("SELECT * FROM hechos WHERE sujeto=? AND clase!='tipado' AND estado!='retirado' "
               "AND desde<=? AND (hasta IS NULL OR hasta>?)")
        if solo_estructural:
            sql += " AND peso='estructural'"
        return self.q(sql + " ORDER BY (peso='estructural') DESC, orden DESC", sujeto, t, t)

    def hecho(self, hid):
        return self.q1("SELECT * FROM hechos WHERE id=?", hid)

    def nivel(self, quien, hecho, t=None, orden=None):
        """Último nivel de conocimiento. Para el lector cuenta el orden narrativo; para un personaje, el tiempo."""
        if quien == "lector":
            f = self.q1("SELECT * FROM conocimiento WHERE quien='lector' AND hecho=? AND orden<=? ORDER BY orden DESC, n DESC LIMIT 1",
                        hecho, orden if orden is not None else 10**12)
        else:
            f = self.q1("SELECT * FROM conocimiento WHERE quien=? AND hecho=? AND t<=? ORDER BY t DESC, orden DESC, n DESC LIMIT 1",
                        quien, hecho, T_INF if t is None else t)
        return f

    def sabe(self, quien, hecho, t=None, orden=None):
        f = self.nivel(quien, hecho, t, orden)
        return bool(f and f["nivel"] in SABE)

    def conocimiento_de(self, quien, t=None, orden=None):
        """Lo que alguien sabe en un punto: una fila por hecho, con su último nivel."""
        if quien == "lector":
            lim = orden if orden is not None else 10**12
            filas = self.q(
                "SELECT k.*, h.sujeto, h.atributo, h.valor, h.peso, h.modo, h.clase FROM conocimiento k JOIN hechos h ON h.id=k.hecho "
                "WHERE k.quien='lector' AND k.orden<=? AND h.estado!='retirado' AND k.n=(SELECT n FROM conocimiento k2 "
                "WHERE k2.quien='lector' AND k2.hecho=k.hecho AND k2.orden<=? ORDER BY k2.orden DESC, k2.n DESC LIMIT 1)", lim, lim)
        else:
            lim = T_INF if t is None else t
            filas = self.q(
                "SELECT k.*, h.sujeto, h.atributo, h.valor, h.peso, h.modo, h.clase FROM conocimiento k JOIN hechos h ON h.id=k.hecho "
                "WHERE k.quien=? AND k.t<=? AND h.estado!='retirado' AND k.n=(SELECT n FROM conocimiento k2 "
                "WHERE k2.quien=k.quien AND k2.hecho=k.hecho AND k2.t<=? ORDER BY k2.t DESC, k2.orden DESC, k2.n DESC LIMIT 1)",
                quien, lim, lim)
        return filas

    def quien_sabe(self, hecho, t=None):
        lim = T_INF if t is None else t
        return self.q(
            "SELECT k.* FROM conocimiento k WHERE k.hecho=? AND k.t<=? AND k.n=(SELECT n FROM conocimiento k2 "
            "WHERE k2.quien=k.quien AND k2.hecho=k.hecho AND k2.t<=? ORDER BY k2.t DESC, k2.orden DESC, k2.n DESC LIMIT 1)",
            hecho, lim, lim)

    def relacion(self, de, a, t=None):
        f = self.q1("SELECT * FROM relaciones WHERE de=? AND a=? AND t<=? ORDER BY t DESC, orden DESC, n DESC LIMIT 1",
                    de, a, T_INF if t is None else t)
        if not f:
            return None
        d = dict(f)
        d["dim"] = json.loads(d["dim"])
        return d

    def ancestros(self, lugar):
        cadena, visto = [], set()
        while lugar and lugar not in visto:
            cadena.append(lugar)
            visto.add(lugar)
            e = self.entidad(lugar)
            lugar = e["ficha"].get("dentro") if e else None
        return cadena

    def mismo_lugar(self, a, b):
        return a == b or a in self.ancestros(b) or b in self.ancestros(a)

    def distancia(self, a, b):
        """Días mínimos de viaje entre dos lugares (o sus contenedores). None si no consta."""
        mejor = None
        for x in self.ancestros(a):
            for y in self.ancestros(b):
                f = self.q1("SELECT MIN(dias) d FROM distancias WHERE (a=? AND b=?) OR (a=? AND b=?)", x, y, y, x)
                if f and f["d"] is not None and (mejor is None or f["d"] < mejor):
                    mejor = f["d"]
            if mejor is not None:
                break
        return mejor

    def avistamientos(self, entidad, excluir=None):
        """(tiempo, lugar, origen) en que consta dónde estaba alguien, por orden de tiempo."""
        filas = self.q(
            "SELECT e.t_fin t, e.lugar lugar, e.id origen FROM presencia p JOIN escenas e ON e.id=p.escena "
            "WHERE p.entidad=? AND e.modo='normal' AND e.lugar IS NOT NULL", entidad)
        filas += self.q(
            "SELECT desde t, valor lugar, COALESCE(escena, id) origen FROM hechos WHERE sujeto=? AND atributo='ubicacion' "
            "AND clase='tipado' AND modo='narrador' AND estado!='retirado' AND desde>?", entidad, T_SIEMPRE)
        return sorted(((f["t"], f["lugar"], f["origen"]) for f in filas if f["origen"] != excluir), key=lambda x: x[0])

    def hilos_abiertos(self):
        return self.q("SELECT * FROM hilos WHERE estado NOT IN ('resuelto','abandonado','planeado') ORDER BY intensidad DESC")

    def buscar(self, consulta, limite=8):
        if self.fts:
            terminos = " OR ".join('"' + w.replace('"', "") + '"' for w in consulta.split() if w.strip())
            if not terminos:
                return []
            try:
                return self.q("SELECT escena, n, texto FROM pasajes WHERE pasajes MATCH ? ORDER BY rank LIMIT ?", terminos, limite)
            except sqlite3.OperationalError:
                pass
        return self.q("SELECT escena, n, texto FROM pasajes WHERE texto LIKE ? LIMIT ?", f"%{consulta}%", limite)

    def max_orden(self):
        f = self.q1("SELECT MAX(orden) m FROM escenas")
        return f["m"] or 0


# ------------------------------------------------------------- construcción
def _cargar_escena(proyecto, sid):
    delta = leer_json(proyecto.ruta(sid, "delta"))
    contrato = proyecto.contrato(sid)
    texto = proyecto.texto(sid, pendiente=False)
    pm = proyecto.ruta(sid, "paquete_meta")
    lec = proyecto.ruta(sid, "lectura")
    return contrato, delta, texto, (leer_json(pm) if pm.exists() else None), (leer_json(lec) if lec.exists() else None)


def comprobar_congelados(proyecto):
    """Los libros congelados no pueden cambiar: se comparan las huellas guardadas."""
    for libro in proyecto.libros():
        sello = proyecto.congelado(libro)
        if not sello:
            continue
        for rel, h in sello["huellas"].items():
            ruta = proyecto.raiz / rel
            if not ruta.exists() or huella(ruta) != h:
                raise ErrorTelar(f"El libro {libro} está congelado y «{rel}» ha cambiado o falta. "
                                 "Lo publicado no se toca: resuélvelo en un libro posterior.")


def construir(proyecto, ruta=":memory:", antes_de=None):
    """Reconstruye el canon desde los archivos. Con antes_de=ID se detiene justo antes de esa escena."""
    comprobar_congelados(proyecto)
    canon = Canon.nuevo(ruta)
    for base in proyecto.bases():
        canon.aplicar(leer_json(base), estado="base", origen=f"base/{base.stem}")
    limite = orden_de(antes_de) if antes_de else None
    for sid in proyecto.escenas_aprobadas():
        if limite is not None and orden_de(sid) >= limite:
            break
        canon.aplicar_escena(*_cargar_escena(proyecto, sid))
    canon.c.commit()
    return canon


def firma(proyecto):
    """Huella barata del estado de los archivos: si cambia, la base derivada está anticuada."""
    partes = []
    rutas = list(proyecto.bases())
    for sid in proyecto.escenas_aprobadas():
        rutas += [proyecto.ruta(sid, x) for x in ("delta", "contrato", "escena", "paquete_meta", "lectura")]
    for r in rutas:
        if r.exists():
            s = r.stat()
            partes.append(f"{r.name}:{s.st_size}:{s.st_mtime_ns}")
    return hashlib.sha256("|".join(partes).encode()).hexdigest()


def reconstruir(proyecto):
    proyecto.db.parent.mkdir(parents=True, exist_ok=True)
    tmp = proyecto.db.with_suffix(".tmp")
    for sufijo in ("", "-journal"):
        p = tmp.parent / (tmp.name + sufijo)
        if p.exists():
            p.unlink()
    canon = construir(proyecto, tmp)
    canon.c.execute("INSERT OR REPLACE INTO meta VALUES('firma', ?)", (firma(proyecto),))
    canon.c.commit()
    canon.c.close()
    tmp.replace(proyecto.db)
    return Canon.abrir(proyecto.db)


def canon_para(proyecto, sid):
    """Canon tal como estaba justo antes de la escena indicada."""
    aprobadas = proyecto.escenas_aprobadas()
    if not aprobadas or orden_de(sid) > orden_de(aprobadas[-1]):
        if not proyecto.db.exists():
            return reconstruir(proyecto)
        canon = Canon.abrir(proyecto.db)
        f = canon.q1("SELECT v FROM meta WHERE k='firma'")
        if f and f["v"] == firma(proyecto):
            return canon
        canon.c.close()
        return reconstruir(proyecto)
    return construir(proyecto, antes_de=sid)
