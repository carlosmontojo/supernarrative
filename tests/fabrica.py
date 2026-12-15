"""Proyecto de prueba: un mundo pequeño con todo lo que los validadores necesitan."""

import copy
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from telar.canon import canon_para, reconstruir  # noqa: E402
from telar.cli import main  # noqa: E402
from telar.proyecto import Proyecto, escribir_json  # noqa: E402
from telar.validar import validar  # noqa: E402

BASE = {"ops": [
    {"tipo": "entidad", "id": "irene", "nombre": "Irene", "alias": ["la farera"], "importancia": 5,
     "ficha": {"deseo": "saber quién dejó la carta", "herida": "creció sin padre", "voz": "frases cortas, ironía seca"}},
    {"tipo": "entidad", "id": "marcos", "nombre": "Marcos", "importancia": 4, "ficha": {"deseo": "que Irene no sepa la verdad"}},
    {"tipo": "entidad", "id": "lucia", "nombre": "Lucía", "importancia": 3},
    {"tipo": "entidad", "id": "tomas", "nombre": "Tomás", "importancia": 2},
    {"tipo": "entidad", "id": "pueblo", "clase_entidad": "lugar", "nombre": "Puerto Sombra"},
    {"tipo": "entidad", "id": "faro", "clase_entidad": "lugar", "nombre": "el faro", "ficha": {"dentro": "pueblo"}},
    {"tipo": "entidad", "id": "ciudad", "clase_entidad": "lugar", "nombre": "Valdoria"},
    {"tipo": "entidad", "id": "isla", "clase_entidad": "lugar", "nombre": "la isla de Aro"},
    {"tipo": "entidad", "id": "llave", "clase_entidad": "objeto", "nombre": "la llave de bronce"},
    {"tipo": "distancia", "a": "pueblo", "b": "ciudad", "dias": {"a_pie": 5, "a_caballo": 2}},
    {"tipo": "hecho", "sujeto": "irene", "atributo": "rasgo:ojos", "valor": "verdes", "peso": "estructural"},
    {"tipo": "hecho", "sujeto": "irene", "atributo": "nacimiento", "valor": "-10950"},
    {"tipo": "hecho", "sujeto": "irene", "atributo": "trato:marcos", "valor": "usted"},
    {"tipo": "hecho", "sujeto": "llave", "atributo": "portador", "valor": "irene"},
    {"tipo": "hecho", "sujeto": "tomas", "atributo": "ubicacion", "valor": "ciudad", "desde": 0},
    {"tipo": "hecho", "id": "f-padre", "sujeto": "marcos", "clase": "libre", "valor": "Marcos es el padre de Irene",
     "peso": "estructural", "saben": ["marcos"]},
    {"tipo": "hilo", "id": "h-carta", "nombre": "La carta sin firma", "escala": "libro", "estado": "abierto",
     "limite": {"libro": 1, "num": 3}},
    {"tipo": "hilo", "id": "h-padre", "nombre": "Quién es el padre de Irene", "escala": "serie", "estado": "abierto",
     "siembras_requeridas": 2, "depende_de": [{"hilo": "h-carta", "estado": "resuelto"}],
     "resolucion_viable": "Marcos confiesa en el libro 2."},
    {"tipo": "regla_mundo", "id": "r-marea", "nombre": "Leer la marea", "descripcion": "Predice una tormenta",
     "coste": "un día de fiebre", "limite": "una vez por luna"},
    {"tipo": "regla_autor", "id": "r1", "regla": "La información se gana, no se regala.", "prioridad": 10},
]}

TEXTO_1 = """Irene subió la escalera del faro con la llave de bronce en el puño.

—No esperaba verle tan pronto —dijo, sin volverse.

Marcos dejó la carta sobre la mesa. No llevaba firma.

—Alguien la echó por debajo de mi puerta —respondió él—. Pensé que usted querría leerla.

Irene miró el sobre. El lacre era de un rojo que ya no se vendía en el pueblo.
"""

DELTA_1 = {"escena": "L01-E001", "resumen": "Marcos lleva a Irene una carta sin firma.",
           "meta": {"tension": 4, "tipo": "conflicto", "gancho": "pregunta", "t_fin": 1.05},
           "presentes": ["irene", "marcos"],
           "ops": [
               {"tipo": "evento", "ref": "carta", "descripcion": "Marcos entrega a Irene una carta sin firma",
                "participantes": ["marcos", "irene"], "lugar": "faro", "cita": "Marcos dejó la carta sobre la mesa."},
               {"tipo": "movimiento", "hilo": "h-carta", "mov": "complicar", "descripcion": "La carta llega a Irene",
                "cita": "No llevaba firma."},
               {"tipo": "pista", "id": "p-lacre", "hilo": "h-padre", "descripcion": "El lacre rojo que ya no se vende",
                "sutileza": 7, "cita": "El lacre era de un rojo que ya no se vendía en el pueblo."},
               {"tipo": "relacion", "de": "irene", "a": "marcos", "dim": {"confianza": 1}, "publica": "vecinos",
                "privada": "ella recela", "cita": "No esperaba verle tan pronto"},
           ],
           "usa": [{"tipo": "objeto", "quien": "irene", "objeto": "llave", "cita": "con la llave de bronce en el puño"}],
           "dialogos": [{"quien": "irene", "linea": "No esperaba verle tan pronto"},
                        {"quien": "marcos", "linea": "Alguien la echó por debajo de mi puerta. Pensé que usted querría leerla."}]}

TEXTO_2 = """En Puerto Sombra tocaban a muerto cuando Irene llegó a la plaza.

Lucía había muerto al amanecer, en su cama, con la ventana abierta.

Irene se quedó junto a la fuente hasta que dejaron de sonar las campanas.
"""

DELTA_2 = {"escena": "L01-E002", "resumen": "Lucía muere; Irene lo sabe en la plaza.",
           "meta": {"tension": 6, "tipo": "revelacion", "gancho": "ninguno", "t_fin": 1.5},
           "presentes": ["irene"],
           "ops": [
               {"tipo": "hecho", "sujeto": "lucia", "atributo": "vital", "valor": "muerto", "peso": "estructural",
                "saben": ["irene"], "cita": "Lucía había muerto al amanecer"},
           ]}


def contrato(sid, **kw):
    libro, num = int(sid[1:3]), int(sid.split("E")[1])
    c = {"id": sid, "libro": libro, "num": num, "capitulo": 1, "pov": "irene", "presentes": ["irene"],
         "lugar": "pueblo", "t": 1.0, "palabras": 60}
    c.update(kw)
    return c


def crear(raiz):
    """Crea el proyecto de prueba con dos escenas aprobadas. Devuelve el Proyecto."""
    assert main(["nuevo", str(raiz), "--sin-git"]) == 0
    proy = Proyecto(raiz)
    escribir_json(proy.raiz / "canon" / "01-mundo.json", BASE)
    aprobar(proy, contrato("L01-E001", presentes=["irene", "marcos"], lugar="faro", t=1.0, hilos=["h-carta"]), TEXTO_1, DELTA_1)
    aprobar(proy, contrato("L01-E002", presentes=["irene"], lugar="pueblo", t=1.5), TEXTO_2, DELTA_2)
    return proy


def pendiente(proy, c, texto, delta):
    sid = c["id"]
    escribir_json(proy.ruta(sid, "contrato"), c)
    proy.ruta(sid, "borrador").parent.mkdir(parents=True, exist_ok=True)
    proy.ruta(sid, "borrador").write_text(texto, "utf-8")
    escribir_json(proy.ruta(sid, "delta_pendiente"), delta)


def aprobar(proy, c, texto, delta):
    pendiente(proy, c, texto, delta)
    assert main(["-p", str(proy.raiz), "contexto", c["id"], "--silencio"]) == 0
    codigo = main(["-p", str(proy.raiz), "commit", c["id"], "--aprobado"])
    assert codigo == 0, f"no se pudo aprobar {c['id']}"


def probar(proy, c, texto, delta):
    """Valida una escena candidata sin escribir nada. Devuelve el informe."""
    escribir_json(proy.ruta(c["id"], "contrato"), c)
    canon = canon_para(proy, c["id"])
    try:
        return validar(canon, proy, proy.contrato(c["id"]), copy.deepcopy(delta), texto)
    finally:
        proy.ruta(c["id"], "contrato").unlink()


def codigos(inf, grav=None):
    return {h["codigo"] for h in inf if grav is None or h["grav"] == grav}
