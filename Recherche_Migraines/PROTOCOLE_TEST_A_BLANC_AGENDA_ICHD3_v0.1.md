# Protocole du test à blanc — agenda quotidien et manuel ICHD-3 sur 3 cycles (v0.1)

**Date :** 20 décembre 2026 · **Statut :** protocole interne de test, **non exécuté**, à valider par le comité scientifique, le statisticien, le neurologue référent et le data manager. **Aucune donnée réelle, aucune participante, aucun contact, aucune collecte, aucun dépôt.** Le protocole verrouillé de la revue systématique vivante v1.1 est hors périmètre et reste inchangé.

**Objet.** Tester, sur des données entièrement fictives, la logique de l'agenda quotidien et les règles du `MANUEL_CLASSIFICATION_ICHD-3_3_CYCLES.md` (v0.1) ; vérifier les cas limites ; simuler les seuils de rétention, de complétude quotidienne et de classabilité ICHD-3 avant tout développement ou recueil réel.

**Documents de référence qui font foi :** `NOTE_CONCEPT_ETUDE_FAISABILITE_3_CYCLES.md` (surtout §6.1, §6.4, annexe B) ; `PROJET_PROTOCOLE_ETUDE_FAISABILITE_3_CYCLES_v1.0.md` (§2.4–2.5, §5.1–5.5) ; `CAHIER_DES_CHARGES_AGENDA_ET_SAP_v0.1.md` (§2.3, §5, §6) ; `MANUEL_CLASSIFICATION_ICHD-3_3_CYCLES.md` (v0.1) ; `PLAN_GESTION_DONNEES_3_CYCLES.md`. En cas de divergence, ces documents et la classification ICHD-3 officielle prévalent ; toute divergence est consignée, jamais corrigée en silence.

## 1. Périmètre et principes

1. **Données fictives uniquement, sans données réelles.** Aucun nom, prénom, courriel, téléphone, adresse, date de naissance réelle, identifiant réel ou donnée de santé réelle. Les identifiants sont du type `FICT-001` à `FICT-060` ; les dates sont fictives (calendrier 2030). Aucun import en production, aucun lien avec la table de contact ou la base de veille.
2. **But du test :** (a) validité logique du classement automatique au regard du manuel ; (b) contrôle des règles de saisie et de qualité de l'agenda ; (c) comportement des seuils de faisabilité et de leurs définitions ; (d) test de non-régression avant toute évolution du manuel ou du programme.
3. **Ce que le test ne fait pas :** il ne mesure pas l'acceptabilité réelle, la prévalence, la concordance réelle ni la rétention réelle ; il ne remplace ni le SAP, ni le protocole v1.0, ni un avis réglementaire ; il ne renvoie aucun diagnostic à une personne ; il ne modifie pas les seuils canoniques.
4. **Gouvernance d'un écart.** Un écart entre le programme et le résultat attendu relève soit d'un bug du programme, soit d'une ambiguïté du manuel, soit d'une erreur de libellé attendu. Chaque écart est inscrit au journal des décisions ; une ambiguïté se règle par décision du comité scientifique et par une nouvelle version du manuel, jamais par une modification silencieuse d'un résultat attendu.

## 2. Rôles et versionnage

| Rôle | Responsabilité dans le test | Désignation |
| --- | --- | --- |
| Pilote méthode / coordination | Rédige le protocole, génère ou fait générer le jeu fictif, tient le journal des décisions, assemble le rapport | [à désigner] |
| Statisticien / data manager | Valide les définitions, le programme de classement, les simulations et les sorties | [à désigner] |
| Neurologue référent (lecture 1) | Lit les cas fictifs en aveugle, confirme les règles cliniques et les cas limites | [à désigner] |
| Lecteur 2 (méthodologiste ou clinicien formé) | Seconde lecture indépendante ; résolution des désaccords avec le lecteur 3 | [à désigner] |
| Lecteur 3 (arbitre) | Tranche les désaccords de lecture et les ambiguïtés cliniques | [à désigner] |
| Secrétariat / archivage | Archive versions, empreintes, sorties et rapport | [à désigner] |

**Versionnage.** Chaque fichier porte un numéro de version et une empreinte SHA-256. Les versions du protocole de test, du générateur, du manuel, du programme de classement et du script de simulation sont figées et archivées avant exécution. Le test est reproductible avec la graine `20261220`. Ce test n'est pas une modification du protocole de revue systématique vivante ; il n'entre pas dans le protocole v1.1 verrouillé.

## 3. Jeu de cycles fictifs

### 3.1 Deux niveaux de données

- **Niveau 1 — jeu de cas limites (obligatoire pour la recette).** **60 dossiers fictifs** (`FICT-001` à `FICT-060`), répartis en **10 familles de 6 cas** (section 4). Chaque dossier prévoit 3 cycles (capacité 180 cycles), avec des cycles volontairement incomplets, manquants ou arrêtés. Le jeu quotidien comporte au minimum 5 000 lignes fictives ; le nombre exact est fixé par le générateur et inscrit au manifeste.
- **Niveau 2 — simulations des seuils (pas de dossiers individuels conservés).** Générateur Monte-Carlo paramétrique, exécuté sur des sujets fictifs simulés, pour les effectifs N = 100 et 150 incluses (N = 200 en exploration). Aucun dossier fictif nominatif n'est nécessaire : seuls les paramètres, la graine, le code et les sorties agrégées sont conservés (section 6).

### 3.2 Fichiers et schéma minimal

Répertoire proposé (à créer seulement lors de l'exécution) : `test_blanc_agenda_ichd3_v0.1/`. Quatre tables fictives séparées, sans clé de contact :

| Fichier | Contenu | Champs minimaux |
| --- | --- | --- |
| `participants.csv` | 60 dossiers fictifs | `case_id`, `famille`, `date_inclusion_fictive`, `statut_final` (`retenue`, `retrait`, `grossesse_arret`, `perdue`, `questionnaire_absent`, `questionnaire_hors_delai`), `Q1_auto_declaration` (`oui`, `non`, `ne_sait_pas`), `Q1_verrouille_le` |
| `cycles.csv` | Cycles simulés (souvent 3 par dossier) | `case_id`, `cycle_no`, `debut_fictif`, `fin_fictive`, `j1_confirme`, `mode_j1` (`regles`, `saignement_privee`, `ambigu_revue`), `statut_cycle` (`complet`, `partiel`, `non_evalue`), `duree_jours` |
| `quotidien.csv` | Lignes quotidiennes fictives | `case_id`, `date_fictive`, `cycle_no`, `jour_fenetre` (`J-2` à `J+3` ou `hors`), `saignement` (`aucun`, `spotting`, `leger`, `modere`, `abondant`), `j1_du_jour`, `type_cephalee` (`aucune`, `non_migraineuse`, `migraine`), `intensite_max` (0–10), `aura` (`oui`, `non`, `ne_sait_pas`), `retentissement`, `traitements`, `delai_saisie_h`, `drapeau_tardive`, `statut_ligne` (`documentee`, `tardive`, `rejetee`, `doublon`) |
| `attendu.csv` | Un attendu par cas (60 lignes) | `case_id`, `case_ref`, `famille`, `objet_attendu` (`classe_dossier`, `workflow`, `controle_ecrf`, `concordance`, `verrouillage`, `invariance_aveugle`), `resultat_attendu`, `classe_attendue` (`PMM`, `MRM`, `menstruelle_indeterminee`, `non_menstruelle`, `non_classable`, `sans_objet`), `cycles_evaluables_attendus` (`1:oui/non;2:oui/non;3:oui/non` ou `sans_objet`), `cycles_positifs_attendus` (même format ou `sans_objet`), `sensibilite_4sur5_attendue`, `sensibilite_toutes_dates_attendue`, `sensibilite_sans_migraine_attendue`, `sensibilite_ne_sait_pas_non`, `sensibilite_ne_sait_pas_oui`, `regle_ref`, `commentaire` |

**Vocabulaire de `attendu.csv`.** `case_ref` reprend F1-1 à F10-6 et `case_id` FICT-001 à FICT-060 dans le même ordre (F1-1 = FICT-001, …, F10-6 = FICT-060). Pour un cas de classement : `objet_attendu = classe_dossier`, `resultat_attendu = classe_attendue` (libellé exact), et les deux colonnes de cycles donnent `oui`/`non` pour chaque cycle 1 à 3 (un cycle non évaluable n'est jamais positif). Pour les cas F5-4, F7, F9 et F10 : `classe_attendue = sans_objet`, `resultat_attendu` porte le code défini au §4, et les deux colonnes de cycles valent `sans_objet`. Les colonnes de sensibilité portent la classe attendue dans la sensibilité considérée pour les cas de classement (la classe principale est répétée si la sensibilité ne change rien), `non_applicable` pour les cas sans classe ; les deux colonnes Q1 `ne sait pas` ne sont renseignées que pour F10-3. Aucune cellule n'est vide ; le générateur rejette toute valeur hors vocabulaire.

Règles de génération : aucune donnée réelle ; aucun texte libre identifiant ; dates fictives sans lien avec des dates de soins réelles ; `delai_saisie_h` contrôlé pour produire exactement 72,0 h (documenté) et 72,0 h + 1 min (tardif) ; les jours manquants sont **absents** de `quotidien.csv` (jamais codés « aucune migraine ») ; `Q1_auto_declaration` est rempli mais **interdit en entrée du programme de classement**.

### 3.3 Manifeste et contrôle d'intégrité

Le manifeste `manifest.sha256` liste chaque fichier, sa version, son nombre de lignes et son empreinte. Un contrôle automatique vérifie : 60 `case_id` uniques, 10 familles de 6, aucune adresse électronique, aucun numéro de téléphone, aucune date réelle, aucune clé de contact, aucune donnée de santé existante. Toute régénération crée une nouvelle version et conserve l'ancienne empreinte.

## 4. Jeu de cas limites — 10 familles de 6 cas

*Chaque cas porte une référence F<famille>-<numéro> (F1-1 à F10-6) et reçoit un identifiant séquentiel `FICT-001` à `FICT-060` dans l'ordre des familles ; `attendu.csv` reprend les deux (voir §3.2). Sauf mention contraire : 3 cycles de 28 jours, complets, J1 confirmé, 5/5 jours de fenêtre documentés ≤ 72 h, 3 cycles évaluables, ≥ 80 % des jours hors fenêtre documentés pour chaque cycle, aucun jour de migraine hors fenêtre ; un cycle non décrit comme positif est négatif. Convention de lecture : « k/3 cycles positifs » = cycles 1 à k positifs et les suivants négatifs ; « 2 cycles évaluables » = cycles 1 et 2 évaluables, sauf mention contraire ; un cycle non évaluable n'est jamais positif. Les cas de classement donnent le libellé exact attendu (`PMM`, `MRM`, `menstruelle_indeterminee`, `non_menstruelle`, `non_classable`) ; les cas `sans_objet` (F5-4, F7, F9, F10) donnent le code exact de `resultat_attendu`. Pour les cas de classement, une sensibilité qui ne modifie pas les données applicables reprend la classe principale ; les règles de sensibilité sont au §5.1 (R11).*

### F1 — Classes de base (3 cycles évaluables)
1. 3/3 cycles positifs, aucun jour de migraine hors fenêtre → **PMM**.
2. 2/3 cycles positifs, aucun jour de migraine hors fenêtre → **PMM**.
3. 2/3 cycles positifs, ≥ 1 jour de migraine hors fenêtre → **MRM**.
4. 3/3 cycles positifs, ≥ 1 jour de migraine hors fenêtre → **MRM**.
5. 1/3 cycle positif → **non_menstruelle**.
6. 0/3 cycle positif → **non_menstruelle**.

### F2 — Fenêtre et cycles évaluables
1. 3 cycles avec J1 confirmé et 5/5 jours de fenêtre documentés ≤ 72 h, 2/3 cycles positifs, aucun jour de migraine hors fenêtre → **3 cycles évaluables, 2 positifs, PMM**.
2. Cycle 3 à 4/5 jours de fenêtre (4 jours documentés sans migraine, 1 jour manquant), cycles 1 et 2 à 5/5 et positifs ; aucun jour de migraine hors fenêtre, ≥ 80 % hors fenêtre documenté par cycle → principal **2 cycles évaluables, 2 positifs, PMM** ; sensibilité 4/5 : **3 cycles évaluables, 2 positifs, PMM**.
3. 1 cycle avec une entrée de fenêtre à exactement 72,0 h, 2/3 cycles positifs, aucun jour de migraine hors fenêtre → jour **documenté**, **3 cycles évaluables, 2 positifs, PMM**.
4. Cycle 3 avec une entrée de fenêtre à 72,0 h + 1 min (jour tardif sans migraine), cycles 1 et 2 complets et positifs ; aucun jour de migraine hors fenêtre, ≥ 80 % hors fenêtre documenté par cycle → principal **2 cycles évaluables, 2 positifs, PMM** ; sensibilité « toutes dates » : **3 cycles évaluables, 2 positifs, PMM**.
5. 2 cycles à 5/5 et positifs, 1 cycle sans J1 confirmé ; aucun jour de migraine hors fenêtre, ≥ 80 % hors fenêtre documenté par cycle (cycles 1–2) → **2 cycles évaluables, 2 positifs, PMM** (règle des 2 cycles).
6. 3 cycles à 4/5 (cycles 1 et 2 positifs, cycle 3 négatif sur ses 4 jours documentés), aucun jour de migraine hors fenêtre, ≥ 80 % hors fenêtre documenté par cycle → principal **0 cycle évaluable, non_classable** ; sensibilité 4/5 : **3 cycles évaluables, 2 positifs, PMM**.

### F3 — Règle des 2 cycles et non-classables
*Sauf mention contraire (F3-6), le cycle 3 n'est pas évaluable (J1 non confirmé) ; les cycles 1 et 2 sont évaluables et la documentation hors fenêtre de chaque cycle évaluable est ≥ 80 %.*
1. 2 cycles évaluables, 2/2 positifs, aucun jour de migraine hors fenêtre → **PMM**.
2. 2 cycles évaluables, 2/2 positifs, ≥ 1 jour de migraine hors fenêtre → **MRM**.
3. 2 cycles évaluables, 2/2 négatifs → **non_menstruelle**.
4. 2 cycles évaluables, cycle 1 positif et cycle 2 négatif → **non_classable**.
5. Seul le cycle 1 est évaluable (positif) ; cycles 2 et 3 non évaluables (J1 non confirmé) → **1 cycle évaluable, 1 positif, non_classable**.
6. Cycle 1 évaluable positif ; cycles 2 et 3 à 4/5 (cycle 2 positif, cycle 3 négatif sur ses 4 jours documentés) ; aucun jour de migraine hors fenêtre, ≥ 80 % hors fenêtre documenté par cycle → principal **1 cycle évaluable, 1 positif, non_classable** ; sensibilité 4/5 : **3 cycles évaluables, 2 positifs, PMM**.

### F4 — Seuil des 80 % hors fenêtre et sous-types
*Cycles de 30 jours : fenêtre de 5 jours, 25 jours hors fenêtre ; 20/25 = 80,0 %, 19/25 = 76,0 %. Le seuil s'apprécie cycle par cycle (lecture du §1 du manuel, à confirmer au §5.3 point 10). Sauf mention contraire : 3 cycles évaluables, 2/3 cycles positifs.*
1. 2/3 cycles positifs, 20/25 jours hors fenêtre documentés dans chaque cycle, aucun jour de migraine hors fenêtre → **PMM**.
2. 2/3 cycles positifs, 1 cycle à 19/25 et les 2 autres à 20/25, aucun jour de migraine hors fenêtre → **menstruelle_indeterminee**.
3. 2/3 cycles positifs, 20/25 jours hors fenêtre documentés dans chaque cycle, 1 jour de migraine hors fenêtre → **MRM**.
4. 2/3 cycles positifs, 1 cycle à 19/25 et les 2 autres à 20/25, 1 jour de migraine hors fenêtre dans un cycle à 20/25 → **menstruelle_indeterminee** selon le §1 du manuel (la table §3 donnerait MRM ; priorité à confirmer, §5.3 point 1).
5. 2/3 cycles positifs, 20/25 jours hors fenêtre documentés dans chaque cycle, uniquement des céphalées non migraineuses hors fenêtre → **PMM**.
6. 2/3 cycles positifs, 25/25 jours hors fenêtre documentés dans chaque cycle, migraine hors fenêtre uniquement en **J+4** → **MRM** (jour hors fenêtre compté).

### F5 — J1, saignements et contraception
*Sauf F5-4 (`sans_objet`), cas de classement : 3 cycles évaluables, 2/3 positifs, aucun jour de migraine hors fenêtre et ≥ 80 % hors fenêtre documenté par cycle.*
1. Spotting isolé 2 jours avant les règles, J1 confirmé au premier jour de flux modéré ; migraines en J1 et J+2 des cycles 1 et 2, aucune dans la fenêtre erronée centrée sur le spotting → le spotting **n'est pas J1**, fenêtre calée sur le J1 confirmé → **3 cycles évaluables, 2 positifs, PMM**.
2. Saignement prolongé de 7 jours, J1 confirmé au premier jour du flux après revue manuelle ; 2/3 cycles positifs dans la fenêtre retenue, aucun jour de migraine hors fenêtre, ≥ 80 % hors fenêtre par cycle → **3 cycles évaluables, 2 positifs, PMM** ; revue tracée (J1 unique, fenêtre J−2 à J+3).
3. Saignement de privation sous contraception hormonale stable, cohérent avec J1 ; 2/3 cycles positifs, aucun jour de migraine hors fenêtre → **PMM**.
4. Changement de contraception en cours d'étude → **signalé** (`changement_contraception_signale`) ; analyse de sensibilité ou exclusion selon le protocole, aucune modification silencieuse ; **sans_objet**.
5. Cycle de 21 jours (borne basse) avec J1 et fenêtre complets ; 2/3 cycles positifs, aucun jour de migraine hors fenêtre → **3 cycles évaluables, 2 positifs, PMM** ; signalé comme cycle court.
6. Cycle de 36 jours (hors 21–35) avec J1 confirmé et fenêtre complète ; 2/3 cycles positifs, aucun jour de migraine hors fenêtre → **3 cycles évaluables, 2 positifs, PMM** ; signalé pour revue, sans modification automatique du classement.

### F6 — Documentation, 72 h et jours manquants
*Sauf mention contraire : 3 cycles, 2/3 cycles positifs, aucun jour de migraine hors fenêtre, ≥ 80 % hors fenêtre documenté par cycle ; les jours manquants ne sont jamais imputés en principal.*
1. 3 cycles à 4/5 jours de fenêtre (cycles 1 et 2 positifs, cycle 3 négatif sur ses 4 jours documentés) → principal **0 cycle évaluable, non_classable** ; sensibilité 4/5 : **3 cycles évaluables, 2 positifs, PMM**.
2. Cycle 3 à 4/5 (4 jours documentés sans migraine), cycles 1 et 2 à 5/5 et positifs → principal **2 cycles évaluables, 2 positifs, PMM** ; sensibilité 4/5 : **3 cycles évaluables, 2 positifs, PMM**.
3. 1 entrée de fenêtre à 73 h dans le cycle 3 (jour tardif sans migraine), cycles 1 et 2 complets et positifs → principal **2 cycles évaluables, 2 positifs, PMM** ; sensibilité « toutes dates » : **3 cycles évaluables, 2 positifs, PMM**.
4. 1 jour hors fenêtre manquant dans un cycle (20/25 → 19/25), 2/3 cycles positifs, aucun jour de migraine hors fenêtre → principal **3 cycles évaluables, 2 positifs, menstruelle_indeterminee** ; sensibilité « jours manquants = sans migraine » : 20/25, **PMM**.
5. Les 5 jours de fenêtre sont saisis à 72,0 h pile, 2/3 cycles positifs, aucun jour de migraine hors fenêtre → **3 cycles évaluables, 2 positifs, PMM** (tous documentés).
6. J1 saisi à 72,0 h + 1 min, jour J1 tardif sans migraine, les autres jours de fenêtre documentés ; cycles 1 et 2 complets et positifs → principal **2 cycles évaluables, 2 positifs, PMM** (cycle 3 non évaluable, J1 non documenté) ; sensibilité « toutes dates » : **3 cycles évaluables, 2 positifs, PMM**.

### F7 — Début, fin, retrait, grossesse et questionnaire final
*Cas `sans_objet` (workflow) : `classe_attendue = sans_objet` ; le code exact de `resultat_attendu` est indiqué en gras.*
1. Inclusion à J8 du cycle en cours, cycle 1 au J1 suivant, 3 cycles complets, questionnaire final à J+3 après la fin → **retenue** (`retenue`) ; jours attendus = `(L0 − d + 1) + L1 + L2 + L3` (définition à confirmer dans le SAP, §5.3 point 3).
2. 4es règles après 3 cycles complets ; agenda arrêté à la veille ; questionnaire final à J+2 → **retenue** (`retenue`).
3. Questionnaire final absent → **non retenue** (`non_retenue_questionnaire_absent`) ; comptée dans les incluses, hors dénominateur complétude/classabilité.
4. Questionnaire final à J+8 (hors délai de 7 jours) → **non retenue** (`non_retenue_hors_delai_7j`) en principal, sans règle de grâce (§5.3 point 4).
5. Retrait après 1 cycle → **non retenue** (`non_retenue_retrait`) ; données antérieures conservées selon l'information ; aucune nouvelle saisie.
6. Grossesse ou allaitement signalé → **arrêt du suivi, non retenue** (`non_retenue_grossesse_ou_allaitement`) ; données antérieures conservées ; flux décrit.

### F8 — Céphalées, migraine, aura et traitements
*Cas de classement : 3 cycles évaluables, aucun jour de migraine hors fenêtre et ≥ 80 % hors fenêtre documenté par cycle, sauf mention contraire.*
1. Céphalées non migraineuses dans la fenêtre et hors fenêtre, aucune migraine → **3 cycles évaluables, 0 positif, non_menstruelle**.
2. Migraine sur **J−2 et J+3** uniquement dans les cycles 1 et 2, cycle 3 négatif → jours de fenêtre comptés, **3 cycles évaluables, 2 positifs, PMM**.
3. Migraine sur **J+4** uniquement (hors fenêtre) dans un cycle, avec 2/3 cycles positifs par ailleurs → J+4 ne rend pas le cycle positif mais compte comme migraine hors fenêtre → **3 cycles évaluables, 2 positifs, MRM**.
4. Aura `oui` (cycle 1), `non` (cycle 2), `ne sait pas` (cycle 3) ; cycles 1 et 2 positifs, cycle 3 négatif → **3 cycles évaluables, 2 positifs, PMM** ; comptage des jours inchangé ; sous-types avec/sans aura décrits séparément, `ne sait pas` décrit.
5. Deux crises de migraine le même jour dans la fenêtre du cycle 1, cycle 2 positif, cycle 3 négatif → **un seul jour de migraine**, cycle positif dès ≥ 1 jour, **3 cycles évaluables, 2 positifs, PMM** ; intensité maximale retenue.
6. Migraine chronique ou usage médicamenteux fréquent (≥ 15 jours de céphalée/mois), 2/3 cycles positifs → **pas d'exclusion automatique**, **3 cycles évaluables, 2 positifs, PMM** ; drapeau pour analyse de sensibilité.

### F9 — Contrôles qualité de l'agenda (eCRF)
*Cas `sans_objet` (`objet_attendu = controle_ecrf`) : `classe_attendue = sans_objet`, compteurs `sans_objet`, `resultat_attendu` = code en gras.*
1. Deux entrées le même jour → **doublon signalé** (`doublon_signale`) ; aucune suppression silencieuse ; décision tracée.
2. Entrée datée dans le futur → **refusée** (`refuse_date_future`).
3. Migraine = oui sans intensité ou intensité 11 → **erreur de contrôle** (`erreur_controle`) ; saisie bloquée ou requête.
4. J1 coché alors que saignement = `aucun` sans confirmation → **refusé** (`refuse_j1_sans_saignement`) ; toute confirmation ultérieure exige une revue manuelle tracée.
5. Modification d'une entrée 73 h après sa date → **refusée** (`refuse_modification_73h`) ; version initiale conservée.
6. Deux J1 dans le même cycle ou cycles qui se chevauchent → **signalement bloquant** (`signalement_bloquant_double_j1`), revue manuelle, aucune correction automatique.

### F10 — Auto-déclaration verrouillée, aveugle et concordance
*Cas `sans_objet` : `classe_attendue = sans_objet` ; `objet_attendu = concordance` pour F10-1 à F10-4, `verrouillage` pour F10-5, `invariance_aveugle` pour F10-6 ; `resultat_attendu` = code en gras.*
1. Q1 = oui, agenda PMM → **cellule d'accord oui/menstruelle** (`accord_oui_menstruelle`) ; classe agenda PMM.
2. Q1 = non, agenda MRM → **discordance non/menstruelle** (`discordance_non_menstruelle`) ; classe agenda MRM inchangée.
3. Q1 = `ne sait pas`, agenda `non_menstruelle` → **exclu de la concordance principale** (`exclu_concordance_principale`) ; `sensibilite_ne_sait_pas_non = accord_non_non_menstruelle`, `sensibilite_ne_sait_pas_oui = discordance_oui_non_menstruelle`.
4. Q1 = oui, agenda `non_menstruelle` → **discordance** (`discordance_oui_non_menstruelle`) ; classe agenda `non_menstruelle` inchangée.
5. Tentative de modifier Q1 après verrouillage → **refusée** (`refus_modification_q1_verrouille`) ; empreinte et journal conservés.
6. Classifieur exécuté avec Q1–Q5 effacés puis permutés → **résultats strictement identiques** (`sorties_identiques_q1q5`).

## 5. Règles de classement et contrôles à vérifier

### 5.1 Checklist des règles

| Réf. | Règle à vérifier | Résultat attendu | Cas |
| --- | --- | --- | --- |
| R1 | J1 = premier jour des règles ou du saignement de privation sous contraception stable ; spotting isolé non J1 par défaut ; ambiguïté confirmée par revue | J1 unique et confirmé par cycle ; spotting exclu sauf revue | F5-1 à F5-4 |
| R2 | Cycle évaluable = J1 identifié + 5/5 jours de fenêtre documentés ≤ 72 h | 4/5 non évaluable en principal ; 4/5 évaluable en sensibilité | F2-2, F2-4, F2-6 |
| R3 | Jour documenté = saisie dans les 72 h suivant le jour concerné (Europe/Paris) ; au-delà, `tardive` | 72,0 h documenté ; 72 h + 1 min non documenté ; jamais imputé « sans migraine » en principal | F2-3, F2-4, F6-3, F6-5, F6-6 |
| R4 | Cycle positif = ≥ 1 jour de migraine dans la fenêtre J−2 à J+3 (J+3 inclus, J+4 exclu) ; plusieurs crises le même jour = 1 jour | J−2 et J+3 comptent ; J+4 compte hors fenêtre ; durée ou nombre de crises non régressé | F1, F8-2, F8-3, F8-5 |
| R5 | Règle des 3 cycles : ≥ 2 cycles positifs sur 3 ; avec 2 cycles évaluables : 2/2 positifs = menstruelle, 2/2 négatifs = non menstruelle, 1 positif / 1 négatif = non classable ; < 2 évaluables = non classable | Table de décision du manuel §2–3 appliquée exactement | F1, F2-5, F3 |
| R6 | Sous-type : ≥ 80 % des jours hors fenêtre documentés par cycle évaluable et aucun jour de migraine hors fenêtre → PMM ; ≥ 1 jour de migraine hors fenêtre → MRM ; < 80 % documenté dans au moins un cycle évaluable → `menstruelle_indeterminee` | 80,0 % suffit ; 76,0 % ne suffit pas ; priorité de < 80 % à confirmer (§5.3) | F4 |
| R7 | Calcul du seuil de 80 % sans arrondi : jours documentés / jours hors fenêtre ≥ 0,80 ; minimum = ceil(0,80 × n) | 20/25 passe ; 19/25 échoue ; 18/23 échoue ; 19/23 passe | F4-1 à F4-5 |
| R8 | Aura : mêmes règles avec ou sans aura ; `ne sait pas` décrit ; analyse principale combinée « migraine menstruelle » vs « non menstruelle » | Classement binaire inchangé par l'aura ; sous-types décrits séparément | F8-4 |
| R9 | Classement à l'aveugle : Q1–Q5 n'entrent pas dans le programme ; `ne sait pas` exclu de la concordance principale et testé en sensibilité | Sorties identiques Q1–Q5 effacés/permutés ; Q1 = `ne sait pas` décrit à part | F10 |
| R10 | Contrôles eCRF : un seul J1 par cycle, dates non futures, cohérence saignement/J1, doublons signalés, modification limitée à 72 h, aucune correction silencieuse | Rejet, signalement ou revue tracée ; données conservées | F9 |
| R11 | Sensibilités : (a) 4 jours sur 5 : cycle évaluable si J1 documenté ≤ 72 h et ≥ 4 des 5 jours de fenêtre documentés ≤ 72 h, positif selon les jours documentés ; (b) jours manquants = sans migraine : chaque jour manquant est imputé sans migraine et compté documenté, sans confirmer un J1 manquant ; (c) toutes dates : les saisies > 72 h sont traitées comme documentées, J1 compris ; (d) `ne sait pas` classé avec `non` puis `oui` | Chaque scénario produit le résultat attendu dans `attendu.csv`, sans remplacer l'analyse principale | F2, F4-4, F6, F10-3 |

### 5.2 Ordre d'exécution du classement automatique

1. Charger les cycles, J1 confirmés et lignes quotidiennes ; exclure toute colonne Q1–Q5.
2. Pour chaque cycle 1 à 3 : vérifier J1, calculer les 5 jours de fenêtre, compter les jours documentés ≤ 72 h (fenêtre et hors fenêtre).
3. Marquer le cycle évaluable, puis positif si ≥ 1 jour de migraine dans la fenêtre.
4. Appliquer la règle des 3 cycles (ou des 2 cycles évaluables) et déterminer le sous-type selon la documentation hors fenêtre et la présence de migraine hors fenêtre.
5. Produire un journal par dossier : cycles évaluables, cycles positifs, jours documentés, règle appliquée, classe. Aucune correction manuelle n'écrase la sortie du programme.

### 5.3 Points de règle à trancher avant gel

Ces points sont testés dans le jeu fictif ; leur résolution est inscrite au journal des décisions et, si nécessaire, dans une version du manuel mise à jour avant le test définitif.

1. **Priorité lorsque ≥ 2 cycles positifs, migraine hors fenêtre présente ET documentation hors fenêtre < 80 %.** Le §1 du manuel exige ≥ 80 % pour distinguer pure et liée ; la table §3 place « ≥ 1 migraine hors fenêtre » avant « < 80 % documenté ». Décision proposée : appliquer le §1 et classer « sous-type indéterminé » dès que la documentation hors fenêtre est < 80 %, même si une migraine hors fenêtre est observée ; cas F4-4. À confirmer par le comité scientifique.
2. **Arrondi du seuil de 80 %.** Décision proposée : aucun arrondi, comparaison du ratio brut à 0,80 ; minimum = ceil(0,80 × n). Cas F4-1, F4-2, F4-5.
3. **Définition des « jours attendus » de complétude.** Décision proposée : partir du jour d'inclusion jusqu'à la veille des 4es règles, en incluant la période entre l'inclusion et le 1er J1 (le protocole annonce environ 80–125 jours ; le modèle de simulation explore 71–137 jours, §6.1). Les jours de cette période pré-cycle comptent dans la complétude quotidienne, mais pas dans les cycles 1–3 classés. À figer dans le SAP.
4. **Questionnaire final entre J+8 et la perte de vue.** Décision proposée : seuls les questionnaires reçus dans les 7 jours comptent pour la rétention ; aucun délai de grâce n'est inventé sans décision du comité scientifique. Cas F7-4.
5. **Entrées tardives (> 72 h) et sensibilité « toutes dates ».** Décision proposée : exclues de la complétude documentée principale ; incluses seulement dans la sensibilité « toutes dates ». Le drapeau `tardive` reste visible. Cas F2-4, F6-3, F6-6.
6. **J1 et saignements prolongés ou spotting.** Décision proposée : J1 confirmé par la participante, avec revue manuelle tracée en cas de doute ; le spotting isolé n'est jamais J1 par défaut. Cas F5-1 à F5-3.
7. **Cycles hors 21–35 jours.** Décision proposée : signalement et revue de cohérence, sans modification automatique des données ; le classement utilise les J1 et fenêtres observés si documentés. Cas F5-5, F5-6.
8. **Aura `ne sait pas`.** Décision proposée : le jour de migraine reste compté ; l'aura est décrite séparément sans exclusion d'office. Cas F8-4.
9. **Définition de la perte de vue et des cycles partiels.** Décision proposée : la rétention exige 3 cycles complets jusqu'à la veille des 4es règles et le questionnaire final ; les autres situations sont décrites dans le flux et ne sont pas comptées dans les dénominateurs de complétude et de classabilité. Cas F7-3, F7-5, F7-6.
10. **Périmètre du seuil de 80 % hors fenêtre (par cycle ou poolé).** Le §1 du manuel vise « les jours du cycle hors fenêtre » ; lecture retenue : le seuil s'apprécie cycle par cycle, sur chaque cycle évaluable (p. ex. 20/25 pour un cycle de 30 jours), et un seul cycle sous 80 % rend le sous-type indéterminé. L'alternative poolée sur les 3 cycles n'est pas retenue par défaut. À confirmer par le comité scientifique ; cas F4-2 et F4-4.

## 6. Simulations des seuils de rétention, complétude et classabilité

### 6.1 Définitions opérationnelles

- **Rétention (R)** = participantes retenues / incluses. Est retenue une participante ayant complété l'agenda jusqu'à la veille des 4es règles (3 cycles complets) **et** le questionnaire final dans les 7 jours. Seuil canonique : **≥ 80 %**.
- **Complétude quotidienne (C)** = jours documentés ≤ 72 h / jours attendus chez les retenues. Les jours attendus vont du jour d'inclusion à la veille des 4es règles (période d'inclusion jusqu'au 1er J1 + 3 cycles). Le protocole annonce environ 80–125 jours ; le modèle Monte-Carlo explore 71–137 jours (moyenne 104) pour ne pas tronquer les durées admissibles (inclusion J4–J14, cycles 21–35 jours, §6.3), ce qui reste le même ordre de grandeur. Seuil canonique : **≥ 80 %**.
- **Classabilité ICHD-3 (K)** = retenues avec un dossier classable / retenues. Un dossier est classable s'il a 3 cycles évaluables, ou 2 cycles évaluables avec 2/2 positifs ou 2/2 négatifs. Il n'est pas classable avec moins de 2 cycles évaluables ou avec 2 cycles évaluables dont 1 positif et 1 négatif. Seuil canonique : **≥ 75 %**.
- **Cycle évaluable** = J1 confirmé et 5/5 jours de fenêtre documentés ≤ 72 h (règle en vigueur : pas de sensibilité 4/5 dans la simulation principale ; celle-ci peut être ajoutée en sensibilité). **Cycle positif** = cycle évaluable avec ≥ 1 jour de migraine dans la fenêtre.

### 6.2 Règles de décision simulées

Les seuils ne sont pas modifiés par la simulation. Pour chaque réplication, on applique les règles canoniques du §6.4 de la note concept, en supposant le recrutement minimal atteint (N = 100 ou 150) et les autres critères non simulés :

- **Go** : R ≥ 80 % **et** C ≥ 80 % **et** K ≥ 75 %.
- **Go avec ajustements** : aucun critère sous sa borne basse et au moins un critère en zone d'ajustement : R ou C dans [70 %, 80 %[, ou K dans [65 %, 75 %[.
- **No-go / refonte** : R < 70 % **ou** C < 70 % **ou** K < 65 %.
- Les pourcentages sont comparés **bruts**, sans arrondi d'affichage ; 79,9 % est sous le seuil de 80 %, 74,9 % sous celui de 75 %. Ces règles sont des repères pragmatiques de faisabilité, pas des tests d'hypothèse.

### 6.3 Modèle de génération Monte-Carlo

**Hypothèses du modèle principal :** rétention indépendante de l'observance ; jours, cycles et statuts positifs indépendants entre eux et entre participantes ; J1 indépendant de la documentation quotidienne. Ces hypothèses sont simplificatrices ; le modèle Beta-Binomial ci-dessous relâche l'indépendance des jours pour l'observance.

Pour chaque scénario, chaque effectif N et chaque répétition (nombre de répétitions : 5 000 ; graine 20261220) :

1. Tirer le nombre de retenues ~ Binomiale(N, R). Les non-retenues restent au dénominateur de R et sortent des dénominateurs de C et K.
2. Pour chaque retenue : tirer la durée du cycle en cours `L0` ~ uniforme discrète 21–35 jours et le jour d'inclusion `d` ~ uniforme discrète 4–14 ; tirer `L1`, `L2`, `L3` ~ uniforme discrète 21–35. Jours attendus = `(L0 − d + 1) + L1 + L2 + L3`.
3. Pour chaque jour de fenêtre des cycles 1–3 (5 jours par cycle), tirer la documentation ≤ 72 h avec la probabilité `p_fenetre` ; pour les autres jours (hors fenêtre et période d'inclusion–1er J1), avec `p_hors`. Pour chaque cycle, tirer la confirmation du J1 avec `p_J1`.
4. Un cycle est évaluable si ses 5 jours de fenêtre sont documentés et J1 confirmé. S'il est évaluable, tirer son statut positif avec `p_pos`.
5. Compter les jours documentés (tous types) et les cycles évaluables/positifs ; calculer R, C, K et la catégorie de décision.
6. Répéter, puis résumer par scénario et par N : moyennes, médianes, intervalle de simulation 2,5–97,5 %, probabilité de chaque critère ≥ seuil, probabilité Go / Go avec ajustements / No-go, effectif retenu médian, demi-largeur moyenne de l'IC 95 % d'une proportion observée.

**Modèle de sensibilité à l'hétérogénéité.** En plus du modèle principal (probabilités constantes par jour), exécuter un modèle Beta-Binomial par participante : pour chaque retenue, tirer `p_fenetre_i ~ Beta(mu_f × κ, (1 − mu_f) × κ)` et `p_hors_i ~ Beta(mu_h × κ, (1 − mu_h) × κ)`, où `mu_f = p_fenetre`, `mu_h = p_hors`, avec κ = 20 puis κ = 5 (plus κ est faible, plus l'observance est hétérogène entre participantes ; κ = 20 donne une variance modérée, κ = 5 une forte dispersion). Seules `p_fenetre` et `p_hors` sont hétérogènes : `p_J1` et `p_pos` restent fixés aux valeurs du scénario. Les tirages de jours deviennent Binomiale(5, `p_fenetre_i`) et Binomiale(n, `p_hors_i`), avec les mêmes hypothèses pour le reste. Un modèle avec J1 manquant (`p_J1` = 0,95) et un modèle avec positivité basse (`p_pos` = 0,30) complètent la sensibilité.

### 6.4 Scénarios de la grille principale

*Paramètres de départ, à valider par le statisticien avant exécution ; ce ne sont pas des prédictions.*

| Scénario | R | p_fenetre | p_hors | p_J1 | p_pos | But du scénario |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| S1 — Dégradé | 0,68 | 0,85 | 0,65 | 1,00 | 0,50 | No-go attendu : tester la sensibilité des seuils bas |
| S2 — Zone d'ajustements | 0,76 | 0,95 | 0,72 | 1,00 | 0,50 | Trois critères en zone d'ajustement (R ≈ 76 %, C ≈ 75 %, K ≈ 67 %) : Go avec ajustements attendu |
| S3 — Seuil de go | 0,80 | 0,964 | 0,775 | 1,00 | 0,50 | Voisinage immédiat de K ≈ 75,1 %, C ≈ 80,2 %, R = 80 % |
| S4 — Cible | 0,85 | 0,97 | 0,83 | 1,00 | 0,50 | Probabilité de décision Go avec une observance attendue |
| S5 — Haute observance | 0,90 | 0,99 | 0,90 | 1,00 | 0,50 | Référence haute ; stabilité maximale des décisions |
| S6 — Fenêtre fragile | 0,82 | 0,88 | 0,90 | 1,00 | 0,50 | C élevée (≈ 90 %) mais K basse (≈ 34 %) : No-go attendu, illustrer la tension entre les seuils C et K |
| S7 — J1 manquants | 0,85 | 0,97 | 0,83 | 0,95 | 0,50 | Effet de 5 % de J1 non confirmés sur K |
| S8 — Positivité basse | 0,85 | 0,97 | 0,83 | 1,00 | 0,30 | Effet d'une faible positivité sur les cas 2 évaluables 1/1 |
| S9 — Hétérogène | 0,85 | 0,97 | 0,83 | 1,00 | 0,50 | Beta-Binomial κ = 20 puis κ = 5 ; dispersion entre participantes |

**Point de vigilance mathématique à mettre en évidence dans le rapport.** Si un même taux de documentation de 80 % s'applique indépendamment à chaque jour, la probabilité qu'un cycle ait ses 5 jours de fenêtre documentés est 0,8^5 ≈ 0,33 ; avec trois cycles et `p_pos` = 0,50, la probabilité d'un dossier classable est d'environ 14 % (et au plus 25 % si l'on ignore le cas 2 évaluables 1/1), très en dessous du seuil de 75 %. Pour atteindre K ≥ 75 % dans ce modèle indépendant, il faut `p_fenetre` ≈ 96,4 % (seuil exact pour `p_pos` = 0,50 et 3 cycles : 0,964 donne K ≈ 75,1 %) et `p_hors` ≈ 77,5 % pour C ≈ 80 % avec R = 80 % (scénario S3). À l'inverse, S6 (`p_fenetre` = 0,88, `p_hors` = 0,90) donne K ≈ 34 % malgré C ≈ 90 % : une complétude globale élevée ne garantit pas la classabilité si les jours de fenêtre manquent. La simulation doit donc séparer `p_fenetre` et `p_hors`, et le rapport doit signaler au comité scientifique la tension entre le seuil de complétude (≥ 80 %) et celui de classabilité (≥ 75 %) ; aucune modification de seuil n'est décidée par la simulation. **Lecture de S8 :** une positivité basse n'abaisse pas mécaniquement K, car avec 2 cycles évaluables, 2/2 négatifs est classable ; le rapport doit commenter K avec la proportion de formes menstruelles, pas seulement avec K.

### 6.5 Sorties et interprétation

- Tableaux par scénario × N (100, 150 ; 200 en exploration) : R, C, K moyens et intervalles de simulation ; probabilités de Go, Go avec ajustements, No-go ; probabilité que chaque seuil soit atteint ; effectif retenu médian ; demi-largeur moyenne des IC 95 %.
- Tableau séparé pour le modèle Beta-Binomial et pour `p_J1` = 0,95 / `p_pos` = 0,30.
- Conclusion à formuler : (i) les seuils sont-ils discriminants entre les scénarios dégradé, seuil et cible ? (ii) à N = 100 et 150, quelle est la probabilité de classer Go / Go avec ajustements / No-go à tort près des seuils ? (iii) la définition de C et K est-elle cohérente avec les taux de documentation réalistes ? (iv) quelles hypothèses doivent être confirmées par le SAP ou le comité scientifique ?
- **Aucune conclusion sur la rétention ou la compliance réelles** ne peut être tirée des simulations : ce sont des expériences de pensée paramétriques. Les seuils canoniques restent ceux du protocole ; toute proposition de modification serait un amendement formel, jamais une conséquence automatique de la simulation.

## 7. Déroulement, critères d'acceptation et livrables

### 7.1 Déroulement

1. **Gel des règles.** Valider ce protocole, trancher les points du §5.3, figer la version du manuel et du programme de classement. Aucun test ne commence avant ce gel.
2. **Génération du jeu fictif.** Produire les 4 tables, le manifeste et les empreintes ; vérifier l'absence de données réelles, les 60 dossiers et les 180 emplacements de cycle ; générer les libellés attendus.
3. **Double lecture.** Deux lecteurs lisent les 60 dossiers en aveugle de Q1–Q5 et du libellé attendu ; les désaccords sont résolus par le lecteur 3. Le taux de désaccord et les résolutions sont consignés.
4. **Classement automatique.** Exécuter le programme sans Q1–Q5 sur les 60 dossiers ; comparer `classe`, `evaluer`, `positif` et chaque sensibilité aux libellés attendus et à la double lecture ; consigner chaque écart.
5. **Contrôles eCRF.** Passer les scénarios F9 et les contrôles de cohérence (dates, J1, doublons, 72 h, intensité, futurs) ; vérifier que rien n'est corrigé silencieusement.
6. **Simulations.** Exécuter la grille §6, les modèles de sensibilité et les sorties agrégées ; archiver le code, la graine et les résultats.
7. **Rapport et décision.** Rédiger le rapport de test, le journal des décisions et la liste des corrections ; valider avec le statisticien, le neurologue référent et le pilote ; mettre à jour le manuel/SAP en version tracée si nécessaire, puis rejouer les cas concernés.

### 7.2 Critères d'acceptation

- 60 dossiers fictifs et 10 familles présents ; manifeste, graine et empreintes cohérents ; **aucune donnée réelle** ni clé de contact.
- **100 % des cas limites** conformes aux libellés attendus dans l'analyse principale et dans chaque sensibilité, ou chaque écart expliqué et corrigé de façon tracée (bug, ambiguïté, libellé).
- Les points du §5.3 sont tranchés et consignés ; les cas F4-4, F6, F7-4 et F9 sont particulièrement vérifiés.
- Les scénarios de simulation S1–S9 (N = 100 et 150 ; N = 200 en option) sont exécutés avec au moins 5 000 répétitions, code et sorties archivés ; les tableaux du §6.5 figurent au rapport.
- Le rapport indique les limites, les écarts résiduels et les décisions à prendre avant le gel du protocole v1.0 ; aucun seuil n'a été modifié sans décision formelle.

### 7.3 Livrables attendus

- `PROTOCOLE_TEST_A_BLANC_AGENDA_ICHD3_v0.1.md` (le présent document) ;
- le dossier `test_blanc_agenda_ichd3_v0.1/` avec `participants.csv`, `cycles.csv`, `quotidien.csv`, `attendu.csv`, `manifest.sha256`, le générateur, le programme de classement, le script de simulation, les sorties CSV et les journaux ;
- `RAPPORT_TEST_A_BLANC_AGENDA_ICHD3_v0.1.md` : résultats, écarts, décisions, simulations, limites et recommandations ;
- les versions mises à jour du manuel et du SAP, si le test conduit à préciser une règle.

## 8. Limites et garde-fous

- Un jeu fictif vérifie la **logique** des règles, pas la validité clinique externe, l'acceptabilité ni la qualité des données réelles. Les cas sont construits pour être discriminants, non représentatifs.
- Les simulations sont paramétriques ; leurs résultats ne sont pas des prévisions et ne peuvent pas remplacer les données de faisabilité réelles.
- Le test ne lance aucune étude, ne contacte aucune participante, ne collecte aucune donnée et ne dépose aucune demande (CPP, CNIL, ANSM, financement, PROSPERO). Les noms et coordonnées publiques ne sont pas utilisés.
- Aucun diagnostic, score ou classification n'est renvoyé à une personne ; les sorties restent internes à la recherche.
- En cas de conflit entre le manuel v0.1, le protocole et les critères ICHD-3 officiels, ces derniers prévalent ; l'écart est documenté et soumis au comité scientifique.

## Annexe A — Schéma minimal et exemple fictif

Exemple de ligne quotidienne fictive (aucune personne réelle) : `case_id=FICT-001`, `date_fictive=2030-01-10`, `cycle_no=1`, `jour_fenetre=J-2`, `saignement=aucun`, `j1_du_jour=non`, `type_cephalee=migraine`, `intensite_max=6`, `aura=non`, `retentissement=modere`, `traitements=triptan`, `delai_saisie_h=2.5`, `drapeau_tardive=non`, `statut_ligne=documentee`.

Le schéma de `attendu.csv` est celui du §3.2 (source unique). Exemple de ligne fictive : `case_id=FICT-013`, `case_ref=F3-1`, `famille=F3`, `objet_attendu=classe_dossier`, `resultat_attendu=PMM`, `classe_attendue=PMM`, `cycles_evaluables_attendus=1:oui;2:oui;3:non`, `cycles_positifs_attendus=1:oui;2:oui;3:non`, `sensibilite_4sur5_attendue=PMM`, `sensibilite_toutes_dates_attendue=PMM`, `sensibilite_sans_migraine_attendue=PMM`, `sensibilite_ne_sait_pas_non=non_applicable`, `sensibilite_ne_sait_pas_oui=non_applicable`, `regle_ref=R5`, `commentaire=2/2 positifs et 2 cycles evaluables`. Chaque ligne est reliée à une règle R1–R11 et à un cas F1–F10.

## Annexe B — Pseudo-code de la simulation (à implémenter et versionner)

```text
graine = 20261220
pour chaque scenario dans {S1..S9} :
  pour N dans {100, 150} (+ 200 en option) :
    pour r dans 1..5000 :
      retenues = Binomiale(N, R)
      R_obs = retenues / N
      dossiers_classables = 0
      somme_jours_documentes = 0
      somme_jours_attendus = 0
      pour chaque participante retenue :
        L0 = Uniforme(21..35) ; d = Uniforme(4..14)
        L1, L2, L3 = Uniforme(21..35) chacun
        jours_attendus = (L0 - d + 1) + L1 + L2 + L3
        [S9, pour kappa dans {20, 5} : p_f_i ~ Beta(p_fenetre*kappa, (1-p_fenetre)*kappa) ;
         p_h_i ~ Beta(p_hors*kappa, (1-p_hors)*kappa)]
        p_f = p_f_i si mode Beta-Binomial sinon p_fenetre
        p_h = p_h_i si mode Beta-Binomial sinon p_hors
        jours_documentes = Binomiale(L0 - d + 1, p_h)
        cycles_evaluables = 0 ; cycles_positifs = 0
        pour c dans 1..3 :
          L_c = L1 si c == 1, L2 si c == 2, L3 si c == 3
          fenetre_doc = Binomiale(5, p_f)
          hors_doc = Binomiale(L_c - 5, p_h)
          jours_documentes += fenetre_doc + hors_doc
          j1_ok = Bernoulli(p_J1)
          evaluable = (fenetre_doc == 5) et j1_ok
          si evaluable :
            cycles_evaluables += 1
            positif = Bernoulli(p_pos)
            si positif : cycles_positifs += 1
        classable = (cycles_evaluables == 3) ou
                    (cycles_evaluables == 2 et (cycles_positifs == 0 ou cycles_positifs == 2))
        si classable : dossiers_classables += 1
        somme_jours_documentes += jours_documentes
        somme_jours_attendus += jours_attendus
      si retenues == 0 :
        C_obs = non_defini ; K_obs = non_defini ; decision = No-go
      sinon :
        C_obs = somme_jours_documentes / somme_jours_attendus
        K_obs = dossiers_classables / retenues
        decision = No-go si R_obs < 0.70 ou C_obs < 0.70 ou K_obs < 0.65
                   sinon Go si R_obs >= 0.80 et C_obs >= 0.80 et K_obs >= 0.75
                   sinon Go avec ajustements
      agreger les resultats par scenario et N
```

*Fin du protocole v0.1 — non exécuté ; aucune donnée réelle utilisée ou collectée.*
