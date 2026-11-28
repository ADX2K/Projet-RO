# Optimisation d'un réseau de data centers IA

Application d'aide à la décision en Python avec Gurobi : elle choisit où, quand et comment faire
tourner des services d'IA au moindre coût, électricité et carbone compris.

## Le projet

Une entreprise répond à des requêtes d'IA venant de cinq villes depuis des data centers. Chaque
requête consomme de l'électricité, qui coûte de l'argent et émet du CO₂. Il faut servir la demande
au moindre coût, carbone compris, en respectant le budget, la latence et la capacité. Quatre modules
se transmettent leurs résultats :

```
données -> M1 sites -> M2 requêtes -> M3 entraînements -> M4 électricité -> coût et CO2
```

| Module | Décision | Classe |
|---|---|---|
| M1 | Quels sites ouvrir ? (avec routage et planning prévisionnels) | PLM |
| M2 | Quel site répond à qui, heure par heure ? | PL |
| M3 | Quand et où faire les entraînements ? | PLNE |
| M4 | Réseau ou batterie ? | PLM |

L'application répond à des questions du type « et si ? » (budget, latence, prix du CO₂, demande,
panne, batteries…) : voir [docs/histoire.md](docs/histoire.md).

## Arborescence

```
.
├── data/             données d'entrée (CSV, scénarios en JSON)
├── optimisation/     code de calcul
├── interface/        application
├── requirements.txt  bibliothèques à installer
└── docs/
    ├── etapes.md     le suivi du travail
    ├── histoire.md   le projet raconté avec des exemples
    └── modeles.md    les modèles mathématiques
```

## Installation

Il faut Python (projet testé avec la version 3.12). Depuis la racine :

```
pip install -r requirements.txt
```

La licence Gurobi installée par `pip` est gratuite mais limitée à 2 000 variables et
2 000 contraintes. Les données fournies tiennent dans cette limite. Un horizon plus long ou des
tableaux plus grands demandent une licence académique.

## Application (depuis la racine)

```
python -m streamlit run interface/application.py
```

Le navigateur s'ouvre sur `http://localhost:8501`. `Ctrl+C` dans le terminal arrête
l'application.

| Onglet | Contenu |
|---|---|
| Réglages (à gauche) | Budget, latence, carbone, demande, pannes et résistance aux pannes, batteries, réglages avancés |
| Résultats | Indicateurs, carte, coûts, détail de M1 à M4, téléchargements |
| Données | Import de fichiers CSV, Excel ou JSON et aperçu des tableaux |
| Comparaison | Essais enregistrés et scénarios préparés, graphiques et export Excel |

Un fichier importé remplace le tableau du même nom (par exemple `demande.xlsx`). Le fond de la
carte demande une connexion internet.

## En ligne de commande

Les quatre modules enchaînés :

```
python -m optimisation.pipeline                           # scénario de référence
python -m optimisation.pipeline --scenario panne_STO      # un scénario
python -m optimisation.pipeline --tous                    # tous, avec comparaison
python -m optimisation.pipeline --liste                   # scénarios disponibles
```

Résultats dans `resultats/<scenario>/` (`indicateurs.csv` et un dossier par module) et
`resultats/comparaison.csv`. Les scénarios se définissent dans `data/scenarios.json`.

Un module seul (il ignore la place que M1 réserve aux entraînements : ses chiffres peuvent
différer de ceux de la chaîne complète) :

```
python -m optimisation.m1_choix_sites                       # quels sites ouvrir
python -m optimisation.m1_choix_sites --budget 60 --latence 30 --carbone 200 --interdire TUN
python -m optimisation.m1_choix_sites --resister            # sites qui résistent à une panne

python -m optimisation.m2_routage_requetes                  # sites PAR et STO
python -m optimisation.m2_routage_requetes PAR STO TUN      # autres sites ouverts
python -m optimisation.m2_routage_requetes PAR --sans-seuil # panne de Stockholm

python -m optimisation.m3_planification_entrainements                       # sites PAR et STO
python -m optimisation.m3_planification_entrainements PAR STO TUN --coupures 0 --redemarrage 500

python -m optimisation.m4_alimentation                      # sites PAR et STO
python -m optimisation.m4_alimentation STO TUN --batterie 3 --rendement 0.9 --carbone 200
```

Un module seul écrit dans `resultats/` :

- `m1/sites.csv` : sites ouverts, coût et part des requêtes ;
- `m2/flux.csv` (qui répond à qui), `m2/charge.csv` (consommation par site et valeur d'un kW
  supplémentaire), `m2/non_servi.csv` ;
- `m3/planning.csv` (entraînement, heure, site), `m3/charge.csv` (requêtes et entraînements
  par site) ;
- `m4/alimentation.csv` (réseau, charge, décharge et stock, par site et par heure).
