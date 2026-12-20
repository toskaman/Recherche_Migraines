<p align="right"><a href="README.fr.md"><kbd>🇫🇷 Français</kbd></a></p>

# Recherche_Migraines

**Working documents — migraine (France), main focus: menstrual migraine**

Last updated: 20 December 2026

## Purpose

This repository collects the working documentation of a French research project on migraine, with a main focus on menstrual migraine. It prepares a pilot observational feasibility study over 3 cycles (Project 1): to measure agreement between self-report and the ICHD-3 classification obtained from a daily electronic diary, to describe the care pathway and to assess the feasibility of this diary. The repository also contains a living systematic review, a literature watch and project management, regulatory qualification and funding documents.

## Status

**Project not launched** as of 20 December 2026. The documents are working versions, not validated and not submitted. No sponsor, partner, funding or regulatory opinion has been secured. No contact, recruitment, application filing, testing on real data or collection has been carried out. This repository is neither a validated protocol, nor medical advice, nor regulatory authorisation.

## File structure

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
├── ... (45 files in total at the root of Recherche_Migraines/, including the 15 above)
├── figures/          # 4 PNG figures
└── research_swarm/   # Python watch tool, tests and bibliographic database
```

- **Key files**: `FILE_LECTURE_PRIORISEE.md` and `.csv` (reading queue), `PAQUET_PREPARATION_2027.md` (index of actions and deliverables), `MEMOIRE_RECHERCHE_LIENS.md` (sources already checked).
- **Content**: migraine research (state of the art, deep research, complementary research, internet search campaign, broad all-topic search), Project 1 concept note and protocol, annexes (diary and analysis plan, ICHD-3 classification, data management, data protection impact assessment, information sheet), living systematic review, watch, project management (including the integrated schedule and the risk register of Project 1), regulatory qualification and funding.
- **Watch tool**: see `Recherche_Migraines/research_swarm/README.md`. By default it searches menstrual migraine, the scope of the living systematic review; the `--perimetre migraine` option searches all migraine topics, not only cycle-related ones. The results of the 20 December 2026 broad search are in `RECHERCHE_MIGRAINE_TOUS_SUJETS_2026-12-20.md`.

## Licence and reuse

No open-source licence is granted at this stage; all rights reserved. Unless otherwise stated, the documents are working documents of the repository owner (`toskaman`). Any reproduction, adaptation, reuse or redistribution, in whole or in part, requires prior written agreement. Citations, publications and third-party data mentioned keep their own rights and licences. For a request, open an issue in the repository.

## Health data

This repository contains **no individual health data**: no patient record, no survey response, no identifying or pseudonymised data, no clinical dataset. Figures and charts come from scientific publications or aggregated public statistics (for example Open Medic). The `research_swarm/data/swarm.sqlite` database is a bibliographic watch database, not a participant database. No participant has been recruited and no study data has been collected. Do not post any health data in issues, pull requests or comments.
