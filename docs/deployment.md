# Deploying the public demo

The public demo is a free Streamlit Community Cloud app connected to this GitHub repository. No secrets, database or external API keys are required.

**Live URL:** <https://my-solar-invt-cal.streamlit.app/> (branch `main`, entrypoint `app.py`, public visibility).

## Prerequisites

- A Streamlit Community Cloud account that can sign in at <https://share.streamlit.io>.
- GitHub access to `faarissalihin/my-solar-invt-cal` with permission to install the Streamlit app.
- The account's Streamlit verification or onboarding requirements completed. The platform may restrict deployment until they are done.
- `requirements.txt` in the repository root (already present and tracked by Git; do not add it to `.gitignore`). It pins the four runtime dependencies used by `app.py`.

## Deploy

> **Deploy from branch `main`, not from tag `v0.1.0`.** The `v0.1.0` tag (`a2ff889`) predates `requirements.txt`; that file was added in commit `501526a`. Streamlit Cloud connects to a branch, so `main` is the deployable version.

1. Sign in at <https://share.streamlit.io> with the GitHub account that owns the repository.
2. Click **Create app** → **Yup, I have an app**.
3. Choose:
   - **Repository:** `faarissalihin/my-solar-invt-cal`
   - **Branch:** `main`
   - **Main file path:** `app.py`
4. Choose an app URL, for example `my-solar-invt-cal` → `https://my-solar-invt-cal.streamlit.app` if available. Otherwise keep the generated address.
5. Open **Advanced settings** and choose **Python 3.12**.
6. Leave **Secrets** empty and deploy.
7. Wait for the first build to finish. Most of the time is dependency installation.

Streamlit Cloud uses `requirements.txt` and installs the dependencies into its own environment. The local `solar_calc` package is imported directly from the repository, so the project does not need to be installed with `pip install -e .` on Cloud.

## Post-deploy checklist

- [ ] The app opens at its `*.streamlit.app` URL in a private browser window.
- [ ] All four tabs render: Summary, Cash flow, Sensitivity, Method & sources.
- [ ] Changing a sidebar value updates the metrics.
- [ ] Switching between Base, Conservative and Optimistic changes the results and overlay caption.
- [ ] **Download Excel report** downloads a readable `.xlsx` with five sheets.
- [ ] The README shows the demo link and the GitHub repository's **Website** field points to it.
- [ ] Cloud logs show no errors.

## Updating the demo

Streamlit Cloud tracks the connected branch (`main`). After changes are pushed to `main`, the app updates automatically. Changes to Python code and static text normally appear almost immediately; changes to `requirements.txt` or other dependencies trigger a full rebuild and can take a few minutes. An app that has gone to sleep applies the latest code when a visitor wakes it.

Keep `main` deployable: run the test suite before pushing. To recover, revert the bad commit or push a fix; the demo updates from the branch again.

## Limits and behaviour

- Free Community Cloud apps share resources. See Streamlit's current documentation for CPU, memory and storage limits: <https://docs.streamlit.io/deploy/streamlit-community-cloud/manage-your-app>.
- Apps without traffic for 12 hours go to sleep. A visitor can wake the app from the sleeping page.
- All apps are hosted in the United States on shared infrastructure. There is no uptime guarantee.
- The demo is public and has no authentication. Do not use it for confidential project data.
- Uploaded or generated files are not persisted. The Excel report is generated in memory and returned to the visitor's browser.

## Troubleshooting

- **Build fails:** open the app's Cloud logs; check that `requirements.txt` is at the repository root and that the selected Python version is 3.12.
- **ModuleNotFoundError: solar_calc:** confirm the main file path is `app.py` at the repository root and that the branch contains the `solar_calc/` directory.
- **Old version still showing:** refresh the app page. If the app is asleep, wake it first.
- **App shows "Oh no":** inspect logs and reboot from **Manage app**. Check resource usage if there is no code error.
- **Need to roll back:** revert the problematic commit on `main` and push; do not rewrite the `v0.1.0` tag.

## Optional next steps after the demo is live

- Add the URL to the top of `README.md` and the repository's **Website** field.
- Add a screenshot or short recording to the README.
- Create a GitHub Release from tag `v0.1.0` if it has not already been published; deployment files added after the tag live on `main`.
