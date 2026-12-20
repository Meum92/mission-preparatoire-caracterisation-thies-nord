"""Suivi du recrutement des menages MODECOM a la source (Poles Thies et Nord).

Mission preparatoire SEGU, 21 au 27 decembre 2026.
Lit les soumissions du formulaire Kobo « Recrutement des menages » et suit
l'avancement par commune et par standing, la qualite des fiches, la carte des
menages et les quartiers profiles. Sans jeton Kobo, un jeu de demonstration
permet de verifier l'application.
"""
import io
import re

import numpy as np
import pandas as pd
import streamlit as st

st.set_page_config(page_title="Suivi recrutement MODECOM - Thiès et Nord",
                   page_icon="♻️", layout="wide")

# =====================================================================
# REFERENTIEL
# =====================================================================
UID_RECRUTEMENT = "aH7Dg22auZKDZrAt3E2s3A"
URL_KOBO = "https://kf.kobotoolbox.org"

POLES = {"thies": "Pôle Thiès", "nord": "Pôle Nord / Saint-Louis"}
DEPARTEMENTS = {"thies": "Thiès", "mbour": "Mbour",
                "saint_louis": "Saint-Louis", "dagana": "Dagana"}
# code: (nom, departement, pole, lat, lon) ; coordonnees indicatives
COMMUNES = {
    "TN": ("Thiès Nord", "thies", "thies", 14.812, -16.928),
    "TE": ("Thiès Est", "thies", "thies", 14.790, -16.905),
    "TO": ("Thiès Ouest", "thies", "thies", 14.786, -16.950),
    "THN": ("Thiénaba", "thies", "thies", 14.778, -16.790),
    "FAN": ("Fandène", "thies", "thies", 14.805, -16.875),
    "MBR": ("Mbour", "mbour", "thies", 14.420, -16.965),
    "MAL": ("Malicounda", "mbour", "thies", 14.478, -16.918),
    "SAN": ("Sandiara", "mbour", "thies", 14.433, -16.800),
    "SAL": ("Saly", "mbour", "thies", 14.448, -17.012),
    "JOA": ("Joal-Fadiouth", "mbour", "thies", 14.170, -16.835),
    "STL": ("Saint-Louis", "saint_louis", "nord", 16.025, -16.495),
    "MPL": ("Mpal", "saint_louis", "nord", 15.920, -16.270),
    "RBT": ("Ross-Béthio", "dagana", "nord", 16.270, -16.140),
}
STANDINGS = {"E": "Élevé", "M": "Moyen", "F": "Faible"}
CIBLE_TITULAIRES = {"E": 20, "M": 40, "F": 40}   # par commune
CIBLE_RESERVE = 10                               # par commune
CIBLE_COMMUNE = sum(CIBLE_TITULAIRES.values())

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
  .bandeau {{ border-bottom: 1px solid {BORDURE}; padding-bottom: 14px; margin-bottom: 18px; }}
  .bandeau h1 {{ font-size: 27px; font-weight: 700; color: {TEXTE}; margin: 0 0 4px 0; }}
  .bandeau p {{ font-size: 14px; color: {TEXTE_DOUX}; margin: 0; }}
  .rubrique {{ font-size: 15px; font-weight: 700; color: {TEXTE}; margin: 22px 0 8px 0; }}
  .fiche {{ background: {SURFACE}; border: 1px solid {BORDURE};
            border-left: 4px solid var(--ton); border-radius: 8px; padding: 13px 16px; }}
  .fiche .t {{ font-size: 11px; font-weight: 600; letter-spacing: .07em;
               text-transform: uppercase; color: {TEXTE_DOUX}; }}
  .fiche .v {{ font-size: 29px; font-weight: 700; color: {TEXTE}; line-height: 1.15; margin: 3px 0; }}
  .fiche .s {{ font-size: 12px; color: {TEXTE_DOUX}; }}
  .attente {{ background: {SURFACE}; border: 1px dashed {BORDURE}; border-radius: 10px;
              padding: 34px 20px; text-align: center; color: {TEXTE_DOUX}; font-size: 14px; }}
  .demo {{ background: #3A2E12; border: 1px solid #F4A93B; color: #F4D9A0; border-radius: 8px;
           padding: 8px 14px; font-size: 13px; margin-bottom: 12px; }}
</style>
""", unsafe_allow_html=True)


def bandeau(titre, sous_titre=""):
    st.markdown(f"<div class='bandeau'><h1>{titre}</h1><p>{sous_titre}</p></div>",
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


def ton_taux(t):
    return "normal" if t >= 0.9 else ("veille" if t >= 0.5 else "alerte")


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
            "uid": sec.get("uid_recrutement", UID_RECRUTEMENT)}


@st.cache_data
def jeu_demo(n_jours=4, graine=7):
    """Soumissions fictives au format du formulaire, pour tester l'application."""
    rng = np.random.default_rng(graine)
    enqueteurs = {c: [f"Enquêteur {c}-{i}" for i in (1, 2)] for c in COMMUNES}
    lignes = []
    debut = pd.Timestamp("2026-12-21")
    for code, (nom, dep, pole, lat, lon) in COMMUNES.items():
        part = rng.uniform(0.35, 1.05)
        quartiers = {s: [f"Quartier {s}{k} {nom.split()[0]}" for k in range(1, 4)] for s in "EMF"}
        for s, cible in CIBLE_TITULAIRES.items():
            for statut, n in (("titulaire", int(cible * part)),
                              ("reserve", int(CIBLE_RESERVE * cible / 100 * part))):
                for i in range(n):
                    qi = int(rng.integers(0, 3))
                    q = quartiers[s][qi] if rng.random() > 0.1 or s != "E" else quartiers[s][0]
                    qi = qi * 2 + 1
                    jour = debut + pd.Timedelta(days=int(rng.integers(0, n_jours)))
                    consent = rng.random() > 0.08
                    elig = consent and rng.random() > 0.06
                    num = i + 1 if statut == "titulaire" else cible + i + 1
                    tel = "7" + "".join(map(str, rng.integers(0, 10, 8)))
                    if rng.random() < 0.03:
                        tel = tel[:6]
                    la = lat + (qi - 3) * 0.004 + rng.normal(0, 0.0015)
                    lo = lon + (s == "E") * 0.01 - (s == "F") * 0.01 + rng.normal(0, 0.0015)
                    gps = "" if rng.random() < 0.02 else f"{la:.6f} {lo:.6f} 20 {rng.integers(3, 30)}"
                    lignes.append({
                        "g_loc/enqueteur": rng.choice(enqueteurs[code]),
                        "g_loc/date_visite": jour.date().isoformat(),
                        "g_loc/pole": pole, "g_loc/departement": dep,
                        "g_loc/commune": code, "g_loc/quartier": q, "g_loc/standing": s,
                        "g_loc/gps": gps,
                        "g_consent/adulte_present": "oui",
                        "g_consent/consentement": "oui" if consent else "non",
                        "g_consent/motif_refus": "" if consent else rng.choice(list(LIBELLES["motif_refus"])),
                        "g_rep/nom_chef": f"Chef {code}{s}{i}", "g_rep/nom_repondant": f"Répondant {i}",
                        "g_rep/tel1": tel,
                        "g_comp/nb_total": (nb := int(rng.integers(3, 16))),
                        "g_comp/nb_repas": nb + int(rng.integers(0, 3)) if rng.random() > .02 else 1,
                        "g_gest/mode_evacuation": rng.choice(
                            ["camion", "bac", "charrette", "depot_sauvage", "brulage"],
                            p=[.35, .2, .25, .12, .08]),
                        "g_elig/resident_periode": "oui" if elig else "non",
                        "g_elig/evenement_prevu": "non",
                        "g_elig/activite_domicile": "non",
                        "g_elig/accepte_sac": "oui", "g_elig/accepte_passage": "oui",
                        "eligible": "oui" if elig else "non",
                        "g_code/statut_menage": statut if elig else "",
                        "g_code/num_ordre": num if elig else np.nan,
                        "code_menage": f"{code}-{s}-{num:02d}" if elig else "",
                        "g_code/heure_passage": rng.choice(list(LIBELLES["heure_passage"])) if elig else "",
                        "_submission_time": (jour + pd.Timedelta(hours=int(rng.integers(9, 19)))).isoformat(),
                        "_id": len(lignes) + 1,
                    })
    df = pd.DataFrame(lignes)
    # deux doublons de code pour montrer le controle
    if len(df) > 10:
        df.loc[df.index[5], "code_menage"] = df.loc[df.index[4], "code_menage"]
    return df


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
    a = []

    def ajoute(masque, gravite, controle, detail):
        for _, r in df[masque].iterrows():
            a.append({"Gravité": gravite, "Contrôle": controle, "Commune": r["commune_nom"],
                      "Quartier": r["quartier"], "Enquêteur": r["enqueteur"],
                      "Code ménage": r["code_menage"], "Détail": detail(r),
                      "_id": r.get("_id", "")})

    rec = df["recrute"]
    codes = df.loc[rec & (df["code_menage"] != ""), "code_menage"]
    dup = df["code_menage"].isin(codes[codes.duplicated()]) & rec
    ajoute(dup, "Grave", "Code ménage en double",
           lambda r: "Même code attribué à deux ménages : renuméroter l'un des deux")

    tels = df.loc[rec & (df["tel1"] != ""), "tel1"]
    ajoute(rec & df["tel1"].isin(tels[tels.duplicated()]), "Grave", "Téléphone en double",
           lambda r: f"Le {r['tel1']} figure sur plusieurs ménages recrutés")

    chiffres = df["tel1"].str.replace(r"\D", "", regex=True).str[-9:]
    ajoute(rec & ~chiffres.str.match(r"^[37]\d{8}$"), "Grave", "Téléphone invalide",
           lambda r: f"« {r['tel1']} » : 9 chiffres commençant par 7 ou 3 attendus")

    ajoute(rec & df["lat"].isna(), "Moyenne", "GPS manquant",
           lambda r: "Pas de position : le ménage sera difficile à retrouver")
    ajoute(rec & (df["precision_gps"] > 25), "Faible", "GPS imprécis",
           lambda r: f"Précision {r['precision_gps']:.0f} m")

    def hors_quota(r):
        cible = CIBLE_TITULAIRES.get(r["standing"])
        return cible is not None and r["statut_menage"] == "titulaire" and r["num_ordre"] > cible
    m = rec & df.apply(hors_quota, axis=1)
    ajoute(m, "Moyenne", "Numéro d'ordre au-delà du quota",
           lambda r: f"N° {int(r['num_ordre'])} pour un quota de {CIBLE_TITULAIRES[r['standing']]} "
                     "titulaires : à passer en réserve ?")

    ajoute((df["eligible"] == "oui") & (df["consentement"] == "oui") & (df["statut_menage"] == ""),
           "Moyenne", "Ménage éligible sans statut",
           lambda r: "Titulaire ou réserve non renseigné, pas de code")
    ajoute(rec & (df["nb_total"] > 40), "Faible", "Taille de ménage élevée",
           lambda r: f"{int(r['nb_total'])} personnes : vérifier qu'il s'agit d'un seul ménage")
    ajoute(rec & (df["nb_repas"] < df["nb_total"] * 0.5), "Faible", "Repas incohérents",
           lambda r: f"{int(r['nb_repas'])} aux repas pour {int(r['nb_total'])} membres")
    ajoute(rec & (df["quartier"] == ""), "Moyenne", "Quartier vide",
           lambda r: "Quartier ou village non saisi")

    t = pd.DataFrame(a)
    if not t.empty:
        ordre = {"Grave": 0, "Moyenne": 1, "Faible": 2}
        t = t.sort_values(["Gravité", "Commune"], key=lambda s: s.map(ordre) if s.name == "Gravité" else s)
    return t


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
logos = sorted(p for d in (RACINE / "assets", RACINE) if d.exists() for p in d.iterdir()
               if "logo_sonaged" in p.name.lower() and p.suffix.lower() in (".png", ".jpg", ".jpeg"))
if logos:
    st.sidebar.image(str(logos[0]), width="stretch")
st.sidebar.caption("Mission préparatoire SEGU, 21 au 27 décembre 2026")

sec = secrets_kobo()
st.sidebar.header("Source")
source = st.sidebar.radio("Données", ["KoboToolbox", "Fichier exporté", "Démonstration"],
                          index=0 if sec["token"] else 2, label_visibility="collapsed")
brut, maj, est_demo = None, None, False

if source == "KoboToolbox":
    token = sec["token"] or st.sidebar.text_input("Jeton d'API Kobo", type="password",
                                                   help="Kobo : Compte, Sécurité, Jeton d'API")
    uid = st.sidebar.text_input("Identifiant du formulaire", sec["uid"])
    if st.sidebar.button("Actualiser", width="stretch"):
        charger_kobo.clear()
    if token:
        try:
            brut, maj = charger_kobo(sec["url"], token, uid)
        except Exception as e:
            st.sidebar.error(f"Lecture Kobo impossible : {e}")
elif source == "Fichier exporté":
    f = st.sidebar.file_uploader("Export Kobo (XLSX ou CSV, noms XML)", type=["xlsx", "csv"])
    if f:
        brut, maj = lire_fichier(f), pd.Timestamp.now()
else:
    brut, maj, est_demo = jeu_demo(), pd.Timestamp.now(), True

bandeau("Suivi du recrutement des ménages MODECOM",
        "Pôles Thiès et Nord / Saint-Louis · 13 communes · cible 1 300 titulaires "
        "(20 / 40 / 40 par commune) et 130 ménages de réserve")

if brut is None or brut.empty:
    attente("Aucune donnée chargée. Coller le jeton d'API Kobo dans la barre latérale "
            "(ou dans les secrets), importer un export, ou choisir « Démonstration ».")
    st.stop()

if est_demo:
    st.markdown("<div class='demo'>Mode démonstration : données fictives générées pour tester "
                "l'application. Passer sur KoboToolbox dès que le jeton est disponible.</div>",
                unsafe_allow_html=True)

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

# =====================================================================
# ONGLETS
# =====================================================================
o_av, o_carte, o_quart, o_qual, o_enq, o_prof, o_liste = st.tabs(
    ["Avancement", "Carte", "Quartiers", "Qualité", "Enquêteurs", "Profil des ménages",
     "Liste des ménages"])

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
    fiche(c[0], "Titulaires", f"{n_tit}", f"sur {cible_tit} · {n_tit / max(cible_tit, 1):.0%}",
          ton_taux(n_tit / max(cible_tit, 1)))
    fiche(c[1], "Réserve", f"{n_res}", f"sur {cible_res} · {n_res / max(cible_res, 1):.0%}",
          ton_taux(n_res / max(cible_res, 1)))
    fiche(c[2], "Ménages visités", f"{n_vis}", "toutes fiches confondues")
    fiche(c[3], "Refus et non-éligibles", f"{n_ref + n_inel}",
          f"{n_ref} refus · {n_inel} non éligibles",
          "veille" if (n_ref + n_inel) / max(n_vis, 1) > 0.2 else "neutre")
    graves = 0 if anom.empty else int((anom["Gravité"] == "Grave").sum())
    fiche(c[4], "Anomalies graves", f"{graves}", "voir l'onglet Qualité",
          "alerte" if graves else "normal")

    rubrique("Titulaires recrutés par commune et par standing")
    tab = (rec[rec["statut_menage"] == "titulaire"]
           .groupby(["commune", "standing"]).size().unstack(fill_value=0)
           .reindex(index=communes, columns=list(STANDINGS), fill_value=0))
    res = rec[rec["statut_menage"] == "reserve"].groupby("commune").size().reindex(communes, fill_value=0)
    lignes = []
    for code in communes:
        ligne = {"Commune": COMMUNES[code][0], "Pôle": POLES[COMMUNES[code][2]]}
        for s, nom in STANDINGS.items():
            ligne[f"{nom} ({CIBLE_TITULAIRES[s]})"] = int(tab.loc[code, s])
        ligne["Titulaires"] = int(tab.loc[code].sum())
        ligne["Réserve (10)"] = int(res[code])
        ligne["Avancement"] = min(tab.loc[code].sum() / CIBLE_COMMUNE, 1.0)
        lignes.append(ligne)
    t_av = pd.DataFrame(lignes)
    st.dataframe(t_av, hide_index=True, width="stretch",
                 column_config={"Avancement": st.column_config.ProgressColumn(
                     "Avancement", format="percentage", min_value=0, max_value=1)})

    g1, g2 = st.columns([3, 2])
    with g1:
        rubrique("Écart à la cible par standing")
        long = []
        for code in communes:
            for s, nom in STANDINGS.items():
                long.append({"Commune": COMMUNES[code][0], "Standing": nom,
                             "Taux": tab.loc[code, s] / CIBLE_TITULAIRES[s]})
        fig = px.bar(pd.DataFrame(long), x="Commune", y="Taux", color="Standing", barmode="group",
                     color_discrete_map=COUL_STANDING)
        fig.add_hline(y=1, line_dash="dot", line_color=TEXTE_DOUX)
        fig.update_yaxes(tickformat=".0%", title=None)
        fig.update_xaxes(title=None)
        st.plotly_chart(habiller(fig), width="stretch")
    with g2:
        rubrique("Rythme de recrutement")
        j = rec.groupby(["jour", "pole_nom"]).size().reset_index(name="Ménages")
        if not j.empty:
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
    if pts.empty:
        attente("Aucune position GPS dans la sélection.")
    else:
        carte = folium.Map(location=[pts["lat"].mean(), pts["lon"].mean()], zoom_start=9,
                           tiles="OpenStreetMap", control_scale=True)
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
        else:
            cs = zones[zone]
            carte.fit_bounds([[min(COMMUNES[c][3] for c in cs) - .02, min(COMMUNES[c][4] for c in cs) - .02],
                              [max(COMMUNES[c][3] for c in cs) + .02, max(COMMUNES[c][4] for c in cs) + .02]])
        st_folium(carte, height=620, width="stretch", returned_objects=[], key=f"carte_{zone}")
        st.caption(f"{len(pts)} points · bleu élevé, orange moyen, vert faible, gris non recruté")

# ---------------- Quartiers
with o_quart:
    rubrique("Quartiers et villages profilés")
    st.caption("Produit attendu de la mission : liste des quartiers par commune, classés par "
               "standing et géolocalisés. La position est le centre des ménages visités.")
    if df.empty:
        attente("Pas encore de fiche.")
    else:
        q = (df[df["quartier"] != ""].groupby(["commune_nom", "standing_nom", "quartier"])
             .agg(Visités=("quartier", "size"), Titulaires=("statut_menage", lambda s: (s == "titulaire").sum()),
                  Réserve=("statut_menage", lambda s: (s == "reserve").sum()),
                  Latitude=("lat", "mean"), Longitude=("lon", "mean"),
                  Enquêteurs=("enqueteur", lambda s: ", ".join(sorted(set(s) - {""}))))
             .reset_index().rename(columns={"commune_nom": "Commune", "standing_nom": "Standing",
                                            "quartier": "Quartier"}))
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
        st.success("Aucune anomalie détectée sur la sélection.")
    else:
        c = st.columns(3)
        for col, (g, ton) in zip(c, [("Grave", "alerte"), ("Moyenne", "veille"), ("Faible", "neutre")]):
            fiche(col, f"Gravité {g.lower()}", int((anom["Gravité"] == g).sum()), "", ton)
        rubrique("Anomalies par contrôle")
        st.dataframe(anom.groupby(["Gravité", "Contrôle"]).size().reset_index(name="Fiches"),
                     hide_index=True)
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
    if rec.empty:
        attente("Pas encore de ménage recruté.")
    else:
        c = st.columns(3)
        fiche(c[0], "Taille moyenne", f"{rec['nb_total'].mean():.1f}", "personnes par ménage")
        fiche(c[1], "Aux repas", f"{rec['nb_repas'].mean():.1f}", "personnes en moyenne")
        fiche(c[2], "Population couverte", f"{int(rec['nb_total'].sum()):,}".replace(",", " "),
              "personnes dans les ménages recrutés")
        p1, p2 = st.columns(2)
        with p1:
            rubrique("Taille moyenne par standing")
            t = rec.groupby(["commune_nom", "standing_nom"])["nb_total"].mean().round(1).unstack()
            st.dataframe(t.reindex(columns=list(STANDINGS.values())), width="stretch")
        with p2:
            rubrique("Mode d'évacuation des déchets")
            ev = (rec["mode_evacuation"].str.split(" ").explode().replace("", np.nan).dropna()
                  .value_counts().reset_index())
            ev.columns = ["Mode", "Ménages"]
            fig = px.bar(ev, x="Ménages", y="Mode", orientation="h", color_discrete_sequence=[VERT])
            fig.update_yaxes(title=None, categoryorder="total ascending")
            st.plotly_chart(habiller(fig, 300), width="stretch")

# ---------------- Liste
with o_liste:
    st.caption("Liste nominative pour le rappel téléphonique du 4 janvier et la distribution des "
               "sacs codifiés. Données personnelles : ne pas diffuser hors de l'équipe.")
    if rec.empty:
        attente("Pas encore de ménage recruté.")
    else:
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
