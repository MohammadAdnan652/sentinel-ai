# Roadmap

By Mohammad Adnan

Ideas in order of value. None of these exist yet.

**Next: prove what is unverified**
1. Test one live call to OpenAI and Anthropic. A local OpenAI-compatible server was tested on 22 December 2026.
2. Test the app as a long-running service on a Linux server behind HTTPS.
3. Measure the LLM judge against human labels.

**Then: better evidence**
4. Give the Company Brain connections together with more passages, and test that on hundreds of long documents with questions written by a person.
5. Tell the reader when an answer is true but does not answer the question. Hold back fewer right answers: still about one in four.
6. Enlarge the benchmark with real, permitted, independently labelled examples.
7. Let two reviewers grade the same result and report their agreement.
8. Import test cases from CSV.
9. Show confidence intervals for small samples.

**Later: larger teams**
10. PostgreSQL and a separate worker process.
11. Single sign-on and multi-factor authentication.
12. Scheduled evaluations with alerts when quality drops.
13. Languages other than English.
