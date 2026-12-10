# energy-pipeline

![tests](https://github.com/wassim-mouloud/energy-pipeline/actions/workflows/tests.yml/badge.svg)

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
    ingest.py             récupération des données brutes (copie figée ou API)
    validate.py           schémas de validation (pandera)
    transform.py          nettoyage et jointure des données
    pipeline.py           la commande qui enchaîne toutes les étapes
    kpis.py               indicateurs journaliers
    features.py           variables des modèles, découpage train/test
    train.py              entraînement et suivi des modèles avec MLflow
    export_models.py      export des modèles MLflow vers models/
    monitoring.py         fraîcheur, complétude et dérive des données
  app/streamlit_app.py    application web
  models/                 modèles exportés et leurs fiches (JSON)
  tests/                  tests automatiques
  notebooks/              exploration seulement, conservée comme archive
  data/frozen/            copie figée des données
  reports/                captures MLflow et graphiques
  data/processed/         tableau produit par le pipeline (seul energy_hourly.parquet est versionné)
  .github/workflows/      workflows GitHub Actions (tests, rafraîchissement quotidien)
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

## Le pipeline

```
ingest   ->   validate    ->   transform     ->     validate   ->    save
```

| Étape | Module | Rôle |
|---|---|---|
| ingest | `ingest.py` | lit la copie figée, ou télécharge les données depuis ODRÉ et Open-Meteo |
| validate | `validate.py` | vérifie les données brutes avec un schéma pandera, et s'arrête si elles sont invalides |
| transform | `transform.py` | nettoie et joint la consommation et la météo |
| validate | `validate.py` | vérifie le tableau horaire final avant de l'écrire |
| save | `pipeline.py` | écrit `data/processed/energy_hourly.parquet` |

Une seule commande construit tout le tableau :

```bash
# à partir de la copie figée, sans internet
uv run python -m energy_pipeline.pipeline --source frozen

# à partir des API, sur les 10 derniers jours
uv run python -m energy_pipeline.pipeline --source api --days 10
```

On peut relancer le pipeline autant de fois qu'on veut sans risque : les heures déjà présentes dans le fichier sont remplacées par leur version la plus récente, jamais dupliquées.

Si la validation échoue, le pipeline affiche les problèmes trouvés, n'écrit rien et s'arrête avec le code 1.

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

## Indicateurs et modèles

Trois produits sont construits à partir du tableau horaire.

**Indicateurs (`kpis.py`).** `daily_summary` donne une ligne par jour local (heure de Paris) : consommation moyenne, pic et heure du pic, énergie en GWh, température moyenne et part renouvelable. Les jours de moins de 20 heures sont exclus. À partir de ce tableau : `thermosensitivity` (MW de plus par degré en dessous de 15 °C), `high_demand_threshold` (seuil d'un jour de forte demande, quantile 85 %) et `weekend_weekday_ratio` (consommation du week-end divisée par celle de la semaine).

La part renouvelable est la production renouvelable de la région divisée par sa consommation. Ce n'est pas la part d'électricité renouvelable réellement consommée, car la région échange de l'électricité avec ses voisines.

**Classifieur.** Il prédit si un jour sera un jour de forte demande, à partir de la météo du jour, du calendrier et de la consommation des jours précédents. Le test se fait sur la dernière année, sans mélanger les dates.

**Clustering.** Il regroupe les jours selon la forme de leur courbe de consommation sur 24 heures.

```bash
uv run python -m energy_pipeline.train classify
uv run python -m energy_pipeline.train cluster
uv run mlflow ui --backend-store-uri sqlite:///mlflow.db
```

Chaque essai est enregistré dans MLflow (paramètres, métriques, modèle, matrice de confusion), et le meilleur modèle est ajouté au registre (`high-demand-classifier`, `daily-profile-clusters`). L'interface est sur http://127.0.0.1:5000. Les captures d'écran et les profils moyens des groupes sont dans `reports/`.

## Application

Une application web Streamlit présente les résultats du projet. Elle tourne en local, dans le navigateur :

```bash
uv run streamlit run app/streamlit_app.py
```

Avec conda : `streamlit run app/streamlit_app.py`. La page s'ouvre sur http://localhost:8501 ; `Ctrl+C` dans le terminal l'arrête.

Un bandeau en haut indique la date des dernières données. Il devient rouge si elles ont plus de 72 heures (rafraîchissement quotidien en panne). Quatre onglets :

| Onglet | Contenu |
|---|---|
| Indicators | pic, énergie, thermosensibilité, part renouvelable, rapport week-end / semaine, et deux graphiques |
| High-demand day | probabilité qu'un jour soit de forte demande, décision avec un seuil réglable, prédictions en lot à partir d'un CSV |
| Types of day | profil moyen de chaque type de journée (hiver, été) et mois où il apparaît |
| Monitoring | fraîcheur, heures manquantes et dérive des données |

L'application lit uniquement des fichiers du dépôt : le tableau `data/processed/energy_hourly.parquet` et les modèles de `models/`. Ces modèles sont exportés depuis MLflow avec leur fiche (version, dates d'entraînement et de test, seuil, scores) :

```bash
uv run python -m energy_pipeline.export_models
```

Relancez cette commande, puis commitez `models/`, chaque fois qu'un nouveau modèle est enregistré dans MLflow.

## Automation

Deux workflows GitHub Actions tournent tout seuls. Ils sont dans `.github/workflows/`.

| Workflow | Quand | Ce qu'il fait |
|---|---|---|
| `tests` (`tests.yml`) | à chaque push, sur toutes les branches, et à chaque pull request | installe exactement les versions de `uv.lock` (`uv sync --locked`), puis lance `ruff check`, `ruff format --check` et `pytest` |
| `refresh data` (`refresh.yml`) | chaque jour à 05:17 UTC (06:17 à Paris en hiver, 07:17 en été), ou à la main avec le bouton **Run workflow** | lance `python -m energy_pipeline.pipeline --source api --days 10`, puis commite `data/processed/energy_hourly.parquet` au nom de `github-actions[bot]` si le tableau a changé ; sinon il affiche `No new data.` et ne commite rien |

Où voir les résultats :

- le badge en haut de ce README montre l'état des tests sur `main` ;
- l'onglet **Actions** du dépôt GitHub montre chaque lancement, avec le journal de chaque étape ;
- les commits `Refresh data AAAA-MM-JJ` de l'historique montrent les jours où de nouvelles données sont arrivées ;
- si le pipeline échoue la nuit (validation refusée, API indisponible), le lancement est marqué en échec, rien n'est enregistré, et GitHub envoie un e-mail.

Les lancements planifiés peuvent démarrer avec du retard quand GitHub est chargé. Dans un dépôt public, GitHub les désactive après 60 jours sans activité : on les réactive depuis l'onglet **Actions**.

Le workflow commite sur GitHub : lancez `git pull` au début de chaque séance de travail.

### Clés d'API

Les deux sources de ce projet n'ont pas besoin de clé. Si une source en demande une, elle ne doit jamais être écrite dans un fichier suivi par Git :

- en local, dans un fichier `.env` à la racine du projet (déjà dans `.gitignore`), par exemple `DEMO_API_KEY=...`, chargé avec `uv run --env-file .env python ...` ;
- sur GitHub, dans **Settings > Secrets and variables > Actions**, puis transmise à l'étape du workflow avec `env: DEMO_API_KEY: ${{ secrets.DEMO_API_KEY }}`.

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
- la jointure ;
- le pipeline complet sans internet, y compris dans un dossier avec espaces et accents ;
- l'idempotence : deux lancements donnent le même tableau ;
- les schémas de validation, et l'arrêt avec le code 1 quand les données sont invalides.
