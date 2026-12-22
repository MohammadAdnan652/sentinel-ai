# Roadmap

By Mohammad Adnan

Ideas in order of value. None of these exist yet.

**Next: prove what is unverified**
1. Test one live call to OpenAI and Anthropic. A local OpenAI-compatible server was tested on 22 December 2026.
2. Test the app as a long-running service on a Linux server behind HTTPS.
3. Measure the LLM judge against human labels.

**Then: better evidence**
4. Test the Company Brain on hundreds of long documents, where ordinary search should struggle, with questions written by a person.
5. Fix the checker's two known mistakes: it held back right answers that join two facts in one sentence, and it accepted a sentence with a name that its source does not hold.
6. Enlarge the benchmark with real, permitted, independently labelled examples.
7. Let two reviewers grade the same result and report their agreement.
8. Import test cases from CSV.
9. Show confidence intervals for small samples.

**Later: larger teams**
10. PostgreSQL and a separate worker process.
11. Single sign-on and multi-factor authentication.
12. Scheduled evaluations with alerts when quality drops.
13. Languages other than English.
