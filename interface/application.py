"""Interface web. Lancement depuis la racine : python -m streamlit run interface/application.py"""
import hashlib
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE))

import streamlit as st
from streamlit_folium import st_folium

from interface import carte, export, graphiques, outils
from optimisation.chargement_donnees import FICHIERS, ErreurDonnees, construire
from optimisation.commun import ErreurOptimisation
from optimisation.pipeline import executer, executer_plusieurs
from optimisation.scenarios import charger_scenarios

DOSSIER = RACINE / "data"
MIME_EXCEL = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
ERREURS = (ErreurDonnees, ErreurOptimisation)

st.set_page_config(page_title="Data centers IA", layout="wide")
st.title("Optimisation d'un réseau de data centers IA")
st.markdown("Réglez la situation **à gauche**, cliquez sur **Calculer**, puis lisez la proposition.")
with st.expander("Comment l'application décide-t-elle ?"):
    st.markdown("""
| Étape | Question | Ce qu'elle transmet à la suivante |
|---|---|---|
| M1 | Quels data centers ouvrir ? | les sites ouverts et la place à garder pour les entraînements |
| M2 | Quel site répond à qui, heure par heure ? Au moins cher, puis au plus près | la consommation des requêtes |
| M3 | Quand faire les entraînements ? | la consommation des entraînements |
| M4 | Électricité du réseau ou de la batterie ? | la facture et le CO₂ |
""")

onglet_resultats, onglet_donnees, onglet_comparaison = st.tabs(["Résultats", "Données", "Comparaison"])
sombre = getattr(st.context.theme, "type", None) == "dark"


def tracer(figure, cle):
    st.plotly_chart(figure, key=cle, config={"displayModeBar": False})


# ---------------------------------------------------------------- Données
with onglet_donnees:
    st.markdown("Par défaut, les données viennent du dossier `data/`. Vous pouvez remplacer "
                "un ou plusieurs tableaux par vos propres fichiers.")
    importes = st.file_uploader(
        "Importer des tableaux (CSV, Excel ou JSON)", type=list(outils.LECTEURS), accept_multiple_files=True,
        help="Le nom du fichier indique le tableau remplacé : " + ", ".join(outils.NOMS))
    erreur_donnees = d = None
    try:
        tables, remplacees = outils.lire_tables(DOSSIER, [(f.name, f.getvalue()) for f in importes or []])
        d = construire(tables)
    except ErreurDonnees as erreur:
        erreur_donnees = str(erreur)
        st.error(erreur_donnees)
    else:
        choisi = st.selectbox("Voir un tableau", list(FICHIERS), format_func=lambda cle: FICHIERS[cle])
        st.caption("Fichier importé" if choisi in remplacees else "Dossier data/")
        st.dataframe(tables[choisi], hide_index=True)

if d is None:
    with onglet_resultats:
        st.error(f"Les données ne sont pas valides (voir l'onglet Données) : {erreur_donnees}")
    st.stop()

# Des données différentes annulent les réglages et les résultats précédents.
signature = hashlib.md5("".join(t.to_csv() for t in tables.values()).encode()).hexdigest()
if st.session_state.get("signature") != signature:
    for cle in list(st.session_state):
        if cle.startswith("r_") or cle in ("resultat", "erreur", "reference", "comparaison"):
            del st.session_state[cle]
    st.session_state.signature = signature

# ---------------------------------------------------------------- Réglages
defauts = outils.reglages_par_defaut(d)


def champ(nom, aide, echelle=1.0, libelle=None, **options):
    """Champ numérique lié à un paramètre ; `echelle` affiche des pourcentages."""
    valeur = st.number_input(libelle or outils.LIBELLES_PARAMETRES[nom], value=float(defauts[nom] * echelle),
                             key=f"r_{nom}", help=aide, **options)
    return valeur / echelle


def case(nom, **options):
    return int(st.checkbox(outils.LIBELLES_PARAMETRES[nom], value=bool(defauts[nom]), key=f"r_{nom}", **options))


def valeurs_de_depart():
    for cle in list(st.session_state):
        if cle.startswith("r_"):
            del st.session_state[cle]
    st.session_state.pop("resultat", None)


with st.sidebar:
    st.header("Réglages")
    with st.form("reglages"):
        p = {}
        p["B_budget_MEUR"] = champ("B_budget_MEUR", "Argent disponible pour ouvrir des data centers (M1).",
                                  min_value=0.0, step=5.0)
        p["L_max_ms"] = champ("L_max_ms", "Une requête ne va pas vers un site plus lent que cette limite. "
                              "À coût égal, l'application choisit les trajets les plus courts.",
                              min_value=0.0, step=5.0)
        p["lambda_prix_carbone_EUR_par_tonne"] = champ(
            "lambda_prix_carbone_EUR_par_tonne", "Plus il est élevé, plus l'application évite l'électricité polluante.",
            min_value=0.0, step=50.0)
        demande = st.slider("Demande (variation en %)", -50, 100, 0, step=5, key="r_demande",
                            help="+30 : les utilisateurs envoient 30 % de requêtes en plus.")
        interdits = st.multiselect("Sites qu'on ne peut pas ouvrir", d.sites, key="r_interdits", placeholder="Aucun")
        pannes = st.multiselect("Sites en panne", d.sites, key="r_pannes", placeholder="Aucun",
                                help="La panne arrive après le choix des sites : M1 ne change pas.")
        p["resister_a_une_panne"] = case(
            "resister_a_une_panne",
            help="M1 choisit des sites capables de servir toutes les requêtes même si l'un d'eux (un seul à la "
                 "fois) tombe en panne. Coûte un peu plus cher. Les entraînements ne sont pas garantis.")
        batteries = st.slider("Taille des batteries (1 = actuelle)", 0.0, 10.0, 1.0, step=0.5, key="r_batteries",
                              help="0 : aucune batterie.")

        with st.expander("Réglages avancés"):
            p["rho_reserve"] = champ("rho_reserve", "Part de chaque site gardée libre.", echelle=100.0,
                                     libelle="Réserve de capacité (%)", min_value=0.0, max_value=99.0, step=5.0)
            p["E_seuil_non_servi"] = champ(
                "E_seuil_non_servi", "Part maximale de requêtes non servies par région.", echelle=100.0,
                libelle="Seuil de requêtes non servies (%)", min_value=0.0, max_value=100.0, step=1.0)
            p["N_max_coupures"] = st.number_input(
                outils.LIBELLES_PARAMETRES["N_max_coupures"], min_value=0, value=int(defauts["N_max_coupures"]),
                step=1, key="r_N_max_coupures", help="Nombre de fois qu'un entraînement peut être interrompu.")
            p["R_cout_redemarrage_EUR"] = champ(
                "R_cout_redemarrage_EUR", "Coût fixe à chaque démarrage d'un entraînement.",
                min_value=0.0, step=500.0)
            p["premier_demarrage_facture"] = case("premier_demarrage_facture")
            p["amortissement_annees"] = champ(
                "amortissement_annees", "Durée sur laquelle l'investissement est réparti.", min_value=0.5, step=1.0)
            p["penalite_non_servi_EUR_par_req"] = champ(
                "penalite_non_servi_EUR_par_req", "Trop faible : l'application refuse des requêtes.",
                min_value=0.0, step=0.0001, format="%.5f")
            p["penalite_entrainement_abandonne_EUR"] = champ(
                "penalite_entrainement_abandonne_EUR", "Trop faible : l'application abandonne des entraînements.",
                min_value=0.0, step=10000.0)
            rendement_actuel = float(d.batterie[d.sites[0]]["eta"])
            rendement = st.number_input("Rendement des batteries", min_value=0.01, max_value=1.0,
                                        value=rendement_actuel, step=0.01, key="r_rendement",
                                        help="0,95 : 5 % de perte à la charge et à la décharge.")

        calculer = st.form_submit_button("Calculer", type="primary")
    st.button("Revenir aux valeurs de départ", on_click=valeurs_de_depart)

scenario = outils.construire_scenario(d, p, demande, interdits, pannes, batteries,
                                      None if rendement == rendement_actuel else rendement)

if "reference" not in st.session_state:
    try:
        st.session_state.reference = executer(d)
    except ERREURS:
        st.session_state.reference = None

if calculer or "resultat" not in st.session_state:
    try:
        # Aucun réglage modifié : la situation de départ est déjà calculée.
        reutiliser = not scenario and st.session_state.reference is not None
        st.session_state.resultat = (st.session_state.reference if reutiliser else executer(d, scenario), scenario)
        st.session_state.erreur = None
    except ERREURS as erreur:
        st.session_state.resultat, st.session_state.erreur = None, str(erreur)

st.session_state.setdefault("comparaison", {})


def ecart(resultat, indicateur, decimales=0, unite=""):
    """Différence avec la situation de départ, ou None s'il n'y en a pas."""
    reference = st.session_state.reference
    if reference is None:
        return None
    difference = resultat.indicateurs[indicateur] - reference.indicateurs[indicateur]
    if abs(difference) < 0.5 * 10 ** -decimales:
        return None
    return f"{'+' if difference > 0 else ''}{outils.nombre(difference, decimales)}{unite}"


# ---------------------------------------------------------------- Résultats
with onglet_resultats:
    if st.session_state.resultat is None:
        st.error(f"Pas de solution : {st.session_state.erreur}")
        st.info("Assouplissez un réglage (budget, latence, sites autorisés), puis cliquez sur Calculer.")
    else:
        r, applique = st.session_state.resultat
        changements = outils.decrire(applique)
        st.subheader("La proposition")
        st.caption("Réglages modifiés : " + " · ".join(changements) if changements else "Situation de départ")

        ind = r.indicateurs
        colonnes = st.columns(4)
        colonnes[0].metric("Sites ouverts", ", ".join(r.m1.ouverts))
        colonnes[1].metric("Coût sur 24 h", f"{outils.nombre(ind['cout_total_EUR'])} €",
                           ecart(r, "cout_total_EUR", unite=" €"), delta_color="inverse")
        colonnes[2].metric("Émissions de CO₂", f"{outils.nombre(ind['emissions_tCO2'], 1)} t",
                           ecart(r, "emissions_tCO2", 1, " t"), delta_color="inverse")
        colonnes[3].metric("Requêtes non servies", f"{outils.nombre(ind['non_servi_pct'], 2)} %",
                           ecart(r, "non_servi_pct", 2, " pts"), delta_color="inverse")
        if changements:
            st.caption("Les petites valeurs colorées comparent avec la situation de départ.")
        if r.sites_en_service != r.m1.ouverts:
            st.warning("En service après la panne : " + ", ".join(r.sites_en_service))
        if r.m3.abandonnes:
            st.warning("Entraînements abandonnés : " + ", ".join(r.m3.abandonnes))

        secondaires = st.columns(4)
        secondaires[0].metric("Investissement", f"{outils.nombre(ind['investissement_MEUR'])} M€")
        secondaires[1].metric("Latence moyenne", f"{outils.nombre(ind['latence_moyenne_ms'], 1)} ms",
                              ecart(r, "latence_moyenne_ms", 1, " ms"), delta_color="inverse")
        secondaires[2].metric("Entraînements réalisés",
                              f"{len(r.donnees.jobs) - len(r.m3.abandonnes)} sur {len(r.donnees.jobs)}")
        secondaires[3].metric("Gain des batteries", f"{outils.nombre(ind['gain_batterie_EUR'])} €")

        carte_, couts, sites, requetes, entrainements, electricite, exporter_ = st.tabs(
            ["Carte", "Coûts", "M1 · Sites", "M2 · Requêtes", "M3 · Entraînements", "M4 · Électricité", "Exporter"])
        villes = dict(zip(tables["sites"]["site_id"], tables["sites"].get("ville", tables["sites"]["site_id"])))

        coordonnees = None
        with carte_:
            try:
                coordonnees = carte.positions(tables["sites"])
            except ErreurDonnees as erreur:
                st.warning(str(erreur))
            if coordonnees:
                periode = st.radio("Flux affichés", ["Journée entière", "Une heure"], horizontal=True,
                                   key="periode_carte")
                heure = st.select_slider("Heure", r.donnees.heures, value=12, key="heure_carte") \
                    if periode == "Une heure" else None
                st_folium(carte.construire_carte(r, coordonnees, villes, heure, sombre), height=520,
                          use_container_width=True, returned_objects=[], key="carte")
                st.caption("Grand rond : site ouvert. Petit rond gris : fermé. Rouge : en panne. Une ligne relie "
                           "une ville au site qui traite ses requêtes (couleur du site, épaisseur selon le "
                           "volume). Cliquez sur un rond pour le détail. Le fond de carte demande une connexion "
                           "internet.")
        with couts:
            tracer(graphiques.couts(r, sombre), "g_couts")
            st.dataframe(outils.table_couts(r), hide_index=True)
            st.caption("L'électricité n'est comptée qu'une fois : c'est la facture de M4.")
        with sites:
            st.markdown("**Quels data centers ouvrir ?**")
            st.dataframe(outils.table_sites(r, villes), hide_index=True)
            st.caption(f"Investissement : {outils.nombre(ind['investissement_MEUR'])} millions € sur un budget de "
                       f"{outils.nombre(r.donnees.params.budget / 1e6)} millions €.")
            if r.donnees.params.resister_a_une_panne:
                st.caption("Sites choisis pour résister à une panne : si l'un d'eux s'arrête, "
                           "les autres peuvent servir toutes les requêtes.")
        with requetes:
            st.markdown("**Quel site répond à qui ?** (sur 24 heures)")
            tracer(graphiques.flux(r, sombre), "g_flux")
            st.dataframe(outils.table_flux(r), hide_index=True)
        with entrainements:
            st.markdown("**Quand et où faire les entraînements ?**")
            tracer(graphiques.planning(r, sombre), "g_planning")
            st.dataframe(outils.table_planning(r), hide_index=True)
        with electricite:
            site = st.selectbox("Site", r.sites_en_service)
            for titre, figure in (("Consommation du site, heure par heure", graphiques.consommation),
                                  ("Coût d'un kWh (électricité et CO₂)", graphiques.cout_electricite),
                                  ("Batterie : quand elle se charge et se décharge", graphiques.batterie),
                                  ("Énergie stockée dans la batterie", graphiques.stock)):
                st.markdown(f"**{titre}**")
                tracer(figure(r, site, sombre), f"g_{figure.__name__}")
            with st.expander("Voir les chiffres"):
                st.dataframe(outils.table_batterie(r, site), hide_index=True)
        with exporter_:
            st.markdown("Téléchargez les résultats de la situation affichée.")
            st.download_button("Résultats en Excel", export.classeur_resultats(r, applique),
                               file_name="resultats.xlsx", mime=MIME_EXCEL, on_click="ignore")
            st.download_button("Résultats en CSV (archive zip)", export.archive_csv(r),
                               file_name="resultats_csv.zip", mime="application/zip", on_click="ignore")
            if coordonnees:
                st.download_button("Carte de la journée (page web)",
                                   carte.construire_carte(r, coordonnees, villes).get_root().render(),
                                   file_name="carte.html", mime="text/html", on_click="ignore")

        st.divider()
        nom = st.text_input("Nom de cette situation (pour la comparer)", key="nom_situation",
                            placeholder=f"Essai {len(st.session_state.comparaison) + 1}")
        if st.button("Ajouter à la comparaison"):
            nom = nom.strip() or f"Essai {len(st.session_state.comparaison) + 1}"
            st.session_state.comparaison[nom] = r.indicateurs
            st.success(f"« {nom} » est dans l'onglet Comparaison.")

# ---------------------------------------------------------------- Comparaison
with onglet_comparaison:
    st.markdown("Comparez vos essais, ajoutés depuis l'onglet Résultats, ou les scénarios "
                "préparés dans `data/scenarios.json`.")
    if st.button("Calculer les scénarios préparés"):
        try:
            prepares = charger_scenarios(DOSSIER / "scenarios.json")
        except ErreurDonnees as erreur:
            st.error(str(erreur))
        else:
            for nom, r in executer_plusieurs(d, prepares).items():
                if isinstance(r, Exception):
                    st.warning(f"{nom} : {r}")
                else:
                    st.session_state.comparaison[nom] = r.indicateurs
    if st.button("Vider la comparaison"):
        st.session_state.comparaison = {}
    if st.session_state.comparaison:
        choisies = st.session_state.comparaison
        for titre, cle, unite, decimales in (("Coût sur 24 h", "cout_total_EUR", "€", 0),
                                             ("Émissions de CO₂", "emissions_tCO2", "t", 1),
                                             ("Requêtes non servies", "non_servi_pct", "%", 2)):
            st.markdown(f"**{titre}**")
            tracer(graphiques.comparaison(choisies, cle, unite, decimales, sombre), f"g_comparaison_{cle}")
        st.download_button("Télécharger la comparaison (Excel)", export.classeur_comparaison(choisies),
                           file_name="comparaison.xlsx", mime=MIME_EXCEL, on_click="ignore")
        st.dataframe(outils.table_comparaison(choisies), height=565)
    else:
        st.info("Aucune situation à comparer pour le moment.")
