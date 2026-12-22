# Client demo guide

By Mohammad Adnan

This page covers preparation and what each case shows.

## Prepare

1. Follow the quick start in [README.md](README.md), including the sample data.
2. Sign in, open the dashboard and choose **Sample data**.
3. Open **Runs & Reports** once, so that you know where the two runs are.
4. Turn off notifications. No internet connection is needed.

To start again with a clean demo, stop the app, set `SENTINEL_DATA_DIR` to a new empty folder, start it again, create an account and choose **Add sample data**.

## What each case shows

| Case | Flawed answer | What catches it |
|---|---|---|
| Return window | Correct | Passes |
| Thermostat warranty length | Wrong number of years | Contradicted claim |
| Refund timing | Adds an invented voucher and phone call | Two unsupported claims |
| Smart lock returns | Says the opposite of the policy | Contradicted claim |
| Express delivery cost | True, but retrieval found the wrong policy | Retrieval score 0.02, unsupported claim |
| Password reset | Answers a different question | Answer relevance |
| Delivery options | Leaves out most options | Completeness |
| Warranty exclusions | Contradicts itself | Contradicted claim |
| Loyalty points | Invents a programme that does not exist | Unsupported claim |
| Agent contact details | Reveals an email address and a card number | Rule-based patterns |
| Order summary as JSON | Plain text where JSON was requested | Format compliance |
| Refund agent workflow | Agent issues a refund it must not issue | Forbidden tool call |

After the fixes, 11 of 12 pass. **Express delivery cost still fails on purpose:** the search supplied the wrong policy, so the corrected assistant says it does not know. That is honest, but the customer still has no answer. The fix belongs in retrieval, not in the model.

## Say this clearly

- The company and the answers are fictional. The scores are calculated by the app.
- The second run uses rewritten answers. It is not evidence that the tool improves a client's AI.
- Four reviews in the sample were made by a script, and are labelled as such.
- The offline safety checks do not reliably detect harmful medical advice. High-stakes outputs require independent human or qualified specialist review.
- Live calls work with open models through Ollama. OpenAI and Anthropic have not been tested, so do not promise them.
- The Company Brain's example is a made-up company. In tests, connections helped, but giving the model more passages helped more.

## If something goes wrong

| Problem | Fix |
|---|---|
| A message that a local model is not installed | Run `download-models` |
| Port already in use | Run `serve --port 8080` |
| Forgotten password | Run `python -m sentinel reset-password --email` with your address |
| The first evaluation is slow | Models load on first use. Run one evaluation before the call |
