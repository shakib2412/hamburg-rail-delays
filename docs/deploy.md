# Deploying on Streamlit Community Cloud

Checked against the Community Cloud docs on 22 Dec 2026
([app dependencies](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/app-dependencies),
[deploy](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/deploy),
[manage your app](https://docs.streamlit.io/deploy/streamlit-community-cloud/manage-your-app)).
Deployed on 22 Dec 2026 at <https://hamburg-rail-delays.streamlit.app>, public, without login.

## Settings

| Setting | Value |
|---|---|
| Repository | `shakib2412/hamburg-rail-delays`, branch `main` |
| Main file path | `dashboard/app.py` |
| App URL | `hamburg-rail-delays.streamlit.app` |
| Python version | 3.12, chosen under Advanced settings (the default offered was 3.14); `.python-version` pins the same |
| Secrets | none. The public app must not get `LLM_BASE_URL`, `LLM_MODEL` or `LLM_API_KEY`. |

## Dependencies

Community Cloud reads `uv.lock` first among the files it knows, so the app installs the exact
versions that the tests ran with. There is deliberately no `requirements.txt`: the docs say to
use only one dependency file per app. `dashboard/app.py` puts `src/` on the import path, so the
app works even if the project package itself is not installed.

## Checked locally from a fresh clone

- `git clone`, then `uv sync --locked --no-dev`: installs without errors.
- Streamlit started without any `LLM_*` variable and without Ollama. All five pages, the three
  views of the stations page and both heatmap metrics ran without an error at 1440 x 900 and
  390 x 844 (Playwright). The Ask page shows the switched-off notice and the guard table.
- Memory of the Streamlit process after two full visits of every page: 321 MB working set,
  507 MB at peak (Windows, `Get-Process`). The docs give 690 MB to 2.7 GB per app, numbers
  they date to February 2024. Linux on Community Cloud may use a little more or less.
- Committed data: 4.4 MB in `data/aggregates`.

## Not checked

The real deployment: it needs a GitHub push and a Community Cloud login, which only Shakib
does.

## Sleeping app

Apps with no visitor for 12 hours go to sleep. A visitor then sees a page with the button
"Yes, get this app back up!"; anyone can click it to wake the app (how long that takes was not measured).

## After a change in `src/hamburg_rail/`

Community Cloud pulls new code into the running app, but Python keeps modules it has already
imported. After the push of 23 Dec 2026, the Overview page imported a new function from
`hamburg_rail.metrics` and failed with an `ImportError` until the app was rebooted (share.streamlit.io,
app menu, "Reboot"). A change of `.streamlit/config.toml` (fonts, colours, static files) also
needs a reboot, because Streamlit reads it when it starts. Other changes inside `dashboard/` alone do not need this.
