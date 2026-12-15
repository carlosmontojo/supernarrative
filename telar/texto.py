"""Medidas exactas sobre el texto. Son alarmas, no juicios: el juicio es de los críticos y del autor."""

import re
import statistics
from collections import Counter

# Tics frecuentes de la prosa generada por modelos, en español. El autor añade los suyos en estilo/perfil.json.
TICS_ES = [
    r"\bno era (?:solo |sólo |simplemente )?[^.;:\n]{1,40}[,;] (?:sino|era) ",
    r"\bno (?:fue|era) [^.;:\n]{1,30}\. (?:Fue|Era) ",
    r"\bun escalofrío (?:le |me |les )?recorri",
    r"\bcontuv[oe] (?:el aliento|la respiración)",
    r"\bsolt[óo] (?:el|un) (?:aire|aliento|suspiro) que no sabía",
    r"\balgo (?:cambió|se quebró|se rompió|se removió|hizo clic) (?:en|dentro)",
    r"\bel corazón (?:le |me )?(?:latía|latió|martilleaba|golpeaba) (?:con fuerza|en el pecho|desbocado)",
    r"\bun nudo en (?:la garganta|el estómago)",
    r"\btrag[óo] saliva",
    r"\bel silencio (?:se hizo|era|se volvió) (?:denso|espeso|pesado|ensordecedor)",
    r"\bun silencio (?:denso|espeso|pesado|ensordecedor|incómodo)",
    r"\bsin saber (?:muy bien )?por qué",
    r"\bpor primera vez en (?:mucho tiempo|años|su vida)",
    r"\bel peso de (?:sus|las|los|aquellas) (?:palabras|años|secretos|decisiones)",
    r"\buna mezcla de [^.,;\n]{1,25} y [^.,;\n]{1,25}",
    r"\bsus ojos (?:se encontraron|se cruzaron)",
    r"\bel tiempo (?:pareció detenerse|se detuvo)",
    r"\b(?:Y|Pero) entonces lo (?:supo|entendió|comprendió)\b",
    r"\bnada volvería a ser (?:igual|lo mismo)",
    r"\ben ese (?:preciso )?(?:instante|momento),? (?:supo|comprendió|entendió)",
]

GESTOS_ES = [
    "asintió", "suspiró", "sonrió", "frunció el ceño", "se encogió de hombros", "arqueó una ceja",
    "apretó la mandíbula", "apretó los dientes", "negó con la cabeza", "tragó saliva", "se mordió el labio",
    "carraspeó", "parpadeó", "desvió la mirada", "bajó la mirada", "respiró hondo", "se pasó la mano por",
]

COLORES_ES = [
    "negro", "negros", "negra", "negras", "azul", "azules", "verde", "verdes", "gris", "grises", "marrón",
    "marrones", "castaño", "castaños", "castaña", "castañas", "rubio", "rubios", "rubia", "rubias", "pelirrojo",
    "pelirroja", "rojo", "rojos", "roja", "rojas", "blanco", "blancos", "blanca", "blancas", "canoso", "canosa",
    "moreno", "morena", "morenos", "morenas", "ámbar", "avellana", "oscuro", "oscuros", "oscura", "oscuras",
    "claro", "claros", "clara", "claras", "dorado", "dorados", "dorada", "doradas", "violeta",
]

VACIAS_ES = set(
    "que de la el en y a los las un una por con no se su para es al lo como más pero sus le ya o fue este ha sí "
    "porque esta son entre está cuando muy sin sobre ser tiene también me hasta hay donde han quien están desde "
    "todo nos durante todos uno les ni contra otros ese eso había ante ellos e esto mí antes algunos qué unos yo "
    "otro otras otra él tanto esa estos mucho quienes nada muchos cual poco ella estar estas algunas algo nosotros "
    "mi mis tú te ti tu tus ellas era eran estaba estaban tenía tenían hacia aunque mientras entonces después "
    "siempre nunca todavía aún apenas casi solo sólo cada mismo misma así bien luego dijo dice había habían".split()
)

_COMILLAS = str.maketrans({"“": '"', "”": '"', "„": '"', "‘": "'", "’": "'", "–": "—", "―": "—", " ": " "})


def normalizar(s):
    return re.sub(r"\s+", " ", (s or "").translate(_COMILLAS)).strip()


def contiene_cita(texto_norm, cita):
    """La cita debe aparecer literalmente. «[...]» o «…» permiten saltar un tramo intermedio."""
    cita = normalizar(cita)
    if not cita:
        return False
    partes = [p.strip() for p in re.split(r"\s*(?:\[\.\.\.\]|\[…\]|\(\.\.\.\))\s*", cita) if p.strip()]
    pos = 0
    for p in partes:
        i = texto_norm.find(p, pos)
        if i < 0:
            return False
        pos = i + len(p)
    return True


def palabras(texto):
    return re.findall(r"[^\W\d_]+", texto, re.UNICODE)


def frases(texto):
    return [f.strip() for f in re.split(r"(?<=[.!?…])\s+|\n+", texto) if len(palabras(f)) > 0]


def parrafos(texto):
    return [p.strip() for p in re.split(r"\n\s*\n", texto) if p.strip()]


def es_dialogo(parrafo):
    return parrafo.lstrip().startswith(("—", "«", '"', "“", "-"))


def metricas(texto):
    ps = parrafos(texto)
    fs = frases(texto)
    longitudes = [len(palabras(f)) for f in fs] or [0]
    total = sum(len(palabras(p)) for p in ps) or 1
    dialogo = sum(len(palabras(p)) for p in ps if es_dialogo(p))
    return {
        "palabras": total,
        "frases": len(fs),
        "frase_media": round(statistics.mean(longitudes), 1),
        "frase_desv": round(statistics.pstdev(longitudes), 1),
        "parrafo_medio": round(total / max(len(ps), 1), 1),
        "dialogo_ratio": round(dialogo / total, 2),
    }


def tics(texto, extra=()):
    hallados = []
    for patron in list(TICS_ES) + list(extra):
        for m in re.finditer(patron, texto, re.IGNORECASE):
            hallados.append(m.group(0).strip())
    return hallados


def gestos(texto):
    bajo = texto.lower()
    return {g: bajo.count(g) for g in GESTOS_ES if bajo.count(g)}


def tipografia_es(texto):
    """Convenciones de diálogo en español: raya (—), no guion ni comillas rectas."""
    problemas = []
    for i, linea in enumerate(texto.splitlines(), 1):
        l = linea.lstrip()
        if re.match(r"-{1,2}\s?\S", l) and not l.startswith("---"):
            problemas.append((i, "diálogo con guion en vez de raya (—)", l[:60]))
        elif l.startswith("— "):
            problemas.append((i, "espacio tras la raya de apertura", l[:60]))
        elif re.match(r'"[^"]{2,}"', l):
            problemas.append((i, "diálogo con comillas rectas; en español se usa raya o comillas latinas", l[:60]))
    return problemas


def tejas(texto, n=6):
    ws = [w.lower() for w in palabras(texto)]
    return {" ".join(ws[i:i + n]) for i in range(len(ws) - n + 1)}


def solapamiento(texto, ejemplares, n=6):
    """Secuencias de n palabras que el texto comparte con los pasajes ejemplares (copia involuntaria)."""
    propias = tejas(texto, n)
    comunes = []
    for nombre, ej in ejemplares:
        for t in propias & tejas(ej, n):
            comunes.append((nombre, t))
    return comunes


def desgaste(textos, nombres=()):
    """Lista de desgaste: gestos y palabras de contenido sobreusados en las últimas escenas."""
    if not textos:
        return []
    salida = []
    total_gestos = Counter()
    for t in textos:
        total_gestos.update(gestos(t))
    for g, n in total_gestos.most_common():
        if n >= max(3, len(textos)):
            salida.append(f"«{g}» ×{n} en las últimas {len(textos)} escenas")
    excluir = {w.lower() for nombre in nombres for w in palabras(nombre)}
    cuenta, presencia = Counter(), Counter()
    for t in textos:
        ws = [w.lower() for w in palabras(t) if len(w) >= 7 and w.lower() not in VACIAS_ES and w.lower() not in excluir]
        cuenta.update(ws)
        presencia.update(set(ws))
    total = sum(len(palabras(t)) for t in textos) or 1
    for w, n in cuenta.most_common(40):
        if n >= 5 and n / total * 1000 >= 2.0 and presencia[w] >= min(2, len(textos)):
            salida.append(f"«{w}» ×{n}")
    simil = sum(len(re.findall(r"\bcomo (?:un|una|si)\b", t, re.IGNORECASE)) for t in textos)
    if simil / total * 1000 >= 6:
        salida.append(f"símiles con «como un/una/si» ×{simil} (muy frecuentes)")
    return salida[:25]


def menciones(texto, alias_por_entidad):
    """Entidades cuyo nombre o alias aparece en el texto. alias_por_entidad: {id: [nombres]}."""
    halladas = {}
    for eid, nombres in alias_por_entidad.items():
        for nombre in sorted(set(nombres), key=len, reverse=True):
            if len(nombre) < 3:
                continue
            m = re.search(r"(?<!\w)" + re.escape(nombre) + r"(?!\w)", texto)
            if m:
                halladas[eid] = nombre
                break
    return halladas


def nombres_desconocidos(texto, conocidos):
    """Nombres propios que no corresponden a ninguna entidad del canon (heurística: mayúscula en mitad de frase)."""
    conocidas = {w.lower() for c in conocidos for w in palabras(c)}
    cuenta = Counter()
    for m in re.finditer(r"(?<![.!?…¿¡—«\"“\n]\s)(?<![.!?…¿¡—«\"“\n])(?<=\s)([A-ZÁÉÍÓÚÑ][a-záéíóúñü]{2,})", texto):
        w = m.group(1)
        if w.lower() not in conocidas and w.lower() not in VACIAS_ES:
            cuenta[w] += 1
    return [w for w, _ in cuenta.most_common(12)]


def rasgos_dudosos(texto, nombres, rasgo, valor):
    """Frases que nombran al personaje junto a un rasgo (p. ej. «ojos») con un color distinto del canónico."""
    valor_ws = {w.lower() for w in palabras(valor)}
    if not valor_ws & set(COLORES_ES):
        return []
    raiz = rasgo.lower().rstrip("s")
    dudas = []
    for f in frases(texto):
        fl = f.lower()
        if not any(n in f for n in nombres) or raiz not in fl:
            continue
        m = re.search(r"\b" + re.escape(raiz) + r"\w*\s+(?:\w+\s+){0,2}?(" + "|".join(COLORES_ES) + r")\b", fl)
        if m and m.group(1) not in valor_ws and m.group(1).rstrip("s") not in {v.rstrip("s") for v in valor_ws}:
            dudas.append((f.strip()[:160], m.group(1)))
    return dudas


def lineas_dialogo(texto):
    """Intervenciones de diálogo sin los incisos del narrador."""
    salida = []
    for p in parrafos(texto):
        if not p.startswith("—"):
            continue
        trozos = p.split("—")[1:]
        habla = " ".join(t.strip() for t in trozos[0::2] if t.strip())
        if len(palabras(habla)) >= 3:
            salida.append(habla)
    return salida
