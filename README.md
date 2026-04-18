# 🏃 Analyseur de Records de Club

Lit un PDF de records de club d'athlétisme via **OPENROUTER** et classe les records les plus faciles à battre grâce à une comparaison vitesse club / vitesse mondiale.

## Structure

```
athle_records/
├── analyze_records.py   # script principal (extraction + analyse + affichage)
├── models.py            # dataclass Record, parsing des temps, modèle physio
└── README.md
```

## Installation

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Copy the environment file and fill in the variables:

```bash
cp .env.example .env
```

```env
OPENROUTER_API_KEY="your_openrouter_api_key_here"
```

## Utilisation

```bash
# Analyse complète
python analyze_records.py PDF/records.pdf

# Filtrer une catégorie
python analyze_records.py records.pdf --categorie "Seniors Masculins"

# Top 20 et export JSON
python analyze_records.py records.pdf --top 20 --export resultats.json
```

## Comment fonctionne le score

Pour chaque épreuve de course (haies, sauts, lancers et multi-épreuves exclus) :

1. **Vitesse club** = distance / temps du record
2. **Vitesse mondiale de référence** = interpolation log-log sur les records du monde à cette distance (modèle Péronnet-Thibault 1989)
3. **Ratio** = vitesse club / vitesse mondiale ∈ ]0, 1]
4. **Score 0–100** = normalisation du ratio sur l'ensemble des records

| Score | Signification |
|-------|--------------|
| ~100  | Record très lent vs potentiel humain → cible prioritaire |
| ~50   | Record dans la moyenne du club |
| ~0    | Niveau quasi-mondial → quasi impossible à dépasser |

**Intuition** : plus la distance est longue, plus l'athlète se fatigue. Le modèle tient compte de la décroissance naturelle de vitesse avec la distance pour comparer des épreuves de distances différentes sur un pied d'égalité.

## Épreuves exclues de l'analyse

Haies, sauts, lancers, multi-épreuves et marche — uniquement parce qu'ils ne sont pas comparables à une vitesse de course pure. Ils sont quand même extraits du PDF par Gemini.