# Paquet de préparation 2027 — actions internes prêtes à valider

**Date :** 19 décembre 2026, mise à jour le 20 décembre 2026 · **Statut :** documents de travail internes, non signés, non envoyés, non déposés. **Aucune étude n'est lancée. Aucun partenaire, aucune association, aucune participante et aucun détenteur de données n'a été contacté. Aucune donnée n'a été collectée. Aucun financement n'est acquis ni demandé. Le protocole de revue v1.1 et son manifeste sont inchangés.**

**Mise à jour du 20 décembre 2026 (deuxième vague).** (i) La SFEMC 2021 (Partie 2, Rw10, force forte) recommande un agenda prospectif de 3 mois : la prémisse de l'avenant v1.2 est corrigée et l'avenant est **sans objet sur le fond** (décision formelle à acter, protocole verrouillé inchangé). (ii) France-Mig (échec des triptans : 26,7 % ; 4 509 = 4 024 inéligibles + 604 résistants − 119 ; 1 384/2 566 = 53,9 % ont continué un triptan après la date d'inéligibilité) et l'enquête Lucas 2025 (anti-CGRP en usage fréquent 7,0 %) précisent les lacunes françaises ; liens d'intérêts Pfizer à déclarer. (iii) La trame PROSPERO est complétée (version interne 0.2) pour PRISMA-LSR, le modèle LSR de PROSPERO et le plan de sortie du mode vivant (L1, §2.25). (iv) NCT06173661 est terminé mais très sous-dimensionné (15/72) et sans résultat publié (échéance 05/05/2027).

Ce paquet exécute les actions internes possibles à partir de `AUDIT_SCIENTIFIQUE_2026-12-19.md` et des documents COPIL (`SYNTHESE_COPILOTE_ETUDE_3_CYCLES.md`, `NOTE_CONCEPT_ETUDE_FAISABILITE_3_CYCLES.md`, `CONVOCATION_ORDRE_DU_JOUR_COPILOTE_ETUDE_3_CYCLES.md`, `PROJET_COMPTE_RENDU_COPILOTE_ETUDE_3_CYCLES.md`). Il ne remplace ni une décision du COPIL, ni une signature, ni un avis réglementaire.

## 1. Ce qui est prêt et ce qui reste humain

| Nature | État au 19/12/2026 |
| --- | --- |
| Décisions D1 à D6, votes, responsables et échéances | **Humain** : à acter en COPIL. Les documents de séance sont prêts. |
| Validation des 14 fiches `benchmark_reviews.json` | **Faite le 19/12/2026** : revues sur sources primaires et passées à `confirme` (notes datées, prochaine revue 15/01/2027). |
| Confirmations écrites eDOL 2027 et publication de l'avis HAS ; rôle Schaal et fiche MIG-ESND | **Externe / documentaire** : aucune demande envoyée ; vérifications publiques du 19/12/2026 consignées (§4) ; rôle Schaal et MIG-ESND traités par mention neutre et réserve de date (§4). |
| Trames de demande ComPaRe, DRCI, DPO/RSSI, dossier unique de qualification et courriers de couverture | **Prêts** ; le dossier unique remplace les trames pour l'envoi (questions fermées, réponses attendues, critères de repli) ; les projets de courriers de couverture accompagnent l'envoi de chaque volet ; à valider par le COPIL avant tout envoi. |
| Dossier de financement 2027 | **Base réutilisable prête** ; aucune lettre signée ni déposée. |
| Cahier des charges agenda/eCRF et spécification SAP v0.1 | **Rédigés** ; développement et gel non lancés. |
| Trame d'information, de non-opposition et d'information RGPD v0.1 | **Rédigée** ; à adapter avec le promoteur, le DPO et le CPP. |
| Projet de protocole v1.0 de l'étude sur 3 cycles | **Rédigé (19/12/2026)** à partir de la note de concept et des annexes ; 63 champs à valider par le COPIL, le DPO et la DRCI identifiés (annexe D) et désignations à compléter (table D.0) ; non validé, non soumis. |
| Avenant v1.2 du protocole de revue (mention SFEMC) | **Sans objet sur le fond (20/12/2026)** : la SFEMC 2021 (Rw10, force forte) recommande l'agenda de 3 mois ; la SFEMC 2022 ne répète pas la durée. Fichier verrouillé et manifeste inchangés ; décision formelle de classement à acter en COPIL. |
| Fichiers protégés G (`RAPPORT_ESSAIM.md`, `etat_veille.json`, `research_swarm/data/swarm.sqlite`, `output/`) | Lecture seule et aucune copie de notre côté ; le cycle de veille préexistant `swarm.py watch` peut les mettre à jour à tout moment. |

**Règle d'or :** aucune démarche externe (courriel, formulaire, appel, dépôt, inscription, demande d'accès, recrutement, collecte) avant décision explicite du COPIL et, pour les données de santé, avant les autorisations requises.

## 2. Actions classées par valeur

| Rang | Action | Ce qui est déjà prêt | Ce qui reste à faire (humain) | Gate |
| ---: | --- | --- | --- | --- |
| 1 | **Tenir le COPIL interne et acter D1–D6** | Convocation, synthèse 1 page, note concept, projet de compte rendu avec tableau unique de désignation | Fixer date/heure, liste des participants, quorum, tenir la séance, cocher D1–D6, voter, nommer responsables et échéances, diffuser le compte rendu validé | Aucun contact avant D2–D3 |
| 2 | **Valider les données et clore les incertitudes** | Audit du 19/12/2026, 14 contrôles benchmark sans écart, 14 fiches passées à `confirme` le 19/12/2026, rôle Schaal et fiche MIG-ESND documentés | Réponse écrite eDOL 2027 ; suivi de la publication de l'avis HAS (réévaluation des antimigraineux inscrite à l'ordre du jour de la CT du 02/12/2026) ; classement formel de l'avenant v1.2 (sans objet sur le fond depuis le 20/12/2026) | Validation avant toute diffusion externe |
| 3 | **Qualifier ComPaRe (scénario A) et le cadre réglementaire** | `TRAME_DEMANDE_COMPARE_ET_AVIS_REGLEMENTAIRE.md` : demande type et questions DRCI/DPO/RSSI ; `DOSSIER_QUALIFICATION_COMPARE_DRCI_DPO_2026-12-20.md` : questions fermées, réponses attendues et critères de repli vers l'e-cohorte autonome ; `PROJETS_COURRIERS_COUVERTURE_QUALIFICATION_2026-12-20.md` : trois courriers courts non envoyés | Décision D2–D3 et décision distincte autorisant le contact, puis envoi des volets et réception des réponses écrites ; confirmation DRCI RIPH 3/hors MDR ; avis DPO sur MR-003/AIPD/HDS ; application des critères de repli B | Envoi seulement après D2–D3 et décision de contact |
| 4 | **Sécuriser le financement** | `TRAME_DOSSIER_FINANCEMENT_2027.md` : fiche projet réutilisable, éligibilité par appel, trame de lettre, budget et jalons | Décision D4 ; choix du porteur réel (établissement ou association) ; lettres d'engagement ; signatures ; dépôt aux appels compatibles | Dépôt seulement après accord du porteur et D4 |
| 5 | **Préparer le protocole v1.0 et ses annexes** | `PROJET_PROTOCOLE_ETUDE_FAISABILITE_3_CYCLES_v1.0.md` (projet complet, champs à valider en annexe D) ; `NOTE_CONCEPT_ETUDE_FAISABILITE_3_CYCLES.md` (§1–13, annexes A–B) ; `CAHIER_DES_CHARGES_AGENDA_ET_SAP_v0.1.md` ; `MANUEL_CLASSIFICATION_ICHD-3_3_CYCLES.md` ; `PLAN_GESTION_DONNEES_3_CYCLES.md` ; `TRAME_AIPD_v0.1.md` ; `TRAME_INFORMATION_NON_OPPOSITION_v0.1.md` | Valider D1 et D5 ; nommer investigateur, statisticien, DPO, DRCI ; valider les 63 champs du registre (COPIL, DPO/RSSI, DRCI) et compléter les désignations (table D.0) ; adapter les trames ; finaliser le protocole v1.0 définitif ; faire tester l'agenda sur données fictives | Aucune donnée réelle avant autorisations |
| 6 | **Maintenir la veille et la revue systématique** | Veille locale, file de lecture priorisée, protocole verrouillé v1.1, trame PROSPERO (`TRAME_ENREGISTREMENT_PROSPERO_v0.1.md`, version interne 0.2 du 20/12/2026 avec PRISMA-LSR et plan de sortie L1 §2.25) | Suivi HAS, publications LUNA/MOSAIC, NCT06173661 (échéance 05/05/2027), FROMM, rimégépant, eDOL, Open Medic ; classement formel de l'avenant v1.2 ; compléter la trame PROSPERO (équipe, conflits, dates) et enregistrer avant toute sélection | Aucune sélection/extraction avant rôles et PROSPERO |

## 3. Matrice des 18 conditions bloquantes

| # | Condition (note concept §10.1) | Livrable préparé ou utile | Preuve attendue | Statut |
| ---: | --- | --- | --- | --- |
| 1 | Validation du concept par le COPIL | Synthèse, convocation, projet de compte rendu | Compte rendu et D1 actée | À faire |
| 2 | Promoteur académique et investigateur coordonnateur | Trames réglementaire et financement | Lettres d'engagement, équipe, budget | À faire |
| 3 | Partenaire ComPaRe ou e-cohorte autonome | Trame de demande ComPaRe | Accord écrit, gouvernance, hébergement | À faire |
| 4 | Partenaires patients/associations | Note concept §9–10, trame d'information | Conventions, rémunération, avis d'éthique si besoin | À faire |
| 5 | Financement sécurisé | Trame de dossier 2027 | Budget approuvé, convention ou dotation | À faire |
| 6 | Protocole v1.0, SAP, manuel ICHD-3, eCRF, plan de gestion des données | Note concept + cahier des charges agenda/SAP + manuel ICHD-3 + plan de gestion des données | Documents versionnés, revus par le comité scientifique | À faire |
| 7 | Qualification RIPH 3 et hors MDR confirmée | Questions DRCI/juridique | Note écrite du promoteur/DRCI | À faire |
| 8 | Information et non-opposition rédigées et lisibles | Trame d'information/non-opposition v0.1 | Documents validés, test de lisibilité | À faire |
| 9 | Agenda électronique développé/adapté, testé et sécurisé | Cahier des charges et scénarios de tests fictifs | Cahier des charges validé, recette, tests | À faire |
| 10 | DPO mobilisé : AIPD, grille MR-003, registre, base légale RGPD | Questions DPO/RSSI + trame AIPD | AIPD validée, grille, décision CNIL | À faire |
| 11 | Hébergement HDS ou SI de recherche dédié, UE/EEE, sous-traitant | Questions DPO/RSSI | Contrat, attestation, avis DPO/RSSI | À faire |
| 12 | Dossier CPP déposé via SI-RIPH2G | Liste des pièces (note concept §8.2) | Accusé de dépôt, avis favorable | À faire |
| 13 | Formalité CNIL et cadre ComPaRe si scénario A | Questions ComPaRe/DPO | Récépissé/décision CNIL ; amendements vérifiés | À faire |
| 14 | Transmission à l'ANSM de l'avis final du CPP et du résumé | Note concept §8.2 | Accusé via demarche.numerique.gouv.fr | Après CPP |
| 15 | Assurance/couverture et conventions | Questions DRCI/juridique | Attestation ou confirmation DRCI, conventions signées | À faire |
| 16 | Matériel et plan de recrutement (200–300 pré-criblées) | Note concept §4.4 | Supports, formulaire, tableau de suivi, formation | À faire |
| 17 | Procédures incident, sécurité, données, contact | Cahier des charges + questions DPO/RSSI | Procédures écrites, registre, plan de continuité | À faire |
| 18 | Enregistrement prospectif et plan de publication/diffusion | Note concept §8.7 | Identifiant OSF/ClinicalTrials.gov ou justification, plan | À faire |

## 4. Incertitudes de l'audit et actions associées

| Point | État vérifié | Action proposée | Gate |
| --- | --- | --- | --- |
| 14 fiches de preuve | Revues sur sources primaires le 19/12/2026 et passées à `confirme` ; notes datées, prochaine revue 15/01/2027 | Maintenir la revue à échéance (15/01/2027) | Veille |
| eDOL-CephaMig | Page officielle de nouveau consultée le 19/12/2026 : contenu inchangé, cohorte nichée annoncée en 2027 (date indexée 01/09/2026, non affichée en clair) ; divergence avec l'Essentiel 2025 (2026) ; aucune procédure publique d'accès | Demander une confirmation écrite de la date et du calendrier | Après autorisation COPIL |
| HAS — antimigraineux (anti-CGRP et AQUIPTA) | Vérifié sur le site HAS le 19/12/2026 : ordre du jour de la CT du 02/12/2026 (PDF en ligne le 25/11/2026) prévoyant l'adoption des projets d'avis pour la réévaluation des antimigraineux (AIMOVIG, AJOVY, AQUIPTA, EMGALITY, VYEPTI) ; aucun avis de réévaluation publié identifié au 19/12/2026 (derniers avis en ligne 2020–2025 : SMR important en périmètre restreint, ASMR V) ; presse octobre 2026 : avis attendu avant fin 2026 | Surveiller la publication officielle ; ne présenter ni l'ordre du jour ni la presse comme un avis | Veille |
| MIG-ESND | Fiche HDH consultée le 19/12/2026 : début 01/02/2024 (métadonnée de page 01/02/2024), fin 04/09/2028 (55 mois) ; étape 1 « Dépôt du projet » au 10/11/2026, incohérente avec le début : probable artefact ou mise à jour de fiche, non résolu | Ne pas utiliser le 10/11/2026 comme date ; demander confirmation au HDH seulement après autorisation COPIL | Après autorisation COPIL |
| Rôle d'Isabelle Schaal | Sources AFC contradictoires : « vice-présidente » dans l'article de l'AFC du 05/11/2026 (France 5) ; « Présidente » sur la page « Présentation » de l'AFC (10/02/2026) | Utiliser la mention neutre « membre de l'AFC », sans titre, avant confirmation | Documenté |
| Protocole de revue v1.1 | Mentionne « SFEMC 2022 » pour l'agenda de 3 cycles : imprécision de citation, mais la SFEMC 2021 (Partie 2, Rw10, force forte) prescrit bien un agenda prospectif de 3 mois (et l'EMA 2007 : 3 cycles de suivi) ; la SFEMC 2022 ne répète pas la durée | Classer formellement l'avenant v1.2 comme **sans objet sur le fond** et l'archiver (`PROPOSITION_AVENANT_PROTOCOLE_v1.2.md`, mise à jour du 20/12/2026) ; ne pas modifier le fichier verrouillé | Décision coordination/COPIL |
| France-Mig et pratiques France (2025) | France-Mig : 26,7 % en échec de triptans ; 4 509 = 4 024 inéligibles + 604 résistants − 119 (ne pas additionner 4 024 + 604) ; 1 364 + 605 + 2 055 = 4 024 ; 700 = total non-CV incluant 95 CV ; 53,9 % = 1 384/2 566 (et non 1 384/4 024) ; 5 auteurs Pfizer. Lucas 2025 : anti-CGRP en usage fréquent 7,0 % ; écarts résumé/presse (71,6 %/93,5 % vs 97,2 %/98,6 %). | Déclarer les liens d'intérêts ; citer les chiffres du résumé avec leur définition ; ne pas extrapoler à la migraine menstruelle | Veille / diffusion |
| NCT06173661 (fremanezumab, Brigham/Teva) | Terminé (fin primaire 05/05/2026, fin 13/07/2026) ; **15 incluses réelles sur 72 prévues** ; aucun résultat publié ; échéance de déclaration 05/05/2027. | Ne pas l'utiliser comme preuve d'efficacité ; surveiller résultats et publication | Veille |
| PRISMA-LSR / PROSPERO | PRISMA-LSR (BMJ 2024) : items L1–L4, diagrammes LSR, statut entre versions ; Cochrane ch. 21 : plan de sortie du mode vivant ; PROSPERO : option « living systematic review » et modèle LSR dédié. | Trame PROSPERO complétée (v0.2 interne) avec plan de sortie du mode vivant (§2.25) ; valider par l'équipe et déposer avant sélection | Avant dépôt |
| ComPaRe-Endométriose | 13 123 participantes (page consultée le 20/12/2026) ; lancement mai 2019 (ComPaRe) vs 29/10/2018 (AP-HP) ; analyse 2026 : 10 671 à baseline, profil de comorbidités « migraine » (résultats non détaillés). | Piste de recrutement ciblé à discuter après COPIL ; biais de sélection (endométriose), absence d'agenda quotidien ; ne remplace pas Q2 | Après autorisation COPIL |
| Région Île-de-France — Santé des femmes | Règlement officiel consulté le 19/12/2026 : dépôt jusqu'au 18/01/2027 via mesdemarches.iledefrance.fr ; organismes de droit privé à but non lucratif dont l'objet statutaire principal est la santé des femmes, gestionnaires de MSP/centres de santé/CPTS et d'établissements de santé publics ou privés d'intérêt collectif (≥ 1 an, SIRET) ; ≤ 80 % des dépenses éligibles, plafond 10 000 € (local) ou 50 000 € (structurant) ; dépenses de fonctionnement uniquement (investissement, dotations aux amortissements, frais bancaires, impôts et taxes exclus) ; projets limités à conférences/spectacles/communication/animations non retenus | Qualifier le porteur éligible ; revérifier le règlement officiel avant dépôt | Avant dépôt |
| Données de veille G | `swarm.sqlite` mise à jour par le cycle `swarm.py watch` préexistant | Ne pas copier ni écraser les fichiers protégés ; lire en lecture seule | Permanent |

## 5. Ordre de passage proposé

1. **Décision COPIL (D1–D6)** et désignation des responsables/échéances : conditionne tout le reste.
2. **Validation documentaire** (fiches de preuve validées le 19/12/2026 ; incertitudes restantes) en parallèle de la qualification du porteur.
3. **Qualification ComPaRe + DRCI/DPO/RSSI** après D2–D3 ; **préparation du financement** après D4, avec les échéances de janvier 2027.
4. **Protocole v1.0 et annexes** après D1/D5, sans collecte ni test sur données réelles.
5. **Classement formel de l'avenant v1.2** (sans objet sur le fond depuis la SFEMC 2021 Rw10) avant tout enregistrement PROSPERO ou diffusion de la revue.
6. **Veille continue** à faible coût.

## 6. Fichiers du paquet

| Fichier | Objet | Statut |
| --- | --- | --- |
| `PAQUET_PREPARATION_2027.md` | Index, actions classées, matrice des 18 conditions, gates | Document de travail (mis à jour le 20/12/2026) |
| `TRAME_DEMANDE_COMPARE_ET_AVIS_REGLEMENTAIRE.md` | Demande type ComPaRe et questions DRCI/DPO/RSSI | Brouillons non envoyés ; remplacée pour l'envoi par le dossier de qualification (ne pas utiliser en parallèle) |
| `DOSSIER_QUALIFICATION_COMPARE_DRCI_DPO_2026-12-20.md` | Dossier unique de qualification : questions fermées C01–C19 (ComPaRe), R01–R24 (DRCI), P01–P22 (DPO/RSSI), réponses écrites attendues, critères de repli K1–K9, W1–W8 et S1–S7 vers l'e-cohorte autonome (B), règle de comparaison A/B, tableau de suivi, journal de décision et checklist | Rédigé le 20/12/2026 (v1.0) ; non envoyé ; aucune réponse acquise |
| `PROJETS_COURRIERS_COUVERTURE_QUALIFICATION_2026-12-20.md` | Trois projets courts de courriers de couverture pour ComPaRe (C01–C19), la DRCI (R01–R24) et le DPO/RSSI (P01–P22) ; règles d'usage, pièces à joindre, signature et date à compléter | Rédigés le 20/12/2026 (v0.1) ; non envoyés ; aucune donnée personnelle |
| `TRAME_DOSSIER_FINANCEMENT_2027.md` | Fiche projet réutilisable, appels, trame de lettre, budget | Base non déposée |
| `CAHIER_DES_CHARGES_AGENDA_ET_SAP_v0.1.md` | Spécification agenda/eCRF, tests fictifs, SAP v0.1 | À valider / geler |
| `MANUEL_CLASSIFICATION_ICHD-3_3_CYCLES.md` | Algorithme ICHD-3, table de décision, cas limites, contrôle qualité | À valider / figer |
| `PLAN_GESTION_DONNEES_3_CYCLES.md` | Flux, rôles, dictionnaire, qualité, sécurité, conservation, partage | À adapter promoteur/DPO |
| `TRAME_AIPD_v0.1.md` | Description du traitement, proportionnalité, risques, mesures, validation DPO | À compléter par le DPO/RSSI |
| `TRAME_INFORMATION_NON_OPPOSITION_v0.1.md` | Information recherche, information RGPD, non-opposition | À adapter DPO/CPP |
| `PROJET_PROTOCOLE_ETUDE_FAISABILITE_3_CYCLES_v1.0.md` | Projet de protocole complet v1.0 : sections 0–15, annexes A–F, registre des 63 champs à valider (COPIL, DPO, DRCI) et table des désignations à compléter | Non validé, non soumis |
| `PROPOSITION_AVENANT_PROTOCOLE_v1.2.md` | Mention SFEMC : mise à jour du 20/12/2026, sans objet sur le fond (SFEMC 2021 Rw10) | Non appliquée, archivée après décision |
| `TRAME_ENREGISTREMENT_PROSPERO_v0.1.md` | Formulaire PROSPERO pré-rempli (champs scientifiques et champs à compléter, checklist) ; version interne 0.2 du 20/12/2026 : PRISMA-LSR, modèle LSR et plan de sortie L1 (§2.25) | Brouillon non déposé |
| `SYNTHESE_COPIL_DEUXIEME_VAGUE_2026-12-20.md` | Synthèse COPIL d'une page : preuves et limites de la deuxième vague, points à acter | Rédigée le 20/12/2026, non diffusée |
| `NOTE_DECISION_COPIL_FICHE_MIGRAINE_CYCLE_2026-12-20.md` | Note de décision COPIL d'une page : ajout de la piste « Ma fiche Migraine & Cycle » (10 000 €), deux votes séparés (Projet 1 : D1–D6 inchangés ; Projet 2 : F1–F4), responsables et échéances à désigner | Rédigée le 20/12/2026, non votée, non diffusée, aucun contact |
| `PROTOCOLE_TEST_A_BLANC_AGENDA_ICHD3_v0.1.md` | Protocole du test à blanc : 60 dossiers fictifs (10 familles de 6 cas), cas limites, règles de classement à vérifier et simulations Monte-Carlo des seuils de rétention, complétude et classabilité | Rédigé le 20/12/2026, non exécuté ; données fictives uniquement |
| `NOTE_DESCRIPTIVE_OPEN_MEDIC_Q1A_2014_2025.md` | Note descriptive du volet Q1-A : triptans N02CC chez les femmes de 20–59 ans, 2014–2025 (tableaux, 4 figures, limites et anomalies, annexes de calcul) ; figures dans `figures/` | Rédigée le 20/12/2026 ; données ouvertes agrégées uniquement, sans contact ni demande d'accès |
| `PAQUET_DEPOT_PROSPERO_2026-12-20.md` | Paquet de dépôt PROSPERO prêt à compléter : champs nominatifs (A01–A08, matrice L4), conflits d'intérêts (fiches C01–C08, formulaire, agrégat), financement (état, tableau, blocs, pays et organisation de rattachement), dates (D01–D16), checklist GO/NO-GO, conditions de report et journal de dépôt ; blocs anglais | Rédigé le 20/12/2026 (v1.0) ; à compléter par l'équipe ; aucun compte créé, aucun dépôt |

## 7. Ce qui ne peut pas être fait sans humain

- Fixer la date, la présidence, les participants, le quorum et tenir le COPIL ; voter D1–D6 ; signer le compte rendu.
- Contacter ComPaRe, la Fondation Analgesia, la HAS, le HDH, l'AFC, un établissement, une association, une équipe ou une participante.
- Signer une lettre d'intention, un budget, une convention ou une attestation ; déposer un dossier de financement, CPP, CNIL ou ANSM ; inscrire la revue dans PROSPERO.
- Recruter, collecter des données de santé, tester l'agenda avec de vraies données ou lancer l'étude.
- Modifier les fichiers protégés de G (`RAPPORT_ESSAIM.md`, `etat_veille.json`, `research_swarm/data/swarm.sqlite`, `output/`).

Tant que ces actes ne sont pas faits, le statut reste : **note de concept — étude non lancée, paquet de préparation interne**.
