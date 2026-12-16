"""Aislamiento entre novelas: ninguna obra debe parecerse a otra que no sea de su misma serie.

Dos piezas:
- la novela activa (`telar activar`), que usa el guardia `bin/telar-guardia` para impedir que nadie
  abra los archivos de las demás mientras se trabaja en ella;
- la comparación por código con las otras novelas (`telar contagio` y los avisos de `verificar`).
  La compara el programa, no el modelo: nadie tiene que leer la otra novela para saber si se parece.
"""

import hashlib
import re
from collections import Counter
from pathlib import Path

from . import texto as tx
from .proyecto import leer_json

import os


def raiz_herramienta():
    return Path(os.environ.get("TELAR_RAIZ") or Path(__file__).resolve().parent.parent).resolve()


MARCA = ".telar-activo"
N = 6  # palabras seguidas que cuentan como frase compartida


# ---- novela activa -----------------------------------------------------------

def ruta_marca(raiz=None):
    return Path(raiz or raiz_herramienta()) / MARCA


def activa(raiz=None):
    m = ruta_marca(raiz)
    if not m.exists():
        return None
    p = m.read_text("utf-8").strip()
    return Path(p) if p else None


def activar(proyecto_raiz, raiz=None):
    ruta_marca(raiz).write_text(str(Path(proyecto_raiz).resolve()) + "\n", "utf-8")


def desactivar(raiz=None):
    m = ruta_marca(raiz)
    if m.exists():
        m.unlink()


def serie_de(carpeta):
    cfg = Path(carpeta) / "telar.json"
    try:
        return (leer_json(cfg).get("serie") or "").strip() or None
    except Exception:
        return None


def misma_obra(a, b):
    """Dos carpetas son la misma obra si son la misma carpeta o declaran la misma serie."""
    a, b = Path(a).resolve(), Path(b).resolve()
    if a == b:
        return True
    sa = serie_de(a)
    return bool(sa) and sa == serie_de(b)


# ---- las otras novelas -------------------------------------------------------

def vecinos(proy):
    """Carpetas de otras novelas con las que esta no debe parecerse."""
    candidatas = []
    zonas = [proy.raiz.parent, raiz_herramienta() / "source", raiz_herramienta() / "ejemplos"]
    zonas += [Path(z) for z in proy.cfg.get("comparar_con", [])]
    for zona in zonas:
        if not zona.is_dir():
            continue
        for d in sorted(zona.iterdir()):
            if (d / "telar.json").exists():
                candidatas.append(d.resolve())
    vistos, salida = set(), []
    for d in candidatas:
        if d in vistos or misma_obra(d, proy.raiz):
            continue
        vistos.add(d)
        salida.append(d)
    return salida


def _ops(carpeta):
    for f in sorted(Path(carpeta).glob("canon/*.json")) + sorted(Path(carpeta).glob("libros/*/deltas/*.json")):
        try:
            for op in leer_json(f).get("ops", []):
                yield op
        except Exception:
            continue


def nombres_propios(carpeta):
    """Palabras con mayúscula de los nombres y alias de las entidades: Irene, Valcárcel, Sombra…"""
    salida = set()
    for op in _ops(carpeta):
        if op.get("tipo") != "entidad":
            continue
        for nombre in [op.get("nombre") or ""] + list(op.get("alias") or []):
            for w in re.findall(r"\b[A-ZÁÉÍÓÚÑ][a-záéíóúñü]{2,}\b", nombre):
                if w.lower() not in tx.VACIAS_ES:
                    salida.add(w)
    return salida


def manuscrito(carpeta):
    return "\n\n".join(p.read_text("utf-8") for p in sorted(Path(carpeta).glob("libros/*/escenas/*.md")))


def ejemplares(carpeta):
    return [(p.name, p.read_text("utf-8").strip()) for p in sorted(Path(carpeta).glob("estilo/ejemplares/*.md"))]


def titulo(carpeta):
    try:
        return leer_json(Path(carpeta) / "telar.json").get("nombre") or Path(carpeta).name
    except Exception:
        return Path(carpeta).name


def indice(carpeta):
    ms = manuscrito(carpeta)
    ejs = ejemplares(carpeta)
    return {
        "carpeta": Path(carpeta),
        "titulo": titulo(carpeta),
        "nombres": nombres_propios(carpeta),
        "tejas": tx.tejas(ms + "\n\n" + "\n\n".join(t for _, t in ejs), N),
        "ejemplares": {hashlib.sha256(t.encode("utf-8")).hexdigest(): n for n, t in ejs},
        "manuscrito": ms,
    }


_CACHE = {}


def indices_vecinos(proy):
    salida = []
    for d in vecinos(proy):
        firma = (str(d), max((p.stat().st_mtime for p in d.rglob("*.md")), default=0),
                 max((p.stat().st_mtime for p in d.rglob("*.json") if ".telar" not in p.parts), default=0))
        if _CACHE.get(str(d), (None,))[0] != firma:
            _CACHE[str(d)] = (firma, indice(d))
        salida.append(_CACHE[str(d)][1])
    return salida


# ---- avisos por escena -------------------------------------------------------

def hallazgos_escena(proy, canon, texto):
    """Lo que una escena tiene de otra novela: nombres ajenos y frases repetidas palabra por palabra."""
    salida = []
    propios = {w.lower() for f in canon.q("SELECT nombre FROM entidades") for w in tx.palabras(f["nombre"])}
    propios |= {w.lower() for f in canon.q("SELECT alias FROM alias") for w in tx.palabras(f["alias"])}
    mias = tx.tejas(texto, N)
    for v in indices_vecinos(proy):
        ajenos = sorted(w for w in v["nombres"] if w.lower() not in propios and re.search(rf"\b{re.escape(w)}\b", texto))
        if ajenos:
            salida.append(("importante", "contagio_nombre",
                           f"El texto usa {', '.join('«' + w + '»' for w in ajenos)}, que no está en el canon de esta novela "
                           f"y sí es un nombre de «{v['titulo']}». Puede ser contagio de otra obra."))
        comunes = sorted(mias & v["tejas"])
        if comunes:
            salida.append(("importante" if len(comunes) >= 3 else "nota", "contagio_frase",
                           f"{len(comunes)} secuencia(s) de {N} palabras coinciden palabra por palabra con «{v['titulo']}»: "
                           + " · ".join("«" + c + "»" for c in _sin_solapes(comunes)[:5])))
    return salida


def _sin_solapes(tejas):
    """Reduce tejas encadenadas (la misma frase larga) a una muestra por frase."""
    salida, vistas = [], set()
    for t in tejas:
        ws = tuple(t.split())
        if any(len(set(ws) & set(o)) >= N - 2 for o in vistas):
            continue
        vistas.add(ws)
        salida.append(t)
    return salida


# ---- informe del proyecto ----------------------------------------------------

def _frecuentes(texto, n=60):
    c = Counter(w.lower() for w in tx.palabras(texto) if len(w) >= 6 and w.lower() not in tx.VACIAS_ES)
    return [w for w, k in c.most_common(n) if k >= 3]


def informe(proy):
    """Compara esta novela entera con cada una de las otras. Devuelve (markdown, n.º de avisos importantes)."""
    yo = indice(proy.raiz)
    perfil = proy.perfil()
    lineas, graves = [f"# Contagio: «{yo['titulo']}» frente a las demás novelas", ""], 0
    vs = indices_vecinos(proy)
    if not vs:
        return "\n".join(lineas + ["No hay otras novelas con las que comparar."]), 0
    m_yo = tx.metricas(yo["manuscrito"]) if yo["manuscrito"].strip() else None
    for v in vs:
        avisos, notas = [], []
        comunes = sorted(yo["nombres"] & v["nombres"])
        if comunes:
            avisos.append("Nombres propios repetidos en el canon: " + ", ".join(comunes))
        frases = _sin_solapes(sorted(yo["tejas"] & v["tejas"]))
        if frases:
            (avisos if len(frases) >= 3 else notas).append(
                f"{len(frases)} frase(s) de {N} palabras idénticas: " + " · ".join("«" + f + "»" for f in frases[:8]))
        repetidos = [n for h, n in yo["ejemplares"].items() if h in v["ejemplares"]]
        if repetidos:
            avisos.append("Pasajes ejemplares copiados de la otra novela: " + ", ".join(repetidos))
        try:
            otro = leer_json(v["carpeta"] / "estilo" / "perfil.json")
        except Exception:
            otro = {}
        for campo in ("descripcion", "negativa", "negativa_literal", "tics", "parametros"):
            if perfil.get(campo) and perfil.get(campo) == otro.get(campo):
                avisos.append(f"El perfil de estilo tiene «{campo}» idéntico al de la otra novela.")
        if m_yo and v["manuscrito"].strip():
            m_v = tx.metricas(v["manuscrito"])
            claves = ("frase_media", "frase_desv", "parrafo_medio", "dialogo_ratio")
            cerca = all(abs(m_yo[k] - m_v[k]) <= 0.1 * max(abs(m_v[k]), 0.01) for k in claves)
            tabla = ", ".join(f"{k} {m_yo[k]} / {m_v[k]}" for k in claves)
            (avisos if cerca and m_yo["palabras"] >= 2000 else notas).append(
                ("Ritmo de prosa casi idéntico (todas las medidas a menos de un 10 %): " if cerca else "Ritmo de prosa (esta / la otra): ") + tabla)
            vocab = [w for w in _frecuentes(yo["manuscrito"]) if w in set(_frecuentes(v["manuscrito"]))]
            if vocab:
                notas.append("Palabras frecuentes en las dos (mira si alguna es un motivo heredado): " + ", ".join(vocab[:25]))
        graves += len(avisos)
        lineas.append(f"## Frente a «{v['titulo']}»")
        lineas.append("")
        if not avisos and not notas:
            lineas.append("- Sin parecidos medibles.")
        lineas += [f"- **{a}**" for a in avisos] + [f"- {n}" for n in notas]
        lineas.append("")
    return "\n".join(lineas), graves
