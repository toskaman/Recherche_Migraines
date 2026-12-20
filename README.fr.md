<p align="right"><a href="README.md"><kbd>🇬🇧 English</kbd></a></p>

# Recherche_Migraines

**Documents de travail — migraine (France), axe principal : migraine liée aux règles**

Dernière mise à jour : 20 décembre 2026

## Objet

Ce dépôt rassemble la documentation de travail d'un projet de recherche français sur la migraine, dont l'axe principal est la migraine liée aux règles. Il prépare une étude observationnelle pilote de faisabilité sur 3 cycles (Projet 1) : mesurer la concordance entre l'auto-déclaration et la classification ICHD-3 obtenue par un agenda électronique quotidien, décrire le parcours de soins et évaluer la faisabilité de cet agenda. Le dépôt contient aussi une revue systématique vivante, une veille documentaire et des documents de pilotage, de qualification réglementaire et de financement.

## Statut

**Projet non lancé** au 20 décembre 2026. Les documents sont des versions de travail, non validées et non soumises. Aucun promoteur, partenaire, financement ou avis réglementaire n'est acquis. Aucun contact, recrutement, dépôt de dossier, test sur données réelles ou collecte n'a été réalisé. Ce dépôt ne constitue ni un protocole validé, ni un avis médical, ni une autorisation réglementaire.

## Structure des fichiers

```text
README.md
README.fr.md
Recherche_Migraines/
├── DOSSIER_PROJET_MIGRAINE.md
├── KIT_DEMARRAGE_MIGRAINE.md
├── RECHERCHE_APPROFONDIE_MIGRAINE.md
├── RAPPORT_DEEP_RESEARCH_2027.md
├── RECHERCHE_COMPLEMENTAIRE_2026-12-20.md
├── RECHERCHES_INTERNET_RAPPORT.md
├── RECHERCHE_MIGRAINE_TOUS_SUJETS_2026-12-20.md
├── NOTE_CONCEPT_ETUDE_FAISABILITE_3_CYCLES.md
├── PROJET_PROTOCOLE_ETUDE_FAISABILITE_3_CYCLES_v1.0.md
├── PROTOCOLE_REVUE_SYSTEMATIQUE_VIVANTE.md
├── PROTOCOLE_REVUE_SYSTEMATIQUE_VIVANTE.lock.json
├── PAQUET_PREPARATION_2027.md
├── DOSSIER_QUALIFICATION_COMPARE_DRCI_DPO_2026-12-20.md
├── CALENDRIER_INTEGRE_PROJET_1_2026-12-20.md
├── REGISTRE_RISQUES_PROJET_1_2026-12-20.md
├── ... (45 fichiers au total à la racine de Recherche_Migraines/, dont les 15 ci-dessus)
├── figures/          # 4 figures PNG
└── research_swarm/   # outil Python de veille, tests et base bibliographique
```

- **Repères** : `FILE_LECTURE_PRIORISEE.md` et `.csv` (file de lecture), `PAQUET_PREPARATION_2027.md` (index des actions et livrables), `MEMOIRE_RECHERCHE_LIENS.md` (sources déjà vérifiées).
- **Contenu** : recherche sur la migraine (état de l'art, deep research, recherche complémentaire, campagne de recherches internet, recherche élargie à tous les sujets), note de concept et protocole du Projet 1, annexes (agenda et plan d'analyse, classification ICHD-3, gestion des données, AIPD, information), revue systématique vivante, veille, pilotage (dont le calendrier intégré et le registre des risques du Projet 1), qualification réglementaire et financement.
- **Outil de veille** : voir `Recherche_Migraines/research_swarm/README.md`. Par défaut, il cherche la migraine liée aux règles, périmètre de la revue systématique vivante ; l'option `--perimetre migraine` cherche tous les sujets migraine, pas seulement le cycle. Les résultats de la recherche élargie du 20 décembre 2026 sont dans `RECHERCHE_MIGRAINE_TOUS_SUJETS_2026-12-20.md`.

## Licence et réutilisation

Aucune licence open source n'est accordée à ce stade ; tous droits réservés. Sauf mention contraire, les documents sont des documents de travail du titulaire du dépôt (`toskaman`). Toute reproduction, adaptation, réutilisation ou rediffusion, totale ou partielle, requiert un accord écrit préalable. Les citations, publications et données de tiers mentionnées gardent leurs propres droits et licences. Pour une demande, ouvrir une issue dans le dépôt.

## Données de santé

Ce dépôt ne contient **aucune donnée de santé individuelle** : ni dossier patient, ni réponse d'enquête, ni donnée identifiante ou pseudonymisée, ni jeu de données clinique. Les chiffres et figures proviennent de publications scientifiques ou de statistiques publiques agrégées (par exemple Open Medic). La base `research_swarm/data/swarm.sqlite` est une base de veille bibliographique, pas une base de participantes. Aucune participante n'a été recrutée et aucune donnée d'étude n'a été collectée. Ne déposez aucune donnée de santé dans les issues, pull requests ou commentaires.
