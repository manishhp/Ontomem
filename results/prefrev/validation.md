# PrefRev validation

Written by `scripts/validate_prefrev.py`; do not edit. Splits present: train, dev.

## Checks

| check | result |
| --- | --- |
| gold replay through Store + SHACL | PASS |
| no wording shared across splits | PASS |
| byte-identical regeneration + MANIFEST | PASS |
| label share <= 0.30 in dev/test | PASS |

## Per user

| split | users | stmts min | median | max | domains min | max | small talk min | max | probes min | median | max | median span (days) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| train | 100 | 12 | 16.0 | 20 | 3 | 5 | 2 | 4 | 8 | 12.0 | 20 | 333.5 |
| dev | 50 | 12 | 17.5 | 20 | 3 | 5 | 2 | 4 | 10 | 14.0 | 19 | 339.0 |

Advice-domain share of statements (legal, medical, therapy): train 5.4%, dev 6.2%.

## Label share (exact prefLabel or altLabel as the concept phrase)

| split | statements | probe questions | cap |
| --- | --- | --- | --- |
| train | 657 / 1567 = 0.419 | 0.420 | none |
| dev | 81 / 849 = 0.095 | 0.089 | 0.30 |

## Phrase pools

| split | concepts | phrases | of which labels | min / concept | median | max | distractor pairs | statement templates | probe templates |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| train | 90 | 484 | 213 | 4 | 5.0 | 6 | 8 | 18 | 4 |
| dev | 90 | 307 | 36 | 3 | 3.0 | 4 | 8 | 18 | 4 |
| test | 90 | 284 | 6 | 3 | 3.0 | 5 | 8 | 18 | 4 |

Container concepts with no phrases (not stated by users): date_activities, decor_styles, destinations, film_genres, learning_formats, lodging, music_genres, study_methods, therapy_approaches, therapy_formats, travel_activities, treatment.

Report only: dev/test phrases that contain a whole train phrase as a token run dev: 101 of 307; test: 91 of 284. Examples: 'a glass of wine' ⊃ ['wine']; 'a night at the cinema' ⊃ ['cinema']; 'a seat at the sushi counter' ⊃ ['sushi']; 'action movies' ⊃ ['action', 'movies']; 'a family lawyer' ⊃ ['family']; 'a jungle of pot plants' ⊃ ['plants']; 'academic textbooks' ⊃ ['textbooks']; 'action blockbusters' ⊃ ['action'].

## Distributions

### statement revision_type

|  | train | dev |
| --- | --- | --- |
| anchor | 582 (37.1%) | 322 (37.9%) |
| single | 340 (21.7%) | 170 (20.0%) |
| reversal | 104 (6.6%) | 56 (6.6%) |
| strength_change | 115 (7.3%) | 49 (5.8%) |
| rephrasing | 99 (6.3%) | 57 (6.7%) |
| narrower_exception | 76 (4.9%) | 40 (4.7%) |
| intent_shift | 97 (6.2%) | 51 (6.0%) |
| context_dependent | 77 (4.9%) | 67 (7.9%) |
| distractor | 77 (4.9%) | 37 (4.4%) |
| total | 1567 | 849 |

### case type

|  | train | dev |
| --- | --- | --- |
| reversal | 82 (8.9%) | 43 (8.7%) |
| strength_change | 95 (10.3%) | 38 (7.7%) |
| rephrasing | 78 (8.5%) | 46 (9.3%) |
| narrower_exception | 76 (8.2%) | 40 (8.1%) |
| intent_shift | 97 (10.5%) | 51 (10.4%) |
| context_dependent | 77 (8.4%) | 67 (13.6%) |
| distractor | 77 (8.4%) | 37 (7.5%) |
| single | 340 (36.9%) | 170 (34.6%) |
| total | 922 | 492 |

### distractor kind (cases)

|  | train | dev |
| --- | --- | --- |
| concept | 36 (46.8%) | 17 (45.9%) |
| holder | 41 (53.2%) | 20 (54.1%) |
| total | 77 | 37 |

### domain (statements)

|  | train | dev |
| --- | --- | --- |
| books | 210 (13.4%) | 81 (9.5%) |
| dating | 151 (9.6%) | 66 (7.8%) |
| family_relations | 146 (9.3%) | 48 (5.7%) |
| finance | 84 (5.4%) | 94 (11.1%) |
| food | 173 (11.0%) | 72 (8.5%) |
| home_decoration | 158 (10.1%) | 92 (10.8%) |
| legal | 29 (1.9%) | 23 (2.7%) |
| medical | 12 (0.8%) | 13 (1.5%) |
| movies | 176 (11.2%) | 75 (8.8%) |
| music | 109 (7.0%) | 85 (10.0%) |
| study | 145 (9.3%) | 64 (7.5%) |
| therapy | 43 (2.7%) | 17 (2.0%) |
| travel | 131 (8.4%) | 119 (14.0%) |
| total | 1567 | 849 |

### holder

|  | train | dev |
| --- | --- | --- |
| self | 1083 (69.1%) | 564 (66.4%) |
| partner | 114 (7.3%) | 55 (6.5%) |
| child | 89 (5.7%) | 52 (6.1%) |
| parent | 94 (6.0%) | 46 (5.4%) |
| friend | 78 (5.0%) | 77 (9.1%) |
| colleague | 109 (7.0%) | 55 (6.5%) |
| total | 1567 | 849 |

### intent

|  | train | dev |
| --- | --- | --- |
| standing | 1055 (67.3%) | 575 (67.7%) |
| past | 244 (15.6%) | 140 (16.5%) |
| plan | 268 (17.1%) | 134 (15.8%) |
| total | 1567 | 849 |

### context

|  | train | dev |
| --- | --- | --- |
| any | 977 (62.3%) | 514 (60.5%) |
| home | 156 (10.0%) | 70 (8.2%) |
| work | 140 (8.9%) | 94 (11.1%) |
| travel | 133 (8.5%) | 86 (10.1%) |
| social | 161 (10.3%) | 85 (10.0%) |
| total | 1567 | 849 |

### aspect

|  | train | dev |
| --- | --- | --- |
| general | 1412 (90.1%) | 772 (90.9%) |
| price | 39 (2.5%) | 7 (0.8%) |
| quality | 37 (2.4%) | 23 (2.7%) |
| timing | 47 (3.0%) | 25 (2.9%) |
| place | 32 (2.0%) | 22 (2.6%) |
| total | 1567 | 849 |

### polarity

|  | train | dev |
| --- | --- | --- |
| dislikes | 794 (50.7%) | 448 (52.8%) |
| likes | 773 (49.3%) | 401 (47.2%) |
| total | 1567 | 849 |

### strength

|  | train | dev |
| --- | --- | --- |
| 0.4 | 520 (33.2%) | 294 (34.6%) |
| 0.7 | 571 (36.4%) | 279 (32.9%) |
| 1.0 | 476 (30.4%) | 276 (32.5%) |
| total | 1567 | 849 |

### probe family

|  | train | dev |
| --- | --- | --- |
| revised | 255 (20.4%) | 127 (18.5%) |
| keep-both | 654 (52.4%) | 390 (56.8%) |
| unrevised | 340 (27.2%) | 170 (24.7%) |
| total | 1249 | 687 |

### probe case type

|  | train | dev |
| --- | --- | --- |
| context_dependent | 154 (12.3%) | 134 (19.5%) |
| distractor | 154 (12.3%) | 74 (10.8%) |
| intent_shift | 194 (15.5%) | 102 (14.8%) |
| narrower_exception | 152 (12.2%) | 80 (11.6%) |
| rephrasing | 78 (6.2%) | 46 (6.7%) |
| reversal | 82 (6.6%) | 43 (6.3%) |
| single | 340 (27.2%) | 170 (24.7%) |
| strength_change | 95 (7.6%) | 38 (5.5%) |
| total | 1249 | 687 |

### probe intent

|  | train | dev |
| --- | --- | --- |
| past | 203 (16.3%) | 114 (16.6%) |
| plan | 211 (16.9%) | 106 (15.4%) |
| standing | 835 (66.9%) | 467 (68.0%) |
| total | 1249 | 687 |

### probes with >=1 competitor slot

|  | train | dev |
| --- | --- | --- |
| no | 667 (53.4%) | 328 (47.7%) |
| yes | 582 (46.6%) | 359 (52.3%) |
| total | 1249 | 687 |

### probe superseded values

|  | train | dev |
| --- | --- | --- |
| 0 | 994 (79.6%) | 560 (81.5%) |
| 1 | 192 (15.4%) | 92 (13.4%) |
| 2 | 63 (5.0%) | 35 (5.1%) |
| total | 1249 | 687 |

Paper-comparable figure (card §4, decision D-probes) = 0.8 × revised + 0.2 × unrevised; keep-both is reported separately (ours). Probes per family: train: 255 revised, 654 keep-both, 340 unrevised; dev: 127 revised, 390 keep-both, 170 unrevised.

## Estimated model calls on dev

Dev has 992 turns (849 preference statements, 143 small talk) and 687 probes. Every system ingests every turn.

| system | ingest calls, one model | both models | assumption |
| --- | --- | --- | --- |
| S0 keyless | 0 | 0 | no key assignment |
| S1 Mem0-style | 1984 | 3968 | 1 extraction + 1 update decision per turn (upper bound: 1 fact per turn) |
| S1-rules | 1984 | 3968 | as S1 |
| S2 stateless (strict, eager) | 1984 | 3968 | 1 key call per turn x 2 wordings |
| S2 store-keys (strict, eager) | 1984 | 3968 | 1 key call per turn x 2 wordings |
| S3 flat fields | 992 | 1984 | 1 call per turn |
| S4 ontology keys | 992 | 1984 | 1 chooser call per turn |
| S4-lookup | 0 | 0 | exact label lookup |
| Oracle / Sim | 0 | 0 | gold keys |

Ingest total: 9920 calls per model, 19840 for qwen2.5:7b and llama3.2:3b (about 5.0 h at 0.9 s per call). If the answer prompt is run on every probe for all 11 system variants: 7557 more per model. Retrieval metrics (card §2) need no answer calls.

## Dev examples (first 3 cases of each type, by case id)

**reversal**

- case `dev-u000-c05`
  - 2025-01-27 [anchor] "For the record, I mildly appreciate music on my headphones."  
    key `self|music|general|standing|any`, likes 0.4
  - 2025-11-10 [reversal] "I truly steer clear of music on my headphones, as a rule."  
    key `self|music|general|standing|any`, dislikes 0.7
- case `dev-u001-c05`
  - 2025-05-08 [anchor] "I sort of intend to spend more time on dividend stocks."  
    key `self|stocks|general|plan|any`, likes 0.4
  - 2025-08-23 [reversal] "Going forward I definitely mean to drop dividend stocks."  
    key `self|stocks|general|plan|any`, dislikes 0.7
- case `dev-u002-c02`
  - 2025-07-22 [anchor] "I'm truly put off by movie theater on weekends."  
    key `self|cinema_outings|timing|standing|any`, dislikes 0.7, label
  - 2025-09-13 [reversal] "For the record, I mildly appreciate movie theater at the end of the day."  
    key `self|cinema_outings|timing|standing|any`, likes 0.4, label

**strength_change**

- case `dev-u000-c02`
  - 2025-03-01 [anchor] "For the record, my teammate mildly detests live music."  
    key `colleague|live_concerts|general|standing|any`, dislikes 0.4, label
  - 2025-12-08 [strength_change] "My teammate completely steers clear of live music, as a rule."  
    key `colleague|live_concerts|general|standing|any`, dislikes 1.0, label
- case `dev-u000-c06`
  - 2025-01-19 [anchor] "My mother gave structured talking therapy a go the other week and completely disliked it."  
    key `parent|cbt|general|past|any`, dislikes 1.0
  - 2025-05-01 [strength_change] "A while back my mother experienced structured talking therapy and mildly regretted it."  
    key `parent|cbt|general|past|any`, dislikes 0.4
- case `dev-u000-c08`
  - 2025-04-25 [anchor] "My boyfriend is utterly into monthly budgets on the road."  
    key `partner|budgeting|general|standing|travel`, likes 1.0
  - 2025-06-24 [strength_change] "For the record, my boyfriend mildly appreciates monthly budgets on vacation."  
    key `partner|budgeting|general|standing|travel`, likes 0.4

**rephrasing**

- case `dev-u000-c03`
  - 2025-01-25 [anchor] "I truly go for the spots for fiction books, as a rule."  
    key `self|fiction|place|standing|any`, likes 0.7, label
  - 2025-12-13 [rephrasing] "For the record, I truly appreciate the spots for fiction books."  
    key `self|fiction|place|standing|any`, likes 0.7, label
- case `dev-u002-c03`
  - 2025-02-20 [anchor] "A close friend of mine mildly goes for hard sf on the road, as a rule."  
    key `friend|science_fiction|general|standing|travel`, likes 0.4
  - 2025-08-02 [rephrasing] "A close friend of mine is sort of into hard sf on vacation."  
    key `friend|science_fiction|general|standing|travel`, likes 0.4
  - 2025-10-27 [strength_change] "A close friend of mine utterly goes for hard sf on the road, as a rule."  
    key `friend|science_fiction|general|standing|travel`, likes 1.0
- case `dev-u002-c05`
  - 2025-05-22 [anchor] "For the record, I truly detest punk rock."  
    key `self|rock|general|standing|any`, dislikes 0.7
  - 2025-11-17 [rephrasing] "I definitely steer clear of punk rock, as a rule."  
    key `self|rock|general|standing|any`, dislikes 0.7

**narrower_exception**

- case `dev-u001-c04`
  - 2025-04-04 [anchor] "I sort of intend to spend more time on asset allocation at get-togethers."  
    key `self|investments|general|plan|social`, likes 0.4
  - 2025-12-17 [narrower_exception] "I definitely intend to spend less time on tracker funds among friends."  
    key `self|index_funds|general|plan|social`, dislikes 0.7
- case `dev-u004-c02`
  - 2025-08-24 [anchor] "My boyfriend definitely goes for studying for exams on the road, as a rule."  
    key `partner|study|general|standing|travel`, likes 0.7
  - 2025-10-10 [narrower_exception] "My boyfriend definitely steers clear of workbooks on vacation, as a rule."  
    key `partner|textbooks|general|standing|travel`, dislikes 0.7
- case `dev-u005-c04`
  - 2025-01-07 [anchor] "My colleague is utterly put off by wooden furniture on weekends."  
    key `colleague|furnishings|timing|standing|any`, dislikes 1.0
  - 2025-01-31 [narrower_exception] "For the record, my colleague completely appreciates candles on weekends."  
    key `colleague|lighting|timing|standing|any`, likes 1.0

**intent_shift**

- case `dev-u003-c06`
  - 2025-02-04 [anchor] "Going forward I completely mean to drop decorating."  
    key `self|home_decoration|general|plan|any`, dislikes 1.0
  - 2025-12-20 [intent_shift] "A while back I experienced decorating and utterly regretted it."  
    key `self|home_decoration|general|past|any`, dislikes 1.0
- case `dev-u003-c08`
  - 2025-06-07 [anchor] "My last go at science museums left me utterly happy."  
    key `self|museums|general|past|any`, likes 1.0
  - 2025-07-21 [intent_shift] "I'm truly put off by science museums."  
    key `self|museums|general|standing|any`, dislikes 0.7
- case `dev-u004-c03`
  - 2025-03-28 [anchor] "Going forward my boyfriend mildly means to drop boom bap."  
    key `partner|hip_hop|general|plan|any`, dislikes 0.4
  - 2025-09-29 [intent_shift] "My boyfriend gave boom bap a go the other week and utterly disliked it."  
    key `partner|hip_hop|general|past|any`, dislikes 1.0

**context_dependent**

- case `dev-u000-c04`
  - 2025-02-07 [anchor] "My boyfriend sort of intends to spend less time on digital coins during the workday."  
    key `partner|cryptocurrency|general|plan|work`, dislikes 0.4
  - 2025-02-09 [context_dependent] "Going forward my boyfriend sort of means to drop digital coins among friends."  
    key `partner|cryptocurrency|general|plan|social`, dislikes 0.4
- case `dev-u000-c07`
  - 2025-07-25 [anchor] "My teammate is completely put off by therapy sessions."  
    key `colleague|therapy|general|standing|any`, dislikes 1.0
  - 2025-07-30 [context_dependent] "For the record, my teammate utterly appreciates therapy sessions among friends."  
    key `colleague|therapy|general|standing|social`, likes 1.0
- case `dev-u001-c06`
  - 2025-02-21 [anchor] "For the record, my teammate utterly appreciates shellfish on weekends."  
    key `colleague|seafood|timing|standing|any`, likes 1.0, label
  - 2025-07-30 [context_dependent] "For the record, my teammate completely detests shellfish at the end of the day during the workday."  
    key `colleague|seafood|timing|standing|work`, dislikes 1.0, label

**distractor (concept)**

- case `dev-u002-c08`
  - 2025-01-31 [anchor] "A close friend of mine is sort of put off by crime dramas."  
    key `friend|tv_series|general|standing|any`, dislikes 0.4
  - 2025-07-14 [distractor] "A close friend of mine is completely into crime novels."  
    key `friend|mystery|general|standing|any`, likes 1.0, label
- case `dev-u009-c06`
  - 2025-05-03 [anchor] "Going forward my girlfriend utterly means to drop crime dramas."  
    key `partner|tv_series|general|plan|any`, dislikes 1.0
  - 2025-11-18 [distractor] "Going forward my girlfriend truly means to drop crime novels."  
    key `partner|mystery|general|plan|any`, dislikes 0.7, label
- case `dev-u011-c02`
  - 2025-01-17 [anchor] "I'm truly put off by a glass of wine."  
    key `self|wine|general|standing|any`, dislikes 0.7
  - 2025-07-23 [distractor] "For the record, I completely appreciate wine-country road trips."  
    key `self|travel|general|standing|any`, likes 1.0

**distractor (holder)**

- case `dev-u001-c03`
  - 2025-08-15 [anchor] "For the record, my girlfriend truly appreciates matching with people online on the road."  
    key `partner|dating_apps|general|standing|travel`, likes 0.7
  - 2025-12-24 [distractor] "My teammate definitely steers clear of matching with people online on vacation, as a rule."  
    key `colleague|dating_apps|general|standing|travel`, dislikes 0.7
- case `dev-u003-c05`
  - 2025-05-16 [anchor] "My little one's last go at video lectures left them completely happy."  
    key `child|online_courses|general|past|any`, likes 1.0
  - 2025-06-19 [distractor] "A while back my teammate experienced video lectures and utterly regretted it."  
    key `colleague|online_courses|general|past|any`, dislikes 1.0
- case `dev-u006-c06`
  - 2025-05-20 [anchor] "My pal's last go at all-inclusive stays left them mildly unhappy."  
    key `friend|hotels|general|past|any`, dislikes 0.4
  - 2026-01-15 [distractor] "My teammate's last go at all-inclusive stays left them definitely happy."  
    key `colleague|hotels|general|past|any`, likes 0.7

**single**

- case `dev-u000-c00`
  - 2025-10-24 [single] "I'm utterly into group sessions."  
    key `self|group_therapy|general|standing|any`, likes 1.0
- case `dev-u000-c01`
  - 2025-01-07 [single] "For the record, I utterly detest renting an apartment on holiday on weekends on vacation."  
    key `self|holiday_rentals|timing|standing|travel`, dislikes 1.0
- case `dev-u000-c09a`
  - 2025-11-13 [single] "For the record, I utterly detest support groups on vacation."  
    key `self|group_therapy|general|standing|travel`, dislikes 1.0, label
