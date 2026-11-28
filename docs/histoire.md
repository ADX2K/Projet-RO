# Une journée dans nos data centers

Ce document raconte le projet avec des exemples. Tous les chiffres viennent de l'application,
pour une journée de 24 heures. Les données sont en partie supposées (demande, capacités, coûts
d'ouverture, batteries) : voir [data/README.md](../data/README.md).

## Le décor

Vous dirigez une entreprise qui propose des services d'intelligence artificielle. Deux métiers :

- **Répondre aux utilisateurs.** Chaque question posée à un modèle déjà prêt est une
  *requête*. On parle d'*inférence*.
- **Entraîner des modèles.** Ce sont de gros calculs, à terminer avant une heure limite.

Pour cela il faut des **data centers**, des bâtiments remplis de serveurs. Ils consomment de
l'électricité. Elle coûte de l'argent, et sa production émet du CO₂.

### Vos utilisateurs

| Ville | Requêtes sur la journée |
|---|---|
| Francfort | 878 millions |
| Paris | 702 millions |
| Stockholm | 176 millions |
| Dublin | 140 millions |
| Tunis | 105 millions |

Au total, environ 2 milliards de requêtes, avec un creux la nuit et des pointes en journée.

### Vos trois entraînements

| Calcul | Énergie à fournir | Puissance | Quand | Durée |
|---|---|---|---|---|
| T1 | 40 000 kWh | 5 000 kW | entre 0 h et 24 h | 8 h |
| T2 | 24 000 kWh | 3 000 kW | entre 6 h et 23 h | 8 h |
| T3 | 64 000 kWh | 8 000 kW | entre 0 h et 24 h | 8 h |

Les requêtes consomment environ **79 %** de l'électricité, les entraînements **21 %**.

### Les cinq sites possibles

| Site | Ouverture | Prix moyen du kWh | CO₂ par kWh | Coût complet du kWh* |
|---|---|---|---|---|
| Stockholm (STO) | 18 M€ | 0,097 € | 35 g | **0,100 €** |
| Paris (PAR) | 22 M€ | 0,156 € | 41 g | 0,160 € |
| Tunis (TUN) | 12 M€ | 0,140 € | 560 g | 0,191 € |
| Francfort (FRA) | 25 M€ | 0,226 € | 330 g | 0,256 € |
| Dublin (DUB) | 24 M€ | 0,255 € | 257 g | 0,278 € |

\* Prix de l'électricité plus le CO₂ à 90 € la tonne.

Chaque site peut fournir 30 000 kW, mais on en garde toujours 20 % libres : il reste
**24 000 kW** utilisables. Vous disposez d'un budget de **70 millions d'euros**.

**Votre question : comment tout faire au moindre coût, CO₂ compris ?**

## Un premier calcul à la main

À minuit, Paris envoie 15,2 millions de requêtes.

| Étape | Calcul | Résultat |
|---|---|---|
| Énergie des serveurs | 15 200 000 × 0,00024 kWh | 3 648 kWh |
| Avec le refroidissement (× 1,54) | 3 648 × 1,54 | 5 618 kWh |

Le facteur 1,54 s'appelle le **PUE** : pour 100 kWh utilisés par les serveurs, le bâtiment en
consomme 154.

Où traiter ces requêtes ?

| Site choisi | Électricité | CO₂ émis | Coût du CO₂ | Total | Délai |
|---|---|---|---|---|---|
| Stockholm | 450 € | 0,21 t | 19 € | **469 €** | 37 ms |
| Paris | 724 € | 0,25 t | 22 € | 747 € | 0,5 ms |
| Tunis | 652 € | **3,33 t** | 300 € | 952 € | 27 ms |

Stockholm est le moins cher. Paris répond le plus vite. Tunis paraît abordable, mais son CO₂
pèse lourd. L'application fait ce raisonnement pour toutes les villes et toutes les heures, en
respectant la place disponible.

## Chapitre 1 : où ouvrir ? (M1)

L'application ouvre **Paris et Stockholm**, soit 40 millions sur les 70 disponibles.

- Stockholm est le meilleur site : peu cher et propre.
- Il ne suffit pas seul. Il faut un second site.
- Tunis coûte 10 millions de moins à ouvrir que Paris, mais chaque kWh y revient plus cher une
  fois le CO₂ compté. Avec une grosse demande, **Paris l'emporte**.

Pour comparer 40 millions à une journée d'électricité, l'investissement est réparti sur 5 ans :
40 000 000 / (5 × 365) = **21 918 € par jour**.

M1 prévoit aussi la place nécessaire aux entraînements. Sinon il choisirait des sites trop
petits ou mal placés.

## Chapitre 2 : qui répond à qui ? (M2)

| Requêtes de | Traitées à Paris | Traitées à Stockholm | Délai moyen |
|---|---|---|---|
| Paris | **96 %** | 4 % | 1,8 ms |
| Francfort | 22 % | 78 % | 24,5 ms |
| Dublin | 0 % | **100 %** | 35 ms |
| Stockholm | 0 % | **100 %** | 0,5 ms |
| Tunis | **100 %** | 0 % | 27,2 ms |

Toutes les requêtes sont servies, avec un délai moyen d'environ **15 millisecondes**.

**Comment l'application choisit :** le coût fixe la quantité que chaque site traite à chaque
heure. Stockholm, moins cher, est occupé à **100 % toute la journée** ; le reste va à Paris.
Quelle ville va où ne change pas le prix : l'application retient alors la répartition la **plus
rapide en moyenne**. La place à Paris revient aux villes qui y gagnent le plus de temps : Paris
(36,5 ms), puis Francfort (16 ms). Dublin n'y gagnerait que 15 ms : elle va à Stockholm, bien que
Paris soit plus proche. Tunis n'a pas le choix : Stockholm est trop loin.

## Chapitre 3 : quand entraîner ? (M3)

| Calcul | Planning |
|---|---|
| T1 | 0 h à 8 h, à Stockholm |
| T2 | 8 h à 16 h, à Stockholm |
| T3 | 0 h à 5 h, puis 21 h à 24 h, à Stockholm |

Les gros calculs vont là où l'électricité est la moins chère. T3 est **coupé en deux** : en
journée, les deux sites n'ont pas assez de place pour lui en plus des requêtes. Il tourne donc
aux heures calmes, au prix d'un démarrage de plus (2 000 €).

## Chapitre 4 : la batterie (M4)

Les data centers tournent sur le réseau. La batterie est un **réservoir d'appoint** : on le
remplit quand l'électricité est peu chère, on le vide quand elle est chère.

| | Heures |
|---|---|
| Elle se charge | 0 h à 3 h, 12 h à 14 h, 21 h à 24 h |
| Elle se décharge | 6 h à 9 h, 16 h à 19 h |

Sur chaque site, 31 053 kWh entrent et 28 025 kWh ressortent : environ 10 % sont perdus. Le
gain est de **1 181 € par jour**.

## La facture de la journée

| Poste | Montant |
|---|---|
| Électricité | 112 163 € |
| Investissement (part d'un jour) | 21 918 € |
| Démarrages des entraînements | 8 000 € |
| CO₂ (35 t × 90 €) | 3 170 € |
| **Total** | **145 251 €** |

---

## Et si… ? L'effet de chaque facteur

On change **un seul réglage à la fois** et on compare à la journée de référence : 145 251 €,
35 t de CO₂, sites Paris et Stockholm. Chaque essai se refait dans l'application.

### 1. Le prix du carbone
*Réglage : Prix du carbone (€/t).*

**Histoire :** un gouvernement taxe davantage le CO₂, ou supprime la taxe.

| Prix | Sites | Coût | CO₂ |
|---|---|---|---|
| 0 € | STO, TUN | 130 954 € | 221 t |
| 45 € | STO, TUN | 140 888 € | 221 t |
| 60 € | STO, TUN | 144 196 € | 221 t |
| **75 €** | **PAR, STO** | 144 723 € | **35 t** |
| 90 € | PAR, STO | 145 251 € | 35 t |
| 500 € | PAR, STO | 159 691 € | 35 t |

**Pourquoi :** quand polluer est presque gratuit, Tunis gagne parce qu'il coûte peu à ouvrir.
Entre 60 et 75 €, son CO₂ devient trop cher : Paris le remplace d'un coup et les émissions sont
divisées par six. Tant que les sites ne changent pas, la facture monte **en ligne droite** :
tonnes émises × prix.

### 2. La demande
*Réglage : Demande (variation en %).*

**Histoire :** votre application devient populaire, ou perd des utilisateurs.

| Demande | Sites | Coût | CO₂ | Entraînement abandonné |
|---|---|---|---|---|
| −50 % | STO, TUN | 82 713 € | 41 t | aucun |
| −10 % | PAR, STO | 133 052 € | 32 t | aucun |
| +10 % | PAR, STO, TUN | 163 732 € | 48 t | aucun |
| +30 % | PAR, STO, TUN | 190 203 € | 98 t | aucun |
| +70 % | PAR, STO, TUN | 337 039 € | 202 t | **T2** |

**Pourquoi :** avec peu de demande, le second site sert peu : on prend le moins cher à ouvrir,
Tunis. Au-delà de la capacité de deux sites, il en faut un troisième. À +70 %, trois sites ne
suffisent plus et un quatrième dépasse le budget : un calcul est abandonné.

### 3. La latence maximale
*Réglage : Latence maximale (ms).* La **latence** est le temps de réponse.

**Histoire :** vos clients exigent des réponses plus rapides.

| Limite | Sites | Coût | CO₂ | Délai moyen |
|---|---|---|---|---|
| 50 ms | PAR, STO | 145 251 € | 35 t | 15,2 ms |
| 40 ms | PAR, STO | 145 251 € | 35 t | 15,3 ms |
| 36 ms | PAR, STO | 145 825 € | 35 t | 14,8 ms |
| 30 ms | PAR, STO | 146 832 € | 35 t | 14,6 ms |
| 27 ms | **PAR, FRA, TUN** | 215 308 € | **190 t** | 7,0 ms |
| 25 ms | **impossible** | | | |

**Pourquoi :** jusqu'à 30 ms, il suffit de répartir les requêtes autrement. À 27 ms,
Stockholm est trop loin des autres villes : il ne servirait presque que ses habitants.
L'application le remplace par Francfort, plus cher et plus polluant, et ouvre Tunis. À 25 ms,
il faudrait un quatrième site, hors budget.

Resserrer la limite fait **payer la rapidité** : la facture monte et le délai moyen baisse. La
relever au-delà de 40 ms ne change pas la facture : le trajet Tunis → Stockholm devient permis
et permet seulement de gagner 0,1 ms.

### 4. Le budget
*Réglage : Budget (millions €).*

| Budget | Sites | Coût | CO₂ |
|---|---|---|---|
| 25 M€ | **impossible** | | |
| 30 M€ | STO, TUN | 150 812 € | 221 t |
| 40 M€ et plus | PAR, STO | 145 251 € | 35 t |

**Pourquoi :** le budget **autorise ou interdit** des sites. Avec 30 millions, seul le couple
le moins cher à ouvrir est possible, et il pollue six fois plus. Au-delà de 40 millions,
l'argent en plus ne sert à rien.

### 5. Une panne
*Réglages : Sites en panne, Résister à la panne d'un site.*

**Histoire :** les sites sont ouverts, puis l'un d'eux s'arrête.

| Panne | Sites restants | Requêtes perdues | Entraînements abandonnés | Coût |
|---|---|---|---|---|
| Stockholm | PAR | 30 % | les 3 | 1 010 772 € |
| Paris | STO | 31 % | les 3 | 997 866 € |

**Pourquoi :** un data center ne s'ouvre pas dans la journée : seuls les sites déjà ouverts
peuvent reprendre le travail, et un seul ne peut pas tout faire. Les requêtes passent avant les
entraînements. Environ 90 % du coût affiché vient des **pénalités** que nous avons choisies :
c'est une façon de chiffrer les dégâts, pas une facture réelle.

**Qui perd ses requêtes ?** À coût égal, l'application partage les pertes entre les villes :

| Ville | Panne de Stockholm | Panne de Paris |
|---|---|---|
| Paris, Francfort, Dublin, Stockholm | 30,3 % chacune | 27,4 % chacune |
| Tunis | 30,3 % | **100 %** |

Quand il ne reste que Stockholm, Tunis ne peut pas être servie : 45,7 ms, au-delà de la limite
de 40 ms.

**Se préparer à la panne :** avec l'option « Résister à la panne d'un site », l'application
choisit dès le départ **Paris, Stockholm et Tunis** (52 millions €).

| Situation | Requêtes perdues | Coût | CO₂ |
|---|---|---|---|
| Aucune panne | 0 % | 151 437 € | 38,4 t |
| Panne de Paris | 0 % | 165 734 € | 235,8 t |
| Panne de Stockholm | 0 % | 198 011 € | 235,5 t |
| Panne de Tunis | 0 % | 153 765 € | 35,4 t |

C'est une **assurance** : 6 186 € de plus par jour sans panne (+4 %). En échange, aucune requête
n'est perdue, et une panne coûte moins de 200 000 € au lieu d'environ 1 million. Quand Tunis doit
remplacer un autre site, le CO₂ grimpe. L'option protège un seul site à la fois. Dans ces essais
les trois entraînements sont aussi réalisés, mais seules les requêtes sont garanties. Elle demande
au moins 52 millions de budget.

### 6. Un site impossible à ouvrir
*Réglage : Sites qu'on ne peut pas ouvrir.*

| Interdit | Sites choisis | Coût | CO₂ |
|---|---|---|---|
| Paris | STO, TUN | 150 812 € | 221 t |
| Stockholm | PAR, TUN | 187 031 € | 224 t |

**Pourquoi :** sans Paris, il existe un remplaçant presque aussi bon en argent (+4 %), mais
bien plus polluant. Sans Stockholm, le meilleur site, la facture bondit de 29 %.

### 7. La réserve de capacité
*Réglage avancé : Réserve de capacité (%).*

**Histoire :** par prudence, vous gardez plus ou moins de place libre.

| Réserve | Sites | Coût | CO₂ |
|---|---|---|---|
| 0 % | PAR, STO | 136 856 € | 35 t |
| 10 % | PAR, STO | 140 832 € | 35 t |
| 20 % | PAR, STO | 145 251 € | 35 t |
| 30 % | PAR, STO, TUN | 156 202 € | 56 t |
| 40 % | PAR, STO, TUN | 162 455 € | 98 t |

**Pourquoi :** plus de prudence signifie moins de place utile, donc des requêtes envoyées vers
des sites plus chers, puis un site de plus. La sécurité se paie.

### 8. Les coupures des entraînements
*Réglage avancé : Coupures maximales.*

| Coupures autorisées | Sites | Coût | CO₂ |
|---|---|---|---|
| 0 | PAR, STO, TUN | 151 437 € | 38 t |
| 2 | PAR, STO | 145 251 € | 35 t |
| 5 | PAR, STO | 145 251 € | 35 t |

**Pourquoi :** si un calcul doit tourner d'une seule traite, il est plus difficile à caser et
il faut un troisième site. Au-delà de 2 coupures, la liberté supplémentaire n'apporte rien.

### 9. Le coût d'un démarrage
*Réglages avancés : Coût d'un démarrage (€), Premier démarrage facturé.*

| Coût | Démarrages | Sites | Total |
|---|---|---|---|
| 0 € | 7 | PAR, STO | 136 343 € |
| 500 € | 5 | PAR, STO | 139 127 € |
| 2 000 € | 4 | PAR, STO | 145 251 € |
| 10 000 € | 3 | PAR, STO, TUN | 175 437 € |

Si le premier démarrage est offert, la facture baisse de 6 000 € (3 calculs × 2 000 €).

**Pourquoi :** gratuit, on coupe souvent pour suivre les bonnes heures. Cher, on évite de
couper, quitte à ouvrir un site de plus.

### 10. La taille des batteries
*Réglage : Taille des batteries.*

| Taille | Gain par jour | CO₂ |
|---|---|---|
| aucune | 0 € | 35,0 t |
| actuelle | 1 181 € | 35,2 t |
| 3 fois | 3 541 € | 35,7 t |
| 10 fois | 8 575 € | 37,5 t |
| 20 fois | 11 636 € | 39,7 t |

**Pourquoi :** les premières batteries profitent des meilleures heures. Les suivantes trouvent
moins de bonnes occasions : le gain grandit **de moins en moins**. Le CO₂ monte à cause des
pertes. Le prix d'achat des batteries n'est pas compté.

### 11. Le rendement des batteries
*Réglage avancé : Rendement des batteries.*

| Rendement | Gain par jour |
|---|---|
| 100 % (parfait) | 2 159 € |
| 95 % (actuel) | 1 181 € |
| 85 % | 123 € |

**Pourquoi :** si on perd trop d'énergie, l'écart entre heures chères et heures peu chères ne
compense plus la perte. La batterie ne sert presque plus.

### 12. La durée d'amortissement
*Réglage avancé : Amortissement (années).*

| Durée | Part par jour | Sites | Total |
|---|---|---|---|
| 2 ans | 41 096 € | STO, TUN | 175 470 € |
| 5 ans | 21 918 € | PAR, STO | 145 251 € |
| 20 ans | 5 479 € | PAR, STO | 128 813 € |

**Pourquoi :** sur 2 ans, l'ouverture pèse lourd chaque jour : on prend les sites les moins
chers à ouvrir. Sur 20 ans, elle pèse peu : c'est l'électricité qui décide. Les totaux ne se
comparent pas entre eux, car la façon de compter change.

### 13. La pénalité d'une requête non servie
*Réglages avancés : Pénalité par requête non servie, Seuil de requêtes non servies.*

| Pénalité | Requêtes refusées |
|---|---|
| 0 € | 5 % (le maximum autorisé) |
| 0,00005 € | 5 % |
| 0,001 € (actuelle) | 0 % |
| 0,01 € | 0 % |

**Pourquoi :** si refuser coûte moins que servir, l'application refuse tout ce qu'elle a le
droit de refuser. Le **seuil** fixe ce maximum : avec une pénalité nulle et un seuil de 10 %,
10 % des requêtes sont refusées.

### 14. La pénalité d'abandon d'un entraînement
*Réglage avancé : Pénalité d'abandon (€).*

| Pénalité | Résultat |
|---|---|
| 5 000 € | Les 3 calculs sont abandonnés, total 126 854 € |
| 20 000 € et plus | Tous les calculs sont faits |

**Pourquoi :** le total baisse à 5 000 €, mais **le travail n'est pas fait**. Une pénalité doit
être assez forte pour que l'abandon reste un dernier recours.

### 15. L'énergie par requête et le PUE
*Dans les fichiers : `parametres.csv` et `sites.csv` (à importer dans l'onglet Données).*

| Changement | Effet |
|---|---|
| Énergie par requête divisée par deux | 82 713 €, comme une demande divisée par deux |
| Énergie par requête de 0,0003 kWh au lieu de 0,00024 | 183 374 €, trois sites |
| PUE de 1,10 sur tous les sites au lieu de 1,54 | 100 265 €, Stockholm et Tunis |

**Pourquoi :** ces deux nombres multiplient toute la consommation. Des modèles plus sobres ou
des bâtiments mieux refroidis réduisent directement la facture, et peuvent changer les sites.

---

## En résumé

| Facteur | Type d'effet |
|---|---|
| Prix du carbone | Ligne droite, avec un **saut** entre 60 et 75 € |
| Demande, énergie par requête, PUE | Plus de consommation ; **saut** quand un site de plus devient nécessaire |
| Latence, budget, réserve | **Seuils** : peu de changement, puis les sites changent ou c'est impossible |
| Panne, site interdit | Changement brutal, surtout pour Stockholm ; s'assurer contre la panne coûte 4 % de plus |
| Coupures, coût de démarrage | Organisation des entraînements, parfois un site de plus |
| Batteries, rendement | Gain limité, **de moins en moins** avec la taille |
| Amortissement | Poids de l'investissement face à l'électricité |
| Pénalités | Règlent ce que l'application accepte de **ne pas faire** |

## Ce que le modèle ne voit pas

Une seule journée de 24 heures, un seul type de requête, pas de prix d'achat des batteries, aucun
site ouvert en urgence après une panne, des délais avec Tunis estimés. La liste complète est dans
[modeles.md](modeles.md#limites).
