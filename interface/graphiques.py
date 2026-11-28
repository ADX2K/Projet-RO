"""Graphiques (Plotly). Chaque site garde sa couleur ; palette lisible par les daltoniens, fond clair ou sombre."""
import plotly.graph_objects as go

from optimisation import m3_planification_entrainements as m3
from optimisation.commun import cout_kwh

PALETTE = {
    False: ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"],
    True: ["#338ced", "#e76624", "#00a888", "#d28e05", "#e24d8b", "#0aac23", "#9887ef", "#eb6263"],
}
GRIS = "#8a8f98"
CRITIQUE = "#dc3c3d"
FOND = {False: "#ffffff", True: "#0e1117"}  # fonds de Streamlit


def couleurs_sites(sites, sombre=False):
    """Une couleur fixe par site ; au-delà de huit sites, gris (les noms restent affichés)."""
    palette = PALETTE[sombre]
    return {j: palette[k] if k < len(palette) else GRIS for k, j in enumerate(sites)}


def _mise_en_page(figure, hauteur=360, titre_x=None, titre_y=None, legende=True):
    figure.update_layout(
        height=hauteur, margin=dict(l=10, r=10, t=40 if legende else 10, b=10),
        showlegend=legende, barcornerradius=4, bargap=0.3,
        legend=dict(orientation="h", yanchor="bottom", y=1.02, x=0, title_text="", traceorder="normal"),
        separators=", ",  # virgule décimale, espace pour les milliers
    )
    figure.update_xaxes(title_text=titre_x)
    figure.update_yaxes(title_text=titre_y)
    return figure


def _separation(sombre):
    """Petit espace de la couleur du fond entre deux segments empilés."""
    return dict(color=FOND[sombre], width=1.5)


def couts(r, sombre=False):
    postes = [("Électricité", "electricite_EUR"),
              ("Part de l'investissement", "investissement_amorti_EUR"),
              ("Démarrages", "demarrages_EUR"), ("Carbone", "carbone_EUR"),
              ("Pénalité non servi", "penalite_non_servi_EUR"),
              ("Pénalité d'abandon", "penalite_abandon_EUR")]
    visibles = [(nom, r.indicateurs[cle]) for nom, cle in postes if r.indicateurs[cle] > 0.5]
    visibles.sort(key=lambda poste: poste[1])
    figure = go.Figure(go.Bar(
        x=[v for _, v in visibles], y=[nom for nom, _ in visibles], orientation="h",
        marker_color=PALETTE[sombre][0], text=[v for _, v in visibles],
        texttemplate="%{x:,.0f} €", textposition="outside", cliponaxis=False,
        hovertemplate="%{y} : %{x:,.0f} €<extra></extra>"))
    figure.update_xaxes(range=[0, 1.18 * max((v for _, v in visibles), default=1)])
    return _mise_en_page(figure, 300, titre_x="euros", legende=False)


def flux(r, sombre=False):
    """Pour chaque région : vers quels sites partent ses requêtes."""
    d = r.donnees
    couleurs = couleurs_sites(d.sites, sombre)
    demande = {i: sum(d.demande[i, t] for t in d.heures) or 1 for i in d.regions}
    parts = [(j, [100 * sum(r.m2.flux.get((i, j, t), 0) for t in d.heures) / demande[i]
                  for i in d.regions], couleurs[j]) for j in r.sites_en_service]
    perdues = [100 * sum(r.m2.non_servi[i, t] for t in d.heures) / demande[i]
               for i in d.regions]
    if max(perdues) > 0.05:
        parts.append(("Non servi", perdues, CRITIQUE))
    figure = go.Figure([go.Bar(
        name=f"vers {nom}" if nom != "Non servi" else nom, x=valeurs, y=d.regions,
        orientation="h", marker=dict(color=couleur, line=_separation(sombre)),
        hovertemplate=f"%{{y}} → {nom} : %{{x:.1f}} %<extra></extra>")
        for nom, valeurs, couleur in parts])
    figure.update_layout(barmode="stack")
    figure.update_yaxes(autorange="reversed")
    return _mise_en_page(figure, 330, titre_x="part des requêtes de la région (%)")


def planning(r, sombre=False):
    """Un calcul par ligne, de son heure de début à son heure de fin."""
    d = r.donnees
    couleurs = couleurs_sites(d.sites, sombre)
    figure = go.Figure()
    for j in r.sites_en_service:
        blocs = [(k, debut, fin) for k in d.jobs
                 for site, debut, fin in m3.blocs(r.m3.planning[k]) if site == j]
        figure.add_bar(
            name=j, orientation="h", marker=dict(color=couleurs[j], line=_separation(sombre)),
            y=[k for k, _, _ in blocs], base=[debut for _, debut, _ in blocs],
            x=[fin - debut for _, debut, fin in blocs],
            customdata=[(debut, fin) for _, debut, fin in blocs],
            text=[j] * len(blocs), textposition="inside",
            hovertemplate=f"%{{y}} à {j} : de %{{customdata[0]}} h à %{{customdata[1]}} h"
                          "<extra></extra>")
    for k in r.m3.abandonnes:
        figure.add_annotation(x=12, y=k, text="abandonné", showarrow=False,
                              font=dict(color=CRITIQUE, size=13))
    figure.update_layout(barmode="overlay")
    premiere, derniere = d.heures[0], d.heures[-1] + 1
    figure.update_xaxes(range=[premiere, derniere], dtick=2)
    figure.update_yaxes(categoryorder="array", categoryarray=list(reversed(d.jobs)))
    return _mise_en_page(figure, 260, titre_x="heure")


def consommation(r, site, sombre=False):
    """Puissance du site : requêtes et entraînements, comparés à la capacité utilisable."""
    d = r.donnees
    limite = (1 - d.params.rho) * d.capacite[site]
    figure = go.Figure()
    for nom, charge, couleur in (("Requêtes", r.m2.charge, PALETTE[sombre][0]),
                                 ("Entraînements", r.m3.charge, PALETTE[sombre][1])):
        figure.add_bar(name=nom, x=d.heures, y=[charge[site, t] for t in d.heures],
                       marker=dict(color=couleur, line=_separation(sombre)),
                       hovertemplate=f"{nom} à %{{x}} h : %{{y:,.0f}} kW<extra></extra>")
    figure.add_scatter(name="Capacité utilisable", x=d.heures, y=[limite] * len(d.heures),
                       mode="lines", line=dict(color=GRIS, width=2), hoverinfo="skip")
    figure.update_layout(barmode="stack")
    return _mise_en_page(figure, 340, titre_x="heure", titre_y="kW")


def cout_electricite(r, site, sombre=False):
    d = r.donnees
    figure = go.Figure(go.Scatter(
        x=d.heures, y=[cout_kwh(d, site, t) for t in d.heures], mode="lines",
        line=dict(color=PALETTE[sombre][0], width=2),
        hovertemplate="%{x} h : %{y:.4f} € par kWh<extra></extra>"))
    return _mise_en_page(figure, 230, titre_x="heure", titre_y="€ par kWh", legende=False)


def batterie(r, site, sombre=False):
    """Charge au-dessus de zéro, décharge en dessous."""
    d = r.donnees
    figure = go.Figure()
    for nom, valeurs, signe, couleur in (
            ("Se charge", r.m4.entree, 1, PALETTE[sombre][0]),
            ("Se décharge", r.m4.sortie, -1, PALETTE[sombre][1])):
        figure.add_bar(name=nom, x=d.heures, y=[signe * valeurs[site, t] for t in d.heures],
                       customdata=[valeurs[site, t] for t in d.heures], marker_color=couleur,
                       hovertemplate=f"{nom} à %{{x}} h : %{{customdata:,.0f}} kW<extra></extra>")
    figure.update_layout(barmode="relative")
    return _mise_en_page(figure, 260, titre_x="heure", titre_y="kW")


def stock(r, site, sombre=False):
    d = r.donnees
    heures = d.heures + [d.heures[-1] + 1]
    niveaux = [r.m4.stock[site, t] for t in d.heures] + [r.m4.stock_final[site]]
    figure = go.Figure(go.Scatter(
        x=heures, y=niveaux, mode="lines", line=dict(color=PALETTE[sombre][0], width=2),
        hovertemplate="%{x} h : %{y:,.0f} kWh<extra></extra>"))
    figure.update_yaxes(rangemode="tozero")
    return _mise_en_page(figure, 230, titre_x="heure", titre_y="kWh", legende=False)


def comparaison(indicateurs_par_nom, cle, unite, decimales=0, sombre=False):
    """Un indicateur comparé entre les situations enregistrées."""
    noms = list(indicateurs_par_nom)
    valeurs = [indicateurs_par_nom[n][cle] for n in noms]
    figure = go.Figure(go.Bar(
        x=valeurs, y=noms, orientation="h", marker_color=PALETTE[sombre][0],
        texttemplate=f"%{{x:,.{decimales}f}} {unite}", textposition="outside",
        cliponaxis=False, hovertemplate=f"%{{y}} : %{{x:,.{decimales}f}} {unite}<extra></extra>"))
    figure.update_xaxes(range=[0, 1.22 * (max(valeurs, default=1) or 1)])
    figure.update_yaxes(autorange="reversed")
    return _mise_en_page(figure, max(220, 42 * len(noms)), titre_x=unite, legende=False)
