# Modèles mathématiques

1. [Comment lire les formules](#comment-lire-les-formules)
2. [Ensembles](#ensembles)
3. [Paramètres](#paramètres)
4. [Quantités calculées](#quantités-calculées)
5. [M1 : choix des sites](#m1--choix-des-sites-plm)
6. [M2 : routage des requêtes](#m2--routage-des-requêtes-pl)
7. [M3 : entraînements](#m3--planification-des-entraînements-plne)
8. [M4 : réseau et batterie](#m4--réseau-et-batterie-plm)
9. [Liens entre les modules, tailles et limites](#liens-entre-les-modules)

## Comment lire les formules

`x_ijt` est la valeur de x pour la région i, le site j et l'heure t (`x_PAR,STO,0` : requêtes de
Paris traitées à Stockholm à 0 h). `Σ_j` somme sur les sites, `∀ i,t` répète la règle pour chaque
région et chaque heure (5 × 24 = 120 fois), `y_j ∈ {0,1}` désigne une variable **binaire**, `x ≥ 0`
une variable **continue**.

Un **paramètre** est connu à l'avance, une **variable** est choisie par Gurobi, une **contrainte**
est une règle à respecter. Le pas de temps est d'une heure : 1 kW pendant une heure = 1 kWh.

## Ensembles

| Ensemble | Indice | Contenu | Taille |
|---|---|---|---|
| `I` régions | `i` | PAR, FRA, DUB, STO, TUN | 5 |
| `J` sites candidats | `j` | les mêmes cinq villes | 5 |
| `T` heures | `t` | 0 à 23 | 24 |
| `K` entraînements | `k` | T1, T2, T3 | 3 |

## Paramètres

« Réel » : valeur publiée (voir `data/sources.csv`). « Hypothèse » : valeur choisie.

### Demande, sites et électricité

| Symbole | Sens | Unité | Valeur | Fichier et colonne | Nature |
|---|---|---|---|---|---|
| `d_it` | requêtes de la région i à l'heure t | requêtes | 1,8 à 50 millions | `demande.csv`, `requetes_par_heure` | hypothèse |
| `L_ij` | délai entre la région i et le site j | ms | 0,5 à 45,7 | `latences.csv`, `latence_RTT_ms_estimee` | mesurée ; estimée avec Tunis |
| `K_j` | capacité du site | kW | 30 000 | `sites.csv`, `capacite_K_kW` | hypothèse |
| `PUE_j` | consommation du bâtiment divisée par celle des serveurs | — | 1,54 | `sites.csv`, `PUE` | réelle |
| `f_j` | coût d'ouverture du site | € | 12 à 25 millions | `sites.csv`, `cout_ouverture_f_MEUR` | hypothèse |
| `N_jt` | prix de l'électricité | €/kWh | 0,08 à 0,31 | `prix_electricite.csv` | moyenne réelle, variation supposée |
| `c_jt` | CO₂ émis par kWh | g/kWh | 31 à 593 | `intensite_carbone.csv` | moyenne réelle, variation supposée |

### Paramètres généraux (`parametres.csv`)

| Symbole | Nom dans le fichier | Sens | Valeur | Modules | Nature |
|---|---|---|---|---|---|
| `e` | `e_kWh_par_requete` | énergie d'une requête, en kWh | 0,00024 | M1, M2 | réelle |
| `ρ` | `rho_reserve` | part de capacité gardée libre | 0,2 | M1, M2, M3 | hypothèse |
| `λ` | `lambda_prix_carbone_EUR_par_tonne` | prix du CO₂, en € par tonne | 90 | M1 à M4 | réelle |
| `Lmax` | `L_max_ms` | délai maximal, en ms | 40 | M1, M2 | hypothèse |
| `B` | `B_budget_MEUR` | budget d'ouverture, en millions € | 70 | M1 | hypothèse |
| `A` | `amortissement_annees` | années sur lesquelles répartir l'investissement | 5 | M1 | hypothèse |
| `E` | `E_seuil_non_servi` | part maximale de requêtes non servies | 0,05 | M2 | hypothèse |
| `π` | `penalite_non_servi_EUR_par_req` | coût d'une requête non servie, en € | 0,001 | M2 | hypothèse |
| `R` | `R_cout_redemarrage_EUR` | coût d'un démarrage, en € | 2 000 | M1, M3 | hypothèse |
| `Nmax` | `N_max_coupures` | interruptions autorisées par entraînement | 2 | M1, M3 | hypothèse |
| `φ` | `premier_demarrage_facture` | 1 : le premier démarrage est payé ; 0 : offert | 1 | M1, M3 | hypothèse |
| `Π` | `penalite_entrainement_abandonne_EUR` | coût d'un entraînement abandonné, en € | 100 000 | M1, M3 | hypothèse |
| `ψ` | `resister_a_une_panne` | 1 : les sites choisis doivent résister à la panne de l'un d'eux | 0 | M1 | choix |

### Entraînements (`entrainements.csv`) et batteries (`batteries.csv`)

| Symbole | Sens | Colonne | T1 | T2 | T3 |
|---|---|---|---|---|---|
| `p_k` | puissance des serveurs (kW) | `puissance_p_kW` | 5 000 | 3 000 | 8 000 |
| `W_k` | énergie à fournir aux serveurs (kWh) | `travail_W_kWh` | 40 000 | 24 000 | 64 000 |
| `début_k` | première heure autorisée | `heure_debut_a_UTC` | 0 | 6 | 0 |
| `fin_k` | dernière heure autorisée, incluse | `heure_fin_b_UTC` | 23 | 22 | 23 |

| Symbole | Sens | Colonne | Valeur par site |
|---|---|---|---|
| `Smax_j` | énergie stockable (kWh) | `S_max_kWh` | 20 000 |
| `bmax_j` | puissance maximale de charge ou de décharge (kW) | `b_max_kW` | 5 000 |
| `S0_j` | énergie stockée au départ (kWh) | `S0_kWh` | 10 000 |
| `η_j` | rendement à chaque passage | `eta` | 0,95 |

## Quantités calculées

Ce ne sont ni des paramètres ni des choix : elles se déduisent des autres.

**Coût complet d'un kWh** (électricité et CO₂) :

```
CT_jt = N_jt + λ · c_jt / 10⁶
```

La division par 10⁶ convertit les grammes en tonnes. Paris à 0 h :
`0,12894 + 90 × 43,9 / 10⁶ = 0,13289 €` par kWh.

**Puissance due aux requêtes** sur le site j :

```
P_jt = PUE_j · e · Σ_i x_ijt
```

15 200 000 requêtes donnent `1,54 × 0,00024 × 15 200 000 = 5 618 kW`.

**Puissance due aux entraînements** (appelée `R_jt` quand M1 la prévoit, `P3_jt` dans M3) :

```
P3_jt = PUE_j · Σ_k p_k · z_kjt
```

T1 sur un site consomme `1,54 × 5 000 = 7 700 kW`.

---

## M1 : choix des sites (PLM)

**Question :** quels sites ouvrir ? Pour répondre, M1 prévoit aussi la répartition des requêtes
et le planning des entraînements. Code : `optimisation/m1_choix_sites.py`.

### Variables

| Variable | Type | Sens | Nombre |
|---|---|---|---|
| `y_j` | binaire | 1 si le site j est ouvert | 5 |
| `x_ijt` | continue, ≥ 0 | requêtes de i traitées par j à l'heure t | 600 |
| `z_kjt` | binaire | 1 si l'entraînement k est prévu sur j à l'heure t | 360 |
| `s_kjt` | binaire | 1 si k démarre sur j à l'heure t | 360 |
| `a_k` | binaire | 1 si k est abandonné | 3 |
| `w_fijt` | continue, ≥ 0 | seulement si ψ = 1 : requêtes de i que j traiterait à l'heure t si le site f tombait en panne | 125 |

Des variables binaires et continues ensemble : c'est une **PLM**.

### Objectif

```
min  α · Σ_j f_j · y_j                              (1) investissement ramené à la période
   + Σ_j Σ_t (P_jt + R_jt) · CT_jt                  (2) électricité et CO₂
   + R · ( Σ_kjt s_kjt − (1 − φ) · Σ_k (1 − a_k) )  (3) démarrages payés
   + Π · Σ_k a_k                                    (4) abandons

α = |T| / (24 · 365 · A)
```

| Terme | Explication |
|---|---|
| (1) | α compare les 24 heures étudiées à la durée d'amortissement. Avec A = 5, `α = 1/1825`. Paris et Stockholm : 40 000 000 / 1825 = 21 918 € |
| (2) | Toute l'électricité consommée, au coût complet de chaque site et de chaque heure |
| (3) | Si φ = 1, tous les démarrages sont payés. Si φ = 0, on en retire un par entraînement réalisé |
| (4) | Pénalité par entraînement non réalisé |

### Contraintes

#### M1-1. Budget

```
Σ_j f_j · y_j ≤ B
```

- **Sens :** la somme des ouvertures ne dépasse pas le budget. Il porte sur le montant complet.
- **Paramètres :** `f_j`, `B`.
- **Exemple :** Paris et Stockholm, 22 + 18 = 40 ≤ 70 : autorisé. Paris, Francfort, Stockholm
  et Tunis, 77 > 70 : interdit.
- **Code :** `budget`.

#### M1-2. Latence

```
x_ijt = 0        si L_ij > Lmax
```

- **Sens :** une requête ne va pas vers un site trop lent.
- **Paramètres :** `L_ij`, `Lmax`.
- **Exemple :** Tunis vers Stockholm, 45,7 ms > 40 : toutes les variables
  `x_TUN,STO,t` valent 0.
- **Code :** borne supérieure `UB = 0` dans `contraintes_routage`.

#### M1-3. Toute la demande est servie

```
Σ_j x_ijt = d_it                                   ∀ i,t
```

- **Sens :** chaque requête est traitée par un site, éventuellement répartie entre plusieurs.
- **Paramètre :** `d_it`.
- **Exemple :** les 15 200 000 requêtes de Paris à 0 h sont partagées entre les sites.
- **Code :** `demande`. **Nombre :** 120.

#### M1-4. Capacité partagée

```
P_jt + R_jt ≤ (1 − ρ) · K_j · y_j                  ∀ j,t
```

- **Sens :** requêtes et entraînements ne dépassent pas la capacité utilisable. Si le site est
  fermé (`y_j = 0`), la limite vaut 0 : rien ne peut y tourner.
- **Paramètres :** `PUE_j`, `e`, `p_k` (à gauche) ; `ρ`, `K_j` (à droite).
- **Exemple :** `(1 − 0,2) × 30 000 = 24 000 kW`. Avec T1 (7 700 kW), il reste 16 300 kW, soit
  environ 44 millions de requêtes par heure.
- **Code :** `capacite`. **Nombre :** 120.

#### M1-5. Liens avec l'ouverture

```
x_ijt ≤ d_it · y_j                                 ∀ i,j,t      (600, code : lien)
z_kjt ≤ y_j                                        ∀ k,j,t      (360, code : site_ouvert)
```

- **Sens :** aucune requête et aucun entraînement sur un site fermé.
- **Remarque :** la première est déjà impliquée par M1-4 ; elle accélère seulement le solveur.

#### M1-6. Règles des entraînements

M1 applique les règles **M3-1 à M3-5 et M3-7** décrites plus bas, avec le même code
(`contraintes_entrainements`).

#### M1-7. Sites interdits (scénarios)

`y_j = 0` pour chaque site interdit.

#### M1-8. Résister à la panne d'un site (seulement si ψ = 1)

Quel que soit le site `f` qui s'arrête, les autres sites ouverts doivent pouvoir servir toute la
demande :

```
Σ_j w_fijt = d_it                                  ∀ f,i, ∀ t ∈ Tc
PUE_j · e · Σ_i w_fijt ≤ (1 − ρ) · K_j · y_j       ∀ f,j, ∀ t ∈ Tc
w_fijt = 0        si j = f ou L_ij > Lmax
```

- **Sens :** pour chaque panne possible, il doit exister un routage de secours qui respecte la
  capacité et la latence.
- **Sans coût :** `w` n'apparaît pas dans l'objectif. Ces variables vérifient seulement que le
  secours existe. M1 paie le fonctionnement normal et choisit les sites les moins chers qui
  passent la vérification.
- **Heures critiques `Tc` :** les heures dont la demande n'est dépassée par aucune autre dans les
  cinq régions à la fois. Des sites qui suffisent à ces heures suffisent à toutes les autres.
  Avec les données actuelles, `Tc = {17}`, ce qui garde le modèle sous la limite de la licence.
- **Entraînements :** absents de ces contraintes, car pendant une panne les requêtes passent
  avant eux. Ils ne sont donc pas garantis.
- **Exemple :** à 17 h, il faut servir 114 millions de requêtes. Un site en traite au plus
  64,9 millions par heure, deux sites 129,9 millions. Il faut donc ouvrir trois sites pour qu'il
  en reste toujours deux : Paris, Stockholm et Tunis (52 millions €).
- **Code :** `panne_demande`, `panne_capacite`. **Nombre :** 50.

#### Second temps : latence

Plusieurs plans d'entraînements coûtent pareil mais réservent la place à des heures différentes,
ce qui change la latence que M2 pourra obtenir. Une fois le coût minimal trouvé, M1 est résolu
à nouveau avec le coût **bloqué** (à 10⁻⁶ près) et l'objectif `min Σ L_ij · x_ijt` : parmi les
plans de même coût, le plus rapide est transmis.

### Résultat transmis

Les sites ouverts (`y_j = 1`) et la place `R_jt` prévue pour les entraînements.

---

## M2 : routage des requêtes (PL)

**Question :** quel site répond à quelle requête, heure par heure ? Code :
`optimisation/m2_routage_requetes.py`.

### Données reçues de M1

`y_j` (site ouvert) et `R_jt` (place à laisser aux entraînements). Ici ce sont des **nombres
connus**, plus des variables. Après une panne, `y_j = 0` pour le site en panne et `R_jt = 0`.

### Variables

| Variable | Type | Sens | Nombre |
|---|---|---|---|
| `x_ijt` | continue, ≥ 0 | requêtes de i traitées par j à l'heure t | 600 |
| `u_it` | continue, ≥ 0 | requêtes de i **non servies** à l'heure t | 120 |

Uniquement des variables continues : c'est une **PL**.

### Objectif

```
min  Σ_j Σ_t P_jt · CT_jt   +   π · Σ_i Σ_t u_it
```

| Terme | Explication |
|---|---|
| Premier | Électricité et CO₂ des requêtes |
| Second | Pénalité des requêtes non servies. Servir coûte au plus 0,00013 € par requête, bien moins que π = 0,001 € : le modèle sert donc dès qu'il le peut. Sans ce terme, il refuserait toujours la part E |

### Contraintes

#### M2-1. Bilan de la demande

```
Σ_j x_ijt + u_it = d_it                            ∀ i,t
```

- **Sens :** chaque requête est soit servie, soit comptée comme non servie.
- **Paramètre :** `d_it`.
- **Code :** `demande`. **Nombre :** 120.

#### M2-2. Seuil de requêtes non servies

```
Σ_t u_it ≤ E · Σ_t d_it                            ∀ i
```

- **Sens :** sur la journée, chaque région voit au moins `1 − E` de ses requêtes servies.
- **Paramètres :** `E`, `d_it`.
- **Exemple :** Paris envoie 702 millions de requêtes ; au plus `0,05 × 702 = 35,1` millions
  peuvent être refusées.
- **Exception :** la contrainte est retirée en cas de panne, sinon aucune solution n'existe.
- **Code :** `seuil_E`. **Nombre :** 5.

#### M2-3. Latence

```
x_ijt = 0        si L_ij > Lmax
```

Identique à M1-2.

#### M2-4. Capacité restante

```
P_jt + R_jt ≤ (1 − ρ) · K_j · y_j                  ∀ j,t
```

- **Sens :** les requêtes utilisent la capacité non réservée aux entraînements.
- **Paramètres :** `PUE_j`, `e`, `R_jt`, `ρ`, `K_j`, `y_j`.
- **Code :** `capacite`. **Nombre :** 120.

### Départager les solutions de même coût

Le coût dépend de ce que chaque site traite à chaque heure, pas de la ville d'origine : de
nombreuses solutions coûtent le même prix, et le solveur en prendrait une au hasard. Le coût est
donc **bloqué à son optimum** (à environ 0,001 € près), puis M2 est résolu à nouveau.

| Temps | On cherche | Quand |
|---|---|---|
| 1 | le coût le plus faible (objectif ci-dessus) | toujours |
| 2 | le partage le plus équitable des pertes | si des requêtes sont perdues |
| 3 | la latence moyenne la plus faible | toujours |

#### Temps 2 : répartition des pertes

Toutes les requêtes perdues coûtent la même pénalité : sans ce temps, une ville pourrait être
sacrifiée au hasard.

```
min  z
coût(x, u) ≤ coût optimal
Σ_t u_it / Σ_t d_it ≤ z                            pour chaque région i non encore fixée
```

| Tour | Ce qui se passe |
|---|---|
| 1 | On rend la plus forte part perdue `z` la plus petite possible |
| 2 | Les régions qui ne peuvent pas descendre sous `z` sont fixées à cette valeur |
| 3 | On recommence avec les autres, jusqu'à ce que toutes soient fixées |

- **Sens :** partage équitable « max-min » : on aide d'abord la région la plus touchée.
- **Exemple :** il ne reste que Stockholm. Tunis perd 100 % (45,7 ms > 40), les quatre autres
  régions perdent chacune 27,39 %.
- **Effet sur le coût :** aucun.
- **Code :** `_repartir_les_pertes` ; contraintes `cout_optimal`, `equite`, `figee`.

#### Temps 3 : latence la plus faible

```
min  Σ_i Σ_j Σ_t L_ij · x_ijt
coût(x, u) ≤ coût optimal
Σ_t u_it ≤ P_i                                     ∀ i
et les contraintes M2-1 à M2-4
```

`P_i` : requêtes perdues par la région i à l'issue des temps précédents.

- **Sens :** à coût égal, les requêtes vont au plus près. Le nombre de requêtes servies ne
  changeant pas, réduire la somme revient à réduire la moyenne.
- **Pourquoi `P_i` :** sans cette borne, refuser une requête ferait « baisser » la latence.
- **Exemple :** à Paris, la part à traiter est fixée par le coût. Elle va aux villes qui y gagnent
  le plus de temps : Paris (36,5 ms de gagnées), puis Francfort (16 ms). Dublin n'y gagnerait que
  15 ms et va donc à Stockholm. Latence moyenne : 15,3 ms, pour la même journée à 145 251 €.
- **Code :** `_rapprocher` ; contrainte `memes_pertes`.

### Analyse de sensibilité

Chaque contrainte M2-4 possède un **prix dual** : l'économie obtenue si le site avait 1 kW
utilisable de plus à cette heure. Il est nul quand le site n'est pas saturé. Résultat exporté
dans `charge.csv` (`valeur_kW_en_plus_EUR`). Cette analyse n'existe que pour les modèles à
variables continues. Les prix duals sont lus au temps 1.

### Résultat transmis

La puissance des requêtes `P2_jt = P_jt`, envoyée à M3 et M4.

---

## M3 : planification des entraînements (PLNE)

**Question :** à quelles heures et sur quels sites faire les entraînements ? Code :
`optimisation/m3_planification_entrainements.py`.

### Données reçues

`y_j` (M1) et `P2_jt` (M2).

### Variables

| Variable | Type | Sens | Nombre |
|---|---|---|---|
| `z_kjt` | binaire | 1 si k tourne sur j à l'heure t | 360 |
| `s_kjt` | binaire | 1 si k démarre sur j à l'heure t | 360 |
| `a_k` | binaire | 1 si k est abandonné | 3 |

Uniquement des variables 0 ou 1 : c'est une **PLNE**.

### Objectif

```
min  Σ_j Σ_t P3_jt · CT_jt
   + R · ( Σ_kjt s_kjt − (1 − φ) · Σ_k (1 − a_k) )
   + Π · Σ_k a_k
```

Électricité et CO₂ des entraînements, démarrages payés et pénalités d'abandon.

**Exemple pour les démarrages :** 3 calculs réalisés avec 4 démarrages au total. Si φ = 1 :
4 × 2 000 = 8 000 €. Si φ = 0 : (4 − 3) × 2 000 = 2 000 €.

### Contraintes

#### M3-1. Le travail est fait, ou le calcul est abandonné

```
Σ_j Σ_t p_k · z_kjt ≥ W_k · (1 − a_k)              ∀ k
```

- **Sens :** si `a_k = 0`, l'énergie reçue atteint `W_k`. Si `a_k = 1`, le membre de droite
  vaut 0 : rien n'est exigé, mais la pénalité est payée.
- **Paramètres :** `p_k`, `W_k`.
- **Exemple :** T1 demande `40 000 / 5 000 = 8` heures de calcul.
- **Pourquoi ≥ et non = :** si `W_k / p_k` n'est pas entier, la dernière heure est incomplète.
- **Code :** `travail`. **Nombre :** 3.

#### M3-2. Fenêtre horaire et sites fermés

```
z_kjt = 0        si t < début_k ou t > fin_k, ou si le site j est fermé
```

- **Paramètres :** `début_k`, `fin_k`, `y_j`.
- **Exemple :** T2 ne peut tourner qu'aux heures 6 à 22.
- **Code :** borne `UB = 0`.

#### M3-3. Un seul site à la fois

```
Σ_j z_kjt ≤ 1                                      ∀ k,t
```

- **Sens :** un calcul ne tourne pas sur deux sites pendant la même heure.
- **Code :** `un_site`. **Nombre :** 72.

#### M3-4. Détection des démarrages

```
s_kjt ≥ z_kjt − z_kj,t−1                           ∀ k,j,t      avec z = 0 avant 0 h
```

- **Sens :** si le calcul tourne maintenant et ne tournait pas à l'heure précédente sur ce
  site, `s` doit valoir 1. Dans les autres cas, la contrainte n'impose rien et le coût pousse
  `s` à 0. Changer de site compte comme un démarrage.
- **Exemple :**

| Heure | 0 | 1 | 2 | 3 | 4 |
|---|---|---|---|---|---|
| `z` | 0 | 1 | 1 | 0 | 1 |
| `s` | 0 | **1** | 0 | 0 | **1** |

- **Code :** `demarrage`. **Nombre :** 360.

#### M3-5. Nombre de coupures limité

```
Σ_j Σ_t s_kjt ≤ Nmax + 1                           ∀ k
```

- **Sens :** `Nmax` coupures donnent au plus `Nmax + 1` morceaux.
- **Exemple :** avec `Nmax = 2`, au plus 3 démarrages par calcul.
- **Code :** `coupures`. **Nombre :** 3.

#### M3-6. Capacité laissée par les requêtes

```
P2_jt + P3_jt ≤ (1 − ρ) · K_j                      ∀ j ouvert, ∀ t
```

- **Sens :** les entraînements utilisent ce que les requêtes ne prennent pas.
- **Paramètres :** `P2_jt`, `PUE_j`, `p_k`, `ρ`, `K_j`.
- **Exemple :** si les requêtes utilisent 18 000 kW, il reste 6 000 kW : T2 (4 620 kW) passe,
  T1 (7 700 kW) non.
- **Code :** `capacite`. **Nombre :** 24 par site ouvert.

#### M3-7. Premier démarrage offert (seulement si φ = 0)

```
Σ_j Σ_t s_kjt ≥ 1 − a_k                            ∀ k
```

- **Sens :** un calcul réalisé compte au moins un démarrage, celui qu'on déduit du coût. Cela
  empêche de déduire un démarrage inexistant.
- **Code :** `premier`.

### Résultat transmis

La puissance des entraînements `P3_jt`, envoyée à M4.

---

## M4 : réseau et batterie (PLM)

**Question :** à chaque heure, acheter au réseau, charger ou décharger la batterie ? Un modèle
est résolu **pour chaque site ouvert** (l'indice j est fixé). Code :
`optimisation/m4_alimentation.py`.

### Données reçues

La consommation du site : `P_jt = P2_jt + P3_jt`.

### Variables

| Variable | Type | Sens | Nombre par site |
|---|---|---|---|
| `g_t` | continue, ≥ 0 | puissance achetée au réseau (kW) | 24 |
| `b⁺_t` | continue, ≥ 0 | puissance mise dans la batterie (kW) | 24 |
| `b⁻_t` | continue, ≥ 0 | puissance fournie par la batterie au site (kW) | 24 |
| `S_t` | continue, ≥ 0 | énergie stockée au début de l'heure t (kWh) | 25 |
| `v_t` | binaire | 1 si la batterie se charge | 24 |

`S` a 25 valeurs : le début de chaque heure, plus la fin de la journée.

### Objectif

```
min  Σ_t g_t · CT_t
```

Seule l'électricité achetée au réseau coûte. C'est la **facture finale** : elle couvre les
requêtes et les entraînements.

### Contraintes

#### M4-1. Équilibre de puissance

```
g_t + b⁻_t = P_t + b⁺_t                            ∀ t
```

- **Sens :** ce qui arrive (réseau et batterie) est égal à ce qui est utilisé (site et charge).
- **Exemple :** site à 20 000 kW, charge de 5 000 : on achète 25 000. Décharge de 4 000 : on
  achète 16 000.
- **Code :** `bilan`.

#### M4-2. Évolution du stock avec les pertes

```
S_t+1 = S_t + η · b⁺_t − b⁻_t / η                  ∀ t
```

- **Sens :** à la charge, seule la part `η` est stockée. À la décharge, il faut retirer plus
  que ce qu'on fournit.
- **Paramètre :** `η`.
- **Exemple :** charger 5 000 kW ajoute 4 750 kWh. Fournir 4 750 kW retire 5 000 kWh.
- **Code :** `stock`.

#### M4-3. Taille de la batterie

```
0 ≤ S_t ≤ Smax
```

- **Paramètre :** `Smax` = 20 000 kWh.
- **Code :** bornes de la variable `S`.

#### M4-4. Puissance, et jamais charge et décharge ensemble

```
b⁺_t ≤ bmax · v_t
b⁻_t ≤ bmax · (1 − v_t)                            ∀ t
```

- **Sens :** si `v_t = 1`, la charge est possible et la décharge vaut 0 ; si `v_t = 0`,
  c'est l'inverse.
- **Paramètre :** `bmax` = 5 000 kW.
- **Code :** `p_charge`, `p_decharge`.

#### M4-5. Niveau au départ et à la fin

```
S_0 = S0
S_fin ≥ S0
```

- **Sens :** la batterie ne finit pas plus vide qu'au départ. Sinon le modèle la viderait
  gratuitement.
- **Paramètre :** `S0` = 10 000 kWh.
- **Code :** bornes de la première heure, et `fin`.

---

## Liens entre les modules

| De | Vers | Ce qui est transmis |
|---|---|---|
| M1 | M2, M3, M4 | sites ouverts `y_j` |
| M1 | M2 | place réservée aux entraînements `R_jt` |
| M2 | M3 | puissance des requêtes `P2_jt` |
| M2 et M3 | M4 | consommation totale `P2_jt + P3_jt` |

**Coût total d'une journée :** investissement ramené à la journée + facture de M4 + démarrages
de M3 + pénalités de M2 et de M3.

### Taille des modèles (données actuelles)

| Module | Classe | Variables | Contraintes |
|---|---|---|---|
| M1 | PLM | 1 328 | 1 640 |
| M1 avec résistance à une panne | PLM | 1 453 | 1 690 |
| M2 au temps 3 (245 contraintes au temps 1 ; au plus 721 variables et 256 contraintes avec des pertes) | PL | 720 | 251 |
| M3 (2 sites ouverts) | PLNE | 723 | 486 |
| M4 (par site) | PLM | 121 | 97 |

Tous restent sous la limite de 2 000 de la licence Gurobi gratuite.

## Limites

- Un seul type de requête, 24 heures, variations horaires synthétiques, PUE identique sur tous
  les sites. L'énergie par requête publiée inclut déjà une part du PUE, qui est donc surestimé.
- M1 ne tient pas compte des batteries, ni de leur prix d'achat : le gain d'une grande batterie est
  surestimé. M4 minimise le coût, pas les émissions : les pertes d'une batterie peuvent
  augmenter légèrement le CO₂.
- Après une panne, les investissements ne changent pas (on n'ouvre pas de site en urgence) et la
  place réservée aux entraînements est annulée : les requêtes passent avant eux. Le coût total
  dépend alors surtout des pénalités choisies.
- L'option « résister à une panne » couvre un seul site à la fois, et seulement les requêtes.
- Avec des prix positifs, la variable `v_t` ne change pas le résultat ; elle deviendrait utile
  avec des prix négatifs. Aucune limite de raccordement au réseau.
- La latence n'est pas un coût : au-delà de la limite, elle ne sert qu'à départager les solutions
  de même prix. Une ville peut rester servie loin pour que d'autres soient proches.
- Latences avec Tunis estimées, probablement trop faibles. Prix du 1er semestre 2026 (publiés le
  4 novembre 2026) : coût de référence 8 % plus élevé, mêmes sites (voir `data/sources.csv`).
