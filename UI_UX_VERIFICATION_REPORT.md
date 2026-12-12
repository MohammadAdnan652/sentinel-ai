# UI and UX verification report

SENTINEL AI 0.1.0, by Mohammad Adnan. Checked on 12 December 2026 in Microsoft Edge on Windows 11.

## Result

Every page was redesigned, and password reset was added. At the time, all 336 automated tests passed with 92% coverage. One thing could not be checked: password reset through a real email provider.

All scores in the screenshots come from synthetic sample data.

## Design system

| Part | Choice |
|---|---|
| Layout | Dark navy sidebar with four groups, breadcrumb bar and white cards. The sidebar collapses to icons, and becomes a menu on phones |
| Color | One blue for actions. Green, amber and red are used for status, with an icon or word beside them |
| Charts | Colors tested for color-blind viewers in light and dark mode. Each model keeps its color when filters change |
| Themes | Light and dark. The choice is remembered |
| Building blocks | Shared cards, tables, tags, tabs, filters, tooltips, dialogs, messages and empty pages |
| Safety | No outside fonts, scripts or images, so the strict content security policy is unchanged |

## What changed

| Page | Main improvements |
|---|---|
| Dashboard | Four-step guide, date shortcuts, quality trend, risk ring, scores by metric |
| Human Review | Queue and answer side by side, expected answer beside the AI answer, then the next answer opens |
| Runs & Reports | Search, status tabs, PDF and CSV on every row |
| Model Comparison | Quality and pass rate charts, score by metric |
| Evaluation Lab | Three numbered steps. Shows which checks can run as you type |
| Knowledge Base | Documents, question and answer check on one page |
| Playground | Setup steps when no provider is configured. It never shows a made-up answer |
| Risk Analysis | Counts by severity, and how many flags a person has checked |
| Test Cases, Audit Log | Search and filters. The audit log is grouped by day in plain words |
| Settings, Methodology | Tabs, setup help and simple explanations |
| Sign in | New brand page, "Create account", "Show password" and "Forgot password?" |

## How it was checked

**Screen sizes.** 25 views were opened at 1920, 1440, 1024, 768 and 375 pixels wide, and in dark mode at 1440 and 375. No page scrolled sideways and no page had a script error.

**Inspected by eye.** Not every capture was looked at. These were:

| View | Pages |
|---|---|
| 1440, light | All pages, all six Settings tabs, empty, no match and not found pages |
| 1440, dark | Sign in, Dashboard, Runs & Reports, one answer, Model Comparison, Risk Analysis, Human Review, Evaluation Lab, Knowledge Base, Playground, Test Cases, Audit Log, Methodology, Settings (People) |
| 1920, light | Dashboard, Human Review, Model Comparison |
| 1024, light | Dashboard, Runs & Reports, Human Review, Model Comparison |
| 768, light | Sign in, Dashboard, Runs & Reports, one run, Knowledge Base, Risk Analysis, Model Comparison, Human Review, Evaluation Lab, Settings (People) |
| 375, light | All pages, and the Settings tabs for providers, projects, people and tokens |
| 375, dark | Sign in, Dashboard, Runs & Reports, Model Comparison, Human Review, Evaluation Lab |

The eight password reset screens were inspected at desktop and phone width.

**Used like a person would.** A script worked through the running app in a real browser:

- All 117 links on the main pages open.
- Filters, search, date shortcuts, tabs, theme and sidebar work, and the last two are remembered.
- Rejecting without a comment is stopped. The confirmation can be cancelled with Escape.
- A new evaluation runs, and its page updates by itself.
- A document can be uploaded, searched and deleted. A fake PDF is refused with a reason.
- An API token is shown once and can be revoked.

## Problems found and fixed

- Tables were cut off on tablets. Rows now become cards when space is short.
- On small laptops, the review list hid risk levels and a button covered a tag.
- Chart labels were too small on laptops.
- Several pages scrolled sideways on phones.
- The first chart colors were hard to tell apart for color-blind viewers.
- The audit log showed internal codes instead of words.

## Password reset

| Requirement | Result |
|---|---|
| Never reveals whether an email is registered | Same reply for every address |
| Time-limited, single use | 30 minutes, works once |
| No plaintext tokens stored | Only a SHA-256 hash is stored |
| New password checked | Length, variety, not the email address, not the current password |
| No fake success when email is not set up | The page says that resets are unavailable and what to do |

Sending was tested with a local mail server, and over STARTTLS and TLS with a temporary certificate. See [SECURITY.md](SECURITY.md#password-resets).

## Create account

The first person creates the administrator account in the browser. Later requests wait for approval in Settings. Sign in, Create account, the approval list and the messages were inspected at desktop width, and two of them at phone width. See [SECURITY.md](SECURITY.md#new-accounts).

## Changed files

| Area | Files |
|---|---|
| New | `mail.py`, `services/password_reset.py`, `services/signup.py`, `web/icons.py`, `web/static/theme.js`, migrations `0002_password_resets.py` and `0003_account_requests.py` |
| New templates | `signup.html`, `signed_out.html`, `forgot.html`, `reset.html` |
| Rewritten | All 18 existing templates, `app.css`, `app.js`, `favicon.svg` |
| Changed | `__main__.py`, `config.py`, `security.py`, `db/models.py`, `services/audit.py`, `playground.py`, `reviews.py`, `sample.py`, `stats.py`, `web/charts.py`, `deps.py`, `pages.py` |
| Tests | New: `test_pages.py`, `test_password_reset.py`, `test_signup.py`. Changed: `conftest.py`, `test_browser.py`, `test_cli.py`, `test_web_security.py`, `test_workflows.py` |

The scoring engine was not changed. Existing databases gain one table and one column the next time the app starts.

Five existing test files were edited, mostly because labels on the pages changed. The form token test now skips the four signed-out forms, which have no session to hold a token. The `Origin` test covers those.

## Limitations

- The evaluator produces high, medium and low risk only. Critical and informational levels are not shown, because nothing calculates them.
- Latency and cost show "n/a" until a model provider is connected.
- No live OpenAI or Anthropic call, real email provider, Firefox, Safari or physical phone has been tested.
- Keyboard use was checked for the main actions. No full accessibility audit or screen reader test was done.
