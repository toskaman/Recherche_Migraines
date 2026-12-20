# Cahier des charges de l'agenda/eCRF et spécification SAP — v0.1

**Date :** 19 décembre 2026 · **Statut :** document de travail interne, à valider par le comité scientifique, le statisticien, le DPO, le RSSI et la DRCI. **Aucun développement n'est lancé. Aucun test sur données réelles n'est autorisé. Aucune étude n'est lancée. Aucun contact n'est pris.**

Ce document complète la `NOTE_CONCEPT_ETUDE_FAISABILITE_3_CYCLES.md` (§4–7, annexes A–B). Il fixe les exigences fonctionnelles, les contrôles, les scénarios de recette fictifs et les principes du plan d'analyse statistique (SAP). En cas de contradiction, la note de concept et le futur protocole v1.0 validé prévalent ; toute évolution est versionnée.

## 1. Principes non négociables

1. **Choix de protocole :** 3 cycles complets. L'ICHD-3 retient **≥ 2 cycles sur 3** avec la fenêtre **J−2 à J+3** (5 jours ; J1 = premier jour des règles ou du saignement de privation). La SFEMC 2021 (Partie 2, Rw10, force forte) recommande un agenda prospectif de 3 mois ; la SFEMC 2022 reprend ≥ 2 cycles sur 3 sans répéter cette durée ; l'EMA 2007 recommande 3 cycles de suivi avant essai. La durée de 3 cycles est donc étayée par les recommandations et retenue comme choix de protocole de l'étude.
2. **Aucun retour interprété :** l'interface affiche uniquement les saisies, l'état d'avancement (jours renseignés, cycles restants) et les messages non médicaux de relance. Aucun diagnostic, score, prédiction, alerte, conseil, classification ICHD-3 ni commentaire sur les données n'est affiché à la participante.
3. **Auto-déclaration verrouillée :** le questionnaire initial (Q1–Q2 socle de concordance, Q3–Q5 exploratoires/descriptifs) est validé et verrouillé avant l'ouverture de l'agenda. La classification est calculée côté recherche, après la fin du suivi, sans être renvoyée.
4. **Hors MDR en principe :** simple support de recueil sans finalité médicale ni interprétation. Toute fonction ajoutant une interprétation, un score, un seuil ou une aide à la décision exige une analyse de qualification séparée et ne fait pas partie de ce marché.
5. **Minimisation et séparation :** la table de contact (identité, courriel, téléphone si SMS) est physiquement et logiquement séparée de la base de recherche pseudonymisée par un code non signifiant. L'équipe d'analyse n'accède qu'aux données pseudonymisées.
6. **Pas d'outils tiers :** aucun analytics, publicité, cookie non essentiel, traceur social, outil d'IA externe ni transfert de données hors de l'hébergement autorisé (HDS ou SI de recherche dédié, stockage exclusivement UE/EEE).
7. **Aucune donnée réelle avant autorisations :** développement et recette sur données fictives uniquement ; aucune pré-inclusion réelle, aucun recrutement et aucune collecte avant avis favorable du CPP, formalités CNIL et contrats requis.

## 2. Spécification fonctionnelle de l'agenda et de l'eCRF

### 2.1 Rôles et permissions

| Rôle | Droits | Contraintes |
| --- | --- | --- |
| Participante | Saisir ses informations et son agenda ; une entrée peut être modifiée ≤ 72 h ; une saisie initiale tardive reste acceptée et marquée `tardive` ; se retirer | Ne voit ni classification, ni score, ni diagnostic ; ne peut pas modifier l'auto-déclaration verrouillée |
| Coordination / recherche | Inviter, relancer, suivre l'avancement, gérer les retraits | Accès aux coordonnées limité au strict nécessaire ; pas d'export identifiant vers l'analyse |
| Data manager | Contrôler la qualité, gérer les requêtes, exporter pseudonymisé | Pas de modification silencieuse : toute correction est tracée |
| DPO / RSSI / auditeur | Lire les journaux, vérifier les accès et les mesures de sécurité | Accès en lecture, tracé |
| Analyste / statisticien | Accéder aux exports pseudonymisés après gel | Ne reçoit jamais la table de contact |
| Développeur / prestataire | Maintenance technique encadrée | Contrat art. 28 RGPD, habilitations limitées, journalisation |

### 2.2 Parcours utilisateur

1. **Pré-criblage** *(après autorisations uniquement)* : information claire, critères d'éligibilité, source de recrutement, acceptation d'être recontactée ; aucune donnée de santé collectée avant le cadre autorisé.
2. **Inclusion (T0)** : information recherche et RGPD, recueil de la non-opposition, création de l'identifiant pseudonymisé, questionnaire initial (sociodémographie minimale, migraine et parcours antérieur, contraception/cycles, auto-déclaration Q1–Q5), aisance numérique. Durée cible : 10–15 min. **Verrouillage immédiat après validation.**
3. **Agenda quotidien** : de l'inclusion jusqu'à la veille des 4es règles. Saisie cible **< 2 min/jour**. Un cycle commence au J1 confirmé et se termine la veille du J1 suivant ; le 4e J1 arrête le suivi.
4. **Fin de chaque cycle (×3)** : confirmation du J1, recours aux soins, changement de traitement, arrêt de travail ou d'école, difficulté technique. Durée cible : 2 min.
5. **Fin d'étude (dans les 7 jours après la fin du 3e cycle)** : rappel rétrospectif, acceptabilité (0–10), utilité perçue, intention de poursuivre, commentaires libres sans données identifiantes. Durée cible : 8–10 min.
6. **Retrait / arrêt** : retrait possible à tout moment sans justification ; grossesse ou allaitement en cours : arrêt du suivi et conservation des données déjà recueillies selon le protocole et l'information validée par le CPP/DPO.

### 2.3 Champs et règles de l'agenda quotidien

| Domaine | Champ | Modalités / contrôle |
| --- | --- | --- |
| Date | Date du jour | Fuseau Europe/Paris ; pas de date future ; une saisie dans les 72 h est comptée « documentée » ; une saisie initiale au-delà de 72 h reste acceptée, conservée et marquée `tardive` (non comptée « documentée ») ; la modification d'une entrée est limitée à 72 h |
| Saignement | Statut | `aucun`, `spotting`, `léger`, `modéré`, `abondant` ; contrôle de cohérence avec « premier jour des règles » |
| Règles | Premier jour des règles (J1) | Case à cocher ou détection proposée puis confirmée ; un seul J1 par cycle ; le spotting isolé n'est pas J1 par défaut |
| Céphalée | Type | `aucune`, `céphalée non migraineuse`, `migraine` (ou question migraine oui/non + céphalée oui/non) ; pas de terme interprétatif |
| Migraine | Intensité maximale | 0–10 si migraine ; obligatoire si migraine = oui |
| Migraine | Aura | `oui`, `non`, `ne sait pas` |
| Migraine | Retentissement | `aucun`, `léger`, `modéré`, `arrêt des activités habituelles` |
| Traitements | Pris aujourd'hui | Cases : triptan, AINS, paracétamol, antiémétique, gépant, autre traitement aigu, traitement de fond ; nom facultatif court sans donnée identifiante |
| Recours | Consultation/urgence en lien avec migraine ou cycle | `oui`, `non` (facultatif) |
| Technique | Incident technique | Champ court facultatif, sans donnée identifiante |

**Contrôles de cohérence :** intensité/aura/retentissement conditionnels à migraine = oui ; borne 0–10 ; nombre de prises non négatif ; si « aucun » saignement, J1 impossible sans confirmation ; dates de cycle non chevauchantes ; un cycle dure 21–35 jours en principe, hors grossesse/arrêt ; signalement automatique des cycles anormalement longs ou courts pour revue par la coordination, sans modification automatique.

### 2.4 Rappels et relances

- Rappel quotidien à l'heure choisie par la participante (notification et/ou courriel ; SMS uniquement si accepté et cadre validé).
- Relance automatique à J+1 et J+2 pour un jour manquant.
- Après 3 jours consécutifs manquants : message non médical de relance, **2 tentatives maximum**, puis relance de fin de cycle.
- Aucun message ne contient de diagnostic, de conseil, de score ni de données de santé détaillées. Les préférences de rappel sont modifiables.

### 2.5 Exigences d'interface et d'accessibilité

- Web responsive (mobile, tablette, ordinateur), en français, lisible et accessible (contrastes, tailles, navigation clavier, compatibilité lecteur d'écran à vérifier).
- Affichage brut des réponses et de l'avancement ; historique des jours ; aucune publicité, aucun classement, aucune pression excessive.
- Export PDF/CSV brut des saisies pour la participante si prévu, sans interprétation.
- Version papier de l'information disponible sur demande (information RGPD électronique possible selon MR-003).
- Aucune donnée de santé dans les notifications push, courriels ou SMS.

## 3. Modèle de données et journalisation

| Entité | Clé | Contenu minimal | Séparation / accès |
| --- | --- | --- | --- |
| `contact` | `contact_id` | Nom, courriel, téléphone facultatif, préférences de contact, statut | Table séparée, accès coordination uniquement ; supprimée selon politique de conservation |
| `participant` | `study_id` non signifiant | Segment d'étude, statut, dates d'inclusion/sortie, canal de recrutement, variables T0 | Base de recherche pseudonymisée ; pas de nom, prénom, adresse postale ni date de naissance complète |
| `auto_declaration` | `study_id` | Q1–Q5, date/heure de validation, empreinte de verrouillage | Lecture seule après verrouillage |
| `cycle` | `study_id`, `cycle_no` | Dates de début/fin, J1 confirmé, statut du cycle, complétude | Calculé et contrôlé |
| `daily_entry` | `study_id`, `date` | Champs du §2.3, horodatage de saisie, date de dernière modification, drapeau `tardive` (> 72 h) | Une entrée par jour ; corrections tracées |
| `cycle_end` | `study_id`, `cycle_no` | Confirmation J1, recours, traitement, arrêt, difficulté | Questionnaire fin de cycle |
| `study_end` | `study_id` | Rappel rétrospectif, acceptabilité, utilité, intention, commentaires | Commentaires examinés pour suppression des données identifiantes |
| `technical_log` | `study_id` (si applicable) | Événements techniques, disponibilité, incidents, relances | Journal d'audit ; pas de données de santé inutiles |

**Traçabilité :** horodatage de création et de modification, auteur (rôle), valeur avant/après pour les corrections de données, journal d'audit non modifiable par les utilisateurs, export des journaux pour audit. Les exports d'analyse contiennent uniquement `study_id` et variables pseudonymisées.

## 4. Sécurité, conformité et exploitation

- Authentification : comptes professionnels avec MFA ; comptes participantes protégés (lien sécurisé ou code à usage limité, politique de mot de passe à valider par le RSSI) ; verrouillage après tentatives.
- Chiffrement en transit (TLS) et au repos ; aucune donnée sensible dans les URL ou les journaux applicatifs.
- Sauvegardes régulières, chiffrées, test de restauration documenté ; plan de continuité et procédure d'incident ; registre des incidents.
- Gestion des habilitations, revue périodique des accès, séparation des environnements de développement et de production, interdiction des données réelles en recette.
- Hébergement HDS ou SI de recherche dédié, stockage exclusivement UE/EEE, contrat sous-traitant art. 28 RGPD, engagements de sécurité, notification d'incident, restitution/suppression en fin de contrat.
- Disponibilité cible ≥ 99 % ; temps de saisie médian < 2 min ; incidents graves = 0.
- Conservation : conformément à MR-003 2026 et à la décision du DPO (base active jusqu'à deux ans après la dernière publication ou la signature du rapport final en l'absence de publication, puis archivage réglementaire).
- AIPD, registre, grille MR-003 et information RGPD validés par le DPO avant mise en œuvre.

## 5. Scénarios de recette sur données fictives (non exécutés)

À exécuter uniquement dans un environnement de test avec des identifiants fictifs, après validation du cahier des charges. Aucune donnée de participante réelle.

| Réf. | Scénario | Résultat attendu |
| --- | --- | --- |
| T01 | Valider l'auto-déclaration puis tenter de la modifier | Modification refusée ; version initiale conservée |
| T02 | Saisir un jour 73 h après la date concernée | Entrée conservée, marquée `tardive`, non comptée « documentée » dans l'analyse principale |
| T03 | Aucune saisie un jour donné | Jour manquant, non imputé « sans migraine » |
| T04 | J1 confirmé au 10 du mois | Fenêtre = 8, 9, 10, 11, 12 (J−2 à J+3, 5 jours) |
| T05 | 2 cycles positifs sur 3, fenêtre complète | Classe « migraine menstruelle » |
| T06 | 2 cycles positifs sur 3, ≥ 80 % hors fenêtre documentés, aucun jour de migraine hors fenêtre | Sous-type PMM ; si jour hors fenêtre → MRM ; si hors fenêtre insuffisant → sous-type indéterminé |
| T07 | 2 cycles évaluables : 2/2 positifs / 2/2 négatifs / 1 positif et 1 négatif | Classable menstruelle / non menstruelle / non classable |
| T08 | Q1 = `ne sait pas` | Décrit séparément ; testé en sensibilité avec `non` puis `oui` ; exclu de l'analyse principale |
| T09 | Grossesse signalée | Suivi arrêté ; données antérieures conservées selon le protocole et l'information |
| T10 | Retrait de participation | Accusé et date enregistrés ; sort des données conforme à l'information validée |
| T11 | Export pour analyse | Contient `study_id` et variables pseudonymisées ; ne contient ni nom, ni courriel, ni téléphone |
| T12 | Correction d'une donnée par le data manager | Valeur antérieure, nouvelle valeur, auteur, date/heure inscrits dans le journal d'audit |
| T13 | Affichage participant | Aucun diagnostic, score, classification, alerte ou conseil |
| T14 | Trois jours manquants consécutifs | Maximum 2 messages de relance non médicaux, puis relance de fin de cycle |
| T15 | Accident de connexion ou de données | Procédure d'incident déclenchée, journalisée, sans perte silencieuse de données |

## 6. Spécification du plan d'analyse statistique (SAP v0.1)

### 6.1 Objectifs et principes

- Étude descriptive et exploratoire ; **aucun test d'hypothèse principal, aucun calcul de puissance** pour la concordance.
- Objectif principal : faisabilité et acceptabilité. Objectif secondaire principal : concordance auto-déclaration binaire vs classification ICHD-3 par agenda. Objectifs secondaires : parcours de soins, paramètres de variance pour une future étude, sous-groupes descriptifs.
- Analyses en aveugle de l'auto-déclaration initiale : la classification par agenda est produite par programme sans utiliser Q1–Q5.
- SAP daté et gelé avant le gel des données ; scripts versionnés et archivés ; toute modification après gel est documentée en avenant.

### 6.2 Populations d'analyse

| Population | Définition | Usage |
| --- | --- | --- |
| Toutes les incluses | Toutes les participantes ayant validé l'auto-déclaration et l'inclusion | Flux de recrutement, rétention, abandons, sécurité |
| Retenues | 3 cycles complets (jusqu'à la veille des 4es règles) + questionnaire final | Complétude, classabilité, parcours, acceptabilité |
| Population de concordance principale | Auto-déclaration binaire disponible (Q1 `oui`/`non` ; `ne sait pas` à part) **et** agenda classable | Tableau 2 × 2, accord, κ, PABAK/AC1, Se/Sp/VPP/VPN |
| Sensibilité | Selon scénarios de données manquantes, `ne sait pas`, cycles partiels | Robustesse ; jamais en analyse principale |

### 6.3 Critères de faisabilité (définitions et seuils)

*Le tableau canonique et les règles de décision font foi dans `NOTE_CONCEPT_ETUDE_FAISABILITE_3_CYCLES.md` §6.1 et §6.4 ; le tableau ci-dessous en est un rappel opérationnel pour le SAP, sans divergence admise.*

| Critère | Numérateur / dénominateur | Seuil go |
| --- | --- | --- |
| Recrutement | Incluses / pré-criblées / éligibles ; motifs et sources | ≥ 100 incluses (cible 150) en ≤ 5 mois ; ≥ 50 à 3 mois |
| Rétention | Retenues / incluses | ≥ 80 % |
| Complétude quotidienne | Jours documentés ≤ 72 h / jours attendus chez les retenues | ≥ 80 % |
| Classabilité ICHD-3 | Retenues avec ≥ 2 cycles évaluables et classables / retenues | ≥ 75 % |
| Parcours de soins | Champs clés complétés / retenues | ≥ 80 % |
| Acceptabilité/technique | Temps quotidien médian < 2 min ; ≥ 80 % notent ≥ 7/10 ; disponibilité ≥ 99 % ; incidents graves = 0 | Tous les seuils |

Règles de décision : §6.4 de la note concept (go, go avec ajustements, no-go/refonte, prolongation 4 semaines maximum par avenant si 80–99 incluses à 5 mois). Ces seuils ont une valeur pragmatique de faisabilité, pas de critère statistique.

### 6.4 Concordance primaire

- Classement agenda : **migraine menstruelle** = ≥ 2 cycles sur 3 positifs dans la fenêtre J−2 à J+3 (PMM, MRM ou sous-type indéterminé selon documentation hors fenêtre) ; **migraine non menstruelle** = < 2 cycles sur 3 positifs. Règles détaillées et cas limites : annexe B de la note concept et `MANUEL_CLASSIFICATION_ICHD-3_3_CYCLES.md`, qui font foi.
- Tableau de contingence 2 × 2 ; accord brut ; κ de Cohen avec IC 95 % bootstrap (1 000 rééchantillonnages) ; PABAK et Gwet AC1 ; sensibilité, spécificité, VPP, VPN avec IC 95 % exacts (Clopper-Pearson) ou bootstrap.
- `ne sait pas` décrit séparément ; en sensibilité classé avec `non` puis avec `oui`.
- Non classables exclus de l'analyse principale, comptés dans le flux et décrits.

### 6.5 Analyses secondaires et exploratoires

- Concordances secondaires : Q2 (nombre de cycles sur 10) vs nombre de cycles positifs sur 3 (corrélation de rang, accord catégoriel) ; rappel final des jours de migraine dans la fenêtre vs total observé (Bland-Altman descriptif, différence médiane) ; durée habituelle du cycle vs médiane observée ; diagnostic rapporté de migraine menstruelle vs classification.
- Jours de migraine dans la fenêtre par cycle et par participante (moyenne, médiane, dispersion, proportion de cycles positifs, jours de traitement aigu) ; ICC ou corrélation inter-cycles ; variance inter- et intra-participante.
- Parcours de soins : fréquences, médianes, retard diagnostique, recours, traitements, contraception, retentissement ; analyse descriptive, pas d'ajustement causal.
- Sous-groupes exploratoires : avec/sans aura, contraception hormonale stable, migraine chronique ou risque d'abus médicamenteux (sensibilité), source de recrutement.
- Acceptabilité : temps de saisie, facilité 0–10, incidents, intention de poursuivre, motifs de retrait.

### 6.6 Données manquantes et sensibilité

- Pas d'imputation multiple pour les critères principaux de faisabilité ; pas d'imputation des jours manquants « sans migraine » en analyse principale.
- Analyse principale de concordance sur cas disponibles ; scénarios de sensibilité : jours manquants « sans migraine », participantes perdues de vue maintenues au dénominateur, cycles avec 4 jours sur 5 documentés, `ne sait pas` classé avec `non` puis `oui`.
- Motifs d'abandon et de données manquantes décrits et comparés aux profils des retenues.

### 6.7 Sorties et gouvernance

- Tableaux types : T1 flux de participantes (PRISMA-like) ; T2 caractéristiques initiales ; T3 faisabilité vs seuils ; T4 tableau 2 × 2 et indices de concordance ; T5 analyses de sensibilité ; T6 cycles et jours de migraine ; T7 parcours de soins ; T8 acceptabilité, incidents et données manquantes.
- Revue de qualité des données avant analyse : cycles anormaux, J1 incohérents, fenêtres incomplètes, doublons, dates futures ; décisions consignées dans un journal.
- Revue de recrutement à 2 et 3 mois ; rapport au comité scientifique ; comité scientifique à voix délibérative sur tout amendement au protocole ou au SAP.
- Rapport final : résultats complets, y compris négatifs, écarts au protocole, limites, disponibilité des scripts ; données pseudonymisées partagées seulement selon cadre validé.

## 7. Points à trancher avant gel

1. Langage et environnement des scripts (R, Python ou SAS) et validation des programmes ; modèle exact des tableaux.
2. Définition opérationnelle de la fenêtre évaluable en cas de cycle court/long, de saignement prolongé ou de spotting ; revue manuelle en aveugle.
3. Traitement des cycles sous contraception hormonale et des changements de contraception ; exclusion ou analyse de sensibilité.
4. Politique de relance et de sortie après 3 cycles ; contenu exact des messages non médicaux.
5. Durée précise de conservation et procédure de purge ; politique de sauvegarde et de journalisation validée par le RSSI.
6. Accès aux données et modalités de partage ; authorship et plan de publication validés par le comité scientifique.
