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
UID_RECRUTEMENT = "aBnqhKUokqwXJKTX55SZ7H"  # Recrutement des menages - NV (formulaire modifie, 29/12)
UID_RECRUTEMENT_ANCIEN = "avtc7cNZqLR4uHZcAivfBK"  # premiere version : ses fiches restent comptees
UID_DEPOTS = "asA3NFn6yaFp5FfwNBPLgB"       # Depots sauvages et activites economiques
UID_ACTEURS = "aJwz2RxDWaGZuDpYTz8XPn"      # Acteurs de la pre-collecte et de la recuperation
# anciennes versions des formulaires, remplacees : ignorees si elles restent dans les secrets
UID_REMPLACES = {"aH7Dg22auZKDZrAt3E2s3A", "a6DMnkeCF9nBiwjY4r2p2A"}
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
# Sur le terrain, la question "Statut" du formulaire sert a distinguer le logement :
# "titulaire" = proprietaire, "reserve" = locataire (precision de l'equipe, 29/12).
# Cible : 110 menages recrutes par commune (100 + 10 du plan), proprietaires et locataires ensemble.
CIBLE_COMMUNE = 110
LIB_STATUT = {"titulaire": "Propriétaire", "reserve": "Locataire"}

LIBELLES = {
    "logement": {"villa_etage": "Villa / immeuble", "maison_basse": "Maison basse en dur",
                 "concession": "Concession traditionnelle", "case_baraque": "Case / baraque"},
    "evacuation": {"camion": "Camion SONAGED", "bac": "Bac / point de regroupement",
                   "charrette": "Charrette payée", "depot_sauvage": "Dépôt sauvage",
                   "brulage": "Brûlage / enfouissement"},
}
# noms du nouveau formulaire de recrutement -> noms utilises dans l'application
RENOMMAGE_RECRUTEMENT = {"tel": "tel1", "nb_personnes": "nb_total", "statut": "statut_menage",
                         "evacuation": "mode_evacuation", "present": "resident_periode",
                         "activite_dom": "activite_domicile"}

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
            border-left: 4px solid var(--ton); border-radius: 8px; padding: 8px 12px;
            min-height: 116px; height: 100%; box-sizing: border-box; }}
  .fiche .t {{ font-size: 10px; font-weight: 600; letter-spacing: .07em;
               text-transform: uppercase; color: {TEXTE_DOUX}; }}
  .fiche .v {{ font-size: 22px; font-weight: 700; color: {TEXTE}; line-height: 1.1; margin: 2px 0; }}
  .fiche .s {{ font-size: 11px; color: {TEXTE_DOUX}; }}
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
    def uid(cle, defaut):
        v = str(sec.get(cle, "") or "").strip()
        return defaut if not v or v in UID_REMPLACES else v
    uid_rec = uid("uid_recrutement", UID_RECRUTEMENT)
    return {"url": sec.get("url", URL_KOBO), "token": sec.get("token", ""),
            "uid": UID_RECRUTEMENT if uid_rec == UID_RECRUTEMENT_ANCIEN else uid_rec,
            "uid_ancien": UID_RECRUTEMENT_ANCIEN,
            "uid_depots": uid("uid_depots", UID_DEPOTS),
            "uid_acteurs": uid("uid_acteurs", UID_ACTEURS),
            "uid_carac": sec.get("uid_caracterisation", "")}


# =====================================================================
# NORMALISATION
# =====================================================================
def aplatir(brut):
    """Retire le prefixe de groupe des colonnes Kobo (groupe/question -> question)."""
    df = brut.copy()
    df.columns = [str(c).split("/")[-1] for c in df.columns]
    return df.loc[:, ~df.columns.duplicated()]


def normaliser(brut):
    df = aplatir(brut)
    df = df.rename(columns={k: v for k, v in RENOMMAGE_RECRUTEMENT.items() if v not in df.columns})
    for c in ["enqueteur", "pole", "commune", "quartier", "standing", "gps", "consentement",
              "eligible", "statut_menage", "code_menage", "tel1", "nom_chef", "logement",
              "mode_evacuation", "_submission_time", "resident_periode", "activite_domicile",
              "observations"]:
        if c not in df.columns:
            df[c] = ""
    for c in ["num_ordre", "nb_total"]:
        df[c] = pd.to_numeric(df.get(c), errors="coerce")
    for c in df.columns:
        if df[c].dtype == object or pd.api.types.is_string_dtype(df[c]):
            df[c] = df[c].fillna("").astype(str).str.strip()

    # eligibilite : champ calcule de l'ancien formulaire, sinon recalculee avec ses criteres.
    # Le nouveau formulaire (NV) n'a plus de criteres : le menage qui accepte est eligible.
    vide = df["eligible"] == ""
    a_criteres = (df["resident_periode"] != "") | (df["activite_domicile"] != "")
    ok = ((df["consentement"] == "oui") & (df["resident_periode"] == "oui") &
          (df["activite_domicile"] == "non"))
    df.loc[vide & a_criteres, "eligible"] = np.where(ok, "oui", "non")[vide & a_criteres]
    df.loc[vide & ~a_criteres, "eligible"] = np.where(df["consentement"] == "oui", "oui", "non")[vide & ~a_criteres]

    df["commune_nom"] = df["commune"].map(lambda c: COMMUNES.get(c, (c,))[0])
    df["pole_nom"] = df["pole"].map(POLES).fillna(df["commune"].map(
        lambda c: POLES.get(COMMUNES[c][2]) if c in COMMUNES else ""))
    df["standing_nom"] = df["standing"].map(STANDINGS).fillna(df["standing"])
    df["statut_nom"] = df["statut_menage"].map(LIB_STATUT).fillna("")

    debut = pd.to_datetime(df.get("start", pd.Series("", index=df.index)), errors="coerce", utc=True)
    sub = pd.to_datetime(df["_submission_time"], errors="coerce", utc=True)
    df["jour"] = debut.fillna(sub).dt.tz_localize(None).dt.normalize()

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


def retirer_anciennes(df):
    """Menage repris dans le nouveau questionnaire : son ancienne fiche non eligible n'est plus comptee.
    Rapprochement par commune et telephone (9 derniers chiffres)."""
    if "formulaire" not in df.columns:
        return df
    tel = (df["tel1"].astype(str).str.replace(r"\.0$", "", regex=True)
           .str.replace(r"\D", "", regex=True).str[-9:])
    cle = df["commune"] + "|" + tel
    valide = tel.str.len() == 9
    reprises = set(cle[(df["formulaire"] == "nouveau") & valide])
    ancienne = ((df["formulaire"] == "première version") & (df["consentement"] == "oui") &
                (df["eligible"] == "non") & valide & cle.isin(reprises))
    return df[~ancienne].copy()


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
           "Ménage éligible sans statut", lambda r: "Propriétaire ou locataire non renseigné, pas de code")
    ajoute(rec & df["lat"].isna(), "GPS manquant", lambda r: "Position de la maison non enregistrée")
    ajoute(rec & (df["quartier"] == ""), "Quartier vide", lambda r: "Quartier ou village non saisi")
    ajoute(rec & (df["tel1"] == ""), "Téléphone manquant", lambda r: "Téléphone principal non saisi")

    t = pd.DataFrame(a)
    if not t.empty:
        t = t.sort_values(["Contrôle", "Commune"])
    return t


# =====================================================================
# DEPOTS SAUVAGES ET ACTIVITES ECONOMIQUES  |  ACTEURS INFORMELS
# (libelles repris des listes de choix des formulaires Kobo)
# =====================================================================
TYPES_RELEVE = {"DS": "Dépôt sauvage", "MA": "Marché", "HO": "Hôtel",
                "RE": "Restaurant / gargote", "QP": "Quai de pêche"}
COUL_TYPE = {"Dépôt sauvage": "#E5484D", "Marché": "#F4A93B", "Hôtel": "#4C9BE8",
             "Restaurant / gargote": "#35C46F", "Quai de pêche": "#8E6CE8"}
LIBELLES_DEP = {
    "emplacement": {"terrain_vague": "Terrain vague", "bord_route": "Bord de route",
                    "marche": "Abords de marché", "canal": "Canal / caniveau",
                    "berge_plage": "Berge, plage, zone humide", "champ": "Champ / périphérie",
                    "autre": "Autre"},
    "dechets_dominants": {"om": "Ordures ménagères mélangées", "plastiques": "Plastiques et sachets",
                          "organiques": "Déchets verts / de marché",
                          "poisson": "Déchets de poisson / coquillages", "gravats": "Gravats / sable",
                          "dangereux": "Déchets dangereux", "autre": "Autre"},
    "pratiques": {"brulage": "Brûlage", "recuperateurs": "Récupérateurs", "animaux": "Animaux",
                  "apports_recents": "Apports récents (< 48 h)", "habitations": "Habitations < 50 m"},
    "acces": {"facile": "Facile", "partiel": "À proximité", "impossible": "Impossible"},
    "activites_quai": {"mareyage": "Mareyage", "transformation": "Transformation",
                       "glace_froid": "Glace / chambre froide", "reparation": "Réparation de pirogues"},
    "evacuation": {"sonaged": "Collecte SONAGED", "prive": "Prestataire privé", "charrette": "Charrette",
                   "depot_sauvage": "Dépôt sauvage", "brulage": "Brûlage",
                   "eleveurs": "Éleveurs / farine de poisson", "mer": "Rejet en mer ou sur la plage"},
    "oui_non": {"oui": "Oui", "non": "Non", "a_confirmer": "À confirmer"},
}
LIBELLES_ACT = {
    "acteur": {"precollecteur": "Pré-collecteur / charretier",
               "recuperateur_decharge": "Récupérateur en décharge",
               "recuperateur_rue": "Récupérateur de rue",
               "acheteur_revendeur": "Acheteur-revendeur / bana-bana",
               "grossiste": "Grossiste", "recycleur": "Recycleur / artisan"},
    "sexe": {"homme": "Homme", "femme": "Femme"},
    "moyen": {"charrette": "Charrette", "tricycle": "Tricycle", "a_pied": "À pied / pousse-pousse",
              "magasin": "Magasin / dépôt fixe", "camion": "Camion"},
    "destination": {"point_regroupement": "Point de regroupement SONAGED", "decharge": "Décharge",
                    "depot_sauvage": "Dépôt sauvage", "champs": "Champs / remblai"},
    "destination_finale": {"local": "Recyclage local", "dakar": "Dakar", "export": "Export",
                           "nsp": "Ne sait pas"},
    "difficultes": {"prix": "Prix bas ou instables", "stockage": "Stockage", "transport": "Transport",
                    "acces": "Accès aux gisements", "sante": "Santé", "harcelement": "Harcèlement",
                    "financement": "Financement"},
    "lieux": {"menages": "Ménages", "rues_depots": "Rues, dépôts sauvages", "decharge": "Décharge",
              "marches": "Marchés, hôtels, restaurants", "quais": "Quais de pêche",
              "achat": "Achat à d'autres récupérateurs"},
    "vendu_a": {"revendeur": "Acheteur-revendeur", "grossiste": "Grossiste", "recycleur": "Recycleur local",
                "usine": "Usine / exportateur", "eleveur": "Éleveur", "non_vendu": "Non vendu"},
    "materiau": {"pet": "Bouteilles PET", "pehd": "Bidons PEHD", "pp": "Plastiques durs PP",
                 "films": "Sachets / films", "ferraille": "Ferraille", "aluminium": "Aluminium / canettes",
                 "cuivre": "Cuivre / laiton", "verre": "Verre", "carton_papier": "Cartons / papiers",
                 "textiles": "Textiles", "restes": "Restes alimentaires, pain sec",
                 "batteries_deee": "Batteries / DEEE", "autre": "Autre"},
}
# Plan d'action : 30 personnes a interroger par pole
CIBLE_ACTEURS_POLE = 30


def libelles(serie, table):
    """Traduit une colonne a choix multiples (codes separes par des espaces)."""
    return serie.fillna("").astype(str).map(
        lambda v: ", ".join(table.get(x, x) for x in v.split()) if v else "")


def liens_photos(d, colonne):
    """URL de la photo d'une colonne, d'apres les pieces jointes Kobo (_attachments)."""
    def lien(r):
        nom = str(r.get(colonne, "") or "")
        pj = r.get("_attachments")
        if not nom or not isinstance(pj, list):
            return None
        for a in pj:
            fichier = str(a.get("filename", "") or a.get("media_file_basename", ""))
            if fichier.endswith(nom.replace(" ", "_")) or fichier.endswith(nom):
                return a.get("download_large_url") or a.get("download_url")
        return None
    return d.apply(lien, axis=1) if not d.empty else pd.Series(dtype=object)


def coords_gps(d, brut_d, colonne):
    parts = d[colonne].astype(str).str.split(" ", expand=True) if colonne in d else pd.DataFrame()
    if parts.shape[1] >= 2:
        d["lat"] = pd.to_numeric(parts[0], errors="coerce")
        d["lon"] = pd.to_numeric(parts[1], errors="coerce")
    else:
        d["lat"] = d["lon"] = np.nan
    if brut_d is not None and "_geolocation" in brut_d.columns:
        geo = brut_d["_geolocation"].apply(lambda v: v if isinstance(v, list) and len(v) == 2 else [None, None])
        d["lat"] = d["lat"].fillna(pd.Series(pd.to_numeric(geo.str[0], errors="coerce").values, index=d.index))
        d["lon"] = d["lon"].fillna(pd.Series(pd.to_numeric(geo.str[1], errors="coerce").values, index=d.index))
    return d


def preparer(brut_d, colonnes):
    d = (brut_d.copy() if brut_d is not None else pd.DataFrame()).reset_index(drop=True)
    d.columns = [str(c).split("/")[-1] for c in d.columns]
    d = d.loc[:, ~d.columns.duplicated()]
    for c in colonnes:
        if c not in d.columns:
            d[c] = ""
    for c in d.columns:
        if d[c].dtype == object and c not in ("materiaux", "_attachments"):
            d[c] = d[c].apply(lambda v: v if isinstance(v, list) else ("" if pd.isna(v) else str(v).strip()))
    d["commune_nom"] = d["commune"].map(lambda c: COMMUNES.get(c, (c,))[0])
    d["pole_nom"] = d["commune"].map(lambda c: POLES.get(COMMUNES[c][2]) if c in COMMUNES else "")
    return d


COLS_DEP = ["enqueteur", "commune", "quartier", "gps", "type", "nom", "num_ordre", "code",
            "emplacement", "longueur", "largeur", "hauteur", "volume_m3", "dechets_dominants",
            "pratiques", "acces", "contact", "tel", "taille", "taux_occupation", "activites_quai",
            "dechets_jour", "evacuation", "accord_suivi", "retenu", "photo", "observations"]


def normaliser_depots(brut_d):
    d = preparer(brut_d, COLS_DEP)
    for c in ["volume_m3", "longueur", "largeur", "hauteur", "num_ordre", "taux_occupation"]:
        d[c] = pd.to_numeric(d[c], errors="coerce")
    d["type_nom"] = d["type"].map(TYPES_RELEVE).fillna(d["type"])
    d["photo_lien"] = liens_photos(d, "photo")
    return coords_gps(d, brut_d, "gps")


COLS_ACT = ["enqueteur", "commune", "quartier", "Record_your_current_location", "consentement",
            "acteur", "sexe", "tel", "moyen", "nb_menages", "tarif", "destination", "lieux",
            "destination_finale", "difficultes", "observations",
            "Point_and_shoot_Use_mera_to_take_a_photo", "Point_and_shoot_Use_mera_to_take_a_photo_001"]


def normaliser_acteurs(brut_a):
    d = preparer(brut_a, COLS_ACT)
    for c in ["nb_menages", "tarif"]:
        d[c] = pd.to_numeric(d[c], errors="coerce")
    d["acteur_nom"] = d["acteur"].map(LIBELLES_ACT["acteur"]).fillna(d["acteur"])
    d["photo1_lien"] = liens_photos(d, "Point_and_shoot_Use_mera_to_take_a_photo")
    d["photo2_lien"] = liens_photos(d, "Point_and_shoot_Use_mera_to_take_a_photo_001")
    return coords_gps(d, brut_a, "Record_your_current_location")


def materiaux_acteurs(d):
    """Une ligne par materiau declare (groupe repete « materiaux » du formulaire)."""
    lignes = []
    if "materiaux" not in d.columns:
        return pd.DataFrame(columns=["Commune", "Acteur", "Matériau", "kg/semaine", "Prix d'achat",
                                     "Prix de vente", "Vendu à"])
    for _, r in d.iterrows():
        items = r["materiaux"] if isinstance(r["materiaux"], list) else []
        for it in items:
            v = {str(k).split("/")[-1]: x for k, x in it.items()}
            code = next((x for x in v.values() if str(x) in LIBELLES_ACT["materiau"]), "")
            vendu = next((x for x in v.values() if isinstance(x, str) and x.split()
                          and all(p in LIBELLES_ACT["vendu_a"] for p in x.split())), "")
            lignes.append({"Commune": r["commune_nom"], "Acteur": r["acteur_nom"],
                           "Matériau": LIBELLES_ACT["materiau"].get(code, code),
                           "kg/semaine": pd.to_numeric(v.get("kg_semaine"), errors="coerce"),
                           "Prix d'achat": pd.to_numeric(v.get("prix_achat"), errors="coerce"),
                           "Prix de vente": pd.to_numeric(v.get("prix_vente"), errors="coerce"),
                           "Vendu à": ", ".join(LIBELLES_ACT["vendu_a"][p] for p in vendu.split())})
    return pd.DataFrame(lignes, columns=["Commune", "Acteur", "Matériau", "kg/semaine",
                                         "Prix d'achat", "Prix de vente", "Vendu à"])


def carte_points(pts, couleurs, colonne_type, info, cle):
    import folium
    from streamlit_folium import st_folium
    if pts.empty:
        st.caption("Aucune position GPS pour l'instant : les points apparaîtront ici au fil des envois.")
    m = folium.Map(location=[14.5, -14.5] if pts.empty else [pts["lat"].mean(), pts["lon"].mean()],
                   zoom_start=7 if pts.empty else 9, tiles="OpenStreetMap", control_scale=True)
    folium.TileLayer(
        tiles="https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
        attr="Esri", name="Satellite").add_to(m)
    for nom_t, coul in couleurs.items():
        g = folium.FeatureGroup(name=nom_t)
        for _, r in pts[pts[colonne_type] == nom_t].iterrows():
            folium.CircleMarker([r["lat"], r["lon"]], radius=6, color="#10151A", weight=1, fill=True,
                                fill_color=coul, fill_opacity=.9, tooltip=nom_t,
                                popup=folium.Popup(info(r), max_width=260)).add_to(g)
        g.add_to(m)
    folium.LayerControl(collapsed=False).add_to(m)
    if not pts.empty:
        m.fit_bounds([[pts["lat"].min(), pts["lon"].min()], [pts["lat"].max(), pts["lon"].max()]],
                     padding=(20, 20), max_zoom=16)
    st_folium(m, height=500, width="stretch", returned_objects=[], key=cle)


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
brut_act = None

if source == "KoboToolbox":
    token = sec["token"] or st.sidebar.text_input("Jeton d'API Kobo", type="password",
                                                   help="Kobo : Compte, Sécurité, Jeton d'API")
    uid = st.sidebar.text_input("Formulaire recrutement des ménages (nouveau)", sec["uid"])
    uid_anc = st.sidebar.text_input("Formulaire recrutement des ménages (première version)",
                                    sec["uid_ancien"])
    uid_dep = st.sidebar.text_input("Formulaire dépôts sauvages et activités économiques",
                                    sec["uid_depots"])
    uid_act = st.sidebar.text_input("Formulaire acteurs de la pré-collecte et de la récupération",
                                    sec["uid_acteurs"])
    if st.sidebar.button("Actualiser", width="stretch"):
        charger_kobo.clear()
    if token:
        parts = []
        for nom, u in (("nouveau", uid), ("première version", uid_anc)):
            if not u.strip():
                continue
            try:
                b, maj_u = charger_kobo(sec["url"], token, u.strip())
                if not b.empty:
                    b = aplatir(b)
                    b["formulaire"] = nom
                    parts.append(b)
                maj = maj or maj_u
            except Exception as e:
                st.sidebar.error(f"Lecture du formulaire de recrutement ({nom}) impossible : {e}")
        if parts:
            brut = pd.concat(parts, ignore_index=True)
        try:
            brut_dep, _ = charger_kobo(sec["url"], token, uid_dep)
        except Exception as e:
            st.sidebar.error(f"Lecture du formulaire dépôts et activités économiques impossible : {e}")
        try:
            brut_act, _ = charger_kobo(sec["url"], token, uid_act)
        except Exception as e:
            st.sidebar.error(f"Lecture du formulaire acteurs impossible : {e}")
elif source == "Fichier exporté":
    f = st.sidebar.file_uploader("Export recrutement des ménages (XLSX ou CSV, noms XML)",
                                 type=["xlsx", "csv"])
    if f:
        brut, maj = lire_fichier(f), pd.Timestamp.now()
    f2 = st.sidebar.file_uploader("Export dépôts sauvages et activités économiques", type=["xlsx", "csv"])
    if f2:
        brut_dep = lire_fichier(f2)
    f3 = st.sidebar.file_uploader("Export acteurs de la pré-collecte et de la récupération",
                                  type=["xlsx", "csv"])
    if f3:
        brut_act = lire_fichier(f3)

bandeau("Suivi de la campagne de caractérisation des déchets : Pôles Thiès et Nord/Saint-Louis",
        "Phase 1 : recrutement des ménages (21 au 27 décembre 2026) · "
        "Phase 2 : caractérisation à la source (5 au 12 janvier 2027)",
        "13 communes · cible 1 430 ménages recrutés (110 par commune), propriétaires et locataires")

sans_donnees = brut is None or brut.empty
if sans_donnees:
    brut = pd.DataFrame()

df_tout = retirer_anciennes(normaliser(brut))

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
act_tout = normaliser_acteurs(brut_act)
act = act_tout[act_tout["commune"].isin(communes) | ~act_tout["commune"].isin(COMMUNES)]
if enq:
    act = act[act["enqueteur"].isin(enq)]

# =====================================================================
# ONGLETS
# =====================================================================
o_av, o_carte, o_quart, o_qual, o_enq, o_prof, o_liste, o_dep, o_act, o_carac = st.tabs(
    ["Avancement", "Carte", "Quartiers", "Qualité", "Enquêteurs", "Profil des ménages",
     "Liste des ménages", "Dépôts et activités économiques", "Acteurs informels",
     "Caractérisation (phase 2)"])

# ---------------- Avancement
with o_av:
    import plotly.express as px

    cible = CIBLE_COMMUNE * len(communes)
    n_rec = len(rec)
    n_pro = int((rec["statut_menage"] == "titulaire").sum())
    n_loc = int((rec["statut_menage"] == "reserve").sum())
    n_vis = len(df)
    n_ref = int((df["consentement"] == "non").sum())
    n_rep = int(((df["consentement"] == "oui") & (df["eligible"] == "non")).sum())
    c = st.columns(5)
    fiche(c[0], "Ménages recrutés", f"{n_rec}",
          f"sur {cible} · {n_rec / max(cible, 1):.0%}<br>{(n_rec + n_rep) / max(cible, 1):.0%} "
          f"avec les {n_rep} à reprendre", "normal")
    fiche(c[1], "Propriétaires", f"{n_pro}", "logement qui leur appartient")
    fiche(c[2], "Locataires", f"{n_loc}", "en location")
    fiche(c[3], "Ménages visités", f"{n_vis}", "toutes fiches confondues")
    fiche(c[4], "Refus", f"{n_ref}", "ménages qui ont refusé de participer")

    rubrique("Recrutement par commune")
    tab = (rec.groupby(["commune", "standing"]).size().unstack(fill_value=0)
           .reindex(index=communes, columns=list(STANDINGS), fill_value=0))
    pro_c = rec[rec["statut_menage"] == "titulaire"].groupby("commune").size().reindex(communes, fill_value=0)
    loc_c = rec[rec["statut_menage"] == "reserve"].groupby("commune").size().reindex(communes, fill_value=0)
    vis_c = df.groupby("commune").size().reindex(communes, fill_value=0)
    ref_c = df[df["consentement"] == "non"].groupby("commune").size().reindex(communes, fill_value=0)
    inel_c = (df[(df["consentement"] == "oui") & (df["eligible"] == "non")]
              .groupby("commune").size().reindex(communes, fill_value=0))
    # total = recrutes + menages a reprendre (leur standing est connu, pas leur statut)
    faits = df[df["recrute"] | ((df["consentement"] == "oui") & (df["eligible"] == "non"))]
    tab_f = (faits.groupby(["commune", "standing"]).size().unstack(fill_value=0)
             .reindex(index=communes, columns=list(STANDINGS), fill_value=0))
    lignes = []
    for code in communes:
        ligne = {"Commune": COMMUNES[code][0], "Pôle": POLES[COMMUNES[code][2]]}
        ligne["Total (110)"] = int(tab.loc[code].sum() + inel_c[code])
        for s, nom in STANDINGS.items():
            ligne[nom] = int(tab_f.loc[code, s])
        ligne["Dont recrutés"] = int(tab.loc[code].sum())
        ligne["Dont à reprendre"] = int(inel_c[code])
        ligne["Propriétaires"] = int(pro_c[code])
        ligne["Locataires"] = int(loc_c[code])
        ligne["Visités"] = int(vis_c[code])
        ligne["Refus"] = int(ref_c[code])
        # avancement : recrutes + menages a reprendre dans le nouveau questionnaire, sur 110 par commune
        ligne["Avancement"] = round(min((tab.loc[code].sum() + inel_c[code]) / CIBLE_COMMUNE, 1.0) * 100)
        lignes.append(ligne)
    t_av = pd.DataFrame(lignes)
    st.dataframe(t_av, hide_index=True, width="stretch",
                 column_config={"Avancement": st.column_config.ProgressColumn(
                     "Avancement", format="%d %%", min_value=0, max_value=100,
                     help="(Ménages recrutés + à reprendre) / 110")})
    st.caption("Total et standings = ménages recrutés + ménages à reprendre. Avancement = total sur 110. À reprendre : ménages qui ont "
               "accepté mais que l'ancien questionnaire a écartés ; leur fiche est à refaire dans le nouveau.")

    g1, g2 = st.columns([3, 2])
    with g1:
        rubrique("Ménages recrutés par standing")
        long = []
        for code in communes:
            for s, nom in STANDINGS.items():
                long.append({"Commune": COMMUNES[code][0], "Standing": nom,
                             "Ménages": int(tab.loc[code, s])})
        fig = px.bar(pd.DataFrame(long), x="Commune", y="Ménages", color="Standing",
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
             .agg(Visités=("quartier", "size"), Propriétaires=("statut_menage", lambda s: (s == "titulaire").sum()),
                  Locataires=("statut_menage", lambda s: (s == "reserve").sum()),
                  Latitude=("lat", "mean"), Longitude=("lon", "mean"),
                  Enquêteurs=("enqueteur", lambda s: ", ".join(sorted(set(s) - {""}))))
             .reset_index().rename(columns={"commune_nom": "Commune", "standing_nom": "Standing",
                                            "quartier": "Quartier"}))
        if q.empty:
            q = pd.DataFrame(columns=["Commune", "Standing", "Quartier", "Visités", "Propriétaires",
                                      "Locataires", "Latitude", "Longitude", "Enquêteurs"])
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
    crit = {"Refus de participer": df["consentement"] == "non",
            "Absent du 5 au 12 janvier ou cérémonie prévue": df["resident_periode"] == "non",
            "Activité à domicile produisant des déchets": df["activite_domicile"] == "oui"}
    st.dataframe(pd.Series({k: int(v.sum()) for k, v in crit.items()}, name="Ménages")
                 .rename_axis("Motif"), width="stretch")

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
        c = st.columns(2)
        fiche(c[0], "Personnes par ménage", moy("nb_total"), "qui mangent habituellement au ménage")
        fiche(c[1], "Population couverte", f"{int(rec['nb_total'].sum()):,}".replace(",", " "),
              "personnes dans les ménages recrutés")
        p1, p2 = st.columns(2)
        with p1:
            rubrique("Personnes par ménage, par standing")
            t = (rec.groupby(["commune_nom", "standing_nom"])["nb_total"].mean().round(1)
                 .unstack(fill_value=np.nan) if not rec.empty else pd.DataFrame())
            t = t.reindex(index=[COMMUNES[c][0] for c in communes], columns=list(STANDINGS.values()))
            st.dataframe(t, width="stretch")
        with p2:
            rubrique("Mode d'évacuation des déchets")
            ev = (rec["mode_evacuation"].str.split(" ").explode().replace("", np.nan).dropna()
                  .map(lambda v: LIBELLES["evacuation"].get(v, v)).value_counts().reset_index())
            ev.columns = ["Mode", "Ménages"]
            if ev.empty:
                attente("Pas encore de ménage recruté.")
            fig = px.bar(ev, x="Ménages", y="Mode", orientation="h", color_discrete_sequence=[VERT])
            fig.update_yaxes(title=None, categoryorder="total ascending")
            st.plotly_chart(habiller(fig, 300), width="stretch")
        rubrique("Type de logement par standing")
        lg = (rec.assign(Logement=rec["logement"].map(LIBELLES["logement"]).fillna(rec["logement"]))
              .groupby(["Logement", "standing_nom"]).size().unstack(fill_value=0) if not rec.empty
              else pd.DataFrame())
        st.dataframe(lg.reindex(index=list(LIBELLES["logement"].values()), columns=list(STANDINGS.values()),
                                fill_value=0).fillna(0).astype(int), width="stretch")

# ---------------- Liste
with o_liste:
    st.caption("Liste nominative pour le rappel téléphonique du 4 janvier et la distribution des "
               "sacs codifiés. Données personnelles : ne pas diffuser hors de l'équipe.")
    if True:
        cols = {"code_menage": "Code", "statut_nom": "Statut", "pole_nom": "Pôle",
                "commune_nom": "Commune", "quartier": "Quartier", "standing_nom": "Standing",
                "nom_chef": "Chef de ménage", "tel1": "Téléphone", "nb_total": "Personnes",
                "logement": "Logement", "enqueteur": "Enquêteur", "observations": "Observations",
                "lat": "Latitude", "lon": "Longitude"}
        liste = rec[list(cols)].rename(columns=cols)
        liste["Logement"] = liste["Logement"].map(LIBELLES["logement"]).fillna(liste["Logement"])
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

# ---------------- Depots sauvages et activites economiques
with o_dep:
    st.caption("Formulaire Kobo « Dépôts sauvages et activités économiques ».")
    est_depot = dep["type"] == "DS"
    etab = dep[~est_depot & (dep["type"] != "")]
    c = st.columns(6)
    fiche(c[0], "Dépôts sauvages", f"{int(est_depot.sum())}",
          f"{int((dep.loc[est_depot, 'retenu'] == 'oui').sum())} proposés caractérisation")
    for col, (code, titre) in zip(c[1:], [("MA", "Marchés"), ("HO", "Hôtels"),
                                          ("RE", "Restaurants"), ("QP", "Quais de pêche")]):
        fiche(col, titre, f"{int((dep['type'] == code).sum())}")
    fiche(c[5], "Accord pour le suivi", f"{int((etab['accord_suivi'] == 'oui').sum())}",
          f"sur {len(etab)} établissements")

    rubrique("Relevés par commune et par type")
    t = (dep.groupby(["commune", "type_nom"]).size().unstack(fill_value=0) if not dep.empty
         else pd.DataFrame())
    t = t.reindex(index=communes, columns=list(TYPES_RELEVE.values()), fill_value=0).fillna(0).astype(int)
    t.insert(0, "Commune", [COMMUNES[x][0] for x in t.index])
    t["Total"] = t[list(TYPES_RELEVE.values())].sum(axis=1)
    st.dataframe(t, hide_index=True, width="stretch")

    rubrique("Carte des relevés")

    def _info_dep(r):
        detail = (f"Volume estimé : {r['volume_m3']:.1f} m³" if r["type"] == "DS" and pd.notna(r["volume_m3"])
                  else r["nom"])
        return f"<b>{r['code']}</b><br>{r['type_nom']}<br>{r['commune_nom']} · {r['quartier']}<br>{detail}"
    carte_points(dep.dropna(subset=["lat", "lon"]), COUL_TYPE, "type_nom", _info_dep, "carte_depots")

    rubrique("Dépôts sauvages")
    td = pd.DataFrame({
        "Code": dep.loc[est_depot, "code"], "Commune": dep.loc[est_depot, "commune_nom"],
        "Quartier": dep.loc[est_depot, "quartier"],
        "Emplacement": dep.loc[est_depot, "emplacement"].map(LIBELLES_DEP["emplacement"]),
        "Longueur (m)": dep.loc[est_depot, "longueur"], "Largeur (m)": dep.loc[est_depot, "largeur"],
        "Hauteur (m)": dep.loc[est_depot, "hauteur"], "Volume (m³)": dep.loc[est_depot, "volume_m3"],
        "Déchets dominants": libelles(dep.loc[est_depot, "dechets_dominants"], LIBELLES_DEP["dechets_dominants"]),
        "Observé sur place": libelles(dep.loc[est_depot, "pratiques"], LIBELLES_DEP["pratiques"]),
        "Accès camion": dep.loc[est_depot, "acces"].map(LIBELLES_DEP["acces"]),
        "Proposé caractérisation": dep.loc[est_depot, "retenu"].map(LIBELLES_DEP["oui_non"]),
        "Observations": dep.loc[est_depot, "observations"], "Photo": dep.loc[est_depot, "photo_lien"],
        "Enquêteur": dep.loc[est_depot, "enqueteur"]})
    lien_photo = {"Photo": st.column_config.LinkColumn("Photo", display_text="Voir la photo")}
    st.dataframe(td, hide_index=True, width="stretch", column_config=lien_photo)

    rubrique("Marchés, hôtels, restaurants et quais de pêche")
    te = pd.DataFrame({
        "Code": etab["code"], "Type": etab["type_nom"], "Nom": etab["nom"],
        "Commune": etab["commune_nom"], "Quartier": etab["quartier"],
        "Personne rencontrée": etab["contact"], "Téléphone": etab["tel"], "Taille": etab["taille"],
        "Taux d'occupation (%)": etab["taux_occupation"],
        "Activités du quai": libelles(etab["activites_quai"], LIBELLES_DEP["activites_quai"]),
        "Déchets par jour": etab["dechets_jour"],
        "Évacuation": libelles(etab["evacuation"], LIBELLES_DEP["evacuation"]),
        "Accord pour le suivi": etab["accord_suivi"].map(LIBELLES_DEP["oui_non"]),
        "Proposé caractérisation": etab["retenu"].map(LIBELLES_DEP["oui_non"]),
        "Observations": etab["observations"], "Photo": etab["photo_lien"], "Enquêteur": etab["enqueteur"]})
    st.dataframe(te, hide_index=True, width="stretch", column_config=lien_photo)

    codes_d = dep.loc[dep["code"] != "", "code"]
    doublons = dep[dep["code"].isin(codes_d[codes_d.duplicated()])]
    sans_gps = dep[dep["lat"].isna() & (dep["type"] != "")]
    if not doublons.empty or not sans_gps.empty:
        rubrique("Fiches à reprendre")
        a = pd.concat([doublons.assign(Contrôle="Code en double"), sans_gps.assign(Contrôle="GPS manquant")])
        st.dataframe(a[["Contrôle", "code", "type_nom", "commune_nom", "quartier", "enqueteur"]]
                     .rename(columns={"code": "Code", "type_nom": "Type", "commune_nom": "Commune",
                                      "quartier": "Quartier", "enqueteur": "Enquêteur"}),
                     hide_index=True, width="stretch")
    st.download_button("Télécharger les relevés (Excel)",
                       vers_excel({"Dépôts sauvages": td, "Établissements": te}),
                       "depots_et_activites_economiques.xlsx")

# ---------------- Acteurs informels
with o_act:
    ok = act[act["consentement"] == "oui"]
    st.caption("Formulaire Kobo « Acteurs de la pré-collecte et de la récupération ». "
               "Plan d'action : 30 personnes à interroger par pôle. "
               f"{int((act['consentement'] == 'non').sum())} refus enregistrés.")
    c = st.columns(5)
    for col, (nom_p, code_p) in zip(c[:2], [(POLES["thies"], "thies"), (POLES["nord"], "nord")]):
        n = int((ok["pole_nom"] == nom_p).sum())
        fiche(col, nom_p.split(" /")[0], f"{n}", f"entretiens sur {CIBLE_ACTEURS_POLE}", "normal")
    fiche(c[2], "Pré-collecteurs", f"{int((ok['acteur'] == 'precollecteur').sum())}")
    fiche(c[3], "Récupérateurs",
          f"{int(ok['acteur'].isin(['recuperateur_decharge', 'recuperateur_rue']).sum())}",
          "en décharge et de rue")
    fiche(c[4], "Acheteurs et recycleurs",
          f"{int(ok['acteur'].isin(['acheteur_revendeur', 'grossiste', 'recycleur']).sum())}",
          "revendeurs, grossistes, recycleurs")

    rubrique("Entretiens par commune et par type d'acteur")
    ta = (ok.groupby(["commune", "acteur_nom"]).size().unstack(fill_value=0) if not ok.empty
          else pd.DataFrame())
    ta = ta.reindex(index=communes, columns=list(LIBELLES_ACT["acteur"].values()), fill_value=0)
    ta = ta.fillna(0).astype(int)
    ta.insert(0, "Commune", [COMMUNES[x][0] for x in ta.index])
    ta["Total"] = ta[list(LIBELLES_ACT["acteur"].values())].sum(axis=1)
    st.dataframe(ta, hide_index=True, width="stretch")

    rubrique("Carte des acteurs")
    coul_act = dict(zip(LIBELLES_ACT["acteur"].values(),
                        ["#F4A93B", "#E5484D", "#4C9BE8", "#35C46F", "#8E6CE8", "#9BA6A0"]))
    carte_points(ok.dropna(subset=["lat", "lon"]), coul_act, "acteur_nom",
                 lambda r: f"<b>{r['acteur_nom']}</b><br>{r['commune_nom']} · {r['quartier']}",
                 "carte_acteurs")

    rubrique("Matériaux récupérés ou achetés")
    mat = materiaux_acteurs(ok)
    if mat.empty:
        attente("Pas encore de matériau déclaré.")
    else:
        sm = (mat.groupby("Matériau").agg(Acteurs=("Matériau", "size"), **{
            "kg/semaine (total)": ("kg/semaine", "sum"),
            "Prix d'achat moyen (FCFA/kg)": ("Prix d'achat", "mean"),
            "Prix de vente moyen (FCFA/kg)": ("Prix de vente", "mean")}).round(0).reset_index()
              .sort_values("kg/semaine (total)", ascending=False))
        st.dataframe(sm, hide_index=True, width="stretch")
        with st.expander("Détail des matériaux déclarés (avec « Vendu à »)"):
            st.dataframe(mat, hide_index=True, width="stretch")

    rubrique("Liste des acteurs interrogés")
    tl = pd.DataFrame({
        "Commune": ok["commune_nom"], "Quartier": ok["quartier"], "Acteur": ok["acteur_nom"],
        "Sexe": ok["sexe"].map(LIBELLES_ACT["sexe"]), "Téléphone": ok["tel"],
        "Moyen de travail": ok["moyen"].map(LIBELLES_ACT["moyen"]),
        "Ménages desservis": ok["nb_menages"], "Tarif mensuel (FCFA)": ok["tarif"],
        "Vidage des déchets": libelles(ok["destination"], LIBELLES_ACT["destination"]),
        "Lieux de récupération ou d'achat": libelles(ok["lieux"], LIBELLES_ACT["lieux"]),
        "Destination finale": libelles(ok["destination_finale"], LIBELLES_ACT["destination_finale"]),
        "Difficultés": libelles(ok["difficultes"], LIBELLES_ACT["difficultes"]),
        "Observations": ok["observations"], "Photo 1": ok["photo1_lien"], "Photo 2": ok["photo2_lien"],
        "Enquêteur": ok["enqueteur"]})
    st.dataframe(tl, hide_index=True, width="stretch", column_config={
        "Photo 1": st.column_config.LinkColumn("Photo 1", display_text="Voir"),
        "Photo 2": st.column_config.LinkColumn("Photo 2", display_text="Voir")})
    st.download_button("Télécharger les acteurs (Excel)",
                       vers_excel({"Acteurs": tl, "Matériaux": mat}), "acteurs_informels.xlsx")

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
