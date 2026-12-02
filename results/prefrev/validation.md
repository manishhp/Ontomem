# PrefRev validation

Written by `scripts/validate_prefrev.py`; do not edit. Splits present: train, dev.

## Checks

| check | result |
| --- | --- |
| gold replay through Store + SHACL | PASS |
| no wording shared across splits | PASS |
| byte-identical regeneration + MANIFEST | PASS |
| label share <= 0.30 in dev/test | PASS |
| dev and test exact-label shares within 0.05 | PASS |

## Per user

| split | users | stmts min | median | max | domains min | max | small talk min | max | probes min | median | max | median span (days) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| train | 100 | 12 | 16.0 | 20 | 3 | 5 | 2 | 4 | 8 | 12.0 | 19 | 332.0 |
| dev | 50 | 12 | 17.5 | 20 | 3 | 5 | 2 | 4 | 7 | 14.0 | 19 | 333.0 |

Advice-domain share of statements (legal, medical, therapy): train 5.2%, dev 2.4%.

## Case mix by family

|  | train | dev |
| --- | --- | --- |
| same-key | 285 (30.8%) | 158 (31.5%) |
| keep-both | 299 (32.3%) | 157 (31.3%) |
| single | 342 (36.9%) | 187 (37.3%) |
| total | 926 | 502 |

## Concept phrase changed within a case

Revisions on the same concept as the statement before them; share whose concept phrase differs. Rephrasing: always. Reversal, strength change and the same-concept keep-both types (intent shift, context, holder distractor; the latter by our choice, so a phrase change does not signal a same-key revision): every other such revision of a user, from a seeded start, so half by design.

| revision type | train | dev |
| --- | --- | --- |
| reversal | 64/126 = 0.51 | 33/66 = 0.50 |
| strength_change | 53/110 = 0.48 | 28/58 = 0.48 |
| rephrasing | 106/106 = 1.00 | 66/66 = 1.00 |
| intent_shift | 41/72 = 0.57 | 22/41 = 0.54 |
| context_dependent | 39/85 = 0.46 | 20/38 = 0.53 |
| distractor (holder) | 17/40 = 0.42 | 10/16 = 0.62 |
| same-key total | 223/342 = 0.65 | 127/190 = 0.67 |

## Plausibility rules

Statements whose case draw was changed by each rule (lexicon [plausible]): aspect-plausible (aspect not plausible in the domain, or place for a concept without venues; redrawn), context-domain (context not plausible in the domain, redrawn), one-modifier (aspect and context both drawn: context set to any). A statement can count under more than one rule.

| rule | train | dev |
| --- | --- | --- |
| aspect-plausible | 23 / 1567 | 13 / 849 |
| context-domain | 203 / 1567 | 119 / 849 |
| one-modifier | 27 / 1567 | 11 / 849 |
| any rule | 251 / 1567 | 140 / 849 |

## Label share (exact prefLabel or altLabel as the concept phrase)

| split | statements | probe questions | cap |
| --- | --- | --- | --- |
| train | 404 / 1567 = 0.258 | 0.251 | none |
| dev | 132 / 849 = 0.155 | 0.202 | 0.30 |

Dev vs test exact-label share (pool-drawn statements; pair phrases excluded). The test split is not generated before pre-registration, so its statement share is the expectation for dev's concept mix under uniform phrase draws.

| measure | dev | test | gap |
| --- | --- | --- | --- |
| pool phrases | 0.196 | 0.205 | 0.010 |
| statements (dev actual, test expected) | 0.161 | 0.196 | 0.035 |
| statements (both expected for dev's concept mix) | 0.176 | 0.196 | 0.020 |

Exact label vs whole-word containment (any ontology prefLabel or altLabel, of any concept, appearing as a whole-word run inside the phrase; exact matches count as contained). Report only.

| phrases | n | exact label | contains a label |
| --- | --- | --- | --- |
| train pool + pair phrases | 379 | 0.240 | 0.699 |
| train statements | 1567 | 0.258 | 0.703 |
| dev pool + pair phrases | 355 | 0.183 | 0.721 |
| dev statements | 849 | 0.155 | 0.691 |
| test pool + pair phrases | 364 | 0.190 | 0.676 |

## Phrase pools

| split | concepts | phrases | of which labels | min / concept | median | max | distractor pairs | statement templates | probe templates |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| train | 89 | 358 | 91 | 4 | 4 | 5 | 21 | 18 | 4 |
| dev | 89 | 332 | 65 | 3 | 4 | 4 | 21 | 18 | 4 |
| test | 89 | 336 | 69 | 3 | 4 | 4 | 21 | 18 | 4 |

Container concepts with no phrases (not stated by users): date_activities, decor_styles, destinations, film_genres, learning_formats, lodging, music_genres, study_methods, therapy_approaches, therapy_formats, travel_activities, treatment, viewing.

AltLabels removed from the ontology in the lexicon review (member-naming or ambiguous) are listed in notebook.md (2026-12-02).

Report only: dev/test phrases that contain a whole train phrase as a token run dev: 134 of 332; test: 118 of 336. Examples: 'activities with the family' ⊃ ['the family']; 'app-based dating' ⊃ ['dating']; 'assigned textbooks' ⊃ ['textbooks']; 'beef dinners' ⊃ ['beef']; 'action movies' ⊃ ['movies']; 'any pasta' ⊃ ['pasta']; 'anything with meat' ⊃ ['meat']; 'beef recipes' ⊃ ['beef'].

## Distributions

### statement revision_type

|  | train | dev |
| --- | --- | --- |
| anchor | 584 (37.3%) | 315 (37.1%) |
| single | 342 (21.8%) | 187 (22.0%) |
| reversal | 126 (8.0%) | 66 (7.8%) |
| strength_change | 110 (7.0%) | 58 (6.8%) |
| rephrasing | 106 (6.8%) | 66 (7.8%) |
| narrower_exception | 72 (4.6%) | 41 (4.8%) |
| intent_shift | 72 (4.6%) | 41 (4.8%) |
| context_dependent | 85 (5.4%) | 38 (4.5%) |
| distractor | 70 (4.5%) | 37 (4.4%) |
| total | 1567 | 849 |

### case type

|  | train | dev |
| --- | --- | --- |
| reversal | 107 (11.6%) | 54 (10.8%) |
| strength_change | 89 (9.6%) | 51 (10.2%) |
| rephrasing | 89 (9.6%) | 53 (10.6%) |
| narrower_exception | 72 (7.8%) | 41 (8.2%) |
| intent_shift | 72 (7.8%) | 41 (8.2%) |
| context_dependent | 85 (9.2%) | 38 (7.6%) |
| distractor | 70 (7.6%) | 37 (7.4%) |
| single | 342 (36.9%) | 187 (37.3%) |
| total | 926 | 502 |

### distractor kind (cases)

|  | train | dev |
| --- | --- | --- |
| concept | 30 (42.9%) | 21 (56.8%) |
| holder | 40 (57.1%) | 16 (43.2%) |
| total | 70 | 37 |

### domain (statements)

|  | train | dev |
| --- | --- | --- |
| books | 154 (9.8%) | 89 (10.5%) |
| dating | 94 (6.0%) | 96 (11.3%) |
| family_relations | 152 (9.7%) | 88 (10.4%) |
| finance | 152 (9.7%) | 75 (8.8%) |
| food | 128 (8.2%) | 113 (13.3%) |
| home_decoration | 142 (9.1%) | 65 (7.7%) |
| legal | 19 (1.2%) | 6 (0.7%) |
| medical | 21 (1.3%) | 4 (0.5%) |
| movies | 180 (11.5%) | 89 (10.5%) |
| music | 161 (10.3%) | 59 (6.9%) |
| study | 148 (9.4%) | 58 (6.8%) |
| therapy | 41 (2.6%) | 10 (1.2%) |
| travel | 175 (11.2%) | 97 (11.4%) |
| total | 1567 | 849 |

### holder

|  | train | dev |
| --- | --- | --- |
| self | 1040 (66.4%) | 600 (70.7%) |
| partner | 106 (6.8%) | 48 (5.7%) |
| child | 111 (7.1%) | 52 (6.1%) |
| parent | 111 (7.1%) | 45 (5.3%) |
| friend | 111 (7.1%) | 53 (6.2%) |
| colleague | 88 (5.6%) | 51 (6.0%) |
| total | 1567 | 849 |

### intent

|  | train | dev |
| --- | --- | --- |
| standing | 1066 (68.0%) | 557 (65.6%) |
| past | 254 (16.2%) | 142 (16.7%) |
| plan | 247 (15.8%) | 150 (17.7%) |
| total | 1567 | 849 |

### context

|  | train | dev |
| --- | --- | --- |
| any | 1126 (71.9%) | 618 (72.8%) |
| home | 99 (6.3%) | 56 (6.6%) |
| work | 118 (7.5%) | 54 (6.4%) |
| travel | 104 (6.6%) | 67 (7.9%) |
| social | 120 (7.7%) | 54 (6.4%) |
| total | 1567 | 849 |

### aspect

|  | train | dev |
| --- | --- | --- |
| general | 1479 (94.4%) | 775 (91.3%) |
| price | 31 (2.0%) | 28 (3.3%) |
| quality | 23 (1.5%) | 23 (2.7%) |
| timing | 34 (2.2%) | 23 (2.7%) |
| place | 0 (0.0%) | 0 (0.0%) |
| total | 1567 | 849 |

### polarity

|  | train | dev |
| --- | --- | --- |
| dislikes | 778 (49.6%) | 438 (51.6%) |
| likes | 789 (50.4%) | 411 (48.4%) |
| total | 1567 | 849 |

### strength

|  | train | dev |
| --- | --- | --- |
| 0.4 | 544 (34.7%) | 276 (32.5%) |
| 0.7 | 507 (32.4%) | 297 (35.0%) |
| 1.0 | 516 (32.9%) | 276 (32.5%) |
| total | 1567 | 849 |

### probe family

|  | train | dev |
| --- | --- | --- |
| revised | 285 (23.3%) | 158 (24.0%) |
| keep-both | 598 (48.8%) | 314 (47.6%) |
| unrevised | 342 (27.9%) | 187 (28.4%) |
| total | 1225 | 659 |

### probe case type

|  | train | dev |
| --- | --- | --- |
| context_dependent | 170 (13.9%) | 76 (11.5%) |
| distractor | 140 (11.4%) | 74 (11.2%) |
| intent_shift | 144 (11.8%) | 82 (12.4%) |
| narrower_exception | 144 (11.8%) | 82 (12.4%) |
| rephrasing | 89 (7.3%) | 53 (8.0%) |
| reversal | 107 (8.7%) | 54 (8.2%) |
| single | 342 (27.9%) | 187 (28.4%) |
| strength_change | 89 (7.3%) | 51 (7.7%) |
| total | 1225 | 659 |

### probe intent

|  | train | dev |
| --- | --- | --- |
| past | 205 (16.7%) | 112 (17.0%) |
| plan | 207 (16.9%) | 114 (17.3%) |
| standing | 813 (66.4%) | 433 (65.7%) |
| total | 1225 | 659 |

### probes with >=1 competitor slot

|  | train | dev |
| --- | --- | --- |
| no | 650 (53.1%) | 353 (53.6%) |
| yes | 575 (46.9%) | 306 (46.4%) |
| total | 1225 | 659 |

### probe superseded values

|  | train | dev |
| --- | --- | --- |
| 0 | 940 (76.7%) | 501 (76.0%) |
| 1 | 228 (18.6%) | 126 (19.1%) |
| 2 | 57 (4.7%) | 32 (4.9%) |
| total | 1225 | 659 |

Paper-comparable figure (card §4, decision D-probes) = 0.8 × revised + 0.2 × unrevised; keep-both is reported separately (ours). Probes per family: train: 285 revised, 598 keep-both, 342 unrevised; dev: 158 revised, 314 keep-both, 187 unrevised.

## Estimated model calls on dev

Dev has 992 turns (849 preference statements, 143 small talk) and 659 probes. Every system ingests every turn.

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

Ingest total: 9920 calls per model, 19840 for qwen2.5:7b and llama3.2:3b (about 5.0 h at 0.9 s per call). If the answer prompt is run on every probe for all 11 system variants: 7249 more per model. Retrieval metrics (card §2) need no answer calls.

## Dev examples (first 3 cases of each type, by case id)

**reversal**

- case `dev-u000-c05`
  - 2025-11-14 [anchor] "I truly steer clear of budgeting money, as a rule."  
    key `self|budgeting|general|standing|any`, dislikes 0.7
  - 2025-12-09 [reversal] "For the record, I truly appreciate budgets."  
    key `self|budgeting|general|standing|any`, likes 0.7, label
- case `dev-u001-c03`
  - 2026-01-09 [anchor] "I'm definitely into seeing people on the road."  
    key `self|dating|general|standing|travel`, likes 0.7
  - 2026-01-10 [reversal] "For the record, I utterly detest seeing people on vacation."  
    key `self|dating|general|standing|travel`, dislikes 1.0
- case `dev-u001-c04`
  - 2025-10-04 [anchor] "I definitely steer clear of prices for short-term holiday rentals, as a rule."  
    key `self|holiday_rentals|price|standing|any`, dislikes 0.7
  - 2025-11-10 [reversal] "I'm utterly into prices for airbnb."  
    key `self|holiday_rentals|price|standing|any`, likes 1.0, label

**strength_change**

- case `dev-u000-c09`
  - 2025-06-13 [anchor] "For the record, I mildly appreciate time at the beach at the end of the day."  
    key `self|beach_holidays|timing|standing|any`, likes 0.4
  - 2025-08-06 [strength_change] "For the record, I completely appreciate time at the beach at the end of the day."  
    key `self|beach_holidays|timing|standing|any`, likes 1.0
- case `dev-u001-c07`
  - 2025-06-10 [anchor] "I gave date nights at restaurants a go the other week and utterly disliked it."  
    key `self|dinner_dates|general|past|any`, dislikes 1.0
  - 2026-01-03 [strength_change] "I gave date nights at restaurants a go the other week and sort of disliked it."  
    key `self|dinner_dates|general|past|any`, dislikes 0.4
- case `dev-u003-c03`
  - 2025-01-09 [anchor] "Going forward I sort of mean to seek out food from italy."  
    key `self|italian_cuisine|general|plan|any`, likes 0.4
  - 2025-12-19 [strength_change] "Going forward I definitely mean to seek out italian restaurants."  
    key `self|italian_cuisine|general|plan|any`, likes 0.7

**rephrasing**

- case `dev-u002-c10`
  - 2025-02-12 [anchor] "Going forward I utterly mean to drop plants."  
    key `self|houseplants|general|plan|any`, dislikes 1.0, label
  - 2025-07-11 [rephrasing] "I utterly intend to spend less time on pot plants."  
    key `self|houseplants|general|plan|any`, dislikes 1.0
- case `dev-u002-c11`
  - 2025-05-22 [anchor] "I'm sort of put off by top-notch ramen soup."  
    key `self|ramen|quality|standing|any`, dislikes 0.4
  - 2025-12-03 [rephrasing] "For the record, I mildly detest the craft behind ramen dishes."  
    key `self|ramen|quality|standing|any`, dislikes 0.4
- case `dev-u003-c02`
  - 2025-02-06 [anchor] "I gave hip hop a go the other week and definitely disliked it."  
    key `self|hip_hop|general|past|any`, dislikes 0.7, label
  - 2025-07-27 [rephrasing] "A while back I experienced hip-hop albums and truly regretted it."  
    key `self|hip_hop|general|past|any`, dislikes 0.7

**narrower_exception**

- case `dev-u000-c04`
  - 2025-10-30 [anchor] "A while back my teammate experienced going travelling and truly liked it."  
    key `colleague|travel|general|past|any`, likes 0.7
  - 2025-12-14 [narrower_exception] "A while back my teammate experienced walking trails and sort of regretted it."  
    key `colleague|hiking|general|past|any`, dislikes 0.4
- case `dev-u000-c06`
  - 2025-04-22 [anchor] "I sort of go for going travelling, as a rule."  
    key `self|travel|general|standing|any`, likes 0.4
  - 2025-05-01 [narrower_exception] "For the record, I completely detest trips to the hills."  
    key `self|mountains|general|standing|any`, dislikes 1.0
- case `dev-u002-c05`
  - 2025-04-13 [anchor] "A while back my close friend experienced seafood of any kind around the house and truly regretted it."  
    key `friend|seafood|general|past|home`, dislikes 0.7
  - 2025-11-01 [narrower_exception] "My close friend's last go at fresh prawns around the house left them mildly happy."  
    key `friend|prawns|general|past|home`, likes 0.4

**intent_shift**

- case `dev-u000-c02`
  - 2025-10-07 [anchor] "I'm completely put off by revision."  
    key `self|study|general|standing|any`, dislikes 1.0
  - 2025-11-25 [intent_shift] "My last go at study time left me completely happy."  
    key `self|study|general|past|any`, likes 1.0
- case `dev-u001-c02`
  - 2025-02-19 [anchor] "For the record, I completely appreciate pared-back interiors."  
    key `self|minimalist_decor|general|standing|any`, likes 1.0
  - 2025-05-26 [intent_shift] "My last go at minimal decor left me completely happy."  
    key `self|minimalist_decor|general|past|any`, likes 1.0
- case `dev-u002-c02`
  - 2025-03-24 [anchor] "My colleague is mildly into e-learning."  
    key `colleague|online_courses|general|standing|any`, likes 0.4, label
  - 2025-10-24 [intent_shift] "A while back my colleague experienced e-learning and definitely regretted it."  
    key `colleague|online_courses|general|past|any`, dislikes 0.7, label

**context_dependent**

- case `dev-u000-c03`
  - 2025-05-29 [anchor] "I sort of go for dinners for two, as a rule."  
    key `self|dinner_dates|general|standing|any`, likes 0.4
  - 2025-06-19 [context_dependent] "For the record, I completely appreciate dinners for two on the road."  
    key `self|dinner_dates|general|standing|travel`, likes 1.0
- case `dev-u001-c05`
  - 2025-03-06 [anchor] "I truly steer clear of evening dinner dates, as a rule."  
    key `self|dinner_dates|general|standing|any`, dislikes 0.7
  - 2025-04-16 [context_dependent] "I'm mildly into evening dinner dates on the road."  
    key `self|dinner_dates|general|standing|travel`, likes 0.4
- case `dev-u005-c03`
  - 2025-02-06 [anchor] "A while back I experienced biographical writing and utterly regretted it."  
    key `self|biography|general|past|any`, dislikes 1.0
  - 2025-05-11 [context_dependent] "I gave life histories on vacation a go the other week and sort of enjoyed it."  
    key `self|biography|general|past|travel`, likes 0.4

**distractor (concept)**

- case `dev-u006-c09`
  - 2025-02-17 [anchor] "My boyfriend sort of goes for jazz albums on the road, as a rule."  
    key `partner|jazz|general|standing|travel`, likes 0.4
  - 2025-04-13 [distractor] "For the record, my boyfriend mildly appreciates jazz concerts on the road."  
    key `partner|live_concerts|general|standing|travel`, likes 0.4
- case `dev-u008-c05`
  - 2025-07-01 [anchor] "I definitely steer clear of fantasy fiction at get-togethers, as a rule."  
    key `self|fantasy|general|standing|social`, dislikes 0.7
  - 2025-10-28 [distractor] "For the record, I utterly appreciate fantasy movies at get-togethers."  
    key `self|movies|general|standing|social`, likes 1.0
- case `dev-u015-c03`
  - 2025-06-07 [anchor] "I completely intend to spend less time on bottles of wine."  
    key `self|wine|general|plan|any`, dislikes 1.0
  - 2025-06-25 [distractor] "I completely intend to spend less time on wine bar dates."  
    key `self|dating|general|plan|any`, dislikes 1.0

**distractor (holder)**

- case `dev-u004-c06`
  - 2025-11-12 [anchor] "My boyfriend definitely goes for prices for the horror genre, as a rule."  
    key `partner|horror_films|price|standing|any`, likes 0.7
  - 2025-12-18 [distractor] "I'm utterly into prices for horror."  
    key `self|horror_films|price|standing|any`, likes 1.0, label
- case `dev-u008-c08`
  - 2025-07-25 [anchor] "I'm truly into top-notch time at the beach."  
    key `self|beach_holidays|quality|standing|any`, likes 0.7
  - 2025-11-27 [distractor] "My teammate definitely steers clear of top-notch seaside holidays, as a rule."  
    key `colleague|beach_holidays|quality|standing|any`, dislikes 0.7
- case `dev-u009-c04`
  - 2025-04-07 [anchor] "I utterly go for dating in general, as a rule."  
    key `self|dating|general|standing|any`, likes 1.0
  - 2025-12-25 [distractor] "My girlfriend utterly steers clear of the dating scene, as a rule."  
    key `partner|dating|general|standing|any`, dislikes 1.0

**single**

- case `dev-u000-c00`
  - 2025-11-26 [single] "I'm mildly put off by passive funds."  
    key `self|index_funds|general|standing|any`, dislikes 0.4
- case `dev-u000-c01`
  - 2025-11-18 [single] "For the record, my mother utterly detests fantasy fiction on vacation."  
    key `parent|fantasy|general|standing|travel`, dislikes 1.0
- case `dev-u000-c07`
  - 2025-12-17 [single] "I'm utterly hoping to try more studying together in the coming months."  
    key `self|group_study|general|plan|any`, likes 1.0, rules: context-domain
