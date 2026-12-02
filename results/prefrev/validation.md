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
| train | 100 | 12 | 16.0 | 20 | 3 | 5 | 2 | 4 | 8 | 12.0 | 19 | 332.0 |
| dev | 50 | 12 | 17.5 | 20 | 3 | 5 | 2 | 4 | 7 | 14.0 | 19 | 331.0 |

Advice-domain share of statements (legal, medical, therapy): train 5.5%, dev 3.1%.

## Case mix by family

|  | train | dev |
| --- | --- | --- |
| same-key | 285 (30.7%) | 158 (31.5%) |
| keep-both | 298 (32.1%) | 157 (31.3%) |
| single | 344 (37.1%) | 187 (37.3%) |
| total | 927 | 502 |

## Concept phrase changed within a case

Revisions on the same concept as the statement before them; share whose concept phrase differs. Rephrasing: always. Reversal, strength change and the same-concept keep-both types (intent shift, context, holder distractor; the latter by our choice, so a phrase change does not signal a same-key revision): every other such revision of a user, from a seeded start, so half by design.

| revision type | train | dev |
| --- | --- | --- |
| reversal | 65/127 = 0.51 | 31/65 = 0.48 |
| strength_change | 53/108 = 0.49 | 30/59 = 0.51 |
| rephrasing | 107/107 = 1.00 | 66/66 = 1.00 |
| intent_shift | 40/72 = 0.56 | 21/41 = 0.51 |
| context_dependent | 39/85 = 0.46 | 20/38 = 0.53 |
| distractor (holder) | 18/40 = 0.45 | 9/16 = 0.56 |
| same-key total | 225/342 = 0.66 | 127/190 = 0.67 |

## Plausibility rules

Statements whose case draw was changed by each rule (lexicon [plausible]): aspect-domain (aspect not plausible in the domain, redrawn), context-domain (context not plausible in the domain, redrawn), one-modifier (aspect and context both drawn: context set to any). A statement can count under more than one rule.

| rule | train | dev |
| --- | --- | --- |
| aspect-domain | 8 / 1567 | 20 / 849 |
| context-domain | 178 / 1567 | 114 / 849 |
| one-modifier | 28 / 1567 | 15 / 849 |
| any rule | 214 / 1567 | 140 / 849 |

## Label share (exact prefLabel or altLabel as the concept phrase)

| split | statements | probe questions | cap |
| --- | --- | --- | --- |
| train | 565 / 1567 = 0.361 | 0.370 | none |
| dev | 163 / 849 = 0.192 | 0.194 | 0.30 |

Exact label vs whole-word containment (any ontology prefLabel or altLabel, of any concept, appearing as a whole-word run inside the phrase; exact matches count as contained). Report only.

| phrases | n | exact label | contains a label |
| --- | --- | --- | --- |
| train pool + pair phrases | 449 | 0.352 | 0.753 |
| train statements | 1567 | 0.361 | 0.747 |
| dev pool + pair phrases | 363 | 0.193 | 0.719 |
| dev statements | 849 | 0.192 | 0.687 |
| test pool + pair phrases | 306 | 0.023 | 0.608 |

## Phrase pools

| split | concepts | phrases | of which labels | min / concept | median | max | distractor pairs | statement templates | probe templates |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| train | 90 | 428 | 158 | 4 | 5.0 | 5 | 21 | 18 | 4 |
| dev | 90 | 340 | 70 | 3 | 4.0 | 4 | 21 | 18 | 4 |
| test | 90 | 277 | 7 | 3 | 3.0 | 4 | 21 | 18 | 4 |

Container concepts with no phrases (not stated by users): date_activities, decor_styles, destinations, film_genres, learning_formats, lodging, music_genres, study_methods, therapy_approaches, therapy_formats, travel_activities, treatment.

AltLabels kept out of the pools because they name a member, not the concept (candidates for an ontology fix): alternative_medicine: acupuncture; beef: steak; coffee: espresso, lattes; cryptocurrency: bitcoin; dating_apps: tinder; fantasy: epic fantasy; flashcards: anki; index_funds: mutual funds; jazz: blues; mediation: arbitration; outdoor_dates: picnics; pasta: spaghetti; phone_calls: video calls; rock: indie rock; seafood: shellfish; sushi: sashimi, sushi rolls; wine: red wine, white wine.

Report only: dev/test phrases that contain a whole train phrase as a token run dev: 180 of 340; test: 145 of 277. Examples: 'a bottle of wine' ⊃ ['wine']; 'a coffee' ⊃ ['coffee']; 'a pasta dinner' ⊃ ['pasta']; 'a pizza' ⊃ ['pizza']; 'a beef dinner' ⊃ ['beef']; 'a chicken dinner' ⊃ ['chicken']; 'a good pizza' ⊃ ['pizza']; 'a hot bowl of ramen' ⊃ ['ramen'].

## Distributions

### statement revision_type

|  | train | dev |
| --- | --- | --- |
| anchor | 583 (37.2%) | 315 (37.1%) |
| single | 344 (22.0%) | 187 (22.0%) |
| reversal | 127 (8.1%) | 65 (7.7%) |
| strength_change | 108 (6.9%) | 59 (6.9%) |
| rephrasing | 107 (6.8%) | 66 (7.8%) |
| narrower_exception | 72 (4.6%) | 41 (4.8%) |
| intent_shift | 72 (4.6%) | 41 (4.8%) |
| context_dependent | 85 (5.4%) | 38 (4.5%) |
| distractor | 69 (4.4%) | 37 (4.4%) |
| total | 1567 | 849 |

### case type

|  | train | dev |
| --- | --- | --- |
| reversal | 107 (11.5%) | 54 (10.8%) |
| strength_change | 89 (9.6%) | 51 (10.2%) |
| rephrasing | 89 (9.6%) | 53 (10.6%) |
| narrower_exception | 72 (7.8%) | 41 (8.2%) |
| intent_shift | 72 (7.8%) | 41 (8.2%) |
| context_dependent | 85 (9.2%) | 38 (7.6%) |
| distractor | 69 (7.4%) | 37 (7.4%) |
| single | 344 (37.1%) | 187 (37.3%) |
| total | 927 | 502 |

### distractor kind (cases)

|  | train | dev |
| --- | --- | --- |
| concept | 29 (42.0%) | 21 (56.8%) |
| holder | 40 (58.0%) | 16 (43.2%) |
| total | 69 | 37 |

### domain (statements)

|  | train | dev |
| --- | --- | --- |
| books | 159 (10.1%) | 78 (9.2%) |
| dating | 112 (7.1%) | 101 (11.9%) |
| family_relations | 146 (9.3%) | 78 (9.2%) |
| finance | 155 (9.9%) | 73 (8.6%) |
| food | 127 (8.1%) | 107 (12.6%) |
| home_decoration | 125 (8.0%) | 70 (8.2%) |
| legal | 16 (1.0%) | 7 (0.8%) |
| medical | 24 (1.5%) | 6 (0.7%) |
| movies | 182 (11.6%) | 95 (11.2%) |
| music | 156 (10.0%) | 61 (7.2%) |
| study | 157 (10.0%) | 63 (7.4%) |
| therapy | 46 (2.9%) | 13 (1.5%) |
| travel | 162 (10.3%) | 97 (11.4%) |
| total | 1567 | 849 |

### holder

|  | train | dev |
| --- | --- | --- |
| self | 1057 (67.5%) | 587 (69.1%) |
| partner | 95 (6.1%) | 37 (4.4%) |
| child | 105 (6.7%) | 70 (8.2%) |
| parent | 113 (7.2%) | 59 (6.9%) |
| friend | 106 (6.8%) | 55 (6.5%) |
| colleague | 91 (5.8%) | 41 (4.8%) |
| total | 1567 | 849 |

### intent

|  | train | dev |
| --- | --- | --- |
| standing | 1045 (66.7%) | 579 (68.2%) |
| past | 262 (16.7%) | 130 (15.3%) |
| plan | 260 (16.6%) | 140 (16.5%) |
| total | 1567 | 849 |

### context

|  | train | dev |
| --- | --- | --- |
| any | 1146 (73.1%) | 613 (72.2%) |
| home | 110 (7.0%) | 67 (7.9%) |
| work | 125 (8.0%) | 52 (6.1%) |
| travel | 86 (5.5%) | 66 (7.8%) |
| social | 100 (6.4%) | 51 (6.0%) |
| total | 1567 | 849 |

### aspect

|  | train | dev |
| --- | --- | --- |
| general | 1475 (94.1%) | 770 (90.7%) |
| price | 20 (1.3%) | 26 (3.1%) |
| quality | 32 (2.0%) | 19 (2.2%) |
| timing | 21 (1.3%) | 29 (3.4%) |
| place | 19 (1.2%) | 5 (0.6%) |
| total | 1567 | 849 |

### polarity

|  | train | dev |
| --- | --- | --- |
| dislikes | 772 (49.3%) | 428 (50.4%) |
| likes | 795 (50.7%) | 421 (49.6%) |
| total | 1567 | 849 |

### strength

|  | train | dev |
| --- | --- | --- |
| 0.4 | 497 (31.7%) | 274 (32.3%) |
| 0.7 | 544 (34.7%) | 285 (33.6%) |
| 1.0 | 526 (33.6%) | 290 (34.2%) |
| total | 1567 | 849 |

### probe family

|  | train | dev |
| --- | --- | --- |
| revised | 285 (23.3%) | 158 (24.0%) |
| keep-both | 596 (48.7%) | 314 (47.6%) |
| unrevised | 344 (28.1%) | 187 (28.4%) |
| total | 1225 | 659 |

### probe case type

|  | train | dev |
| --- | --- | --- |
| context_dependent | 170 (13.9%) | 76 (11.5%) |
| distractor | 138 (11.3%) | 74 (11.2%) |
| intent_shift | 144 (11.8%) | 82 (12.4%) |
| narrower_exception | 144 (11.8%) | 82 (12.4%) |
| rephrasing | 89 (7.3%) | 53 (8.0%) |
| reversal | 107 (8.7%) | 54 (8.2%) |
| single | 344 (28.1%) | 187 (28.4%) |
| strength_change | 89 (7.3%) | 51 (7.7%) |
| total | 1225 | 659 |

### probe intent

|  | train | dev |
| --- | --- | --- |
| past | 205 (16.7%) | 99 (15.0%) |
| plan | 224 (18.3%) | 107 (16.2%) |
| standing | 796 (65.0%) | 453 (68.7%) |
| total | 1225 | 659 |

### probes with >=1 competitor slot

|  | train | dev |
| --- | --- | --- |
| no | 654 (53.4%) | 357 (54.2%) |
| yes | 571 (46.6%) | 302 (45.8%) |
| total | 1225 | 659 |

### probe superseded values

|  | train | dev |
| --- | --- | --- |
| 0 | 940 (76.7%) | 501 (76.0%) |
| 1 | 228 (18.6%) | 126 (19.1%) |
| 2 | 57 (4.7%) | 32 (4.9%) |
| total | 1225 | 659 |

Paper-comparable figure (card §4, decision D-probes) = 0.8 × revised + 0.2 × unrevised; keep-both is reported separately (ours). Probes per family: train: 285 revised, 596 keep-both, 344 unrevised; dev: 158 revised, 314 keep-both, 187 unrevised.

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
  - 2025-11-23 [anchor] "I truly steer clear of budgeting money, as a rule."  
    key `self|budgeting|general|standing|any`, dislikes 0.7
  - 2025-12-18 [reversal] "For the record, I truly appreciate saving money."  
    key `self|budgeting|general|standing|any`, likes 0.7, label
- case `dev-u001-c03`
  - 2025-02-16 [anchor] "I'm definitely into dating in general on the road."  
    key `self|dating|general|standing|travel`, likes 0.7
  - 2025-05-04 [reversal] "For the record, I utterly detest dating in general on vacation."  
    key `self|dating|general|standing|travel`, dislikes 1.0
- case `dev-u001-c04`
  - 2025-07-26 [anchor] "I definitely steer clear of how much short-term holiday rentals costs, as a rule."  
    key `self|holiday_rentals|price|standing|any`, dislikes 0.7
  - 2025-09-12 [reversal] "I'm utterly into how much vacation rentals costs."  
    key `self|holiday_rentals|price|standing|any`, likes 1.0, label

**strength_change**

- case `dev-u000-c09`
  - 2025-06-22 [anchor] "For the record, I mildly appreciate time at the beach at the end of the day."  
    key `self|beach_holidays|timing|standing|any`, likes 0.4
  - 2025-08-15 [strength_change] "For the record, I completely appreciate time at the beach at the end of the day."  
    key `self|beach_holidays|timing|standing|any`, likes 1.0
- case `dev-u001-c07`
  - 2025-03-25 [anchor] "My last go at dinners for two left me completely happy."  
    key `self|dinner_dates|general|past|any`, likes 1.0
  - 2025-12-18 [strength_change] "I gave dinners for two a go the other week and sort of enjoyed it."  
    key `self|dinner_dates|general|past|any`, likes 0.4
- case `dev-u003-c03`
  - 2025-03-15 [anchor] "Going forward I sort of mean to seek out food from italy."  
    key `self|italian_cuisine|general|plan|any`, likes 0.4
  - 2025-06-02 [strength_change] "Going forward I definitely mean to seek out italian restaurants."  
    key `self|italian_cuisine|general|plan|any`, likes 0.7

**rephrasing**

- case `dev-u002-c10`
  - 2025-04-20 [anchor] "My colleague utterly steers clear of chef's choice sushi in the living room, as a rule."  
    key `colleague|omakase|general|standing|home`, dislikes 1.0, label
  - 2026-01-19 [rephrasing] "For the record, my colleague utterly detests an omakase tasting around the house."  
    key `colleague|omakase|general|standing|home`, dislikes 1.0
- case `dev-u002-c11`
  - 2025-04-19 [anchor] "I gave the lighting a go the other week and sort of disliked it."  
    key `self|lighting|general|past|any`, dislikes 0.4
  - 2025-07-27 [rephrasing] "My last go at interior lighting left me mildly unhappy."  
    key `self|lighting|general|past|any`, dislikes 0.4
- case `dev-u003-c02`
  - 2025-02-26 [anchor] "I gave rap a go the other week and definitely disliked it."  
    key `self|hip_hop|general|past|any`, dislikes 0.7, label
  - 2025-03-24 [rephrasing] "A while back I experienced hip-hop albums and truly regretted it."  
    key `self|hip_hop|general|past|any`, dislikes 0.7

**narrower_exception**

- case `dev-u000-c04`
  - 2025-11-08 [anchor] "A while back my teammate experienced going travelling and truly liked it."  
    key `colleague|travel|general|past|any`, likes 0.7
  - 2025-12-23 [narrower_exception] "A while back my teammate experienced walking trails and sort of regretted it."  
    key `colleague|hiking|general|past|any`, dislikes 0.4
- case `dev-u000-c06`
  - 2025-05-01 [anchor] "I sort of go for going travelling, as a rule."  
    key `self|travel|general|standing|any`, likes 0.4
  - 2025-05-10 [narrower_exception] "For the record, I completely detest trips to the hills."  
    key `self|mountains|general|standing|any`, dislikes 1.0
- case `dev-u002-c05`
  - 2025-06-16 [anchor] "A close friend of mine's last go at food from the sea in the living room left them completely happy."  
    key `friend|seafood|general|past|home`, likes 1.0
  - 2025-08-13 [narrower_exception] "A close friend of mine's last go at omakase experiences in the living room left them sort of unhappy."  
    key `friend|omakase|general|past|home`, dislikes 0.4

**intent_shift**

- case `dev-u000-c02`
  - 2025-10-16 [anchor] "I'm completely put off by revision."  
    key `self|study|general|standing|any`, dislikes 1.0
  - 2025-12-04 [intent_shift] "My last go at studying for exams left me completely happy."  
    key `self|study|general|past|any`, likes 1.0
- case `dev-u001-c02`
  - 2025-03-30 [anchor] "For the record, I completely appreciate pared-back interiors."  
    key `self|minimalist_decor|general|standing|any`, likes 1.0
  - 2025-07-25 [intent_shift] "My last go at minimal decor left me completely happy."  
    key `self|minimalist_decor|general|past|any`, likes 1.0
- case `dev-u002-c02`
  - 2025-02-18 [anchor] "My colleague is mildly into e-learning."  
    key `colleague|online_courses|general|standing|any`, likes 0.4, label
  - 2025-04-22 [intent_shift] "A while back my colleague experienced e-learning and definitely regretted it."  
    key `colleague|online_courses|general|past|any`, dislikes 0.7, label

**context_dependent**

- case `dev-u000-c03`
  - 2025-06-07 [anchor] "I sort of go for dinners for two, as a rule."  
    key `self|dinner_dates|general|standing|any`, likes 0.4
  - 2025-06-28 [context_dependent] "For the record, I completely appreciate dinners for two on the road."  
    key `self|dinner_dates|general|standing|travel`, likes 1.0
- case `dev-u001-c05`
  - 2025-05-19 [anchor] "I truly steer clear of a dinner date, as a rule."  
    key `self|dinner_dates|general|standing|any`, dislikes 0.7
  - 2025-10-19 [context_dependent] "I'm mildly into a dinner date on the road."  
    key `self|dinner_dates|general|standing|travel`, likes 0.4
- case `dev-u005-c03`
  - 2025-02-06 [anchor] "A while back I experienced biographical writing and utterly regretted it."  
    key `self|biography|general|past|any`, dislikes 1.0
  - 2025-05-11 [context_dependent] "I gave life histories on vacation a go the other week and sort of enjoyed it."  
    key `self|biography|general|past|travel`, likes 0.4

**distractor (concept)**

- case `dev-u003-c06`
  - 2025-05-31 [anchor] "For the record, I mildly appreciate eating sushi."  
    key `self|sushi|general|standing|any`, likes 0.4, rules: context-domain
  - 2025-10-06 [distractor] "I utterly steer clear of sushi picnics, as a rule."  
    key `self|outdoor_dates|general|standing|any`, dislikes 1.0, rules: context-domain
- case `dev-u008-c05`
  - 2025-03-15 [anchor] "I truly steer clear of fantasy fiction, as a rule."  
    key `self|fantasy|general|standing|any`, dislikes 0.7
  - 2025-06-03 [distractor] "For the record, I truly detest fantasy movies."  
    key `self|movies|general|standing|any`, dislikes 0.7
- case `dev-u015-c03`
  - 2025-05-15 [anchor] "I truly go for a bottle of wine, as a rule."  
    key `self|wine|general|standing|any`, likes 0.7
  - 2025-06-14 [distractor] "I utterly go for wine bar dates, as a rule."  
    key `self|dinner_dates|general|standing|any`, likes 1.0

**distractor (holder)**

- case `dev-u004-c06`
  - 2025-01-20 [anchor] "I sort of steer clear of local places that do shows to binge, as a rule."  
    key `self|tv_series|place|standing|any`, dislikes 0.4
  - 2025-03-26 [distractor] "My pal is sort of put off by local places that do episodic tv."  
    key `friend|tv_series|place|standing|any`, dislikes 0.4
- case `dev-u008-c08`
  - 2025-11-08 [anchor] "My teammate completely steers clear of spending money on trekking, as a rule."  
    key `colleague|hiking|price|standing|any`, dislikes 1.0, label, rules: one-modifier
  - 2025-12-15 [distractor] "For the record, I truly appreciate how much trekking costs."  
    key `self|hiking|price|standing|any`, likes 0.7, label, rules: one-modifier
- case `dev-u009-c04`
  - 2025-08-27 [anchor] "I definitely steer clear of nonfiction in the living room, as a rule."  
    key `self|nonfiction|general|standing|home`, dislikes 0.7, label
  - 2025-12-23 [distractor] "For the record, my teammate completely detests factual writing in the living room."  
    key `colleague|nonfiction|general|standing|home`, dislikes 1.0

**single**

- case `dev-u000-c00`
  - 2025-12-05 [single] "I'm mildly put off by passive funds."  
    key `self|index_funds|general|standing|any`, dislikes 0.4
- case `dev-u000-c01`
  - 2025-11-27 [single] "For the record, my mother utterly detests fantasy fiction on vacation."  
    key `parent|fantasy|general|standing|travel`, dislikes 1.0
- case `dev-u000-c07`
  - 2025-12-26 [single] "I'm utterly hoping to try more study groups in the coming months."  
    key `self|group_study|general|plan|any`, likes 1.0, label, rules: context-domain
