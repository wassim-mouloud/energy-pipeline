# energy-pipeline

Ce projet combine la consommation et la production d'électricité de la région Provence-Alpes-Côte d'Azur avec la météo de Marseille. Il en fait un seul tableau propre, avec une ligne par heure en UTC.

## Données

Les données sont dans `data/frozen/`. C'est une copie figée : tout le monde travaille sur les mêmes chiffres.

| Fichier | Contenu | Source |
|---|---|---|
| `consumption_paca.csv` | Consommation et production électrique en PACA, toutes les 15 ou 30 minutes, depuis novembre 2024, en MW. Le séparateur est `;`. | [ODRÉ, éCO2mix régional](https://odre.opendatasoft.com/) |
| `weather_marseille.csv` | Température, vitesse du vent et humidité à Marseille, toutes les heures | [Open-Meteo](https://open-meteo.com/) |

## Structure

```
energy-pipeline/
  pyproject.toml          dépendances du projet
  uv.lock                 versions exactes installées
  config.toml             réglages (dossier des données, région, coordonnées)
  src/energy_pipeline/
    config.py             lecture de config.toml
    transform.py          nettoyage et jointure des données
  tests/                  tests automatiques
  notebooks/              exploration seulement, conservée comme archive
  data/frozen/            copie figée des données
```

## Installation

Il faut Python 3.11 ou plus récent, et Git.

**Avec uv**

```bash
git clone https://github.com/wassim-mouloud/energy-pipeline.git
cd energy-pipeline
uv sync
```

**Avec conda**

```bash
git clone https://github.com/wassim-mouloud/energy-pipeline.git
cd energy-pipeline
conda create -n mlops python=3.12
conda activate mlops
pip install -e . --group dev
```

Pour vérifier l'installation, lancez `uv run python check_setup.py` (ou `python check_setup.py` avec conda). La dernière ligne doit être `All good`.

Avec conda, enlevez le préfixe `uv run` de toutes les commandes ci-dessous.

## Configuration

Les réglages sont dans `config.toml` :

| Clé | Rôle | Valeur |
|---|---|---|
| `paths.data_dir` | dossier des données, relatif à la racine du projet | `data` |
| `consumption.region_code` | code INSEE de la région | `93` (PACA) |
| `weather.latitude`, `weather.longitude` | point de la météo | Marseille |

La variable d'environnement `DATA_DIR` remplace `paths.data_dir` quand elle est définie :

```bash
DATA_DIR=/chemin/vers/mes/donnees uv run python ...
```

## Utilisation

Ce code construit le tableau horaire à partir des données figées :

```bash
uv run python -c "
import pandas as pd
from energy_pipeline.config import load_config
from energy_pipeline.transform import clean_consumption, clean_weather, build_hourly_table

config = load_config()
frozen = config.data_dir / 'frozen'
consumption = clean_consumption(pd.read_csv(frozen / 'consumption_paca.csv', sep=';'))
weather = clean_weather(pd.read_csv(frozen / 'weather_marseille.csv'))
table = build_hourly_table(consumption, weather)
print(table.shape)
print(table.head())
"
```

Il affiche `(18190, 9)`, puis les premières lignes du tableau.

Les trois fonctions de `transform.py` :

- `clean_consumption(raw)` : convertit les dates en UTC et les valeurs en nombres. Quand une même heure est publiée plusieurs fois, la version la plus vérifiée gagne : définitive, puis consolidée, puis temps réel. La fonction calcule ensuite la moyenne de chaque heure.
- `clean_weather(raw)` : convertit les dates en UTC et les valeurs en nombres, renomme les colonnes, supprime les lignes sans température et les doublons, puis trie par heure.
- `build_hourly_table(consumption, weather)` : joint les deux tableaux sur l'heure. Les heures qui ne sont présentes que d'un côté sont supprimées. Si une heure apparaît plusieurs fois d'un côté, la jointure s'arrête avec une erreur.

Aucune de ces fonctions ne modifie le tableau qu'elle reçoit.

## Colonnes du tableau final

| Colonne | Unité | Signification |
|---|---|---|
| `timestamp` | date et heure, en UTC | début de l'heure |
| `consumption_mw` | MW | consommation électrique moyenne de la région sur l'heure |
| `solar_mw` | MW | production solaire moyenne |
| `wind_mw` | MW | production éolienne moyenne |
| `hydro_mw` | MW | production hydraulique moyenne |
| `thermal_mw` | MW | production thermique moyenne (gaz, fioul, charbon) |
| `temperature_c` | °C | température à 2 m à Marseille |
| `wind_kmh` | km/h | vitesse du vent à 10 m à Marseille |
| `humidity_pct` | % | humidité relative à 2 m à Marseille |

## Tests et qualité du code

```bash
uv run pytest
uv run ruff check
uv run ruff format
```

Les tests vérifient notamment :

- la moyenne à l'intérieur d'une heure ;
- le choix de la donnée consolidée plutôt que la donnée temps réel ;
- la conversion des nombres écrits en texte ;
- les 24 heures du jour du changement d'heure ;
- le nettoyage de la météo ;
- la jointure.
