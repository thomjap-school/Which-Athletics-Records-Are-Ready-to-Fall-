import re
import math
from dataclasses import dataclass

# ── Vitesses records du monde (m/s) par distance (m) ──────────────
# Source : records du monde hommes, calibrage Péronnet-Thibault 1989
WORLD_SPEEDS = {
    60: 10.44, 100: 10.44, 200: 9.28, 400: 8.05,
    800: 6.70, 1000: 6.37, 1500: 6.20, 1609: 6.11,
    2000: 5.97, 3000: 5.77, 5000: 5.54, 10000: 5.30,
    21097: 5.18, 42195: 5.00,
}

SKIP_KEYWORDS = [
    'hauteur', 'perche', 'longueur', 'triple', 'bond',
    'poids', 'disque', 'javelot', 'marteau', 'anneau', 'balle', 'vortex',
    'triathlon', 'quadrathlon', 'tetrathlon', 'pentathlon', 'hexathlon',
    'octathlon', 'ennéathlon', 'décathlon', 'decathlon', 'heptathlon',
    'minute', 'heure', 'marche',
]


@dataclass
class Record:
    categorie: str
    epreuve: str
    nom: str
    performance: str
    niveau: str = ""
    date: str = ""
    lieu: str = ""
    # Calculés
    distance_m: float | None = None
    temps_s: float | None = None
    vitesse_ms: float | None = None
    vitesse_ref_ms: float | None = None
    ratio: float | None = None       # v_club / v_monde ∈ ]0,1]
    score: float | None = None       # 0 (élite) → 100 (battable)
    tag: str = ""


def world_speed(distance_m: float) -> float:
    """Vitesse mondiale interpolée par log-log."""
    ds = sorted(WORLD_SPEEDS)
    if distance_m <= ds[0]:
        return WORLD_SPEEDS[ds[0]]
    if distance_m >= ds[-1]:
        return WORLD_SPEEDS[ds[-1]]
    for i in range(len(ds) - 1):
        d1, d2 = ds[i], ds[i + 1]
        if d1 <= distance_m <= d2:
            v1, v2 = WORLD_SPEEDS[d1], WORLD_SPEEDS[d2]
            t = math.log(distance_m / d1) / math.log(d2 / d1)
            return math.exp(math.log(v1) + t * (math.log(v2) - math.log(v1)))
    return WORLD_SPEEDS[ds[-1]]


def parse_time(s: str) -> float | None:
    """Convertit un temps athlétisme en secondes.
    Formats gérés : 9"58 / 47"8 / 1'53"28 / 2'30"9 / 2h18'55"0
    """
    if not s:
        return None
    s = (str(s).strip()
         .replace('\u201c', '"').replace('\u201d', '"')
         .replace('\u2019', "'").replace('\u2018', "'")
         .replace(',', '.'))

    # hh'mm'ss"cc  ou  2h18'55"0
    m = re.match(r'^(\d+)[h\'`](\d+)[\'`](\d+)(?:["\.](\d+))?$', s, re.IGNORECASE)
    if m:
        h, mi, sec, frac = m.groups()
        t = int(h) * 3600 + int(mi) * 60 + int(sec)
        return float(t + int(frac) / 10 ** len(frac)) if frac else float(t)

    # mm'ss"cc  →  1'53"28 = 113.28s  |  2'30"9 = 150.9s
    m = re.match(r"^(\d+)'(\d+)\"(\d+)$", s)
    if m:
        mi, sec, frac = m.groups()
        return int(mi) * 60 + int(sec) + int(frac) / 10 ** len(frac)

    # mm'ss" ou mm'ss.cc
    m = re.match(r"^(\d+)'(\d+(?:\.\d+)?)\"?$", s)
    if m:
        mi, sec = m.groups()
        return int(mi) * 60 + float(sec)

    # hh:mm:ss ou mm:ss
    if ':' in s:
        parts = s.split(':')
        try:
            if len(parts) == 3:
                return int(parts[0]) * 3600 + int(parts[1]) * 60 + float(parts[2])
            return int(parts[0]) * 60 + float(parts[1])
        except ValueError:
            pass

    # ss"cc  →  10"97 = 10.97s  |  47"8 = 47.8s
    m = re.match(r'^(\d+)"(\d+)$', s)
    if m:
        sec, frac = m.groups()
        return int(sec) + int(frac) / 10 ** len(frac)

    try:
        return float(s)
    except ValueError:
        return None


def parse_distance(event: str) -> float | None:
    """Retourne la distance en mètres depuis le nom d'une épreuve.
    Retourne None pour sauts, lancers, multi-épreuves, haies, marche.
    """
    e = event.lower().strip()

    if any(kw in e for kw in SKIP_KEYWORDS):
        return None
    if re.search(r'\bhaies?\b', e):
        return None

    if 'marathon' in e and 'semi' not in e and 'demi' not in e:
        return 42195.0
    if 'semi' in e or 'demi' in e:
        return 21097.0
    if 'mile' in e:
        return 1609.0

    # steeple : "3000 m steeple" → 3000
    m = re.search(r'(\d+(?:[.,]\d+)?)\s*m?\s*steeple', e)
    if m:
        return float(m.group(1).replace(',', '.'))

    # numérique : "100 m", "1500m", "10 km"
    m = re.search(r'(\d+(?:[.,]\d+)?)\s*(km|m)\b', e)
    if m:
        val = float(m.group(1).replace(',', '.'))
        return val * 1000 if m.group(2) == 'km' else val

    return None


def fmt_time(seconds: float) -> str:
    """Formate des secondes en temps lisible."""
    if seconds < 60:
        return f"{seconds:.2f}s"
    if seconds < 3600:
        return f"{int(seconds // 60)}'{seconds % 60:05.2f}\""
    h = int(seconds // 3600)
    rem = seconds % 3600
    return f"{h}h{int(rem // 60):02d}'{rem % 60:05.2f}\""