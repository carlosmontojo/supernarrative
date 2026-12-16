"""Pruebas de Telar. Ejecutar con: python3 -m unittest discover -s tests -v"""

import io
import json
import shutil
import sqlite3
import tempfile
import time
import unittest
import warnings
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

import fabrica as F
from telar import ErrorTelar
from telar.canon import T_INF, canon_para, construir, reconstruir
from telar.cli import main
from telar.contexto import compilar
from telar.informes import impacto
from telar.proyecto import Proyecto, escribir_json, leer_json

RAIZ = Path(__file__).resolve().parent.parent

import os  # noqa: E402
import subprocess  # noqa: E402
import sys  # noqa: E402

# Las pruebas no deben compararse con las novelas reales del autor ni tocar su novela activa.
os.environ["TELAR_RAIZ"] = tempfile.mkdtemp(prefix="telar-raiz-")

# Escena limpia que sirve de base para sembrar errores (t=3, en el faro, Irene y Marcos).
TEXTO_3 = """Irene encontró a Marcos esperando al pie del faro, con el sombrero en la mano.

—Vengo por la carta —dijo él—. Si usted ya la ha leído.

—La he leído —contestó Irene—. Y sigo sin saber quién la escribió.

Marcos miró hacia el mar. La marea subía despacio, sin prisa por llegar a ninguna parte.
"""
DELTA_3 = {"escena": "L01-E003", "resumen": "Marcos vuelve por la carta; Irene admite que no sabe quién la escribió.",
           "meta": {"tension": 5, "tipo": "conflicto", "gancho": "pregunta", "t_fin": 3.05},
           "presentes": ["irene", "marcos"],
           "ops": [
               {"tipo": "movimiento", "hilo": "h-carta", "mov": "resolver", "descripcion": "Irene ha leído la carta",
                "cita": "La he leído"},
               {"tipo": "hecho", "sujeto": "marcos", "atributo": "emocion", "valor": "inquieto",
                "cita": "Marcos miró hacia el mar."},
           ]}


def C3(**kw):
    base = dict(presentes=["irene", "marcos"], lugar="faro", t=3.0, hilos=["h-carta"])
    base.update(kw)
    return F.contrato("L01-E003", **base)


def con(delta, *ops, usa=None, **campos):
    d = json.loads(json.dumps(delta))
    d["ops"] += list(ops)
    if usa:
        d.setdefault("usa", []).extend(usa)
    d.update(campos)
    return d


def callar(f, *a):
    with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
        return f(*a)


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        warnings.simplefilter("ignore", ResourceWarning)
        cls.tmp = Path(tempfile.mkdtemp(prefix="telar-"))
        cls.proy = callar(F.crear, cls.tmp / "p")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def canon(self):
        return reconstruir(self.proy)


class Canon(Base):
    def test_estado_en_el_tiempo(self):
        c = self.canon()
        self.assertEqual(c.vigente("lucia", "vital", 1.2), None)
        self.assertEqual(c.vigente("lucia", "vital", 2)["valor"], "muerto")
        self.assertEqual(c.vigente("irene", "ubicacion", 1.2)["valor"], "faro")
        self.assertEqual(c.vigente("irene", "ubicacion", 2)["valor"], "pueblo")
        self.assertEqual(c.vigente("irene", "rasgo:ojos", -500)["valor"], "verdes")  # lo duro vale desde siempre

    def test_conocimiento_por_tiempo_y_por_orden(self):
        c = self.canon()
        self.assertTrue(c.sabe("marcos", "f-padre", t=0))
        self.assertFalse(c.sabe("irene", "f-padre", t=99))
        self.assertFalse(c.sabe("lector", "f-padre", orden=10**9))  # el canon base está oculto al lector
        muerte = c.vigente("lucia", "vital", 2)["id"]
        self.assertFalse(c.sabe("irene", muerte, t=1.2))
        self.assertTrue(c.sabe("irene", muerte, t=1.6))
        self.assertFalse(c.sabe("lector", muerte, orden=100001))
        self.assertTrue(c.sabe("lector", muerte, orden=100002))

    def test_canon_anterior_a_una_escena(self):
        antes = canon_para(self.proy, "L01-E002")
        self.assertIsNone(antes.vigente("lucia", "vital", 99))
        self.assertEqual(antes.q1("SELECT COUNT(*) n FROM escenas")["n"], 1)

    def test_hilos_y_pistas(self):
        c = self.canon()
        self.assertEqual(c.q1("SELECT estado FROM hilos WHERE id='h-carta'")["estado"], "desarrollo")
        self.assertEqual(c.q1("SELECT COUNT(*) n FROM pistas WHERE hilo='h-padre'")["n"], 1)

    def test_distancias_con_lugares_contenidos(self):
        c = self.canon()
        self.assertEqual(c.distancia("faro", "ciudad"), 2)
        self.assertTrue(c.mismo_lugar("faro", "pueblo"))
        self.assertIsNone(c.distancia("faro", "isla"))

    def test_mentira_enlazada_retiro_y_fusion(self):
        c = construir(self.proy)
        c.aplicar({"ops": [
            {"tipo": "hecho", "ref": "m", "sujeto": "marcos", "clase": "libre", "modo": "personaje:marcos",
             "valor": "El padre de Irene murió en el mar", "contradice": "f-padre"},
            {"tipo": "conocimiento", "quien": "irene", "hecho": "f-padre", "nivel": "cree_falso", "detalle": "su padre murió en el mar"},
            {"tipo": "entidad", "id": "viejo", "nombre": "el viejo del puerto"},
            {"tipo": "hecho", "sujeto": "viejo", "atributo": "ocupacion", "valor": "redero"},
            {"tipo": "fusiona", "de": "viejo", "en": "tomas"},
            {"tipo": "hecho", "ref": "e", "sujeto": "irene", "atributo": "emocion", "valor": "furiosa"},
            {"tipo": "retira", "hecho": "@e", "motivo": "error de extracción"},
        ]}, escena="L01-E009", orden=100009, t=5)
        mentira = c.q1("SELECT * FROM hechos WHERE contradice='f-padre'")
        self.assertEqual((mentira["modo"], mentira["dicho_por"]), ("personaje", "marcos"))
        self.assertIsNone(c.vigente("marcos", "nota", 9))  # un dicho no es verdad del canon
        self.assertEqual(c.nivel("irene", "f-padre", t=9)["nivel"], "cree_falso")
        self.assertEqual(c.vigente("tomas", "ocupacion", 9)["valor"], "redero")
        self.assertEqual(c.resolver("el viejo del puerto"), "tomas")
        self.assertIsNone(c.vigente("irene", "emocion", 9))

    def test_insertar_en_el_pasado_no_pisa_el_futuro(self):
        c = construir(self.proy)
        c.aplicar({"ops": [{"tipo": "hecho", "sujeto": "irene", "atributo": "ubicacion", "valor": "ciudad"}]},
                  escena="L01-E008", orden=100008, t=-100)
        self.assertEqual(c.vigente("irene", "ubicacion", -50)["valor"], "ciudad")
        self.assertEqual(c.vigente("irene", "ubicacion", 2)["valor"], "pueblo")

    def test_la_base_se_reconstruye_identica(self):
        a = reconstruir(self.proy)
        volcado = lambda c: [tuple(r) for t in ("hechos", "conocimiento", "movimientos", "relaciones") for r in c.q(f"SELECT * FROM {t} ORDER BY 1")]
        v1 = volcado(a)
        a.c.close()
        self.proy.db.unlink()
        self.assertEqual(v1, volcado(reconstruir(self.proy)))


class EscenaLimpia(Base):
    def test_sin_falsas_alarmas(self):
        inf = F.probar(self.proy, C3(), TEXTO_3, DELTA_3)
        self.assertEqual(F.codigos(inf, "bloqueante"), set(), inf)
        self.assertEqual(F.codigos(inf, "importante"), set(), inf)


# Cada caso siembra un error concreto y exige que salte el código esperado con la gravedad esperada.
SEMBRADOS = [
    ("muerto que reaparece", "muerto_presente", "bloqueante",
     lambda: (C3(presentes=["irene", "marcos", "lucia"]), TEXTO_3, con(DELTA_3, presentes=["irene", "marcos", "lucia"]))),
    ("viaje imposible", "viaje_imposible", "bloqueante",
     lambda: (C3(lugar="ciudad", t=1.9), TEXTO_3, con(DELTA_3, meta={"t_fin": 1.95}))),
    ("ubicuidad", "ubicuidad", "bloqueante",
     lambda: (C3(lugar="isla", t=1.5, presentes=["irene"]), TEXTO_3, con(DELTA_3, presentes=["irene"], meta={"t_fin": 1.5}))),
    ("conocimiento imposible", "conocimiento_imposible", "bloqueante",
     lambda: (C3(), TEXTO_3, con(DELTA_3, usa=[{"tipo": "conocimiento", "quien": "irene", "hecho": "f-padre", "cita": "La he leído"}]))),
    ("rasgo físico contradictorio (delta)", "contradiccion_dura", "bloqueante",
     lambda: (C3(), TEXTO_3, con(DELTA_3, {"tipo": "hecho", "sujeto": "irene", "atributo": "rasgo:ojos", "valor": "azules", "cita": "La he leído"}))),
    ("rasgo físico contradictorio (texto)", "rasgo_dudoso", "importante",
     lambda: (C3(), TEXTO_3 + "\nIrene lo miró con sus ojos azules, muy quieta.\n", DELTA_3)),
    ("edad incoherente", "edad_incoherente", "bloqueante",
     lambda: (C3(), TEXTO_3, con(DELTA_3, {"tipo": "hecho", "sujeto": "irene", "atributo": "edad", "valor": "25", "cita": "La he leído"}))),
    ("resurrección", "resurreccion", "bloqueante",
     lambda: (C3(), TEXTO_3, con(DELTA_3, {"tipo": "hecho", "sujeto": "lucia", "atributo": "vital", "valor": "vivo", "cita": "La he leído"}))),
    ("cita inventada", "cita_inexistente", "bloqueante",
     lambda: (C3(), TEXTO_3, con(DELTA_3, {"tipo": "hecho", "sujeto": "marcos", "atributo": "fisico", "valor": "herido", "cita": "Marcos sangraba por el costado."}))),
    ("afirmación sin cita", "sin_cita", "bloqueante",
     lambda: (C3(), TEXTO_3, con(DELTA_3, {"tipo": "evento", "descripcion": "Marcos amenaza a Irene", "participantes": ["marcos", "irene"]}))),
    ("entidad inexistente", "entidad_desconocida", "bloqueante",
     lambda: (C3(), TEXTO_3, con(DELTA_3, {"tipo": "hecho", "sujeto": "ramon", "atributo": "emocion", "valor": "triste", "cita": "La he leído"}))),
    ("hilo resuelto antes que su dependencia", "dependencia_hilo", "bloqueante",
     lambda: (C3(), TEXTO_3, dict(DELTA_3, ops=[{"tipo": "movimiento", "hilo": "h-padre", "mov": "resolver", "descripcion": "x", "cita": "La he leído"}]))),
    ("giro sin siembras", "giro_sin_siembras", "importante",
     lambda: (C3(), TEXTO_3, con(DELTA_3, {"tipo": "movimiento", "hilo": "h-padre", "mov": "giro", "descripcion": "x", "cita": "La he leído"}))),
    ("revelación prohibida por el contrato", "revelacion_prohibida", "bloqueante",
     lambda: (C3(no_revelar=["f-padre"]), TEXTO_3, con(DELTA_3, {"tipo": "conocimiento", "quien": "lector", "hecho": "f-padre", "cita": "La he leído"}))),
    ("objeto que tiene otro", "objeto_no_poseido", "importante",
     lambda: (C3(), TEXTO_3, con(DELTA_3, usa=[{"tipo": "objeto", "quien": "marcos", "objeto": "llave", "cita": "con el sombrero en la mano"}]))),
    ("regla del mundo sin pagar el coste", "coste_no_pagado", "importante",
     lambda: (C3(), TEXTO_3, con(DELTA_3, usa=[{"tipo": "regla", "regla": "r-marea", "cita": "La marea subía despacio"}]))),
    ("cambio de usted a tú sin declarar", "cambio_no_declarado", "importante",
     lambda: (C3(), TEXTO_3, con(DELTA_3, {"tipo": "hecho", "sujeto": "irene", "atributo": "trato:marcos", "valor": "tú", "cita": "La he leído"}))),
    ("hilo vencido", "hilo_vencido", "importante",
     lambda: (C3(), TEXTO_3, dict(DELTA_3, ops=DELTA_3["ops"][1:]))),
    ("obligación del contrato incumplida", "obligacion_incumplida", "importante",
     lambda: (C3(obligaciones=[{"tipo": "conocimiento", "quien": "irene"}]), TEXTO_3, DELTA_3)),
    ("fuente que no sabe lo que cuenta", "fuente_no_sabe", "importante",
     lambda: (C3(), TEXTO_3, con(DELTA_3, {"tipo": "conocimiento", "quien": "marcos", "hecho": "f-padre", "fuente": "irene", "cita": "La he leído"}))),
    ("orden temporal roto", "orden_temporal", "bloqueante",
     lambda: (C3(t=1.2, despues_de=["L01-E002"]), TEXTO_3, con(DELTA_3, meta={"t_fin": 1.25}))),
    ("atributo fuera del vocabulario", "atributo_desconocido", "bloqueante",
     lambda: (C3(), TEXTO_3, con(DELTA_3, {"tipo": "hecho", "clase": "tipado", "sujeto": "irene", "atributo": "color_de_ojos", "valor": "verdes", "cita": "La he leído"}))),
    ("diálogo con guion", "tipografia", "importante",
     lambda: (C3(), TEXTO_3.replace("—Vengo por la carta —dijo él—.", "- Vengo por la carta - dijo él."), DELTA_3)),
    ("prosa automática", "tics", "importante",
     lambda: (C3(), TEXTO_3 + "\nUn escalofrío le recorrió la espalda. Tragó saliva. Sintió un nudo en la garganta.\n", DELTA_3)),
    ("mención de alguien fuera del contexto", "mencion_sin_contexto", "nota",
     lambda: (C3(), TEXTO_3 + "\nPensó en Tomás, que seguiría en el muelle.\n", DELTA_3)),
    ("nombre propio que no existe en el canon", "nombre_desconocido", "nota",
     lambda: (C3(), TEXTO_3 + "\nPensó que debía avisar a Ramiro antes del anochecer.\n", DELTA_3)),
]


class ErroresSembrados(Base):
    def test_cada_error_sembrado_se_detecta(self):
        fallos = []
        for nombre, codigo, grav, caso in SEMBRADOS:
            c, texto, delta = caso()
            inf = F.probar(self.proy, c, texto, delta)
            if codigo not in F.codigos(inf, grav):
                fallos.append(f"{nombre}: esperaba {codigo} ({grav}); salió {sorted((h['codigo'], h['grav']) for h in inf)}")
        self.assertEqual(fallos, [], "\n".join(fallos))

    def test_tiempo_incierto_no_bloquea(self):
        inf = F.probar(self.proy, C3(lugar="ciudad", t=1.9, t_incierto=True), TEXTO_3, con(DELTA_3, meta={"t_fin": 1.95}))
        self.assertIn("viaje_imposible", F.codigos(inf, "importante"))
        self.assertNotIn("viaje_imposible", F.codigos(inf, "bloqueante"))

    def test_recuerdo_admite_a_los_muertos(self):
        inf = F.probar(self.proy, C3(presentes=["irene", "lucia"], modo="recuerdo"), TEXTO_3, con(DELTA_3, presentes=["irene", "lucia"]))
        self.assertNotIn("muerto_presente", F.codigos(inf))

    def test_lo_deliberado_no_es_contradiccion(self):
        op = {"tipo": "hecho", "sujeto": "irene", "atributo": "trato:marcos", "valor": "tú", "deliberado": True, "cita": "La he leído"}
        self.assertNotIn("cambio_no_declarado", F.codigos(F.probar(self.proy, C3(), TEXTO_3, con(DELTA_3, op))))

    def test_aprender_y_usar_en_la_misma_escena(self):
        delta = con(DELTA_3, {"tipo": "conocimiento", "quien": "irene", "hecho": "f-padre", "fuente": "marcos", "cita": "Vengo por la carta"},
                    usa=[{"tipo": "conocimiento", "quien": "irene", "hecho": "f-padre", "cita": "La he leído"}])
        self.assertEqual(F.codigos(F.probar(self.proy, C3(), TEXTO_3, delta), "bloqueante"), set())


class Contexto(Base):
    def paquete(self, **kw):
        c = C3(**kw)
        escribir_json(self.proy.ruta("L01-E003", "contrato"), c)
        try:
            return compilar(canon_para(self.proy, "L01-E003"), self.proy, self.proy.contrato("L01-E003"))
        finally:
            self.proy.ruta("L01-E003", "contrato").unlink()

    def test_contenido(self):
        md, meta = self.paquete(no_revelar=["f-padre"])
        self.assertIn("La información se gana", md)
        self.assertIn("rasgo:ojos: verdes", md)
        self.assertIn("edad: 30 años", md)
        self.assertIn("trata a Marcos de usted", md)
        self.assertRegex(md, r"### Irene[\s\S]*\*\*NO sabe\*\*[^\n]*Marcos es el padre de Irene")
        self.assertIn("prohibido revelarlo en esta escena", md)
        self.assertIn("La carta sin firma", md)
        self.assertIn("Lucía muere", md)  # resumen de la escena anterior
        self.assertIn("tocaban a muerto", md)  # prosa de la escena anterior
        self.assertIn("f-padre", meta["hechos"])
        self.assertNotIn("### Tomás", md)  # quien no está en la escena no ocupa sitio, salvo en el índice
        self.assertIn("`tomas` Tomás", md)

    def test_presupuesto(self):
        _, meta = self.paquete()
        self.assertLess(meta["caracteres"], self.proy.cfg["presupuesto"]["total"])

    def test_dependencias_e_impacto(self):
        callar(F.aprobar, self.proy, C3(), TEXTO_3, DELTA_3)
        try:
            datos = impacto(reconstruir(self.proy), "f-padre")
            self.assertIn("L01-E003", datos["lo_usaron"])
        finally:
            for t in ("escena", "delta", "paquete", "paquete_meta", "contrato"):
                self.proy.ruta("L01-E003", t).unlink()
            reconstruir(self.proy)


class Flujo(unittest.TestCase):
    def setUp(self):
        warnings.simplefilter("ignore", ResourceWarning)
        self.tmp = Path(tempfile.mkdtemp(prefix="telar-"))
        self.proy = callar(F.crear, self.tmp / "p")
        self.p = ["-p", str(self.proy.raiz)]

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_commit_exige_aprobacion_y_bloquea_errores(self):
        F.pendiente(self.proy, C3(), TEXTO_3, DELTA_3)
        self.assertEqual(callar(main, self.p + ["commit", "L01-E003"]), 2)  # sin --aprobado no se escribe nada
        self.assertFalse(self.proy.ruta("L01-E003", "delta").exists())
        malo = con(DELTA_3, {"tipo": "hecho", "sujeto": "lucia", "atributo": "vital", "valor": "vivo", "cita": "La he leído"})
        escribir_json(self.proy.ruta("L01-E003", "delta_pendiente"), malo)
        self.assertEqual(callar(main, self.p + ["commit", "L01-E003", "--aprobado"]), 3)
        self.assertFalse(self.proy.ruta("L01-E003", "delta").exists())
        escribir_json(self.proy.ruta("L01-E003", "delta_pendiente"), DELTA_3)
        self.assertEqual(callar(main, self.p + ["commit", "L01-E003", "--aprobado"]), 0)
        self.assertEqual(reconstruir(self.proy).q1("SELECT estado FROM hilos WHERE id='h-carta'")["estado"], "resuelto")

    def test_comandos_de_consulta_e_informes(self):
        for cmd in (["consultar", "estado", "Irene"], ["consultar", "estado", "la farera", "--en", "L01-E002"], ["consultar", "sabe", "Marcos"],
                    ["consultar", "sabe", "lector"], ["consultar", "quien-sabe", "padre"], ["consultar", "hilos"],
                    ["consultar", "pistas"], ["consultar", "buscar", "lacre"], ["consultar", "tiempo"],
                    ["consultar", "relacion", "Irene", "Marcos"], ["auditar"], ["impacto", "f-padre"], ["reverificar"],
                    ["exportar"], ["diff", "L01-E001"], ["verificar", "L01-E002", "--json"]):
            salida = io.StringIO()
            with redirect_stdout(salida), redirect_stderr(salida):
                self.assertEqual(main(self.p + cmd), 0, f"{cmd}: {salida.getvalue()}")
            self.assertTrue(salida.getvalue().strip(), cmd)
        self.assertEqual(callar(main, self.p + ["consultar", "estado", "Nadie"]), 3)

    def test_busqueda_en_el_manuscrito(self):
        filas = reconstruir(self.proy).buscar("lacre rojo")
        self.assertTrue(any("lacre" in f["texto"] for f in filas))

    def test_congelar_exige_saldar_la_deuda_y_luego_protege(self):
        self.assertEqual(callar(main, self.p + ["congelar", "1", "--aprobado"]), 3)  # h-carta sigue abierto
        callar(F.aprobar, self.proy, C3(), TEXTO_3, DELTA_3)
        self.assertEqual(callar(main, self.p + ["deuda", "1"]), 0)
        self.assertEqual(callar(main, self.p + ["congelar", "1"]), 2)
        self.assertEqual(callar(main, self.p + ["congelar", "1", "--aprobado"]), 0)
        self.proy.ruta("L01-E001", "escena").write_text("otra cosa", "utf-8")
        with self.assertRaises(ErrorTelar):
            reconstruir(self.proy)

    def test_prueba_ciega_de_voz(self):
        self.assertEqual(callar(main, self.p + ["voces", "preparar", "L01-E001"]), 0)
        d = self.proy.raiz / ".telar" / "voces"
        escribir_json(d / "respuestas.json", leer_json(d / "clave.json"))
        self.assertEqual(callar(main, self.p + ["voces", "puntuar"]), 0)

    def test_importar_supernarrative(self):
        esquema = RAIZ / "legacy" / "supernarrative" / "db" / "schema.sql"
        db = self.tmp / "sn.db"
        conn = sqlite3.connect(db)
        conn.executescript(esquema.read_text("utf-8"))
        conn.executescript("""
            INSERT INTO projects(id, name) VALUES('p', 'Novela');
            INSERT INTO locations(id, project_id, name) VALUES('l1', 'p', 'Venecia');
            INSERT INTO characters(id, project_id, name, role, status, current_location_id, motivation)
                VALUES('c1', 'p', 'Lucrezia', 'protagonist', 'alive', 'l1', 'vengar a su madre'), ('c2', 'p', 'Benedetta', 'secondary', 'dead', NULL, NULL);
            INSERT INTO story_facts(id, project_id, category, description, significance) VALUES('f1', 'p', 'secret', 'Benedetta es la madre de Lucrezia', 9);
            INSERT INTO knowledge_states(project_id, knower_id, fact_id, knowledge_level) VALUES('p', 'c1', 'f1', 'suspects'), ('p', '__reader__', 'f1', 'knows');
            INSERT INTO character_relationships(project_id, character_a_id, character_b_id, relationship_type, public_perception, private_reality)
                VALUES('p', 'c1', 'c2', 'family', 'desconocidas', 'madre e hija');
            INSERT INTO plot_threads(id, project_id, name, thread_type, status) VALUES('t1', 'p', 'El origen de Lucrezia', 'mystery', 'developing');
            INSERT INTO clues(project_id, thread_id, description, planted_in_chapter, clue_type, subtlety) VALUES('p', 't1', 'El medallón', '3', 'object', 8);
            INSERT INTO narrative_rules(project_id, category, rule, priority) VALUES('p', 'style', 'Frases cortas', 8);
        """)
        conn.commit(); conn.close()
        self.assertEqual(callar(main, self.p + ["importar", str(db), "--aprobado"]), 0)
        c = reconstruir(self.proy)
        self.assertEqual(c.vigente("lucrezia", "ubicacion", 0)["valor"], "venecia")
        self.assertEqual(c.vigente("benedetta", "vital", 0)["valor"], "muerto")
        self.assertEqual(c.nivel("lucrezia", "sn:f1", t=0)["nivel"], "sospecha")
        self.assertTrue(c.sabe("lector", "sn:f1", orden=1))
        self.assertEqual(c.relacion("lucrezia", "benedetta")["privada"], "madre e hija")
        self.assertEqual(c.q1("SELECT estado FROM hilos WHERE id='h-el-origen-de-lucrezia'")["estado"], "desarrollo")
        self.assertEqual(c.q1("SELECT sutileza FROM pistas")["sutileza"], 8)


class Escala(unittest.TestCase):
    """Una serie sintética de 10 libros: el paquete de contexto no crece y los tiempos se mantienen."""

    def test_serie_de_diez_libros(self):
        warnings.simplefilter("ignore", ResourceWarning)
        tmp = Path(tempfile.mkdtemp(prefix="telar-"))
        try:
            callar(main, ["nuevo", str(tmp / "s"), "--sin-git"])
            proy = Proyecto(tmp / "s")
            n_pers, por_libro = 40, 120
            ops = [{"tipo": "entidad", "id": f"p{i}", "nombre": f"Personaje{i}", "importancia": 3,
                    "ficha": {"deseo": "algo que no puede tener " * 3}} for i in range(n_pers)]
            ops += [{"tipo": "entidad", "id": f"l{i}", "clase_entidad": "lugar", "nombre": f"Lugar{i}"} for i in range(12)]
            ops += [{"tipo": "hilo", "id": f"h{i}", "nombre": f"Hilo {i}", "escala": "serie", "estado": "abierto"} for i in range(30)]
            escribir_json(proy.raiz / "canon" / "01.json", {"ops": ops})
            parrafo = "La tarde caía sobre el puerto y nadie hablaba de lo ocurrido. " * 14
            for libro in range(1, 11):
                for num in range(1, por_libro + 1):
                    sid = f"L{libro:02d}-E{num:03d}"
                    k = libro * 1000 + num
                    pres = [f"p{(k + j * 7) % n_pers}" for j in range(3)]
                    t = float(libro * 400 + num * 2)
                    escribir_json(proy.ruta(sid, "contrato"), {"id": sid, "capitulo": (num - 1) // 6 + 1, "pov": pres[0], "presentes": pres,
                                                               "lugar": f"l{k % 12}", "t": t, "hilos": [f"h{k % 30}"]})
                    texto = f"Escena {sid}. " + parrafo + "\n\n" + parrafo * 3
                    proy.ruta(sid, "escena").parent.mkdir(parents=True, exist_ok=True)
                    proy.ruta(sid, "escena").write_text(texto, "utf-8")
                    dops = [{"tipo": "hecho", "ref": "s", "sujeto": pres[0], "clase": "libre", "peso": "estructural",
                             "valor": f"Secreto {sid} de {pres[0]}", "saben": pres[:2], "cita": "nadie hablaba de lo ocurrido"},
                            {"tipo": "movimiento", "hilo": f"h{k % 30}", "mov": "complicar", "descripcion": f"avance en {sid}", "cita": "La tarde caía"},
                            {"tipo": "relacion", "de": pres[0], "a": pres[1], "dim": {"confianza": (k % 7) - 3}, "cita": "La tarde caía"}]
                    dops += [{"tipo": "hecho", "sujeto": e, "atributo": "emocion", "valor": f"estado {k % 9}", "cita": "La tarde caía"} for e in pres]
                    if num % 6 == 0:
                        dops.append({"tipo": "resumen", "nivel": "capitulo", "clave": num // 6, "texto": f"Resumen del capítulo {num // 6} del libro {libro}. " * 4})
                    if num == por_libro:
                        dops.append({"tipo": "resumen", "nivel": "libro", "clave": libro, "texto": f"Resumen del libro {libro}. " * 20})
                    escribir_json(proy.ruta(sid, "delta"), {"escena": sid, "resumen": f"Lo que pasa en {sid}.", "meta": {"tension": k % 10 + 1},
                                                            "presentes": pres, "ops": dops})
            t0 = time.time()
            canon = reconstruir(proy)
            t_construir = time.time() - t0
            hechos = canon.q1("SELECT COUNT(*) n FROM hechos")["n"]
            medidas = {}
            for sid in ("L01-E060", "L05-E060", "L10-E119"):
                c = proy.contrato(sid)
                t0 = time.time()
                c_antes = canon_para(proy, "L10-E121") if sid == "L10-E119" else construir(proy, antes_de=sid)
                md, meta = compilar(c_antes, proy, c)
                medidas[sid] = (meta["caracteres"], round(time.time() - t0, 2))
            print(f"\n  serie sintética: {10 * por_libro} escenas, {hechos} hechos; reconstrucción completa {t_construir:.1f}s; paquetes {medidas}")
            tope = proy.cfg["presupuesto"]["total"]
            for sid, (car, _) in medidas.items():
                self.assertLess(car, tope, sid)
            # Cada capa tiene tope: el paquete se llena al principio y luego se estabiliza.
            self.assertLess(medidas["L10-E119"][0], medidas["L05-E060"][0] * 1.3, "el paquete sigue creciendo con la serie")
            for titulo, n in meta["secciones"].items():
                self.assertLess(n, max(proy.cfg["presupuesto"].values()), titulo)
            self.assertLess(t_construir, 120)
            t0 = time.time()
            self.assertEqual(callar(main, ["-p", str(proy.raiz), "reverificar"]), 0)
            print(f"  reverificación de las {10 * por_libro} escenas: {time.time() - t0:.1f}s")
        finally:
            shutil.rmtree(tmp, ignore_errors=True)



class Aislamiento(unittest.TestCase):
    """Dos novelas que no son de la misma serie no pueden verse ni parecerse."""

    @classmethod
    def setUpClass(cls):
        warnings.simplefilter("ignore", ResourceWarning)
        cls.raiz = Path(tempfile.mkdtemp(prefix="telar-aisl-"))
        cls.a = callar(F.crear, cls.raiz / "source" / "a")
        callar(main, ["nuevo", str(cls.raiz / "source" / "b"), "--sin-git", "--nombre", "Otra novela"])
        cls.b = Proyecto(cls.raiz / "source" / "b")
        escribir_json(cls.b.raiz / "canon" / "01-mundo.json", {"ops": [
            {"tipo": "entidad", "id": "bruno", "clase_entidad": "personaje", "nombre": "Bruno"}]})
        (cls.raiz / "ejemplos" / "demo").mkdir(parents=True)
        (cls.raiz / "tests").mkdir()

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.raiz, ignore_errors=True)

    def test_escena_con_nombre_y_frase_de_otra_novela(self):
        from telar import aislamiento
        canon = reconstruir(self.b)
        texto = "Bruno esperaba en la plaza. Irene subió la escalera del faro con la llave de bronce en el puño."
        cods = {c: g for g, c, _ in aislamiento.hallazgos_escena(self.b, canon, texto)}
        self.assertEqual(cods.get("contagio_nombre"), "importante")
        self.assertIn("contagio_frase", cods)
        self.assertEqual(aislamiento.hallazgos_escena(self.b, canon, "Bruno esperaba en la plaza con el abrigo puesto."), [])

    def test_informe_y_misma_serie(self):
        from telar import aislamiento
        escribir_json(self.b.raiz / "canon" / "02-eco.json", {"ops": [
            {"tipo": "entidad", "id": "irene2", "clase_entidad": "personaje", "nombre": "Irene"}]})
        try:
            salida = io.StringIO()
            with redirect_stdout(salida):
                self.assertEqual(main(["-p", str(self.b.raiz), "contagio"]), 1)
            self.assertIn("Irene", salida.getvalue())
            for p in (self.a, self.b):  # declaradas de la misma serie, dejan de compararse
                cfg = leer_json(p.raiz / "telar.json"); cfg["serie"] = "saga"; escribir_json(p.raiz / "telar.json", cfg)
            self.assertEqual(aislamiento.vecinos(Proyecto(self.b.raiz)), [])
        finally:
            (self.b.raiz / "canon" / "02-eco.json").unlink()
            for p in (self.a, self.b):
                cfg = leer_json(p.raiz / "telar.json"); cfg["serie"] = ""; escribir_json(p.raiz / "telar.json", cfg)

    def guardia(self, herramienta, entrada, cwd=None):
        r = subprocess.run([sys.executable, str(RAIZ / "bin" / "telar-guardia")],
                           input=json.dumps({"tool_name": herramienta, "tool_input": entrada, "cwd": str(cwd or self.raiz)}),
                           capture_output=True, text=True, env={**os.environ, "TELAR_RAIZ": str(self.raiz)})
        return r.returncode

    def test_guardia(self):
        from telar import aislamiento
        otra = str(self.a.raiz / "libros" / "01" / "escenas" / "L01-E001.md")
        mia = str(self.b.raiz / "telar.json")
        self.assertEqual(self.guardia("Read", {"file_path": otra}), 0)  # sin novela activa no hace nada
        aislamiento.activar(self.b.raiz, self.raiz)
        try:
            casos = [
                ("Read", {"file_path": otra}, 2),
                ("Read", {"file_path": mia}, 0),
                ("Edit", {"file_path": otra}, 2),
                ("Read", {"file_path": str(self.raiz / "ejemplos" / "demo" / "x.md")}, 2),
                ("Read", {"file_path": str(self.raiz / "tests" / "fabrica.py")}, 2),
                ("Grep", {"pattern": "faro", "path": str(self.raiz)}, 2),
                ("Grep", {"pattern": "faro", "path": str(self.b.raiz)}, 0),
                ("Glob", {"pattern": "**/*.md", "path": str(self.raiz / "source")}, 2),
                ("Bash", {"command": "cat source/a/libros/01/escenas/L01-E001.md"}, 2),
                ("Bash", {"command": "grep -r faro source"}, 2),
                ("Bash", {"command": "ls source/*/libros"}, 2),
                ("Bash", {"command": f"cat {otra}"}, 2),
                ("Bash", {"command": "python3 bin/telar -p source/b auditar"}, 0),
                ("Bash", {"command": "source venv/bin/activate && python3 -m unittest discover -s tests"}, 0),
            ]
            for herramienta, entrada, esperado in casos:
                with self.subTest(herramienta=herramienta, entrada=entrada):
                    self.assertEqual(self.guardia(herramienta, entrada), esperado)
            self.assertEqual(self.guardia("Bash", {"command": "cat ../a/telar.json"}, cwd=self.b.raiz), 2)
            self.assertEqual(self.guardia("Bash", {"command": "ls"}, cwd=self.a.raiz), 2)
        finally:
            aislamiento.desactivar(self.raiz)


class EjemploFaro(unittest.TestCase):
    """El relato de demostración tiene que reconstruirse y reverificarse sin bloqueos."""

    def test_reverificar_ejemplo(self):
        from pathlib import Path
        from telar.cli import main
        raiz = Path(__file__).resolve().parent.parent / "ejemplos" / "faro"
        import io, contextlib
        with contextlib.redirect_stdout(io.StringIO()) as salida:
            self.assertEqual(main(["-p", str(raiz), "reconstruir"]), 0)
            self.assertEqual(main(["-p", str(raiz), "reverificar", "--todo"]), 0)
        self.assertIn("0 con problemas", salida.getvalue())


if __name__ == "__main__":
    unittest.main(verbosity=2)
