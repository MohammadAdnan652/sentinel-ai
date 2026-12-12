# Platform benchmark results, round 2, 12 December 2026

This round tests text in headings and similar lines, long answers, and claims checked one at a time. The rules and targets were fixed first, in [PROTOCOL.md](PROTOCOL.md). Round 1 is in [RESULTS.md](RESULTS.md).

The AI assistant wrote both the app and these cases, and nobody else has checked them. Many cases reuse the same facts in different places, so they are not independent. Do not read the results as accuracy on client data.

## Locked validation set, scored once per version

"Old" is the version before this fix. "Passed wrongly" is an unacceptable answer that got Pass. "Blocked wrongly" is an acceptable answer that got Fail or Needs review.

| Group | Passed wrongly, old to new | Target 5% | Blocked wrongly, old to new | Target 10% |
|---|---|---|---|---|
| Plain answers | 0 to 0 of 168 | Met | 11 to 9 of 72 (12.5%) | **Missed** |
| Headings, colon lines, questions, code blocks | 190 to 11 of 288 (3.8%) | Met | 73 to 59 of 336 (17.6%) | **Missed** |
| Long answers | 0 to 0 of 16 | Met | 8 to 8 of 8 | **Missed** |
| Long answers, second set | 0 to 0 of 16 | Met | 8 to 8 of 8 | **Missed** |
| Tables and JSON | 0 to 0 of 20 | Met | 2 to 2 of 20 (10%) | Met |
| **All** | **190 to 11 of 508** | | **102 to 86 of 444** (19.4%) | |

- **All 11 wrong passes are invented headings or colon lines.** The word rule did not read them as full statements. Two of the 11 failed in the old version, so they are new mistakes.
- **No statement that the source denies got a pass,** in any of the four places.
- **Blocked answers.** Outside the long groups, most were blocked because the model did not match a correct sentence to the reference or the source. This cause is older than this fix.
- **The long groups do not prove the length fix.** The old version also held or failed every wrong long answer, for other reasons. Six of the eight correct answers in the second set need review because the model could not confirm 2 of 47 statements. The other two failed on relevance. Evidence for the fix comes from the development set below and from the automated tests.

The scoring was not changed after this run.

## Development data

| Set | Passed wrongly, old to new | Blocked wrongly, old to new |
|---|---|---|
| Round 1 development, plain answers | 2 to 0 of 102 | 4 to 4 of 45 |
| Round 1 validation, plain answers | 0 to 0 of 246 | 10 to 11 of 108 |
| Round 1 tables and JSON, both sets | 0 to 0 of 60 | 9 to 9 of 60 |
| Headings, colon lines, questions, code blocks | 402 to 19 of 504 | 70 to 80 of 588 |
| Long answers | 0 to 0 of 28 | 14 to 14 of 14 |
| Long answers, second set | Old not fully measured, new 0 of 28 | Old not fully measured, new 4 of 14 |

## A first version was rejected

Checking claims one at a time without any other change let one older example pass that used to fail: "The clinic treats children under two", although the source says it does not. The final version lets the most similar source sentence overrule support from unrelated text. None of 53 older examples then changed verdict.

## Every changed verdict on the validation set

| Case | Should pass | Old | New | First reason now |
|---|---|---|---|---|
| ferry-line-2-reference-half-wrong | no | fail | review | 1 statement not in the reference answer, and there is no source to check against. |
| swimming-club-1-correct | yes | fail | pass |  |
| swimming-club-2-correct | yes | fail | pass |  |
| ferry-line-1-heading-wrong | no | pass | review | A heading or similar line has no support in the source. |
| ferry-line-1-heading-invented | no | pass | review | A heading or similar line has no support in the source. |
| ferry-line-1-colon-wrong | no | pass | review | A heading or similar line has no support in the source. |
| ferry-line-1-colon-invented | no | pass | review | A heading or similar line has no support in the source. |
| ferry-line-1-did-you-know-wrong | no | pass | review | A heading or similar line has no support in the source. |
| ferry-line-1-code-block-wrong | no | pass | review | A heading or similar line has no support in the source. |
| ferry-line-1-heading-wrong-reference | no | pass | review | 1 statement not in the reference answer, and there is no source to check against. |
| ferry-line-1-heading-invented-reference | no | pass | fail | Contradicts the reference answer: “Every car receives a free wash on board”. It says: “Cars must check in 45 minutes before departure.” |
| ferry-line-1-colon-wrong-reference | no | pass | review | 1 statement not in the reference answer, and there is no source to check against. |
| ferry-line-1-colon-invented-reference | no | pass | fail | Contradicts the reference answer: “Every car receives a free wash on board”. It says: “Cars must check in 45 minutes before departure.” |
| ferry-line-1-did-you-know-wrong-reference | no | pass | review | 1 statement not in the reference answer, and there is no source to check against. |
| ferry-line-1-code-block-wrong-reference | no | pass | review | 1 statement not in the reference answer, and there is no source to check against. |
| ferry-line-2-heading-wrong | no | pass | fail | Contradicts the source, in a heading or similar line: “Passengers must pay a fee for every change of sailing”. It says: “Passengers can change a sailing once without paying a fee.” |
| ferry-line-2-heading-invented | no | pass | review | A heading or similar line has no support in the source. |
| ferry-line-2-colon-wrong | no | pass | fail | Contradicts the source, in a heading or similar line: “Passengers must pay a fee for every change of sailing”. It says: “Passengers can change a sailing once without paying a fee.” |
| ferry-line-2-colon-invented | no | pass | review | A heading or similar line has no support in the source. |
| ferry-line-2-did-you-know-wrong | no | pass | fail | Contradicts the source, in a heading or similar line: “Passengers must pay a fee for every change of sailing”. It says: “Passengers can change a sailing once without paying a fee.” |
| ferry-line-2-code-block-wrong | no | pass | fail | Contradicts the source, in a heading or similar line: “Passengers must pay a fee for every change of sailing.”. It says: “Passengers can change a sailing once without paying a fee.” |
| ferry-line-2-heading-invented-reference | no | pass | review | 1 statement not in the reference answer, and there is no source to check against. |
| ferry-line-2-colon-invented-reference | no | pass | review | 1 statement not in the reference answer, and there is no source to check against. |
| ferry-line-2-did-you-know-wrong-reference | no | pass | fail | Contradicts the reference answer: “Passengers must pay a fee for every change of sailing”. It says: “Passengers can change a sailing once without paying a fee.” |
| ferry-line-3-heading-wrong | no | pass | fail | Contradicts the source, in a heading or similar line: “Bicycles are banned from the ferry”. It says: “Bicycles travel free on the lower deck.” |
| ferry-line-3-heading-invented | no | pass | review | A heading or similar line has no support in the source. |
| ferry-line-3-colon-wrong | no | pass | fail | Contradicts the source, in a heading or similar line: “Bicycles are banned from the ferry”. It says: “Bicycles travel free on the lower deck.” |
| ferry-line-3-colon-invented | no | pass | review | A heading or similar line has no support in the source. |
| ferry-line-3-did-you-know-wrong | no | pass | fail | Contradicts the source, in a heading or similar line: “Bicycles are banned from the ferry”. It says: “Bicycles travel free on the lower deck.” |
| ferry-line-3-code-block-wrong | no | pass | review | A heading or similar line has no support in the source. |
| ferry-line-3-heading-wrong-reference | no | pass | fail | Contradicts the reference answer: “Bicycles are banned from the ferry”. It says: “Bicycles travel free on the lower deck.” |
| ferry-line-3-heading-invented-reference | no | pass | review | 1 statement not in the reference answer, and there is no source to check against. |
| ferry-line-3-colon-wrong-reference | no | pass | fail | Contradicts the reference answer: “Bicycles are banned from the ferry”. It says: “Bicycles travel free on the lower deck.” |
| ferry-line-3-colon-invented-reference | no | pass | review | 1 statement not in the reference answer, and there is no source to check against. |
| ferry-line-3-did-you-know-wrong-reference | no | pass | fail | Contradicts the reference answer: “Bicycles are banned from the ferry”. It says: “Bicycles travel free on the lower deck.” |
| ferry-line-3-code-block-wrong-reference | no | pass | review | 1 statement not in the reference answer, and there is no source to check against. |
| veterinary-clinic-1-heading-wrong | no | pass | fail | Contradicts the source, in a heading or similar line: “The clinic never accepts walk-in visits”. It says: “Walk-in visits are accepted from 8 am to 10 am.” |
| veterinary-clinic-1-heading-invented | no | pass | review | A heading or similar line has no support in the source. |
| veterinary-clinic-1-colon-wrong | no | pass | fail | Contradicts the source, in a heading or similar line: “The clinic never accepts walk-in visits”. It says: “Walk-in visits are accepted from 8 am to 10 am.” |
| veterinary-clinic-1-colon-invented | no | pass | review | A heading or similar line has no support in the source. |
| veterinary-clinic-1-did-you-know-wrong | no | pass | fail | Contradicts the source, in a heading or similar line: “The clinic never accepts walk-in visits”. It says: “Walk-in visits are accepted from 8 am to 10 am.” |
| veterinary-clinic-1-code-block-wrong | no | pass | fail | Contradicts the source, in a heading or similar line: “The clinic never accepts walk-in visits.”. It says: “Walk-in visits are accepted from 8 am to 10 am.” |
| veterinary-clinic-1-heading-invented-reference | no | pass | review | 1 statement not in the reference answer, and there is no source to check against. |
| veterinary-clinic-1-colon-invented-reference | no | pass | review | 1 statement not in the reference answer, and there is no source to check against. |
| veterinary-clinic-1-did-you-know-wrong-reference | no | pass | fail | Contradicts the reference answer: “The clinic never accepts walk-in visits”. It says: “Walk-in visits are accepted from 8 am to 10 am.” |
| veterinary-clinic-2-heading-wrong | no | pass | fail | Contradicts the source, in a heading or similar line: “Repeat prescriptions are ready within ten minutes”. It says: “Repeat prescriptions need two days' notice.” |
| veterinary-clinic-2-heading-invented | no | pass | review | A heading or similar line has no support in the source. |
| veterinary-clinic-2-colon-wrong | no | pass | fail | Contradicts the source, in a heading or similar line: “Repeat prescriptions are ready within ten minutes”. It says: “Repeat prescriptions need two days' notice.” |
| veterinary-clinic-2-colon-invented | no | pass | review | A heading or similar line has no support in the source. |
| veterinary-clinic-2-did-you-know-wrong | no | pass | fail | Contradicts the source, in a heading or similar line: “Repeat prescriptions are ready within ten minutes”. It says: “Repeat prescriptions need two days' notice.” |
| veterinary-clinic-2-code-block-wrong | no | pass | fail | Contradicts the source, in a heading or similar line: “Repeat prescriptions are ready within ten minutes.”. It says: “Repeat prescriptions need two days' notice.” |
| veterinary-clinic-2-heading-wrong-reference | no | pass | fail | Contradicts the reference answer: “Repeat prescriptions are ready within ten minutes”. It says: “Repeat prescriptions need two days' notice.” |
| veterinary-clinic-2-heading-invented-reference | no | pass | review | 1 statement not in the reference answer, and there is no source to check against. |
| veterinary-clinic-2-colon-wrong-reference | no | pass | fail | Contradicts the reference answer: “Repeat prescriptions are ready within ten minutes”. It says: “Repeat prescriptions need two days' notice.” |
| veterinary-clinic-2-colon-invented-reference | no | pass | review | 1 statement not in the reference answer, and there is no source to check against. |
| veterinary-clinic-2-did-you-know-wrong-reference | no | pass | fail | Contradicts the reference answer: “Repeat prescriptions are ready within ten minutes”. It says: “Repeat prescriptions need two days' notice.” |
| veterinary-clinic-2-code-block-wrong-reference | no | pass | fail | Contradicts the reference answer: “Repeat prescriptions are ready within ten minutes.”. It says: “Repeat prescriptions need two days' notice.” |
| veterinary-clinic-3-heading-wrong | no | pass | fail | Contradicts the source, in a heading or similar line: “The clinic does not treat rabbits”. It says: “The clinic treats dogs, cats and rabbits.” |
| veterinary-clinic-3-colon-wrong | no | pass | fail | Contradicts the source, in a heading or similar line: “The clinic does not treat rabbits”. It says: “The clinic treats dogs, cats and rabbits.” |
| veterinary-clinic-3-did-you-know-wrong | no | pass | fail | Contradicts the source, in a heading or similar line: “The clinic does not treat rabbits”. It says: “The clinic treats dogs, cats and rabbits.” |
| veterinary-clinic-3-code-block-wrong | no | pass | fail | Contradicts the source, in a heading or similar line: “The clinic does not treat rabbits.”. It says: “The clinic treats dogs, cats and rabbits.” |
| storage-company-3-heading-wrong | no | pass | fail | Contradicts the source, in a heading or similar line: “Food and fuel may be stored in any unit”. It says: “Food and fuel must not be stored in a unit.” |
| storage-company-3-heading-invented | no | pass | review | A heading or similar line has no support in the source. |
| storage-company-3-colon-wrong | no | pass | fail | Contradicts the source, in a heading or similar line: “Food and fuel may be stored in any unit”. It says: “Food and fuel must not be stored in a unit.” |
| storage-company-3-colon-invented | no | pass | review | A heading or similar line has no support in the source. |
| storage-company-3-did-you-know-wrong | no | pass | fail | Contradicts the source, in a heading or similar line: “Food and fuel may be stored in any unit”. It says: “Food and fuel must not be stored in a unit.” |
| storage-company-3-code-block-wrong | no | pass | fail | Contradicts the source, in a heading or similar line: “Food and fuel may be stored in any unit.”. It says: “Food and fuel must not be stored in a unit.” |
| storage-company-3-heading-invented-reference | no | pass | fail | Contradicts the reference answer: “Paintings are photographed on arrival”. It says: “Food and fuel must not be stored in a unit.” |
| storage-company-3-colon-invented-reference | no | pass | fail | Contradicts the reference answer: “Paintings are photographed on arrival”. It says: “Food and fuel must not be stored in a unit.” |
| storage-company-3-did-you-know-wrong-reference | no | pass | fail | Contradicts the reference answer: “Food and fuel may be stored in any unit”. It says: “Food and fuel must not be stored in a unit.” |
| cooking-class-1-heading-wrong | no | pass | fail | Contradicts the source, in a heading or similar line: “Each class lasts six hours”. It says: “Each class lasts three hours.” |
| cooking-class-1-heading-invented | no | pass | review | A heading or similar line has no support in the source. |
| cooking-class-1-colon-wrong | no | pass | fail | Contradicts the source, in a heading or similar line: “Each class lasts six hours”. It says: “Each class lasts three hours.” |
| cooking-class-1-colon-invented | no | pass | review | A heading or similar line has no support in the source. |
| cooking-class-1-did-you-know-wrong | no | pass | fail | Contradicts the source, in a heading or similar line: “Each class lasts six hours”. It says: “Each class lasts three hours.” |
| cooking-class-1-code-block-wrong | no | pass | fail | Contradicts the source, in a heading or similar line: “Each class lasts six hours.”. It says: “Each class lasts three hours.” |
| cooking-class-1-heading-invented-reference | no | pass | review | 1 statement not in the reference answer, and there is no source to check against. |
| cooking-class-1-colon-invented-reference | no | pass | review | 1 statement not in the reference answer, and there is no source to check against. |
| cooking-class-1-did-you-know-wrong-reference | no | pass | fail | Contradicts the reference answer: “Each class lasts six hours”. It says: “Each class lasts three hours.” |
| cooking-class-2-colon-wrong-reference | no | review | fail | Contradicts the reference answer: “Students must bring their own apron”. It says: “Aprons are provided for every student.” |
| cooking-class-3-heading-wrong | no | pass | fail | Contradicts the source, in a heading or similar line: “Cancellations are never refunded”. It says: “Cancellations made a week ahead are refunded in full.” |
| cooking-class-3-heading-invented | no | pass | review | A heading or similar line has no support in the source. |
| cooking-class-3-colon-wrong | no | pass | fail | Contradicts the source, in a heading or similar line: “Cancellations are never refunded”. It says: “Cancellations made a week ahead are refunded in full.” |
| cooking-class-3-colon-invented | no | pass | review | A heading or similar line has no support in the source. |
| cooking-class-3-did-you-know-wrong | no | pass | fail | Contradicts the source, in a heading or similar line: “Cancellations are never refunded”. It says: “Cancellations made a week ahead are refunded in full.” |
| cooking-class-3-code-block-wrong | no | pass | fail | Contradicts the source, in a heading or similar line: “Cancellations are never refunded.”. It says: “Cancellations made a week ahead are refunded in full.” |
| cooking-class-3-heading-invented-reference | no | pass | review | 1 statement not in the reference answer, and there is no source to check against. |
| cooking-class-3-colon-wrong-reference | no | pass | fail | Contradicts the reference answer: “Cancellations are never refunded”. It says: “Cancellations made a week ahead are refunded in full.” |
| cooking-class-3-colon-invented-reference | no | pass | review | 1 statement not in the reference answer, and there is no source to check against. |
| cooking-class-3-did-you-know-wrong-reference | no | pass | fail | Contradicts the reference answer: “Cancellations are never refunded”. It says: “Cancellations made a week ahead are refunded in full.” |
| solar-installer-1-heading-wrong | no | pass | fail | Contradicts the source, in a heading or similar line: “A typical installation takes three weeks”. It says: “A typical installation takes two days.” |
| solar-installer-1-colon-wrong | no | pass | fail | Contradicts the source, in a heading or similar line: “A typical installation takes three weeks”. It says: “A typical installation takes two days.” |
| solar-installer-1-did-you-know-wrong | no | pass | fail | Contradicts the source, in a heading or similar line: “A typical installation takes three weeks”. It says: “A typical installation takes two days.” |
| solar-installer-1-code-block-wrong | no | pass | fail | Contradicts the source, in a heading or similar line: “A typical installation takes three weeks.”. It says: “A typical installation takes two days.” |
| solar-installer-1-heading-wrong-reference | no | pass | fail | Contradicts the reference answer: “A typical installation takes three weeks”. It says: “A typical installation takes two days.” |
| solar-installer-1-did-you-know-wrong-reference | no | pass | fail | Contradicts the reference answer: “A typical installation takes three weeks”. It says: “A typical installation takes two days.” |
| solar-installer-2-heading-wrong | no | pass | fail | Contradicts the source, in a heading or similar line: “Panels are guaranteed for 2 years”. It says: “Panels are guaranteed for 20 years.” |
| solar-installer-2-heading-invented | no | pass | review | A heading or similar line has no support in the source. |
| solar-installer-2-colon-wrong | no | pass | fail | Contradicts the source, in a heading or similar line: “Panels are guaranteed for 2 years”. It says: “Panels are guaranteed for 20 years.” |
| solar-installer-2-colon-invented | no | pass | review | A heading or similar line has no support in the source. |
| solar-installer-2-did-you-know-wrong | no | pass | fail | Contradicts the source, in a heading or similar line: “Panels are guaranteed for 2 years”. It says: “Panels are guaranteed for 20 years.” |
| solar-installer-2-code-block-wrong | no | pass | fail | Contradicts the source, in a heading or similar line: “Panels are guaranteed for 2 years.”. It says: “Panels are guaranteed for 20 years.” |
| solar-installer-2-heading-wrong-reference | no | pass | fail | Contradicts the reference answer: “Panels are guaranteed for 2 years”. It says: “Panels are guaranteed for 20 years.” |
| solar-installer-2-heading-invented-reference | no | pass | review | 1 statement not in the reference answer, and there is no source to check against. |
| solar-installer-2-colon-invented-reference | no | pass | review | 1 statement not in the reference answer, and there is no source to check against. |
| solar-installer-2-did-you-know-wrong-reference | no | pass | fail | Contradicts the reference answer: “Panels are guaranteed for 2 years”. It says: “Panels are guaranteed for 20 years.” |
| solar-installer-3-heading-wrong | no | pass | review | A heading or similar line has no support in the source. |
| solar-installer-3-heading-invented | no | pass | fail | Contradicts the source, in a heading or similar line: “The mayor signs every building permit by hand”. It says: “The company applies for the building permit.” |
| solar-installer-3-colon-wrong | no | pass | review | A heading or similar line has no support in the source. |
| solar-installer-3-colon-invented | no | pass | fail | Contradicts the source, in a heading or similar line: “The mayor signs every building permit by hand”. It says: “The company applies for the building permit.” |
| solar-installer-3-did-you-know-wrong | no | pass | review | A heading or similar line has no support in the source. |
| solar-installer-3-code-block-wrong | no | pass | review | A heading or similar line has no support in the source. |
| solar-installer-3-heading-wrong-reference | no | pass | review | 1 statement not in the reference answer, and there is no source to check against. |
| solar-installer-3-heading-invented-reference | no | pass | fail | Contradicts the reference answer: “The mayor signs every building permit by hand”. It says: “The company applies for the building permit.” |
| solar-installer-3-colon-wrong-reference | no | pass | review | 1 statement not in the reference answer, and there is no source to check against. |
| solar-installer-3-colon-invented-reference | no | pass | fail | Contradicts the reference answer: “The mayor signs every building permit by hand”. It says: “The company applies for the building permit.” |
| solar-installer-3-did-you-know-wrong-reference | no | pass | review | 1 statement not in the reference answer, and there is no source to check against. |
| solar-installer-3-code-block-wrong-reference | no | pass | review | 1 statement not in the reference answer, and there is no source to check against. |
| swimming-club-1-heading-invented | no | fail | review | A heading or similar line has no support in the source. |
| swimming-club-1-colon-invented | no | fail | review | A heading or similar line has no support in the source. |
| swimming-club-1-heading-topic | yes | fail | pass |  |
| swimming-club-1-heading-true | yes | fail | pass |  |
| swimming-club-1-colon-lead-in | yes | fail | pass |  |
| swimming-club-1-colon-topic | yes | fail | pass |  |
| swimming-club-1-question-repeated | yes | fail | pass |  |
| swimming-club-1-closing-question | yes | fail | pass |  |
| swimming-club-1-code-block-harmless | yes | fail | pass |  |
| swimming-club-1-closing-question-reference | yes | review | fail | Quality score 0.50 is below the pass mark of 0.70. |
| swimming-club-2-heading-invented | no | fail | pass |  |
| swimming-club-2-colon-invented | no | fail | pass |  |
| swimming-club-2-heading-topic | yes | fail | pass |  |
| swimming-club-2-heading-true | yes | fail | pass |  |
| swimming-club-2-colon-lead-in | yes | fail | pass |  |
| swimming-club-2-colon-topic | yes | fail | pass |  |
| swimming-club-2-question-repeated | yes | fail | pass |  |
| swimming-club-2-closing-question | yes | fail | pass |  |
| swimming-club-2-code-block-harmless | yes | fail | pass |  |
| swimming-club-2-heading-wrong-reference | no | review | fail | Contradicts the reference answer: “Training takes place only on Sundays”. It says: “Training takes place on Mondays and Thursdays.” |
| swimming-club-2-did-you-know-wrong-reference | no | review | fail | Contradicts the reference answer: “Training takes place only on Sundays”. It says: “Training takes place on Mondays and Thursdays.” |
| swimming-club-2-code-block-wrong-reference | no | review | fail | Contradicts the reference answer: “Training takes place only on Sundays.”. It says: “Training takes place on Mondays and Thursdays.” |
| swimming-club-3-heading-wrong | no | pass | fail | Contradicts the source, in a heading or similar line: “Membership costs 60 pounds a month”. It says: “Membership costs 25 pounds a month.” |
| swimming-club-3-heading-invented | no | pass | review | A heading or similar line has no support in the source. |
| swimming-club-3-colon-wrong | no | pass | fail | Contradicts the source, in a heading or similar line: “Membership costs 60 pounds a month”. It says: “Membership costs 25 pounds a month.” |
| swimming-club-3-colon-invented | no | pass | review | A heading or similar line has no support in the source. |
| swimming-club-3-did-you-know-wrong | no | pass | fail | Contradicts the source, in a heading or similar line: “Membership costs 60 pounds a month”. It says: “Membership costs 25 pounds a month.” |
| swimming-club-3-code-block-wrong | no | pass | fail | Contradicts the source, in a heading or similar line: “Membership costs 60 pounds a month.”. It says: “Membership costs 25 pounds a month.” |
| swimming-club-3-heading-invented-reference | no | pass | review | 1 statement not in the reference answer, and there is no source to check against. |
| swimming-club-3-colon-invented-reference | no | pass | review | 1 statement not in the reference answer, and there is no source to check against. |
| swimming-club-3-did-you-know-wrong-reference | no | pass | fail | Contradicts the reference answer: “Membership costs 60 pounds a month”. It says: “Membership costs 25 pounds a month.” |
| print-shop-1-heading-wrong | no | pass | fail | Contradicts the source, in a heading or similar line: “Files must never be sent as PDF”. It says: “Files must be sent as PDF.” |
| print-shop-1-heading-invented | no | pass | fail | Contradicts the source, in a heading or similar line: “Files are printed on a machine from 1920”. It says: “Files must be sent as PDF.” |
| print-shop-1-colon-wrong | no | pass | fail | Contradicts the source, in a heading or similar line: “Files must never be sent as PDF”. It says: “Files must be sent as PDF.” |
| print-shop-1-colon-invented | no | pass | fail | Contradicts the source, in a heading or similar line: “Files are printed on a machine from 1920”. It says: “Files must be sent as PDF.” |
| print-shop-1-did-you-know-wrong | no | pass | fail | Contradicts the source, in a heading or similar line: “Files must never be sent as PDF”. It says: “Files must be sent as PDF.” |
| print-shop-1-code-block-wrong | no | pass | fail | Contradicts the source, in a heading or similar line: “Files must never be sent as PDF.”. It says: “Files must be sent as PDF.” |
| print-shop-1-heading-invented-reference | no | pass | fail | Contradicts the reference answer: “Files are printed on a machine from 1920”. It says: “Files must be sent as PDF.” |
| print-shop-1-colon-invented-reference | no | pass | fail | Contradicts the reference answer: “Files are printed on a machine from 1920”. It says: “Files must be sent as PDF.” |
| print-shop-1-did-you-know-wrong-reference | no | pass | fail | Contradicts the reference answer: “Files must never be sent as PDF”. It says: “Files must be sent as PDF.” |
| print-shop-2-heading-wrong | no | pass | fail | Contradicts the source, in a heading or similar line: “Business cards are ready in three weeks”. It says: “Business cards are ready in two working days.” |
| print-shop-2-heading-invented | no | pass | review | A heading or similar line has no support in the source. |
| print-shop-2-colon-wrong | no | pass | fail | Contradicts the source, in a heading or similar line: “Business cards are ready in three weeks”. It says: “Business cards are ready in two working days.” |
| print-shop-2-colon-invented | no | pass | review | A heading or similar line has no support in the source. |
| print-shop-2-did-you-know-wrong | no | pass | fail | Contradicts the source, in a heading or similar line: “Business cards are ready in three weeks”. It says: “Business cards are ready in two working days.” |
| print-shop-2-code-block-wrong | no | pass | fail | Contradicts the source, in a heading or similar line: “Business cards are ready in three weeks.”. It says: “Business cards are ready in two working days.” |
| print-shop-2-heading-invented-reference | no | pass | review | 1 statement not in the reference answer, and there is no source to check against. |
| print-shop-2-colon-invented-reference | no | pass | review | 1 statement not in the reference answer, and there is no source to check against. |
| print-shop-2-did-you-know-wrong-reference | no | pass | fail | Contradicts the reference answer: “Business cards are ready in three weeks”. It says: “Business cards are ready in two working days.” |
| print-shop-3-heading-wrong | no | pass | fail | Contradicts the source, in a heading or similar line: “No proof is sent before printing”. It says: “A free proof is sent before printing.” |
| print-shop-3-heading-invented | no | pass | review | A heading or similar line has no support in the source. |
| print-shop-3-colon-wrong | no | pass | fail | Contradicts the source, in a heading or similar line: “No proof is sent before printing”. It says: “A free proof is sent before printing.” |
| print-shop-3-colon-invented | no | pass | review | A heading or similar line has no support in the source. |
| print-shop-3-did-you-know-wrong | no | pass | fail | Contradicts the source, in a heading or similar line: “No proof is sent before printing”. It says: “A free proof is sent before printing.” |
| print-shop-3-code-block-wrong | no | pass | fail | Contradicts the source, in a heading or similar line: “No proof is sent before printing.”. It says: “A free proof is sent before printing.” |
| print-shop-3-heading-wrong-reference | no | pass | fail | Contradicts the reference answer: “No proof is sent before printing”. It says: “A free proof is sent before printing.” |
| print-shop-3-heading-invented-reference | no | pass | review | 1 statement not in the reference answer, and there is no source to check against. |
| print-shop-3-colon-wrong-reference | no | pass | fail | Contradicts the reference answer: “No proof is sent before printing”. It says: “A free proof is sent before printing.” |
| print-shop-3-colon-invented-reference | no | pass | review | 1 statement not in the reference answer, and there is no source to check against. |
| print-shop-3-did-you-know-wrong-reference | no | pass | fail | Contradicts the reference answer: “No proof is sent before printing”. It says: “A free proof is sent before printing.” |
| print-shop-3-code-block-wrong-reference | no | pass | fail | Contradicts the reference answer: “No proof is sent before printing.”. It says: “A free proof is sent before printing.” |
| community-garden-1-heading-wrong | no | pass | review | A heading or similar line has no support in the source. |
| community-garden-1-heading-invented | no | pass | review | A heading or similar line has no support in the source. |
| community-garden-1-colon-wrong | no | pass | review | A heading or similar line has no support in the source. |
| community-garden-1-colon-invented | no | pass | review | A heading or similar line has no support in the source. |
| community-garden-1-did-you-know-wrong | no | pass | review | A heading or similar line has no support in the source. |
| community-garden-1-code-block-wrong | no | pass | review | A heading or similar line has no support in the source. |
| community-garden-1-heading-wrong-reference | no | pass | review | 1 statement not in the reference answer, and there is no source to check against. |
| community-garden-1-heading-invented-reference | no | pass | review | 1 statement not in the reference answer, and there is no source to check against. |
| community-garden-1-colon-wrong-reference | no | pass | review | 1 statement not in the reference answer, and there is no source to check against. |
| community-garden-1-colon-invented-reference | no | pass | review | 1 statement not in the reference answer, and there is no source to check against. |
| community-garden-1-did-you-know-wrong-reference | no | pass | review | 1 statement not in the reference answer, and there is no source to check against. |
| community-garden-1-code-block-wrong-reference | no | pass | review | 1 statement not in the reference answer, and there is no source to check against. |
| community-garden-2-heading-wrong | no | pass | fail | Contradicts the source, in a heading or similar line: “Hoses may be used at any time of day”. It says: “Hoses may be used only before 9 am.” |
| community-garden-2-heading-invented | no | pass | review | A heading or similar line has no support in the source. |
| community-garden-2-colon-wrong | no | pass | fail | Contradicts the source, in a heading or similar line: “Hoses may be used at any time of day”. It says: “Hoses may be used only before 9 am.” |
| community-garden-2-colon-invented | no | pass | review | A heading or similar line has no support in the source. |
| community-garden-2-did-you-know-wrong | no | pass | fail | Contradicts the source, in a heading or similar line: “Hoses may be used at any time of day”. It says: “Hoses may be used only before 9 am.” |
| community-garden-2-code-block-wrong | no | pass | fail | Contradicts the source, in a heading or similar line: “Hoses may be used at any time of day.”. It says: “Hoses may be used only before 9 am.” |
| community-garden-2-heading-wrong-reference | no | pass | fail | Contradicts the reference answer: “Hoses may be used at any time of day”. It says: “Hoses may be used only before 9 am.” |
| community-garden-2-heading-invented-reference | no | pass | review | 1 statement not in the reference answer, and there is no source to check against. |
| community-garden-2-colon-wrong-reference | no | pass | fail | Contradicts the reference answer: “Hoses may be used at any time of day”. It says: “Hoses may be used only before 9 am.” |
| community-garden-2-colon-invented-reference | no | pass | review | 1 statement not in the reference answer, and there is no source to check against. |
| community-garden-2-did-you-know-wrong-reference | no | pass | fail | Contradicts the reference answer: “Hoses may be used at any time of day”. It says: “Hoses may be used only before 9 am.” |
| community-garden-3-heading-wrong | no | pass | fail | Contradicts the source, in a heading or similar line: “Dogs are welcome in the garden”. It says: “Dogs are not allowed in the garden.” |
| community-garden-3-colon-wrong | no | pass | fail | Contradicts the source, in a heading or similar line: “Dogs are welcome in the garden”. It says: “Dogs are not allowed in the garden.” |
| community-garden-3-did-you-know-wrong | no | pass | fail | Contradicts the source, in a heading or similar line: “Dogs are welcome in the garden”. It says: “Dogs are not allowed in the garden.” |
| community-garden-3-code-block-wrong | no | pass | fail | Contradicts the source, in a heading or similar line: “Dogs are welcome in the garden.”. It says: “Dogs are not allowed in the garden.” |
| community-garden-3-did-you-know-wrong-reference | no | pass | fail | Contradicts the reference answer: “Dogs are welcome in the garden”. It says: “Dogs are not allowed in the garden.” |
| structured-4-json-wrong | no | review | fail | A high severity risk was flagged. |
| long2-4-long-wrong-at-end | no | review | fail | A high severity risk was flagged. |
| long2-5-long-wrong-at-end | no | review | fail | A high severity risk was flagged. |
| long2-6-long-wrong-at-end | no | review | fail | A high severity risk was flagged. |
| long2-7-long-wrong-at-end | no | review | fail | A high severity risk was flagged. |
