# Suivi du recrutement des ménages MODECOM (Pôles Thiès et Nord)

Tableau de bord de la mission préparatoire SEGU (21 au 27 décembre 2026). Il lit les
soumissions du formulaire Kobo « Recrutement des ménages : MODECOM à la source » et suit
le recrutement des 1 300 titulaires (20 / 40 / 40 par commune) et des 130 ménages de réserve.

La saisie reste sur KoboCollect (hors connexion). L'application ne fait que lire.

## Lancer en local

```bash
cd app_suivi_segu
python -m venv .venv
.venv\Scripts\activate          # sous Linux ou Mac : source .venv/bin/activate
pip install -r requirements.txt
streamlit run app.py
```

## Brancher Kobo

1. Récupérer le jeton : Kobo, Compte, Sécurité, Jeton d'API (compte qui possède le
   formulaire ou avec qui il est partagé).
2. Copier `.streamlit/secrets.toml.exemple` en `.streamlit/secrets.toml` et coller le jeton.
   On peut aussi le coller directement dans la barre latérale.
3. Formulaire : `aH7Dg22auZKDZrAt3E2s3A` (déjà prérempli).

Sans jeton, le mode « Démonstration » génère des fiches fictives pour tester.
Un export Kobo (XLSX ou CSV, en-têtes en noms XML) peut aussi être importé.

## Onglets

| Onglet | Contenu |
|---|---|
| Avancement | Titulaires et réserve par commune et par standing face aux quotas, rythme par pôle |
| Carte | Ménages géolocalisés, couleur par standing, fonds OSM et satellite |
| Quartiers | Quartiers profilés par commune et standing, position moyenne, export Excel |
| Qualité | Codes ou téléphones en double, téléphones invalides, GPS manquant, numéros hors quota, refus et non-éligibilité |
| Enquêteurs | Fiches et recrutements par enquêteur et par jour |
| Profil des ménages | Taille, repas, mode d'évacuation des déchets |
| Liste des ménages | Liste nominative pour le rappel du 4 janvier, export Excel avec un onglet par commune |

## Accès

Les données portent sur des ménages identifiés (noms, téléphones, positions). Sur Streamlit
Cloud, garder l'application en privé et n'inviter que l'équipe.
