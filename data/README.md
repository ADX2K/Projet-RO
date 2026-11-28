# Données

24 heures (UTC). Les sites et les régions sont les mêmes cinq villes : Paris (PAR), Francfort
(FRA), Dublin (DUB), Stockholm (STO) et Tunis (TUN).

| Fichier | Contenu | Modules |
|---|---|---|
| `sites.csv` | Position, capacité (kW), PUE, coût d'ouverture (millions €) | M1 à M4 |
| `latences.csv` | Latence entre région et site (ms) | M1, M2 |
| `demande.csv` | Requêtes par région et par heure | M1, M2 |
| `prix_electricite.csv` | € par kWh, par site et par heure | M1 à M4 |
| `intensite_carbone.csv` | gCO₂ par kWh, par site et par heure | M1 à M4 |
| `parametres.csv` | Paramètres généraux | M1 à M4 |
| `entrainements.csv` | Puissance, travail et fenêtre horaire des entraînements | M1, M3 |
| `batteries.csv` | Capacité, puissance, niveau initial et rendement | M4 |
| `sources.csv` | Origine des valeurs et leurs limites | compte rendu |
| `scenarios.json` | Scénarios à comparer | chaîne complète |

## Ajouter un scénario

Dans `scenarios.json`, un scénario a un nom et les changements voulus parmi : `description`,
`parametres` (noms de `parametres.csv`), `facteur_demande`, `sites_interdits`, `sites_en_panne`,
`plafond_E`, `taille_batteries`, `rendement_batteries`.

## Valeurs réelles et hypothèses

- **Réelles** (voir `sources.csv`) : prix moyens de l'électricité, taux de change du dinar,
  intensité carbone moyenne, prix du carbone, PUE moyen, énergie par requête et latences entre
  Paris, Francfort, Dublin et Stockholm. La moyenne journalière de chaque courbe horaire est
  égale à la moyenne citée, à l'arrondi près.
- **Hypothèses :** variations heure par heure, demande, capacités, coûts d'ouverture, budget,
  latence maximale, seuil de requêtes non servies, coupures, coût de redémarrage, pénalités,
  durée d'amortissement, batteries, entraînements et latences avec Tunis.

## Choix de modélisation réglables

Dans `parametres.csv`, ou pour un seul scénario dans `scenarios.json` :

| Paramètre | Valeur | Effet |
|---|---|---|
| `amortissement_annees` | 5 | Plus la durée est longue, moins l'investissement pèse dans M1 |
| `penalite_non_servi_EUR_par_req` | 0.001 | Trop faible : M2 refuse des requêtes |
| `penalite_entrainement_abandonne_EUR` | 100000 | Trop faible : M3 abandonne des entraînements |
| `premier_demarrage_facture` | 1 | 1 : facturé ; 0 : offert |
| `resister_a_une_panne` | 0 | 1 : M1 choisit des sites qui servent toutes les requêtes même si l'un d'eux tombe en panne |

## Latences

- **Entre Paris, Francfort, Dublin et Stockholm :** délais médians mesurés par Microsoft entre
  les régions Azure les plus proches de ces villes (voir `sources.csv`).
- **Avec Tunis, et pour une même ville :** estimation
  `latence_ms = 2 × distance_km / 200 × 1,7 + 2`, avec la distance à vol d'oiseau (0,5 ms pour
  une même ville). Les mesures étant plus élevées que ce type d'estimation, les délais avec
  Tunis sont probablement trop faibles.
