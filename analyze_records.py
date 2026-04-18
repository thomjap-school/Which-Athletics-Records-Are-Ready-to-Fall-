#!/usr/bin/env python3
"""
Analyseur de records de club d'athlétisme via Gemini 2.5.
Identifie les records les plus faciles à battre grâce à une
comparaison vitesse club / vitesse mondiale à chaque distance.
"""

import sys
import os
import json
import argparse
import base64
import re
from pathlib import Path
from dotenv import load_dotenv
import requests

from models import Record, world_speed, parse_time, parse_distance, fmt_time

load_dotenv()

# ── Prompt d'extraction ───────────────────────────────────────────

PROMPT = """Tu es un expert en athlétisme. Analyse ce PDF de records de club.

Extrais TOUS les records individuels sous forme JSON :
{
  "records": [
    {
      "categorie": "Seniors Masculins",
      "epreuve": "100 m",
      "nom": "DUPONT Jean",
      "performance": "10\\"97",
      "niveau": "N3",
      "date": "2014",
      "lieu": "Paris"
    }
  ]
}

Règles :
- Inclus TOUTES les catégories (Ecole, Poussins, Benjamins, Minimes, Cadets, Juniors, Espoirs, Seniors)
- Garde le format EXACT de la performance (ex: 10"97, 1'53"28, 2h18'55"0)
- Si un champ est absent, mets ""
- Inclus sauts et lancers (ils seront ignorés à l'analyse, pas à l'extraction)
- Ne jamais inclure les relais (4x100m, etc.)
- RÉPONDS UNIQUEMENT AVEC LE JSON BRUT, sans markdown
"""


# ── Extraction via Gemini ─────────────────────────────────────────

def extract(pdf_path: str, api_key: str) -> list[Record]:
    with open(pdf_path, 'rb') as f:
        pdf_b64 = base64.standard_b64encode(f.read()).decode()

    print("🤖 Envoi à OpenRouter...")
    response = requests.post(
        "https://openrouter.ai/api/v1/chat/completions",
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json"
        },
        json={
            "model": "google/gemma-4-31b-it:free",
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "text",
                            "text": PROMPT
                        },
                        {
                            "type": "image_url",
                            "image_url": {
                                "url": f"data:application/pdf;base64,{pdf_b64}"
                            }
                        }
                    ]
                }
            ]
        },
        timeout=120
    )

    resp_json = response.json()
    print("🔍 Réponse API:", resp_json)
    raw = resp_json['choices'][0]['message']['content']
    raw = re.sub(r'^```(?:json)?\n?|\n?```$', '', raw.strip())
    rows = json.loads(raw).get('records', [])
    print(f"✅ {len(rows)} records extraits")

    records = []
    for r in rows:
        rec = Record(
            categorie=r.get('categorie', ''),
            epreuve=r.get('epreuve', ''),
            nom=r.get('nom', ''),
            performance=r.get('performance', ''),
            niveau=r.get('niveau', ''),
            date=str(r.get('date', '')),
            lieu=r.get('lieu', ''),
        )
        rec.distance_m = parse_distance(rec.epreuve)
        if rec.distance_m:
            rec.temps_s = parse_time(rec.performance)
        records.append(rec)

    return records


# ── Calcul des scores ─────────────────────────────────────────────

def compute_scores(records: list[Record]) -> list[Record]:
    """
    ratio = v_club / v_monde  (plus bas = record plus lent = plus battable)
    score = normalisé 0-100 (100 = le plus battable du lot)
    """
    for r in records:
        if r.distance_m and r.temps_s and r.temps_s > 0:
            r.vitesse_ms = r.distance_m / r.temps_s
            r.vitesse_ref_ms = world_speed(r.distance_m)
            r.ratio = r.vitesse_ms / r.vitesse_ref_ms

    valid = [r for r in records if r.ratio is not None]
    if not valid:
        return records

    lo, hi = min(r.ratio for r in valid), max(r.ratio for r in valid)

    for r in valid:
        r.score = (1 - (r.ratio - lo) / (hi - lo)) * 100 if hi > lo else 50.0
        retard = r.temps_s - r.distance_m / r.vitesse_ref_ms
        pct = r.ratio * 100

        if r.ratio >= 0.95:
            r.tag = "🔴 Niveau élite"
        elif r.ratio >= 0.88:
            r.tag = "🟠 Record solide"
        elif r.ratio >= 0.78:
            r.tag = "🟡 Accessible"
        else:
            r.tag = "🟢 Battable rapidement"

        r.tag += (f"  —  {pct:.1f}% du record monde"
                  f"  |  {r.vitesse_ms:.2f} m/s vs {r.vitesse_ref_ms:.2f} m/s"
                  f"  |  retard +{fmt_time(retard)}")

    return records


# ── Affichage ─────────────────────────────────────────────────────

def print_results(records: list[Record], top_n: int, cat_filter: str | None):
    pool = records
    if cat_filter:
        pool = [r for r in records if cat_filter.lower() in r.categorie.lower()]

    ranked = sorted(
        [r for r in pool if r.score is not None],
        key=lambda r: r.score, reverse=True
    )

    if not ranked:
        print("⚠️  Aucun record de course trouvé.")
        return

    W = 108
    print("\n" + "═" * W)
    header = "🏃  RECORDS DU CLUB — CLASSEMENT PAR FACILITÉ À BATTRE"
    if cat_filter:
        header += f"  [{cat_filter}]"
    print(f"  {header}")
    print("═" * W)
    print(f"\n  {len(ranked)} épreuves de course / {len(records)} records au total\n")

    print(f"  {'#':<4} {'Catégorie':<22} {'Épreuve':<22} {'Record':<13} "
          f"{'km/h':<7} {'% Monde':<9} {'Score'}")
    print("  " + "─" * (W - 2))

    for i, r in enumerate(ranked[:top_n], 1):
        print(f"  {i:<4} {r.categorie[:21]:<22} {r.epreuve[:21]:<22} {r.performance:<13} "
              f"{r.vitesse_ms * 3.6:>5.1f}   {r.ratio * 100:>5.1f}%   {r.score:>5.1f}")

    print("\n" + "─" * W + "\n  Détail\n")
    for i, r in enumerate(ranked[:top_n], 1):
        meta = r.nom
        if r.date:
            meta += f", {r.date}"
        if r.lieu:
            meta += f", {r.lieu}"
        print(f"  {i:>2}. [{r.categorie}] {r.epreuve} — {r.performance}  ({meta})")
        print(f"      {r.tag}\n")

    print("═" * W)
    print("  Score 100 = le plus lent par rapport au potentiel humain → cible prioritaire")
    print("  Score 0   = niveau quasi-mondial → très difficile à dépasser")
    print("═" * W + "\n")


# ── Export JSON ───────────────────────────────────────────────────

def export_json(records: list[Record], path: str):
    rows = []
    for r in sorted(
        [r for r in records if r.score is not None],
        key=lambda r: r.score, reverse=True
    ):
        rows.append({
            "rank": 0,
            "categorie": r.categorie,
            "epreuve": r.epreuve,
            "nom": r.nom,
            "performance": r.performance,
            "niveau": r.niveau,
            "date": r.date,
            "lieu": r.lieu,
            "distance_m": r.distance_m,
            "temps_s": round(r.temps_s, 3),
            "vitesse_ms": round(r.vitesse_ms, 4),
            "vitesse_ref_ms": round(r.vitesse_ref_ms, 4),
            "ratio_pct": round(r.ratio * 100, 2),
            "score": round(r.score, 2),
        })
    for i, row in enumerate(rows, 1):
        row["rank"] = i

    with open(path, 'w', encoding='utf-8') as f:
        json.dump(rows, f, ensure_ascii=False, indent=2)
    print(f"💾 Export JSON : {path}")


# ── CLI ───────────────────────────────────────────────────────────

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('pdf', help='PDF des records du club')
    p.add_argument('--api-key', default=os.environ.get('OPENROUTER_API_KEY', ''),
                   help='Clé API OpenRouter')
    p.add_argument('--categorie', default=None,
                   help='Filtrer par catégorie ex: "Seniors Masculins"')
    p.add_argument('--top', type=int, default=15,
                   help='Nombre de records à afficher (défaut: 15)')
    p.add_argument('--export', default=None,
                   help='Chemin export JSON')
    args = p.parse_args()

    if not Path(args.pdf).exists():
        sys.exit(f"❌ Fichier introuvable : {args.pdf}")
    if not args.api_key:
        sys.exit("❌ Clé API manquante.\n   export OPENROUTER_API_KEY='sk-or-...'")

    records = extract(args.pdf, args.api_key)
    records = compute_scores(records)
    print_results(records, top_n=args.top, cat_filter=args.categorie)

    if args.export:
        export_json(records, args.export)


if __name__ == "__main__":
    main()