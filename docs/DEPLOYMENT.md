# Public deployment checklist

Local verification only. No public URL has been verified. Publishing requires authorization.

## Before publication

1. From a fresh checkout, use Python 3.12, install requirements-dev.txt, then run python -m pip check and python -m pytest -q. The app requires SQLite with STRICT tables and JSON support. The local test environment used Python 3.12.10 and SQLite 3.49.1.
2. Inspect git ls-files and the history before making a repository public. Exclude the assignment PDF, credentials, environment files, runtime databases, uploads and private information. Include both sample sets, config, .streamlit/config.toml, src/ui/theme.css and the application modules.
3. After authorization, create or select the public GitHub repository, connect the local repository and push the reviewed branch. Verify CI. Do not add credentials to Git. The candidate must supply the handover separately before submission.

## Streamlit Community Cloud

Follow [Streamlit deployment instructions](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/deploy) and [dependency guidance](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/app-dependencies).

1. From the hosting account, connect the authorized GitHub repository. Select the reviewed branch and root entry point app.py. Choose Python 3.12 in advanced settings. The root requirements.txt pins direct runtime dependencies. No secrets or external APIs are required.
2. Deploy and check the build log, Python environment, SQLite compatibility and public viewing settings. Ensure sample paths are case-correct on Linux. The app loads the bundled demo into a new session without a CLI seed job.
3. Open the public app and repository in a fresh signed-out browser. Check that neither prompts a reviewer to authenticate. Cross-check the four KPIs against docs/executive_snapshot.json. Open a case, inspect its ERP, tracking and billing, then download both draft types.
4. In a second private browser context, import the clean samples into a custom workspace. Check that the first visitor still sees the original demo. Confirm filters, cutoff, repeat import, quarantine and reset. Restart the host and confirm that a new session can bootstrap. Record URLs in README only after verification.

## Storage and operating limits

No production data. Each visitor gets a server-generated temporary directory with separate file-backed demo and custom databases. Connections close after each rerun. Nothing is written into the tracked sample directories. Changes persist on normal widget reruns but may be lost on reload, disconnect, session cleanup, sleep, restart or redeployment. No durable backup, account identity or production access controls are provided. Files are limited to 2 MiB and 5,000 rows each. Monitor memory and disk under concurrent use. There is no cumulative workspace quota.

The default cutoff is historical. Changing it reruns reconciliation without changing source timestamps. The demo files arrive at the default cutoff. Earlier views can have no data. Custom imports use the currently selected simulated receipt time. Use the same cutoff for all three clean files when checking the example.
