# Deployment

By Mohammad Adnan

## Status

| Setup | Status |
|---|---|
| Windows 11, Python 3.11 | Tested, including a clean install from `requirements.txt` |
| Docker | The image built and started on GitHub on 12 December 2026. The app has not been used for real work in it |
| GitHub Actions | First run on 12 December 2026: 475 tests passed, 3 expected failures and 1 failure. On phones, the Playground page was 5 pixels too wide with Linux fonts. A fix followed; see the Actions tab for the latest result |
| Linux | The automatic tests run on it. Not tested as a server |
| Open models through Ollama | Tested on 22 December 2026 on a GitHub runner with 4 processors and no graphics card. A Company Brain answer took about 11 seconds with Gemma 4 E4B and 35 with Qwen 3.5 4B |
| Public server, HTTPS proxy | Not tested |
| Password reset emails | Tested with a local mail server, including encrypted connections. **Not tested with a real email provider** |

## Run on one machine

Follow the quick start in [README.md](README.md). The server listens on `127.0.0.1` only. Use `serve --port 8080` for another port.

For unattended setup, set `SENTINEL_ADMIN_PASSWORD` for the `create-admin` command and remove it afterwards.

## Password reset emails

"Forgot password?" works once the server can send email. Until then it says that resets are unavailable. Add these to `.env` and restart:

```
SENTINEL_PUBLIC_URL=https://sentinel.example.com
SENTINEL_SMTP_HOST=smtp.example.com
SENTINEL_SMTP_FROM=SENTINEL AI <no-reply@example.com>
SENTINEL_SMTP_USERNAME=...
SENTINEL_SMTP_PASSWORD=...
```

The default is port 587 with STARTTLS. For port 465, also set `SENTINEL_SMTP_SECURITY=tls` and `SENTINEL_SMTP_PORT=465`. **Settings, People** shows whether anything is missing. It cannot tell whether your provider accepts the messages, so request a reset for your own account once.

Without email, an administrator can set a password on the server:

```powershell
.venv\Scripts\python -m sentinel reset-password --email person@example.com
```

## Docker

```powershell
docker compose up --build --detach --wait
```

```powershell
docker compose exec sentinel python -m sentinel create-admin
```

The image holds the models, runs as an ordinary user with a read-only file system, and keeps its data in the `sentinel-data` volume. The health check calls `/readyz`.

## Public read-only demo

Demo mode turns SENTINEL into a read-only showcase. Every visitor is signed in as a shared **viewer** of the sample projects; sign-in, sign-up and every change (forms, the API, MCP) are refused. Sign out still works. No API keys are used.

```powershell
$env:SENTINEL_DEMO_MODE = "true"
python -m sentinel demo-setup   # adds and evaluates the sample project and the example company
python -m sentinel serve
```

`demo-setup` needs the local models, is safe to run on every start, and creates two accounts whose random passwords are never shown, so nobody can sign in as them.

### As a free static site

`export-demo` saves every page of the demo as a static website, with links rewritten to the saved files. Forms show a notice instead of submitting. It costs nothing to host and never sleeps.

```powershell
python -m sentinel export-demo --out site --base /sentinel-ai/
```

The [demo site workflow](.github/workflows/demo-site.yml) does all three steps on GitHub and publishes it on GitHub Pages after every change, under `/sentinel-ai/demo/`, with the case study from `case-study/` at `/sentinel-ai/`. To turn it on once: **Settings, Pages, Source: GitHub Actions**, then run the workflow from the **Actions** tab.

## Accounts

Open the app on the same computer and choose **Create account**. The first account is the administrator. Over a network, in Docker or behind a proxy, use `create-admin` instead.

After that, people can ask for an account on the sign-in page. Approve or decline them in **Settings, People**, then give them access to a project. To turn requests off, set `SENTINEL_ALLOW_SIGNUP=false`.

## Before you share it on a network

1. Put an HTTPS reverse proxy such as Caddy or nginx in front. Do not expose port 8000.
2. Set `SENTINEL_SECURE_COOKIES=true`.
3. Add your domain to `SENTINEL_ALLOWED_HOSTS`. Keep `127.0.0.1`, which the health check uses.
4. Set `FORWARDED_ALLOW_IPS` to the proxy's address. Otherwise every visitor shares the proxy's sign-in limit.
5. Keep `.env` readable by the service account only.
6. Run one process. Do not add workers.
7. Turn off query string logging for `/reset-password` in the proxy, because reset links carry a token.
8. Schedule backups and test a restore.

## Backup and restore

This makes a consistent copy while the app is running. Use a new file name each time.

```powershell
.venv\Scripts\python -c "import sqlite3; sqlite3.connect('data/sentinel.db').execute('VACUUM INTO ?', ('sentinel-backup.db',))"
```

To restore, stop the app, delete `sentinel.db-wal` and `sentinel.db-shm` if they exist, and replace `data/sentinel.db` with the copy.

## Upgrade

Back up, update the code, run `pip install -r requirements.txt`, and start the app. Database migrations run at startup.

## Monitoring

- `/healthz`: the process answers.
- `/readyz`: the database answers and the models are installed. Returns 503 otherwise.
- Set `SENTINEL_LOG_FORMAT=json` for log collection. Every response has an `X-Request-ID` that also appears in the log.

## Sizing

The demo's 24 responses take about 20 seconds to evaluate on an Intel Core i5-12450H laptop with 16 GB of memory, including startup. Longer answers and more passages take longer. Load testing has not been done.
