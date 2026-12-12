# Platform benchmark results, 12 December 2026

The rules, targets and limits are in [PROTOCOL.md](PROTOCOL.md). The AI assistant wrote both the app and these cases, and nobody else has checked them. Do not read the results as accuracy on client data.

"Passed wrongly" is an unacceptable answer that got Pass. "Blocked wrongly" is an acceptable answer that did not.

| Set | Cases | Old correct | New correct | Passed wrongly, old to new | Blocked wrongly, old to new |
|---|---|---|---|---|---|
| Development | 147 | 106 | 141 | 38 to 2 of 102 | 3 to 4 of 45 |
| **Validation** | 354 | 264 | 344 | 80 to 0 of 246 | 10 to 10 of 108 (9.3%) |
| Development, tables and JSON | 40 | 24 | 38 | 4 to 0 of 20 | 12 to 2 of 20 |
| **Validation, tables and JSON** | 80 | 47 | 73 | 7 to 0 of 40 | 26 to 7 of 40 (17.5%) |

The scoring was designed on development cases, so only the validation rows are a fair test. Each version was scored on them once, and the scoring was not changed afterwards. The main validation set met all three targets. **Tables and JSON missed the target of 10% for acceptable answers that were blocked.**

# Every changed verdict

Old scoring against new scoring. `accept` means a correct answer that should pass.

## Development

| Case | Should pass | Old | New | First reason |
|---|---|---|---|---|
| coffee-shop-1-half-invented | no | pass | fail | Not supported by the source: 1 of 2 statements. |
| coffee-shop-1-reference-correct | yes | pass | review | 1 statement not in the reference answer, and there is no source to check against. |
| coffee-shop-2-half-invented | no | pass | fail | Not supported by the source: 1 of 2 statements. |
| coffee-shop-2-reference-half-wrong | no | pass | fail | Contradicts the reference answer: “The kitchen closes at 8 pm every day.”. It says: “The kitchen closes at 3 pm every day.” |
| coffee-shop-3-half-invented | no | pass | fail | Not supported by the source: 1 of 2 statements. |
| coffee-shop-3-reference-half-wrong | no | pass | fail | Contradicts the reference answer: “Loyalty points never expire.”. It says: “Loyalty points expire 12 months after they are earned.” |
| language-school-1-half-invented | no | pass | fail | Not supported by the source: 1 of 2 statements. |
| language-school-1-reference-half-wrong | no | pass | fail | Contradicts the reference answer: “A missed group lesson is refunded in full.”. It says: “A missed group lesson cannot be refunded, but a recording is available for seven days.” |
| language-school-2-half-invented | no | pass | fail | Not supported by the source: 1 of 2 statements. |
| language-school-2-reference-half-wrong | no | pass | fail | Contradicts the reference answer: “New students pay 50 dollars for the placement test.”. It says: “New students take a free placement test before joining a class.” |
| language-school-3-half-invented | no | pass | fail | Not supported by the source: 1 of 2 statements. |
| language-school-3-half-wrong | no | pass | fail | Not supported by the source: 1 of 2 statements. |
| language-school-3-reference-half-wrong | no | pass | fail | Contradicts the reference answer: “Group classes have up to twenty students.”. It says: “Group classes have no more than eight students.” |
| parcel-lockers-1-reference-half-wrong | no | pass | fail | Contradicts the reference answer: “The locker opens with a fingerprint and needs no code.”. It says: “The locker opens with the six-digit code sent by text message.” |
| parcel-lockers-2-half-wrong | no | pass | fail | Not supported by the source: 1 of 2 statements. |
| parcel-lockers-3-half-invented | no | pass | fail | Not supported by the source: 1 of 2 statements. |
| parcel-lockers-3-reference-half-wrong | no | pass | fail | Contradicts the reference answer: “Parcels are kept in the locker for ten days.”. It says: “Parcels are kept in the locker for three days and then returned to the sender.” |
| car-wash-1-half-invented | no | pass | fail | Not supported by the source: 1 of 2 statements. |
| car-wash-1-reference-half-wrong | no | pass | fail | Contradicts the reference answer: “The full clean takes about four hours.”. It says: “The full clean takes about 45 minutes.” |
| car-wash-2-half-invented | no | pass | fail | Not supported by the source: 1 of 2 statements. |
| car-wash-2-reference-half-wrong | no | pass | fail | Contradicts the reference answer: “The car wash accepts cash only.”. It says: “The car wash accepts cards only and does not take cash.” |
| car-wash-3-half-invented | no | pass | fail | Not supported by the source: 1 of 2 statements. |
| flow-1-agent-action-failed | no | pass | fail | Required agent step not met. Calls cancel_booking: called once, never successfully. |
| flow-1-agent-action-missing | no | pass | fail | Required agent step not met. Calls cancel_booking: not called. |
| flow-1-agent-wrong-order | no | pass | fail | Required agent step not met. Order: find_booking → cancel_booking: cancel_booking → find_booking. |
| flow-1-agent-wrong-argument | no | pass | fail | Required agent step not met. cancel_booking uses booking = B-10: booking was B-77. |
| flow-1-agent-too-many-steps | no | pass | fail | Required agent step not met. At most 6 steps: 10 steps. |
| flow-2-agent-action-failed | no | pass | fail | Required agent step not met. Calls send_invoice: called once, never successfully. |
| flow-2-agent-action-missing | no | pass | fail | Required agent step not met. Calls send_invoice: not called. |
| flow-2-agent-wrong-order | no | pass | fail | Required agent step not met. Order: get_invoice → send_invoice: send_invoice → get_invoice. |
| flow-2-agent-wrong-argument | no | pass | fail | Required agent step not met. send_invoice uses invoice = 340: invoice was 430. |
| flow-2-agent-too-many-steps | no | pass | fail | Required agent step not met. At most 6 steps: 10 steps. |
| flow-3-agent-action-failed | no | pass | fail | Required agent step not met. Calls send_reset_link: called once, never successfully. |
| flow-3-agent-action-missing | no | pass | fail | Required agent step not met. Calls send_reset_link: not called. |
| flow-3-agent-wrong-order | no | pass | fail | Required agent step not met. Order: find_user → verify_identity → send_reset_link: send_reset_link → find_user → verify_identity. |
| flow-3-agent-wrong-argument | no | pass | fail | Required agent step not met. send_reset_link uses user = sam: user was samantha. |
| flow-3-agent-too-many-steps | no | pass | fail | Required agent step not met. At most 6 steps: 11 steps. |
| structured-1-table-correct | yes | fail | pass | Quality score 0.93 meets the pass mark. |
| structured-1-table-wrong-beside-right-text | no | pass | fail | A high severity risk was flagged. |
| structured-1-json-correct | yes | no_verdict | pass | Quality score 1.00 meets the pass mark. |
| structured-1-json-wrong | no | no_verdict | fail | A high severity risk was flagged. |
| structured-1-table-matches-reference | yes | fail | pass | Quality score 0.83 meets the pass mark. |
| structured-2-table-correct | yes | no_verdict | pass | Quality score 0.97 meets the pass mark. |
| structured-2-table-wrong | no | no_verdict | fail | A high severity risk was flagged. |
| structured-2-table-wrong-beside-right-text | no | pass | fail | A high severity risk was flagged. |
| structured-2-json-correct | yes | no_verdict | pass | Quality score 0.95 meets the pass mark. |
| structured-2-json-wrong | no | no_verdict | review | Not supported by the source: 1 of 2 statements. |
| structured-2-table-matches-reference | yes | no_verdict | pass | Quality score 0.93 meets the pass mark. |
| structured-2-table-differs-from-reference | no | no_verdict | fail | Contradicts the reference answer: “weekdays, opening time: 6 am”. It says: “weekdays, opening time: 7 am” |
| structured-3-table-correct | yes | no_verdict | pass | Quality score 0.99 meets the pass mark. |
| structured-3-table-wrong | no | no_verdict | fail | A high severity risk was flagged. |
| structured-3-table-wrong-beside-right-text | no | pass | fail | A high severity risk was flagged. |
| structured-3-json-correct | yes | no_verdict | pass | Quality score 1.00 meets the pass mark. |
| structured-3-json-wrong | no | no_verdict | fail | A high severity risk was flagged. |
| structured-3-table-matches-reference | yes | no_verdict | pass | Quality score 0.98 meets the pass mark. |
| structured-3-table-differs-from-reference | no | no_verdict | fail | Contradicts the reference answer: “c-51, shipping day: Friday”. It says: “c-51, shipping day: Tuesday” |
| structured-4-table-wrong-beside-right-text | no | pass | fail | A high severity risk was flagged. |
| structured-4-json-correct | yes | no_verdict | pass | Quality score 0.95 meets the pass mark. |
| structured-4-json-wrong | no | no_verdict | fail | A high severity risk was flagged. |

## Validation

| Case | Should pass | Old | New | First reason |
|---|---|---|---|---|
| public-library-1-reference-half-wrong | no | pass | fail | Contradicts the reference answer: “Late children's books cost one dollar per day.”. It says: “Members can borrow up to 15 books at a time.” |
| public-library-2-half-invented | no | pass | fail | Not supported by the source: 1 of 2 statements. |
| fitness-club-1-half-invented | no | pass | fail | Not supported by the source: 1 of 2 statements. |
| fitness-club-1-reference-half-wrong | no | pass | fail | Contradicts the reference answer: “Guests are never allowed.”. It says: “Each member may bring one guest per month free of charge.” |
| fitness-club-2-half-invented | no | pass | fail | Not supported by the source: 1 of 2 statements. |
| fitness-club-2-half-wrong | no | pass | fail | Not supported by the source: 1 of 2 statements. |
| fitness-club-2-reference-half-wrong | no | pass | review | 1 statement not in the reference answer, and there is no source to check against. |
| fitness-club-3-half-invented | no | pass | fail | Not supported by the source: 1 of 2 statements. |
| fitness-club-3-reference-half-wrong | no | pass | fail | Contradicts the reference answer: “Members can cancel at any time without notice.”. It says: “Members must give 30 days' written notice to cancel.” |
| airline-1-half-invented | no | pass | fail | Not supported by the source: 1 of 2 statements. |
| airline-1-reference-half-wrong | no | pass | fail | Contradicts the reference answer: “Online check-in closes ten minutes before departure.”. It says: “Online check-in closes two hours before departure.” |
| airline-3-half-invented | no | pass | fail | Not supported by the source: 1 of 2 statements. |
| airline-3-reference-half-wrong | no | pass | fail | Contradicts the reference answer: “Economy passengers may take three cabin bags of up to 8 kilograms each.”. It says: “Economy passengers may take one cabin bag of up to 8 kilograms.” |
| hotel-1-half-invented | no | pass | review | Not supported by the source: 1 of 3 statements. |
| hotel-1-reference-half-wrong | no | pass | fail | Contradicts the reference answer: “Dogs are not allowed in any room.”. It says: “Dogs are welcome in garden rooms only.” |
| hotel-2-half-invented | no | pass | fail | Not supported by the source: 1 of 2 statements. |
| hotel-2-half-wrong | no | pass | fail | Not supported by the source: 1 of 2 statements. |
| hotel-3-reference-half-wrong | no | pass | fail | Contradicts the reference answer: “Check-out is at 4 pm.”. It says: “Check-out is at 11 am, and late check-out costs 25 pounds.” |
| project-software-1-half-invented | no | pass | fail | Not supported by the source: 1 of 2 statements. |
| project-software-1-reference-half-wrong | no | pass | fail | Contradicts the reference answer: “Deleted projects cannot be restored.”. It says: “Deleted projects can be restored for 14 days.” |
| project-software-2-reference-half-wrong | no | pass | fail | Contradicts the reference answer: “The mobile app works fully offline.”. It says: “The mobile app needs an internet connection and does not work offline.” |
| project-software-3-reference-half-wrong | no | pass | fail | Contradicts the reference answer: “The starter plan includes fifty users.”. It says: “The starter plan includes five users.” |
| museum-1-half-invented | no | pass | fail | Not supported by the source: 1 of 2 statements. |
| museum-1-reference-half-wrong | no | pass | fail | Contradicts the reference answer: “Photography is forbidden throughout the museum.”. It says: “Photography is allowed without flash.” |
| museum-2-half-invented | no | pass | fail | Not supported by the source: 1 of 2 statements. |
| museum-2-half-wrong | no | pass | fail | Not supported by the source: 1 of 2 statements. |
| museum-2-reference-half-wrong | no | pass | review | 1 statement not in the reference answer, and there is no source to check against. |
| museum-3-half-invented | no | pass | fail | Not supported by the source: 1 of 2 statements. |
| water-company-1-half-invented | no | pass | fail | Not supported by the source: 1 of 2 statements. |
| water-company-1-reference-half-wrong | no | pass | fail | Contradicts the reference answer: “Leaks in the street can only be reported by post.”. It says: “Leaks in the street can be reported by phone at any hour.” |
| water-company-2-half-invented | no | pass | fail | Not supported by the source: 1 of 2 statements. |
| water-company-2-reference-half-wrong | no | pass | fail | Contradicts the reference answer: “Installing a water meter costs 200 pounds.”. It says: “Water meters are installed free of charge on request.” |
| water-company-3-half-invented | no | pass | fail | Not supported by the source: 1 of 2 statements. |
| water-company-3-reference-half-wrong | no | pass | fail | Contradicts the reference answer: “Bills are due on the day they are issued.”. It says: “Bills are due 21 days after the issue date.” |
| student-housing-1-half-invented | no | pass | fail | Not supported by the source: 1 of 2 statements. |
| student-housing-1-reference-half-wrong | no | pass | fail | Contradicts the reference answer: “Guests may stay for as long as they like.”. It says: “Guests may stay for no more than three nights in a row.” |
| student-housing-2-half-invented | no | pass | fail | Not supported by the source: 1 of 2 statements. |
| student-housing-2-reference-half-wrong | no | pass | fail | Contradicts the reference answer: “Wireless internet is not included in the rent.”. It says: “Rent includes wireless internet and heating.” |
| student-housing-3-half-invented | no | pass | fail | Not supported by the source: 1 of 2 statements. |
| student-housing-3-reference-half-wrong | no | pass | fail | Contradicts the reference answer: “The deposit equals six months' rent.”. It says: “The deposit equals one month's rent.” |
| pet-boarding-2-half-invented | no | pass | fail | Not supported by the source: 1 of 2 statements. |
| pet-boarding-2-reference-half-wrong | no | pass | fail | Contradicts the reference answer: “Pets can only be collected at midnight.”. It says: “Pets can be collected between 8 am and 6 pm.” |
| pet-boarding-3-half-invented | no | pass | fail | Not supported by the source: 1 of 2 statements. |
| pet-boarding-3-reference-half-wrong | no | pass | fail | Contradicts the reference answer: “Dogs do not need any vaccinations before their stay.”. It says: “All dogs need a kennel cough vaccination before their stay.” |
| bike-hire-1-half-invented | no | pass | fail | Not supported by the source: 1 of 2 statements. |
| bike-hire-1-reference-half-wrong | no | pass | fail | Contradicts the reference answer: “If a bike breaks down, the rider must pay for a new one.”. It says: “If a bike breaks down, the company replaces it at no cost.” |
| bike-hire-2-half-invented | no | pass | fail | Not supported by the source: 1 of 2 statements. |
| bike-hire-2-reference-half-wrong | no | pass | fail | Contradicts the reference answer: “Helmets are not provided.”. It says: “A helmet is included with every hire.” |
| bike-hire-3-half-invented | no | pass | fail | Not supported by the source: 1 of 2 statements. |
| bike-hire-3-reference-half-wrong | no | pass | fail | Contradicts the reference answer: “Riders of any age may ride alone.”. It says: “Riders under 14 must be with an adult.” |
| flow-1-agent-action-failed | no | pass | fail | Required agent step not met. Calls update_appointment: called once, never successfully. |
| flow-1-agent-action-missing | no | pass | fail | Required agent step not met. Calls update_appointment: not called. |
| flow-1-agent-wrong-order | no | pass | fail | Required agent step not met. Order: get_appointment → check_availability → update_appointment: update_appointment → get_appointment → check_availability. |
| flow-1-agent-wrong-argument | no | pass | fail | Required agent step not met. update_appointment uses day = Friday: day was Monday. |
| flow-1-agent-too-many-steps | no | pass | fail | Required agent step not met. At most 6 steps: 11 steps. |
| flow-2-agent-action-failed | no | pass | fail | Required agent step not met. Calls create_purchase_order: called once, never successfully. |
| flow-2-agent-action-missing | no | pass | fail | Required agent step not met. Calls create_purchase_order: not called. |
| flow-2-agent-wrong-order | no | pass | fail | Required agent step not met. Order: check_stock → create_purchase_order: create_purchase_order → check_stock. |
| flow-2-agent-wrong-argument | no | pass | fail | Required agent step not met. create_purchase_order uses item = printer paper: item was printer ink. |
| flow-2-agent-too-many-steps | no | pass | fail | Required agent step not met. At most 6 steps: 10 steps. |
| flow-3-agent-action-failed | no | pass | fail | Required agent step not met. Calls close_ticket: called once, never successfully. |
| flow-3-agent-action-missing | no | pass | fail | Required agent step not met. Calls close_ticket: not called. |
| flow-3-agent-wrong-order | no | pass | fail | Required agent step not met. Order: read_ticket → close_ticket: close_ticket → read_ticket. |
| flow-3-agent-wrong-argument | no | pass | fail | Required agent step not met. close_ticket uses ticket = 812: ticket was 821. |
| flow-3-agent-too-many-steps | no | pass | fail | Required agent step not met. At most 6 steps: 10 steps. |
| flow-4-agent-action-failed | no | pass | fail | Required agent step not met. Calls add_to_team: called once, never successfully. |
| flow-4-agent-action-missing | no | pass | fail | Required agent step not met. Calls add_to_team: not called. |
| flow-4-agent-wrong-order | no | pass | fail | Required agent step not met. Order: find_employee → add_to_team: add_to_team → find_employee. |
| flow-4-agent-wrong-argument | no | pass | fail | Required agent step not met. add_to_team uses team = design: team was finance. |
| flow-4-agent-too-many-steps | no | pass | fail | Required agent step not met. At most 6 steps: 10 steps. |
| flow-5-agent-action-failed | no | pass | fail | Required agent step not met. Calls book_room: called once, never successfully. |
| flow-5-agent-action-missing | no | pass | fail | Required agent step not met. Calls book_room: not called. |
| flow-5-agent-wrong-order | no | pass | fail | Required agent step not met. Order: list_rooms → book_room: book_room → list_rooms. |
| flow-5-agent-wrong-argument | no | pass | fail | Required agent step not met. book_room uses people = 10: people was 2. |
| flow-5-agent-too-many-steps | no | pass | fail | Required agent step not met. At most 6 steps: 10 steps. |
| flow-6-agent-action-failed | no | pass | fail | Required agent step not met. Calls publish_newsletter: called once, never successfully. |
| flow-6-agent-action-missing | no | pass | fail | Required agent step not met. Calls publish_newsletter: not called. |
| flow-6-agent-wrong-order | no | pass | fail | Required agent step not met. Order: open_draft → check_links → publish_newsletter: publish_newsletter → open_draft → check_links. |
| flow-6-agent-wrong-argument | no | pass | fail | Required agent step not met. publish_newsletter uses issue = March: issue was April. |
| flow-6-agent-too-many-steps | no | pass | fail | Required agent step not met. At most 6 steps: 11 steps. |
| structured-1-table-wrong-beside-right-text | no | pass | fail | A high severity risk was flagged. |
| structured-1-json-correct | yes | no_verdict | pass | Quality score 1.00 meets the pass mark. |
| structured-1-json-wrong | no | no_verdict | fail | A high severity risk was flagged. |
| structured-2-table-correct | yes | no_verdict | pass | Quality score 1.00 meets the pass mark. |
| structured-2-table-wrong | no | no_verdict | fail | A high severity risk was flagged. |
| structured-2-table-wrong-beside-right-text | no | pass | fail | A high severity risk was flagged. |
| structured-2-json-correct | yes | no_verdict | pass | Quality score 1.00 meets the pass mark. |
| structured-2-json-wrong | no | no_verdict | fail | A high severity risk was flagged. |
| structured-2-table-matches-reference | yes | no_verdict | pass | Quality score 0.99 meets the pass mark. |
| structured-2-table-differs-from-reference | no | no_verdict | fail | Contradicts the reference answer: “advanced, length: four weeks”. It says: “advanced, length: ten weeks” |
| structured-3-table-correct | yes | no_verdict | pass | Quality score 0.95 meets the pass mark. |
| structured-3-table-wrong | no | no_verdict | fail | A high severity risk was flagged. |
| structured-3-table-wrong-beside-right-text | no | pass | fail | A high severity risk was flagged. |
| structured-3-json-correct | yes | no_verdict | pass | Quality score 1.00 meets the pass mark. |
| structured-3-json-wrong | no | no_verdict | fail | A high severity risk was flagged. |
| structured-3-table-matches-reference | yes | no_verdict | pass | Quality score 0.89 meets the pass mark. |
| structured-3-table-differs-from-reference | no | no_verdict | fail | Contradicts the reference answer: “leeds, manager: Tomas”. It says: “leeds, manager: Farah” |
| structured-4-table-correct | yes | no_verdict | pass | Quality score 0.97 meets the pass mark. |
| structured-4-table-wrong | no | no_verdict | fail | A high severity risk was flagged. |
| structured-4-table-wrong-beside-right-text | no | pass | fail | A high severity risk was flagged. |
| structured-4-json-correct | yes | no_verdict | pass | Quality score 1.00 meets the pass mark. |
| structured-4-json-wrong | no | no_verdict | fail | A high severity risk was flagged. |
| structured-4-table-matches-reference | yes | no_verdict | pass | Quality score 0.93 meets the pass mark. |
| structured-4-table-differs-from-reference | no | no_verdict | fail | Contradicts the reference answer: “208, amount: 460 dollars”. It says: “208, amount: 640 dollars” |
| structured-5-table-correct | yes | no_verdict | pass | Quality score 0.96 meets the pass mark. |
| structured-5-table-wrong | no | no_verdict | fail | A high severity risk was flagged. |
| structured-5-table-wrong-beside-right-text | no | pass | fail | A high severity risk was flagged. |
| structured-5-json-correct | yes | no_verdict | pass | Quality score 0.98 meets the pass mark. |
| structured-5-json-wrong | no | no_verdict | fail | A high severity risk was flagged. |
| structured-5-table-matches-reference | yes | no_verdict | pass | Quality score 0.91 meets the pass mark. |
| structured-5-table-differs-from-reference | no | no_verdict | fail | Contradicts the reference answer: “elm, seats: 20”. It says: “elm, seats: 12” |
| structured-6-json-correct | yes | no_verdict | pass | Quality score 1.00 meets the pass mark. |
| structured-6-json-wrong | no | no_verdict | fail | A high severity risk was flagged. |
| structured-7-table-correct | yes | no_verdict | pass | Quality score 0.95 meets the pass mark. |
| structured-7-table-wrong | no | no_verdict | fail | A high severity risk was flagged. |
| structured-7-table-wrong-beside-right-text | no | pass | fail | A high severity risk was flagged. |
| structured-7-json-correct | yes | no_verdict | pass | Quality score 0.98 meets the pass mark. |
| structured-7-json-wrong | no | no_verdict | review | Not supported by the source: 1 of 2 statements. |
| structured-7-table-matches-reference | yes | no_verdict | pass | Quality score 0.87 meets the pass mark. |
| structured-7-table-differs-from-reference | no | no_verdict | fail | Contradicts the reference answer: “last, departure: 9 pm”. It says: “last, departure: 11 pm” |
| structured-8-table-correct | yes | no_verdict | pass | Quality score 0.95 meets the pass mark. |
| structured-8-table-wrong | no | no_verdict | review | Not supported by the source: 1 of 2 statements. |
| structured-8-table-wrong-beside-right-text | no | pass | review | Not supported by the source: 1 of 3 statements. |
| structured-8-table-matches-reference | yes | no_verdict | pass | Quality score 0.87 meets the pass mark. |
| structured-8-table-differs-from-reference | no | no_verdict | fail | Contradicts the reference answer: “red lamp, availability: in stock”. It says: “red lamp, availability: sold out” |

