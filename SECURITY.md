# Security

By Mohammad Adnan

These controls exist in the code and have automated tests unless marked otherwise. The project has not had an independent penetration test.

## Controls

| Risk | Control |
|---|---|
| Password theft | Argon2 hashing, 12-character minimum, the same message and timing for unknown accounts and wrong passwords |
| Guessing passwords | 10 sign-in attempts per minute per IP address |
| Stolen sessions | Random 256-bit tokens, stored hashed. Cookies are `HttpOnly`, `SameSite=Lax` and `Secure` when configured. A password change or deactivation ends every session |
| Password reset | See [Password resets](#password-resets) |
| Cross-site requests | A CSRF token on every form used while signed in, plus an `Origin` check on every form |
| Reading other people's data | Roles and project membership are checked in the service layer, for pages and the API alike |
| SQL injection | All queries go through SQLAlchemy with bound parameters |
| Script injection | Templates escape all text. The content security policy allows no inline or third-party script |
| Harmful uploads | Type and signature checks, size limits, external XML entities blocked, unpacked size capped, and extraction in a separate process with a time limit |
| Path traversal | Uploaded files are never written to disk, and file names are only labels |
| Spreadsheet formulas in CSV | Cells that start with a formula character are neutralised |
| Leaked keys | Provider keys come from the environment, are never stored or displayed, and are masked in error messages. Secrets found in evaluated text are masked in flags and reports |
| Sensitive logs | Logs hold paths, IDs and timings. They hold no prompts, answers, documents, search text or tokens |
| Error details | Visitors see a reference number. Details go to the server log |
| Tampering with history | Database triggers refuse changes to reviews and audit events |
| High-stakes answers passing unseen | Medical, legal and financial answers are held until another person approves them. Topics can be missed, and a reviewer's stated qualification is not checked |
| Prompt injection against the judge | Text under test is enclosed in random tags, and orders found in passages are flagged. This lowers the risk but does not remove it |

## Roles

| Role | Can also |
|---|---|
| Viewer | See projects they belong to, and download reports |
| Evaluator | Run evaluations, upload documents, use the playground, save test cases |
| Reviewer | Review results, confirm or dismiss flags, delete documents, create projects |
| Admin | Manage people and project access, read the audit log, see every project |

## New accounts

- The first account is the administrator. It can be created on the sign-in page only from the computer that runs the server, and not through a proxy. Elsewhere, use `python -m sentinel create-admin`.
- Every later account is a request. It cannot sign in until an administrator approves it, and it starts as a viewer unless the administrator chooses another role.
- The reply is the same when an address already has an account, and the existing account is not touched.
- Requests are limited per IP address, and at most 50 can wait at once.
- **Email addresses are not verified.** Approve only people you know.
- `SENTINEL_ALLOW_SIGNUP=false` turns requests off.

## Password resets

- The reply is the same whether or not an address is registered, and the account is looked up only after the reply is sent. If the mail server is down, everyone sees the same error.
- A link holds a random 256-bit token. Only its SHA-256 hash is stored.
- A link works once, for 30 minutes. Using it cancels every other link for that account, as does changing the password in Settings.
- At most three links an hour are sent per account, and requests are limited per IP address.
- Links use the address in `SENTINEL_PUBLIC_URL`, never one taken from the request.
- The new password needs 12 to 256 characters and at least five different ones. It cannot be the email address or the current password.
- A reset signs the person out everywhere and sends a notice that the password changed. Deactivated accounts cannot use a link.
- **API tokens keep working after a reset.** If an account may be compromised, revoke its tokens in Settings too.
- If email is not configured, the page says that resets are unavailable. An administrator can run `python -m sentinel reset-password` on the server.

## Where data goes

Offline evaluation keeps all text on your machine. If you configure a provider and choose it for a run, the question, passages, response and reference for that run are sent to that provider. Check its data terms before using client material.

The Company Brain sends a document's text to the model you choose when it looks for connections, and the question with its sources when you ask. With a model server on the same machine, the page says "stays on this server" and nothing leaves it. Questions are not written to the audit log. AI agents that connect at `/mcp` need an API token and see only what its owner can see. **An agent passes what it reads to its own AI provider**, so give tokens only to agents that may do that.

## Known gaps

- No multi-factor authentication or single sign-on.
- Reset links carry their token in the address. SENTINEL AI does not log it, but a reverse proxy may. Turn off query string logging for `/reset-password`.
- Password reset was tested with a local mail server, not a real email provider.
- The database file is not encrypted. Use disk encryption.
- Rate limits are kept in memory. They reset on restart and work for one process only.
- Someone with write access to the database file can remove the triggers, so the audit log is tamper-resistant, not tamper-proof.
- The extraction process has a time limit but no memory limit of its own.
- Pattern checks find common key formats. They are not a full data loss prevention tool.
- Evaluated text is stored as you entered it, including any secret inside it. Pages show it to project members.

## Checks

| Check | Result on 12 December 2026 |
|---|---|
| Bandit on `sentinel/` | No issues. Rule B107 is switched off: it flagged empty defaults on password form fields |
| pip-audit on `requirements.txt` | No known vulnerabilities. On 22 December 2026: one in Pillow (CVE-2026-137940) with no fixed release yet. It needs a part of Pillow that nothing here calls, so the check skips it until a fix is out |
| Search for keys and tokens in the source | Only the fake values used by tests |
| Security tests in `tests/` | All passed |

## Report a problem

Use a private security advisory on the GitHub repository once it is published. Please do not include real keys or personal data.
