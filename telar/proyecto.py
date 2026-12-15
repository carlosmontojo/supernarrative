"""Disposición de archivos de un proyecto Telar.

La fuente de verdad son archivos de texto: el manuscrito (una escena por
archivo) y los deltas de canon aprobados. La base de datos se deriva de ellos.

    telar.json                      configuración de la serie
    canon/*.json                    canon base (biblia, mundo, reglas), en orden alfabético
    estilo/perfil.json              perfil de estilo
    estilo/ejemplares/*.md          pasajes ejemplares
    libros/NN/contratos/ID.json     contrato de cada escena
    libros/NN/pendiente/ID.md       borrador sin aprobar
    libros/NN/pendiente/ID.delta.json
    libros/NN/escenas/ID.md         texto aprobado
    libros/NN/deltas/ID.json        delta aprobado
    libros/NN/paquetes/ID.md|json   contexto que recibió el escritor
    libros/NN/lecturas/ID.json      informe del lector en frío
    libros/NN/CONGELADO.json        huellas de un libro publicado
    .telar/canon.db                 base derivada (no se versiona)
"""

import hashlib
import json
import os
import re
from pathlib import Path

from . import ErrorTelar

ID_RE = re.compile(r"^L(\d{2})-E(\d{3,4})$")

CFG_DEFECTO = {
    "nombre": "",
    "idioma": "es",
    "dias_por_anio": 365,
    "presupuesto": {
        "total": 120000,
        "reglas": 2500,
        "estilo": 5000,
        "ejemplares": 12000,
        "resumenes": 14000,
        "contrato": 3000,
        "presentes": 10000,
        "relaciones": 4000,
        "conocimiento": 10000,
        "hilos": 6000,
        "mundo": 4000,
        "ecos": 5000,
        "busqueda": 4000,
        "desgaste": 1500,
        "continuidad": 42000,
    },
    "umbrales": {
        "hilo_sin_tocar": 25,
        "pista_sin_refuerzo": 30,
        "personaje_ausente": 30,
        "tics_por_mil": 4.0,
        "solapamiento_ejemplares": 2,
        "obligaciones_max": 3,
    },
}


def partir_id(sid):
    m = ID_RE.match(sid or "")
    if not m:
        raise ErrorTelar(f"Identificador de escena no válido: {sid!r} (formato L01-E001)")
    return int(m.group(1)), int(m.group(2))


def orden_de(sid):
    libro, num = partir_id(sid)
    return libro * 100000 + num


def leer_json(ruta):
    try:
        return json.loads(Path(ruta).read_text("utf-8"))
    except json.JSONDecodeError as e:
        raise ErrorTelar(f"JSON no válido en {ruta}: {e}") from e


def escribir_json(ruta, datos):
    ruta = Path(ruta)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text(json.dumps(datos, ensure_ascii=False, indent=2) + "\n", "utf-8")


def huella(ruta):
    return hashlib.sha256(Path(ruta).read_bytes()).hexdigest()


class Proyecto:
    def __init__(self, raiz):
        self.raiz = Path(raiz).resolve()
        cfg = self.raiz / "telar.json"
        if not cfg.exists():
            raise ErrorTelar(f"No hay proyecto Telar en {self.raiz} (falta telar.json)")
        datos = leer_json(cfg)
        self.cfg = json.loads(json.dumps(CFG_DEFECTO))
        for k, v in datos.items():
            if isinstance(v, dict) and isinstance(self.cfg.get(k), dict):
                self.cfg[k].update(v)
            else:
                self.cfg[k] = v

    @classmethod
    def buscar(cls, desde=None):
        if desde is None:
            desde = os.environ.get("TELAR_PROYECTO", ".")
        p = Path(desde).resolve()
        for d in [p, *p.parents]:
            if (d / "telar.json").exists():
                return cls(d)
        raise ErrorTelar(
            f"No encuentro telar.json en {p} ni en sus carpetas superiores. "
            "Usa -p RUTA o crea un proyecto con «telar nuevo RUTA»."
        )

    # rutas -----------------------------------------------------------------
    @property
    def db(self):
        return self.raiz / ".telar" / "canon.db"

    def dir_libro(self, libro):
        return self.raiz / "libros" / f"{libro:02d}"

    def ruta(self, sid, tipo):
        libro, _ = partir_id(sid)
        d = self.dir_libro(libro)
        return {
            "contrato": d / "contratos" / f"{sid}.json",
            "borrador": d / "pendiente" / f"{sid}.md",
            "delta_pendiente": d / "pendiente" / f"{sid}.delta.json",
            "escena": d / "escenas" / f"{sid}.md",
            "delta": d / "deltas" / f"{sid}.json",
            "paquete": d / "paquetes" / f"{sid}.md",
            "paquete_meta": d / "paquetes" / f"{sid}.json",
            "lectura": d / "lecturas" / f"{sid}.json",
        }[tipo]

    # contenido -------------------------------------------------------------
    def contrato(self, sid):
        r = self.ruta(sid, "contrato")
        if not r.exists():
            raise ErrorTelar(f"Falta el contrato de {sid}: {r}")
        c = leer_json(r)
        c.setdefault("id", sid)
        if c["id"] != sid:
            raise ErrorTelar(f"El contrato {r} dice ser {c['id']}, no {sid}")
        libro, num = partir_id(sid)
        c.setdefault("libro", libro)
        c.setdefault("num", num)
        c.setdefault("presentes", [])
        c.setdefault("modo", "normal")
        if "t" not in c:
            raise ErrorTelar(f"El contrato de {sid} no tiene tiempo de historia («t»)")
        return c

    def bases(self):
        d = self.raiz / "canon"
        return sorted(d.glob("*.json")) if d.exists() else []

    def libros(self):
        d = self.raiz / "libros"
        if not d.exists():
            return []
        return sorted(int(x.name) for x in d.iterdir() if x.is_dir() and x.name.isdigit())

    def escenas_aprobadas(self, libro=None):
        """Identificadores de escenas con delta aprobado, en orden narrativo."""
        ids = []
        for lb in self.libros() if libro is None else [libro]:
            d = self.dir_libro(lb) / "deltas"
            if d.exists():
                ids += [p.stem for p in d.glob("L*-E*.json") if ID_RE.match(p.stem)]
        return sorted(ids, key=orden_de)

    def texto(self, sid, pendiente=None):
        """Texto de la escena. Con pendiente=None prefiere el borrador si existe."""
        b, e = self.ruta(sid, "borrador"), self.ruta(sid, "escena")
        if pendiente is True or (pendiente is None and b.exists()):
            r = b
        else:
            r = e
        if not r.exists():
            raise ErrorTelar(f"No hay texto para {sid} ({r})")
        return r.read_text("utf-8")

    def perfil(self):
        r = self.raiz / "estilo" / "perfil.json"
        return leer_json(r) if r.exists() else {}

    def ejemplares(self):
        d = self.raiz / "estilo" / "ejemplares"
        if not d.exists():
            return []
        return [(p.stem, p.read_text("utf-8").strip()) for p in sorted(d.glob("*.md"))]

    def congelado(self, libro):
        r = self.dir_libro(libro) / "CONGELADO.json"
        return leer_json(r) if r.exists() else None
