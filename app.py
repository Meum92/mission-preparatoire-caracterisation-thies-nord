"""Suivi du recrutement des menages MODECOM a la source (Poles Thies et Nord).

Mission preparatoire SEGU, 21 au 27 decembre 2026.
Lit les soumissions du formulaire Kobo « Recrutement des menages » et suit
l'avancement par commune et par standing, la qualite des fiches, la carte des
menages et les quartiers profiles. Sans jeton Kobo, un export peut etre
importe a la main.
"""
import io
import re

import numpy as np
import pandas as pd
import streamlit as st

st.set_page_config(page_title="Suivi caractérisation - Thiès et Nord/Saint-Louis",
                   page_icon="♻️", layout="wide")

# =====================================================================
# REFERENTIEL
# =====================================================================
UID_RECRUTEMENT = "aH7Dg22auZKDZrAt3E2s3A"
UID_DEPOTS = "a6DMnkeCF9nBiwjY4r2p2A"   # Depots sauvages, marches, hotels et restaurants
URL_KOBO = "https://kf.kobotoolbox.org"

POLES = {"thies": "Pôle Thiès", "nord": "Pôle Nord / Saint-Louis"}
DEPARTEMENTS = {"thies": "Thiès", "mbour": "Mbour",
                "saint_louis": "Saint-Louis", "dagana": "Dagana"}
# code: (nom, departement, pole), d'apres les listes de choix du formulaire Kobo
COMMUNES = {
    "TN": ("Thiès Nord", "thies", "thies"),
    "TE": ("Thiès Est", "thies", "thies"),
    "TO": ("Thiès Ouest", "thies", "thies"),
    "THN": ("Thiénaba", "thies", "thies"),
    "FAN": ("Fandène", "thies", "thies"),
    "MBR": ("Mbour", "mbour", "thies"),
    "MAL": ("Malicounda", "mbour", "thies"),
    "SAN": ("Sandiara", "mbour", "thies"),
    "SAL": ("Saly", "mbour", "thies"),
    "JOA": ("Joal-Fadiouth", "mbour", "thies"),
    "STL": ("Saint-Louis", "saint_louis", "nord"),
    "MPL": ("Mpal", "saint_louis", "nord"),
    "RBT": ("Ross-Béthio", "dagana", "nord"),
}
STANDINGS = {"E": "Élevé", "M": "Moyen", "F": "Faible"}
# Plan d'action SEGU : 100 titulaires par commune (20 / 40 / 40 selon le standing,
# repartition par standing non precisee) et 10 menages de reserve par commune.
CIBLE_COMMUNE = 100
CIBLE_RESERVE = 10

LIBELLES = {
    "motif_refus": {"pas_temps": "Pas le temps / trop contraignant",
                    "mefiance": "Méfiance envers l'étude",
                    "accord_chef": "Attendre l'accord du chef de ménage",
                    "absence": "Absence prévue pendant le suivi", "autre": "Autre"},
    "heure_passage": {"matin": "Matin (7 h – 10 h)", "midi": "Mi-journée (12 h – 15 h)",
                      "soir": "Fin d'après-midi (16 h – 19 h)"},
}

# =====================================================================
# PRESENTATION (charte de l'app MODECOM Pole Nord)
# =====================================================================
SURFACE, BORDURE = "#19212A", "#2C3742"
TEXTE, TEXTE_DOUX = "#E9ECE8", "#9BA6A0"
VERT = "#35C46F"
TONS = {"neutre": "#5A6672", "normal": VERT, "veille": "#F4A93B", "alerte": "#E5484D"}
COUL_STANDING = {"Élevé": "#4C9BE8", "Moyen": "#F4A93B", "Faible": "#35C46F"}

st.markdown(f"""
<style>
  .block-container {{ padding-top: 1.6rem; }}
  section[data-testid="stSidebar"] {{ background: {SURFACE}; }}
  section[data-testid="stSidebar"] img {{ background: #FFFFFF; border-radius: 8px; padding: 6px;
                                          height: 96px !important; width: 100% !important;
                                          object-fit: contain; }}
  .bandeau {{ border-bottom: 1px solid {BORDURE}; padding-bottom: 14px; margin-bottom: 18px; }}
  .bandeau h1 {{ font-size: 27px; font-weight: 700; color: {TEXTE}; margin: 0 0 4px 0; }}
  .bandeau p {{ font-size: 14px; color: {TEXTE_DOUX}; margin: 0; }}
  .bandeau p.s1 {{ font-size: 15px; color: {TEXTE}; font-weight: 600; margin: 2px 0 3px 0; }}
  .rubrique {{ font-size: 15px; font-weight: 700; color: {TEXTE}; margin: 22px 0 8px 0; }}
  .fiche {{ background: {SURFACE}; border: 1px solid {BORDURE};
            border-left: 4px solid var(--ton); border-radius: 8px; padding: 13px 16px;
            min-height: 138px; height: 100%; box-sizing: border-box; }}
  .fiche .t {{ font-size: 11px; font-weight: 600; letter-spacing: .07em;
               text-transform: uppercase; color: {TEXTE_DOUX}; }}
  .fiche .v {{ font-size: 29px; font-weight: 700; color: {TEXTE}; line-height: 1.15; margin: 3px 0; }}
  .fiche .s {{ font-size: 12px; color: {TEXTE_DOUX}; }}
  .attente {{ background: {SURFACE}; border: 1px dashed {BORDURE}; border-radius: 10px;
              padding: 34px 20px; text-align: center; color: {TEXTE_DOUX}; font-size: 14px; }}
</style>
""", unsafe_allow_html=True)


def bandeau(titre, sous_titre="", sous_titre_2=""):
    s2 = f"<p>{sous_titre_2}</p>" if sous_titre_2 else ""
    st.markdown(f"<div class='bandeau'><h1>{titre}</h1><p class='s1'>{sous_titre}</p>{s2}</div>",
                unsafe_allow_html=True)


def rubrique(titre):
    st.markdown(f"<div class='rubrique'>{titre}</div>", unsafe_allow_html=True)


def fiche(col, titre, valeur, sous="", ton="neutre"):
    col.markdown(f"<div class='fiche' style='--ton:{TONS[ton]}'><div class='t'>{titre}</div>"
                 f"<div class='v'>{valeur}</div><div class='s'>{sous}</div></div>",
                 unsafe_allow_html=True)


def attente(msg):
    st.markdown(f"<div class='attente'><div style='font-size:30px'>⏳</div>{msg}</div>",
                unsafe_allow_html=True)


def habiller(fig, hauteur=360):
    fig.update_layout(height=hauteur, margin=dict(l=0, r=10, t=10, b=0),
                      paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                      font=dict(color=TEXTE, size=12), legend=dict(bgcolor="rgba(0,0,0,0)"))
    fig.update_xaxes(gridcolor=BORDURE, zerolinecolor=BORDURE)
    fig.update_yaxes(gridcolor=BORDURE, zerolinecolor=BORDURE)
    return fig


# =====================================================================
# SOURCES
# =====================================================================
DUREE_CACHE = 300


@st.cache_data(ttl=DUREE_CACHE, show_spinner="Lecture des soumissions sur Kobo...")
def charger_kobo(url, token, uid):
    import requests
    page = f"{url.rstrip('/')}/api/v2/assets/{uid}/data.json"
    lignes = []
    while page:
        r = requests.get(page, headers={"Authorization": f"Token {token}"}, timeout=60)
        r.raise_for_status()
        js = r.json()
        lignes.extend(js.get("results", []))
        page = js.get("next")
    return pd.json_normalize(lignes), pd.Timestamp.now()


def lire_fichier(f):
    if f.name.lower().endswith(".csv"):
        brut = f.getvalue()
        for sep in (";", ","):
            df = pd.read_csv(io.BytesIO(brut), sep=sep)
            if df.shape[1] > 3:
                return df
        return df
    return pd.read_excel(f)


def secrets_kobo():
    try:
        sec = dict(st.secrets.get("kobo", {}))
    except Exception:
        sec = {}
    return {"url": sec.get("url", URL_KOBO), "token": sec.get("token", ""),
            "uid": sec.get("uid_recrutement", UID_RECRUTEMENT),
            "uid_depots": sec.get("uid_depots", UID_DEPOTS),
            "uid_carac": sec.get("uid_caracterisation", "")}


# =====================================================================
# NORMALISATION
# =====================================================================
def normaliser(brut):
    df = brut.copy()
    df.columns = [str(c).split("/")[-1] for c in df.columns]
    df = df.loc[:, ~df.columns.duplicated()]
    for c in ["enqueteur", "pole", "departement", "commune", "quartier", "standing", "gps",
              "consentement", "motif_refus", "eligible", "statut_menage", "code_menage",
              "tel1", "nom_chef", "nom_repondant", "repere", "heure_passage", "date_visite",
              "mode_evacuation", "_submission_time", "resident_periode", "evenement_prevu",
              "activite_domicile", "accepte_sac", "accepte_passage"]:
        if c not in df.columns:
            df[c] = ""
    for c in ["num_ordre", "nb_total", "nb_repas"]:
        df[c] = pd.to_numeric(df.get(c), errors="coerce")
    for c in df.columns:
        if df[c].dtype == object:
            df[c] = df[c].fillna("").astype(str).str.strip()

    # l'eligibilite est recalculee si la colonne calculee manque
    if (df["eligible"] == "").all():
        ok = ((df["resident_periode"] == "oui") & (df["evenement_prevu"] == "non") &
              (df["activite_domicile"] == "non") & (df["accepte_sac"] == "oui") &
              (df["accepte_passage"] == "oui"))
        df["eligible"] = np.where(ok, "oui", "non")

    df["commune_nom"] = df["commune"].map(lambda c: COMMUNES.get(c, (c,))[0])
    df["pole_nom"] = df["pole"].map(POLES).fillna(df["commune"].map(
        lambda c: POLES.get(COMMUNES[c][2]) if c in COMMUNES else ""))
    df["standing_nom"] = df["standing"].map(STANDINGS).fillna(df["standing"])
    df["statut_nom"] = df["statut_menage"].map({"titulaire": "Titulaire", "reserve": "Réserve"}).fillna("")

    date = pd.to_datetime(df["date_visite"], errors="coerce")
    sub = pd.to_datetime(df["_submission_time"], errors="coerce", utc=True).dt.tz_localize(None)
    df["jour"] = date.fillna(sub).dt.normalize()

    coords = df["gps"].str.split(" ", expand=True)
    if coords.shape[1] >= 2:
        df["lat"] = pd.to_numeric(coords[0], errors="coerce")
        df["lon"] = pd.to_numeric(coords[1], errors="coerce")
        df["precision_gps"] = pd.to_numeric(coords[3], errors="coerce") if coords.shape[1] >= 4 else np.nan
    else:
        df["lat"] = df["lon"] = df["precision_gps"] = np.nan
    if "_geolocation" in brut.columns:
        geo = brut["_geolocation"].apply(lambda v: v if isinstance(v, list) and len(v) == 2 else [None, None])
        df["lat"] = df["lat"].fillna(pd.to_numeric(geo.str[0], errors="coerce"))
        df["lon"] = df["lon"].fillna(pd.to_numeric(geo.str[1], errors="coerce"))

    df["recrute"] = (df["consentement"] == "oui") & (df["eligible"] == "oui") & (df["statut_menage"] != "")
    return df


# =====================================================================
# CONTROLES QUALITE
# =====================================================================
def controler(df):
    """Fiches a reprendre : doublons de code, informations du formulaire manquantes."""
    a = []

    def ajoute(masque, controle, detail):
        for _, r in df[masque].iterrows():
            a.append({"Contrôle": controle, "Commune": r["commune_nom"],
                      "Quartier": r["quartier"], "Enquêteur": r["enqueteur"],
                      "Code ménage": r["code_menage"], "Détail": detail(r),
                      "_id": r.get("_id", "")})

    rec = df["recrute"]
    codes = df.loc[rec & (df["code_menage"] != ""), "code_menage"]
    ajoute(df["code_menage"].isin(codes[codes.duplicated()]) & rec, "Code ménage en double",
           lambda r: "Même code attribué à plusieurs ménages")
    ajoute((df["eligible"] == "oui") & (df["consentement"] == "oui") & (df["statut_menage"] == ""),
           "Ménage éligible sans statut", lambda r: "Titulaire ou réserve non renseigné, pas de code")
    ajoute(rec & df["lat"].isna(), "GPS manquant", lambda r: "Position de la maison non enregistrée")
    ajoute(rec & (df["quartier"] == ""), "Quartier vide", lambda r: "Quartier ou village non saisi")
    ajoute(rec & (df["tel1"] == ""), "Téléphone manquant", lambda r: "Téléphone principal non saisi")

    t = pd.DataFrame(a)
    if not t.empty:
        t = t.sort_values(["Contrôle", "Commune"])
    return t


# =====================================================================
# DEPOTS, MARCHES, HOTELS ET RESTAURANTS (formulaire d'identification)
# =====================================================================
TYPES_RELEVE = {"depot": "Dépôt sauvage", "marche": "Marché",
                "hotel": "Hôtel / auberge / campement", "hotel_restaurant": "Hôtel avec restaurant",
                "restaurant": "Restaurant / gargote / fast-food", "autre": "Autre établissement"}
COUL_TYPE = {"Dépôt sauvage": "#E5484D", "Marché": "#F4A93B",
             "Hôtel / auberge / campement": "#4C9BE8", "Hôtel avec restaurant": "#8E6CE8",
             "Restaurant / gargote / fast-food": "#35C46F", "Autre établissement": "#9BA6A0"}
LIBELLES_DEP = {
    "type_site": {"terrain_vague": "Terrain vague", "bord_route": "Bord de route",
                  "pres_marche": "Près d'un marché", "canal": "Canal", "berge": "Berge",
                  "plage": "Plage", "carriere": "Carrière", "champ": "Champ",
                  "cimetiere": "Cimetière", "autre": "Autre"},
    "anciennete": {"moins_1m": "Moins d'un mois", "1_6m": "1 à 6 mois", "6_12m": "6 à 12 mois",
                   "plus_1a": "Plus d'un an", "nsp": "Ne sait pas"},
    "acces_camion": {"facile": "Facile", "partiel": "Partiel", "impossible": "Impossible"},
    "oui_non": {"oui": "Oui", "non": "Non", "a_decider": "À décider", "a_confirmer": "À confirmer",
                "nsp": "Ne sait pas"},
    "heure_passage": {"matin": "Matin", "midi": "Midi", "soir": "Soir"},
}
COLS_DEP = ["enqueteur", "date_visite", "pole", "departement", "commune", "quartier", "gps", "repere",
            "type_releve", "type_releve_autre", "nom_etab", "num_ordre", "code_releve",
            "type_site", "longueur", "largeur", "hauteur", "surface_m2", "volume_m3", "classe_taille",
            "anciennete", "apports_recents", "flux_dominant", "brulage", "dangereux", "acces_camion",
            "retenu_depot", "consentement", "nom_repondant", "fonction", "tel", "accord_suivi",
            "heure_passage", "retenu", "mode_evacuation", "volume_jour_l", "_submission_time"]


def normaliser_depots(brut_d):
    d = (brut_d.copy() if brut_d is not None else pd.DataFrame())
    d.columns = [str(c).split("/")[-1] for c in d.columns]
    d = d.loc[:, ~d.columns.duplicated()]
    for c in COLS_DEP:
        if c not in d.columns:
            d[c] = ""
    for c in ["surface_m2", "volume_m3", "volume_jour_l", "longueur", "largeur", "hauteur", "num_ordre"]:
        d[c] = pd.to_numeric(d[c], errors="coerce")
    for c in d.columns:
        if d[c].dtype == object:
            d[c] = d[c].fillna("").astype(str).str.strip()
    d["type_nom"] = d["type_releve"].map(TYPES_RELEVE).fillna(d["type_releve"])
    d["commune_nom"] = d["commune"].map(lambda c: COMMUNES.get(c, (c,))[0])
    d["pole_nom"] = d["pole"].map(POLES).fillna("")
    coords = d["gps"].str.split(" ", expand=True)
    if coords.shape[1] >= 2:
        d["lat"] = pd.to_numeric(coords[0], errors="coerce")
        d["lon"] = pd.to_numeric(coords[1], errors="coerce")
    else:
        d["lat"] = d["lon"] = np.nan
    if brut_d is not None and "_geolocation" in brut_d.columns:
        geo = brut_d["_geolocation"].apply(lambda v: v if isinstance(v, list) and len(v) == 2 else [None, None])
        d["lat"] = d["lat"].fillna(pd.to_numeric(geo.str[0], errors="coerce"))
        d["lon"] = d["lon"].fillna(pd.to_numeric(geo.str[1], errors="coerce"))
    return d


# =====================================================================
# EXPORT
# =====================================================================
def vers_excel(feuilles):
    tampon = io.BytesIO()
    with pd.ExcelWriter(tampon, engine="openpyxl") as w:
        for nom, t in feuilles.items():
            t.to_excel(w, sheet_name=nom[:31], index=False)
            ws = w.sheets[nom[:31]]
            for col in ws.columns:
                larg = max(len(str(c.value or "")) for c in col[:200])
                ws.column_dimensions[col[0].column_letter].width = min(max(10, larg + 2), 45)
            ws.freeze_panes = "A2"
    return tampon.getvalue()


# =====================================================================
# BARRE LATERALE : SOURCE ET FILTRES
# =====================================================================
from pathlib import Path  # noqa: E402

RACINE = Path(__file__).parent
_images = [p for d in (RACINE / "assets", RACINE) if d.exists() for p in sorted(d.iterdir())
           if p.suffix.lower() in (".png", ".jpg", ".jpeg")]
logo_sonaged = next((p for p in _images if "logo_sonaged" in p.name.lower()), None)
logo_segu = next((p for p in _images if "segu" in p.name.lower() or p.name == "1797891604421_image.png"), None)
_logos = [p for p in (logo_sonaged, logo_segu) if p]
if _logos:
    _cols = st.sidebar.columns(len(_logos), vertical_alignment="center")
    for _c, _p in zip(_cols, _logos):
        _c.image(str(_p), width="stretch")

sec = secrets_kobo()
st.sidebar.header("Source")
source = st.sidebar.radio("Données", ["KoboToolbox", "Fichier exporté"],
                          index=0, label_visibility="collapsed")
brut, maj = None, None
brut_dep = None

if source == "KoboToolbox":
    token = sec["token"] or st.sidebar.text_input("Jeton d'API Kobo", type="password",
                                                   help="Kobo : Compte, Sécurité, Jeton d'API")
    uid = st.sidebar.text_input("Formulaire recrutement des ménages", sec["uid"])
    uid_dep = st.sidebar.text_input("Formulaire dépôts, marchés, hôtels et restaurants",
                                    sec["uid_depots"])
    if st.sidebar.button("Actualiser", width="stretch"):
        charger_kobo.clear()
    if token:
        try:
            brut, maj = charger_kobo(sec["url"], token, uid)
        except Exception as e:
            st.sidebar.error(f"Lecture du formulaire de recrutement impossible : {e}")
        try:
            brut_dep, _ = charger_kobo(sec["url"], token, uid_dep)
        except Exception as e:
            st.sidebar.error(f"Lecture du formulaire dépôts et établissements impossible : {e}")
elif source == "Fichier exporté":
    f = st.sidebar.file_uploader("Export recrutement des ménages (XLSX ou CSV, noms XML)",
                                 type=["xlsx", "csv"])
    if f:
        brut, maj = lire_fichier(f), pd.Timestamp.now()
    f2 = st.sidebar.file_uploader("Export dépôts, marchés, hôtels et restaurants", type=["xlsx", "csv"])
    if f2:
        brut_dep = lire_fichier(f2)

bandeau("Suivi de la campagne de caractérisation des déchets : Pôles Thiès et Nord/Saint-Louis",
        "Phase 1 : recrutement des ménages (21 au 27 décembre 2026) · "
        "Phase 2 : caractérisation à la source (5 au 12 janvier 2027)",
        "13 communes · cible 1 300 titulaires (20 / 40 / 40 par commune) et 130 ménages de réserve")

sans_donnees = brut is None or brut.empty
if sans_donnees:
    brut = pd.DataFrame()

df_tout = normaliser(brut)

st.sidebar.header("Filtres")
poles = st.sidebar.multiselect("Pôle", list(POLES.values()), default=list(POLES.values()))
codes_dispo = [c for c in COMMUNES if POLES[COMMUNES[c][2]] in poles]
communes = st.sidebar.multiselect("Commune", codes_dispo, default=codes_dispo,
                                  format_func=lambda c: COMMUNES[c][0])
enqs = sorted(e for e in df_tout["enqueteur"].unique() if e)
enq = st.sidebar.multiselect("Enquêteur", enqs)
df = df_tout[df_tout["commune"].isin(communes) | ~df_tout["commune"].isin(COMMUNES)]
if enq:
    df = df[df["enqueteur"].isin(enq)]
if maj is not None:
    st.sidebar.caption(f"Mise à jour : {maj:%d/%m/%Y %H:%M}")

rec = df[df["recrute"]]
anom = controler(df)
dep_tout = normaliser_depots(brut_dep)
dep = dep_tout[dep_tout["commune"].isin(communes) | ~dep_tout["commune"].isin(COMMUNES)]
if enq:
    dep = dep[dep["enqueteur"].isin(enq)]

# =====================================================================
# ONGLETS
# =====================================================================
o_av, o_carte, o_quart, o_qual, o_enq, o_prof, o_liste, o_dep, o_carac = st.tabs(
    ["Avancement", "Carte", "Quartiers", "Qualité", "Enquêteurs", "Profil des ménages",
     "Liste des ménages", "Dépôts, marchés, hôtels, restos", "Caractérisation (phase 2)"])

# ---------------- Avancement
with o_av:
    import plotly.express as px

    cible_tit = CIBLE_COMMUNE * len(communes)
    cible_res = CIBLE_RESERVE * len(communes)
    n_tit = int((rec["statut_menage"] == "titulaire").sum())
    n_res = int((rec["statut_menage"] == "reserve").sum())
    n_vis = len(df)
    n_ref = int((df["consentement"] == "non").sum())
    n_inel = int(((df["consentement"] == "oui") & (df["eligible"] == "non")).sum())
    c = st.columns(5)
    fiche(c[0], "Titulaires", f"{n_tit}", f"sur {cible_tit} · {n_tit / max(cible_tit, 1):.0%}", "normal")
    fiche(c[1], "Réserve", f"{n_res}", f"sur {cible_res} · {n_res / max(cible_res, 1):.0%}", "normal")
    fiche(c[2], "Ménages visités", f"{n_vis}", "toutes fiches confondues")
    fiche(c[3], "Refus et non-éligibles", f"{n_ref + n_inel}",
          f"{n_ref} refus · {n_inel} non éligibles")
    nb_anom = 0 if anom.empty else len(anom)
    fiche(c[4], "Fiches à reprendre", f"{nb_anom}", "voir l'onglet Qualité",
          "alerte" if nb_anom else "normal")

    rubrique("Titulaires recrutés par commune et par standing")
    tab = (rec[rec["statut_menage"] == "titulaire"]
           .groupby(["commune", "standing"]).size().unstack(fill_value=0)
           .reindex(index=communes, columns=list(STANDINGS), fill_value=0))
    res = rec[rec["statut_menage"] == "reserve"].groupby("commune").size().reindex(communes, fill_value=0)
    lignes = []
    for code in communes:
        ligne = {"Commune": COMMUNES[code][0], "Pôle": POLES[COMMUNES[code][2]]}
        for s, nom in STANDINGS.items():
            ligne[nom] = int(tab.loc[code, s])
        ligne["Titulaires (100)"] = int(tab.loc[code].sum())
        ligne["Réserve (10)"] = int(res[code])
        ligne["Avancement"] = min(tab.loc[code].sum() / CIBLE_COMMUNE, 1.0)
        lignes.append(ligne)
    t_av = pd.DataFrame(lignes)
    st.dataframe(t_av, hide_index=True, width="stretch",
                 column_config={"Avancement": st.column_config.ProgressColumn(
                     "Avancement", format="percentage", min_value=0, max_value=1)})

    g1, g2 = st.columns([3, 2])
    with g1:
        rubrique("Titulaires par standing")
        long = []
        for code in communes:
            for s, nom in STANDINGS.items():
                long.append({"Commune": COMMUNES[code][0], "Standing": nom,
                             "Titulaires": int(tab.loc[code, s])})
        fig = px.bar(pd.DataFrame(long), x="Commune", y="Titulaires", color="Standing",
                     color_discrete_map=COUL_STANDING)
        fig.add_hline(y=CIBLE_COMMUNE, line_dash="dot", line_color=TEXTE_DOUX)
        fig.update_yaxes(title=None)
        fig.update_xaxes(title=None)
        st.plotly_chart(habiller(fig), width="stretch")
    with g2:
        rubrique("Rythme de recrutement")
        j = rec.groupby(["jour", "pole_nom"]).size().reset_index(name="Ménages")
        if j.empty:
            attente("Pas encore de ménage recruté.")
        else:
            j["Cumul"] = j.groupby("pole_nom")["Ménages"].cumsum()
            fig = px.line(j, x="jour", y="Cumul", color="pole_nom", markers=True,
                          color_discrete_sequence=[VERT, "#4C9BE8"])
            fig.update_layout(legend_title=None)
            fig.update_xaxes(title=None, tickformat="%d/%m")
            fig.update_yaxes(title=None)
            st.plotly_chart(habiller(fig), width="stretch")

# ---------------- Carte
with o_carte:
    import folium
    from streamlit_folium import st_folium

    pts = df.dropna(subset=["lat", "lon"])
    k1, k2 = st.columns([2, 3])
    choix = k1.radio("Afficher", ["Ménages recrutés", "Toutes les visites"], horizontal=True)
    if choix == "Ménages recrutés":
        pts = pts[pts["recrute"]]
    # zones proposees : chaque pole puis chaque commune, dans l'ordre du referentiel
    zones = {}
    for p, nom_p in POLES.items():
        cs = [c for c in communes if COMMUNES[c][2] == p]
        if cs:
            zones[nom_p] = cs
            for c in cs:
                zones[f"   {COMMUNES[c][0]}"] = [c]
    zones["Toutes les zones"] = list(communes)
    # par defaut : le pole qui a le plus de points
    compte = {z: int(pts["commune"].isin(cs).sum()) for z, cs in zones.items() if z in POLES.values()}
    defaut = max(compte, key=compte.get) if compte else "Toutes les zones"
    zone = k2.selectbox("Zoomer sur", list(zones), index=list(zones).index(defaut),
                        format_func=lambda z: z.replace("   ", "↳ "))
    vue = pts[pts["commune"].isin(zones[zone])]
    if True:
        if vue.empty:
            st.caption("Aucune position GPS pour cette zone : les ménages apparaîtront ici au fil des envois.")
        carte = folium.Map(location=[14.5, -14.5] if vue.empty else [vue["lat"].mean(), vue["lon"].mean()],
                           zoom_start=7 if vue.empty else 9, tiles="OpenStreetMap", control_scale=True)
        folium.TileLayer(
            tiles="https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
            attr="Esri", name="Satellite").add_to(carte)
        for s, nom in STANDINGS.items():
            g = folium.FeatureGroup(name=f"Standing {nom.lower()}")
            for _, r in pts[pts["standing"] == s].iterrows():
                coul = COUL_STANDING[nom] if r["recrute"] else "#9BA6A0"
                folium.CircleMarker(
                    [r["lat"], r["lon"]], radius=5, color="#10151A", weight=1,
                    fill=True, fill_color=coul, fill_opacity=.9,
                    tooltip=f"{r['code_menage'] or 'non recruté'} · {r['quartier']}",
                    popup=folium.Popup(
                        f"<b>{r['code_menage'] or 'Non recruté'}</b><br>{r['commune_nom']} · "
                        f"{r['quartier']}<br>Standing {nom.lower()} · {r['statut_nom']}<br>"
                        f"Enquêteur : {r['enqueteur']}", max_width=260)).add_to(g)
            g.add_to(carte)
        folium.LayerControl(collapsed=False).add_to(carte)
        if not vue.empty:
            carte.fit_bounds([[vue["lat"].min(), vue["lon"].min()], [vue["lat"].max(), vue["lon"].max()]],
                             padding=(20, 20), max_zoom=16)
        st_folium(carte, height=620, width="stretch", returned_objects=[], key=f"carte_{zone}")
        st.caption(f"{len(pts)} points · bleu élevé, orange moyen, vert faible, gris non recruté")

# ---------------- Quartiers
with o_quart:
    rubrique("Quartiers et villages profilés")
    st.caption("Produit attendu de la mission : liste des quartiers par commune, classés par "
               "standing et géolocalisés. La position est le centre des ménages visités.")
    if True:
        q = (df[df["quartier"] != ""].groupby(["commune_nom", "standing_nom", "quartier"])
             .agg(Visités=("quartier", "size"), Titulaires=("statut_menage", lambda s: (s == "titulaire").sum()),
                  Réserve=("statut_menage", lambda s: (s == "reserve").sum()),
                  Latitude=("lat", "mean"), Longitude=("lon", "mean"),
                  Enquêteurs=("enqueteur", lambda s: ", ".join(sorted(set(s) - {""}))))
             .reset_index().rename(columns={"commune_nom": "Commune", "standing_nom": "Standing",
                                            "quartier": "Quartier"}))
        if q.empty:
            q = pd.DataFrame(columns=["Commune", "Standing", "Quartier", "Visités", "Titulaires",
                                      "Réserve", "Latitude", "Longitude", "Enquêteurs"])
        q["Latitude"], q["Longitude"] = q["Latitude"].round(5), q["Longitude"].round(5)
        nbq = q.groupby(["Commune", "Standing"]).size().unstack(fill_value=0)
        peu = [(c, s) for c in nbq.index for s in nbq.columns if 0 < nbq.loc[c, s] < 2]
        if peu:
            st.info("Un seul quartier retenu pour : " + ", ".join(f"{c} ({s.lower()})" for c, s in peu)
                    + ". Le plan d'action prévoit 2 à 3 quartiers par standing.")
        st.dataframe(q, hide_index=True, width="stretch", height=480)
        st.download_button("Télécharger la liste des quartiers (Excel)",
                           vers_excel({"Quartiers": q}), "quartiers_profiles_MODECOM.xlsx")

# ---------------- Qualite
with o_qual:
    if anom.empty:
        st.success("Aucune fiche à reprendre sur la sélection.")
    else:
        rubrique("Fiches à reprendre par contrôle")
        st.dataframe(anom.groupby("Contrôle").size().reset_index(name="Fiches"), hide_index=True)
        rubrique("Détail")
        filtre = st.multiselect("Contrôles", sorted(anom["Contrôle"].unique()))
        vue = anom[anom["Contrôle"].isin(filtre)] if filtre else anom
        st.dataframe(vue.drop(columns="_id"), hide_index=True, width="stretch", height=420)
        st.download_button("Exporter les anomalies (Excel)", vers_excel({"Anomalies": vue}),
                           "anomalies_recrutement.xlsx")
    rubrique("Refus et non-éligibilité")
    r1, r2 = st.columns(2)
    refus = df[df["consentement"] == "non"]["motif_refus"].map(LIBELLES["motif_refus"]).value_counts()
    r1.dataframe(refus.rename("Refus").rename_axis("Motif"), width="stretch")
    crit = {"Absent du 5 au 12 janvier": df["resident_periode"] == "non",
            "Événement prévu": df["evenement_prevu"] == "oui",
            "Activité à domicile": df["activite_domicile"] == "oui",
            "Refuse le sac": df["accepte_sac"] == "non",
            "Personne pour remettre le sac": df["accepte_passage"] == "non"}
    r2.dataframe(pd.Series({k: int(v.sum()) for k, v in crit.items()}, name="Ménages")
                 .rename_axis("Critère non rempli"), width="stretch")

# ---------------- Enqueteurs
with o_enq:
    if df.empty:
        st.dataframe(pd.DataFrame(columns=["Enquêteur", "Commune", "Fiches", "Recrutés", "Jours",
                                           "Dernière", "Par jour"]), hide_index=True, width="stretch")
        rubrique("Fiches reçues par jour")
        attente("Pas encore de fiche.")
    else:
        e = (df.groupby(["enqueteur", "commune_nom"])
             .agg(Fiches=("enqueteur", "size"), Recrutés=("recrute", "sum"),
                  Jours=("jour", "nunique"), Dernière=("jour", "max")).reset_index())
        e["Par jour"] = (e["Recrutés"] / e["Jours"].clip(lower=1)).round(1)
        if not anom.empty:
            na = anom.groupby("Enquêteur").size()
            e["Anomalies"] = e["enqueteur"].map(na).fillna(0).astype(int)
        e = e.rename(columns={"enqueteur": "Enquêteur", "commune_nom": "Commune"})
        e["Dernière"] = e["Dernière"].dt.strftime("%d/%m")
        st.dataframe(e.sort_values("Recrutés", ascending=False), hide_index=True, width="stretch")
        rubrique("Fiches reçues par jour")
        jj = df.groupby(["jour", "enqueteur"]).size().reset_index(name="Fiches")
        fig = px.bar(jj, x="jour", y="Fiches", color="enqueteur")
        fig.update_layout(showlegend=False)
        fig.update_xaxes(title=None, tickformat="%d/%m")
        st.plotly_chart(habiller(fig, 300), width="stretch")

# ---------------- Profil
with o_prof:
    if True:
        def moy(col):
            return "–" if rec[col].dropna().empty else f"{rec[col].mean():.1f}"
        c = st.columns(3)
        fiche(c[0], "Taille moyenne", moy("nb_total"), "personnes par ménage")
        fiche(c[1], "Aux repas", moy("nb_repas"), "personnes en moyenne")
        fiche(c[2], "Population couverte", f"{int(rec['nb_total'].sum()):,}".replace(",", " "),
              "personnes dans les ménages recrutés")
        p1, p2 = st.columns(2)
        with p1:
            rubrique("Taille moyenne par standing")
            t = (rec.groupby(["commune_nom", "standing_nom"])["nb_total"].mean().round(1)
                 .unstack(fill_value=np.nan) if not rec.empty else pd.DataFrame())
            t = t.reindex(index=[COMMUNES[c][0] for c in communes], columns=list(STANDINGS.values()))
            st.dataframe(t, width="stretch")
        with p2:
            rubrique("Mode d'évacuation des déchets")
            ev = (rec["mode_evacuation"].str.split(" ").explode().replace("", np.nan).dropna()
                  .value_counts().reset_index())
            ev.columns = ["Mode", "Ménages"]
            if ev.empty:
                attente("Pas encore de ménage recruté.")
            fig = px.bar(ev, x="Ménages", y="Mode", orientation="h", color_discrete_sequence=[VERT])
            fig.update_yaxes(title=None, categoryorder="total ascending")
            st.plotly_chart(habiller(fig, 300), width="stretch")

# ---------------- Liste
with o_liste:
    st.caption("Liste nominative pour le rappel téléphonique du 4 janvier et la distribution des "
               "sacs codifiés. Données personnelles : ne pas diffuser hors de l'équipe.")
    if True:
        cols = {"code_menage": "Code", "statut_nom": "Statut", "pole_nom": "Pôle",
                "commune_nom": "Commune", "quartier": "Quartier", "standing_nom": "Standing",
                "nom_chef": "Chef de ménage", "nom_repondant": "Répondant", "tel1": "Téléphone",
                "repere": "Repère", "heure_passage": "Passage", "nb_total": "Taille",
                "enqueteur": "Enquêteur", "lat": "Latitude", "lon": "Longitude"}
        liste = rec[list(cols)].rename(columns=cols)
        liste["Passage"] = liste["Passage"].map(LIBELLES["heure_passage"]).fillna(liste["Passage"])
        liste = liste.sort_values(["Pôle", "Commune", "Standing", "Statut", "Code"])
        cherche = st.text_input("Rechercher (code, nom, téléphone, quartier)")
        if cherche:
            m = liste.astype(str).apply(lambda s: s.str.contains(re.escape(cherche), case=False)).any(axis=1)
            liste = liste[m]
        st.dataframe(liste, hide_index=True, width="stretch", height=480)
        par_commune = {c: t for c, t in liste.groupby("Commune")}
        st.download_button("Télécharger la liste (un onglet par commune)",
                           vers_excel({"Tous": liste, **par_commune}),
                           "menages_recrutes_MODECOM.xlsx")

# ---------------- Depots, marches, hotels et restaurants
with o_dep:
    import folium as _folium
    from streamlit_folium import st_folium as _st_folium

    st.caption("Formulaire Kobo « Dépôts sauvages, marchés, hôtels et restaurants (Pôles Thiès et Nord) ».")
    est_depot = dep["type_releve"] == "depot"
    etab = dep[~est_depot & (dep["type_releve"] != "")]
    c = st.columns(5)
    fiche(c[0], "Relevés", f"{len(dep)}", "toutes fiches confondues")
    fiche(c[1], "Dépôts sauvages", f"{int(est_depot.sum())}",
          f"{int((dep.loc[est_depot, 'retenu_depot'] == 'oui').sum())} proposés pour la caractérisation")
    fiche(c[2], "Marchés", f"{int((dep['type_releve'] == 'marche').sum())}")
    fiche(c[3], "Hôtels", f"{int(dep['type_releve'].isin(['hotel', 'hotel_restaurant']).sum())}")
    fiche(c[4], "Restaurants", f"{int((dep['type_releve'] == 'restaurant').sum())}",
          f"{int((etab['accord_suivi'] == 'oui').sum())} établissements d'accord pour le suivi")

    rubrique("Relevés par commune et par type")
    t = (dep.groupby(["commune", "type_nom"]).size().unstack(fill_value=0) if not dep.empty
         else pd.DataFrame())
    t = t.reindex(index=communes, columns=list(TYPES_RELEVE.values()), fill_value=0).fillna(0).astype(int)
    t.insert(0, "Commune", [COMMUNES[x][0] for x in t.index])
    t["Total"] = t[list(TYPES_RELEVE.values())].sum(axis=1)
    st.dataframe(t, hide_index=True, width="stretch")

    rubrique("Carte des relevés")
    pd_pts = dep.dropna(subset=["lat", "lon"])
    if pd_pts.empty:
        st.caption("Aucune position GPS pour l'instant : les relevés apparaîtront ici au fil des envois.")
    m = _folium.Map(location=[14.5, -14.5] if pd_pts.empty else [pd_pts["lat"].mean(), pd_pts["lon"].mean()],
                    zoom_start=7 if pd_pts.empty else 9, tiles="OpenStreetMap", control_scale=True)
    _folium.TileLayer(
        tiles="https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
        attr="Esri", name="Satellite").add_to(m)
    for nom_t, coul in COUL_TYPE.items():
        g = _folium.FeatureGroup(name=nom_t)
        for _, r in pd_pts[pd_pts["type_nom"] == nom_t].iterrows():
            detail = (f"Volume estimé : {r['volume_m3']:.1f} m³ ({r['classe_taille']})"
                      if r["type_releve"] == "depot" and pd.notna(r["volume_m3"]) else r["nom_etab"])
            _folium.CircleMarker(
                [r["lat"], r["lon"]], radius=6, color="#10151A", weight=1, fill=True,
                fill_color=coul, fill_opacity=.9,
                tooltip=f"{r['code_releve']} · {nom_t}",
                popup=_folium.Popup(f"<b>{r['code_releve']}</b><br>{nom_t}<br>{r['commune_nom']} · "
                                    f"{r['quartier']}<br>{detail}", max_width=260)).add_to(g)
        g.add_to(m)
    _folium.LayerControl(collapsed=False).add_to(m)
    if not pd_pts.empty:
        m.fit_bounds([[pd_pts["lat"].min(), pd_pts["lon"].min()], [pd_pts["lat"].max(), pd_pts["lon"].max()]],
                     padding=(20, 20), max_zoom=16)
    _st_folium(m, height=520, width="stretch", returned_objects=[], key="carte_depots")

    rubrique("Dépôts sauvages")
    cols_d = {"code_releve": "Code", "commune_nom": "Commune", "quartier": "Quartier",
              "type_site": "Emplacement", "surface_m2": "Surface (m²)", "volume_m3": "Volume (m³)",
              "classe_taille": "Taille", "anciennete": "Ancienneté", "apports_recents": "Apports < 48 h",
              "flux_dominant": "Déchets dominants", "brulage": "Brûlage", "dangereux": "Déchets dangereux",
              "acces_camion": "Accès camion", "retenu_depot": "Proposé caractérisation",
              "enqueteur": "Enquêteur"}
    td = dep.loc[est_depot, list(cols_d)].rename(columns=cols_d)
    td["Emplacement"] = td["Emplacement"].map(LIBELLES_DEP["type_site"]).fillna(td["Emplacement"])
    td["Ancienneté"] = td["Ancienneté"].map(LIBELLES_DEP["anciennete"]).fillna(td["Ancienneté"])
    td["Accès camion"] = td["Accès camion"].map(LIBELLES_DEP["acces_camion"]).fillna(td["Accès camion"])
    for col in ["Apports < 48 h", "Brûlage", "Déchets dangereux", "Proposé caractérisation"]:
        td[col] = td[col].map(LIBELLES_DEP["oui_non"]).fillna(td[col])
    st.dataframe(td, hide_index=True, width="stretch")

    rubrique("Marchés, hôtels et restaurants")
    cols_e = {"code_releve": "Code", "type_nom": "Type", "nom_etab": "Nom", "commune_nom": "Commune",
              "quartier": "Quartier", "nom_repondant": "Personne rencontrée", "tel": "Téléphone",
              "accord_suivi": "Accord pour le suivi", "heure_passage": "Passage",
              "retenu": "Proposé caractérisation", "volume_jour_l": "Volume par jour (L)",
              "enqueteur": "Enquêteur"}
    te = etab[list(cols_e)].rename(columns=cols_e)
    for col in ["Accord pour le suivi", "Proposé caractérisation"]:
        te[col] = te[col].map(LIBELLES_DEP["oui_non"]).fillna(te[col])
    te["Passage"] = te["Passage"].map(LIBELLES_DEP["heure_passage"]).fillna(te["Passage"])
    st.dataframe(te, hide_index=True, width="stretch")

    codes_d = dep.loc[dep["code_releve"] != "", "code_releve"]
    doublons = dep[dep["code_releve"].isin(codes_d[codes_d.duplicated()])]
    sans_gps = dep[dep["lat"].isna() & (dep["type_releve"] != "")]
    if not doublons.empty or not sans_gps.empty:
        rubrique("Fiches à reprendre")
        a = pd.concat([doublons.assign(Contrôle="Code en double"), sans_gps.assign(Contrôle="GPS manquant")])
        st.dataframe(a[["Contrôle", "code_releve", "type_nom", "commune_nom", "quartier", "enqueteur"]]
                     .rename(columns={"code_releve": "Code", "type_nom": "Type", "commune_nom": "Commune",
                                      "quartier": "Quartier", "enqueteur": "Enquêteur"}),
                     hide_index=True, width="stretch")
    st.download_button("Télécharger les relevés (Excel)",
                       vers_excel({"Dépôts sauvages": td, "Établissements": te}),
                       "depots_marches_hotels_restaurants.xlsx")

# ---------------- Caracterisation (phase 2)
with o_carac:
    rubrique("Caractérisation à la source : phase 2")
    st.caption("Calendrier repris du plan d'action SEGU.")
    st.dataframe(pd.DataFrame([
        {"Date": "Lun. 4 janv. 2027",
         "Étape": "Rappel téléphonique des ménages, distribution des sacs codifiés et des étiquettes, "
                  "remplacement des absents par la réserve ; formation des enquêteurs-peseurs à la pesée"},
        {"Date": "Mar. 5 janv. 2027", "Étape": "Collecte à blanc (J0) dans les 13 communes"},
        {"Date": "6 au 12 janv. 2027", "Étape": "Suivi des ménages"},
        {"Date": "8 févr. 2027", "Étape": "Rapports provisoires"},
    ]), hide_index=True, width="stretch")
    if sec.get("uid_carac"):
        st.info(f"Formulaire de caractérisation déclaré : `{sec['uid_carac']}`. "
                "Son suivi sera ajouté ici à partir des champs du formulaire.")
    else:
        attente("Formulaire de caractérisation pas encore disponible. Cet onglet sera branché "
                "dès que le formulaire Kobo sera déployé.")
