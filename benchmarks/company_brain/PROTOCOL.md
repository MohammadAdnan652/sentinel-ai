# Company Brain benchmark: rules fixed before the first model run

Written on 22 December 2026, before any model had answered a question from this set.

**Question.** Does following connections between people, decisions and projects help a model answer questions about a company, compared with only searching the text? And does SENTINEL AI notice when the answer is wrong?

**Material.** Tidewell is a made-up company: 17 short documents, 38 questions and 35 hand-listed connections. It uses no real company's data. The other made-up company, Marlow & Finch, ships with the app and was used while the feature was built. No prompt or rule was tried on Tidewell. `tidewell.sha256` locks the files.

| Questions | Count | What they need |
|---|---|---|
| Single | 8 | One sentence of one document |
| Two steps | 10 | Two linked facts |
| Three steps | 6 | Three linked facts |
| Replaced | 7 | The newer of two decisions |
| Not in the documents | 7 | Saying that the documents do not say |

**Three ways to answer.** The model, instruction and question stay the same. Only the sources differ.
1. `search`: the 4 passages closest in meaning. This is ordinary document search.
2. `more search`: the 10 closest passages, the most the app allows. This control shows whether extra text alone explains a gain.
3. `connections`: the 4 closest passages, plus up to 30 connections. The model under test read them from the documents itself. The hand-listed ones are never used here. If a model's list cannot be read for a document, that document has no connections, and the number of such documents is reported.

**Main score, by fixed rule.** An answer is right if it holds every expected name or number and does not say that the sources lack the answer. For the last group, it is right if it says that they do. The exact rule is `is_right` in `run.py`.

**Second score.** Claude reads each question, the expected answer and the given answer, without being told the way or the model, and says right or wrong. Agreement between the two scores is reported. When they differ, the main score is not changed.

**Reading connections.** Found: the share of the hand-listed connections whose two names the model linked. Correct: the share of kept connections that Claude, reading the quote and its passage, says are stated there.

**Catching mistakes.** Every answer is also checked by SENTINEL AI, which sees neither the expected answer nor the scores. Reported together: the share of wrong answers it does not mark "supported", and the share of right answers it does not mark "supported".

**One run each.** Prompts, rules and questions are not changed after the first run, whatever the result. A technical failure, such as a crash or a missing reply, may be repeated and is noted. If a mistake is found in a question, it stays in the results and is noted.

**Limits, known in advance.** Claude wrote the documents, the questions and the app, and is also the second scorer and one of the tested models. No person has checked the labels. The set is small, so a difference of two or three questions means little. The text is clean English. With only 17 short documents, 10 passages hold more than half the company, which favours `more search` in a way that a real company would not.
