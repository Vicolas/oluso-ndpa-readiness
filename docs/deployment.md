# Deploying the public demo

The public demo runs on [Streamlit Community Cloud](https://share.streamlit.io), free of charge.
It is for **fictional data only**. Private Pilot Mode is never deployed: it runs only on the
organisation's own machine.

Checked on 2026-12-28 against the current Streamlit documentation and a clean install of
`main`. Button names may change.

## Before you start

- The code to deploy is merged into `main` and the tests pass.
- The repository is public, and the GitHub account used to sign in has admin rights on it.
- The Gemini and Groq keys work: `make check-providers` prints `OK` for both. If Gemini says
  `provider unavailable`, wait and try again: the service is busy, the key is fine.
- The keys come from free-tier projects with **no billing account attached**, so that heavy use
  of a public demo can reach a limit but never create a bill.

## Steps

1. Go to [share.streamlit.io](https://share.streamlit.io) and sign in with GitHub. Allow access
   to public repositories; access to private ones is not needed.
2. Switch to the `Vicolas` workspace (upper-left corner), then click **Create app**.
3. When asked "Do you already have an app?", click **Yup, I have an app**.
4. Fill in:

   | Field | Value |
   |---|---|
   | Repository | `Vicolas/oluso-ndpa-readiness` |
   | Branch | `main` |
   | Main file path | `app/Home.py` |
   | App URL | a short name of your choice; it can be changed later |

5. Click **Advanced settings**.
   - **Python version:** 3.12. The project does not support other versions, and changing it later
     means deleting the app and deploying it again.
   - **Secrets:** add the names in the next section, each with its value.
   - Click **Save**.
6. Click **Deploy** and watch the log. The first build installs `requirements.txt` and takes a
   few minutes.

## Secrets

Add these in **Advanced settings → Secrets** when deploying, or later from the app's menu in the
workspace: **⋮ → Settings → Secrets**.

| Name | What it is |
|---|---|
| `OLUSO_MODE` | must be `demo` |
| `GEMINI_API_KEY` | key from Google AI Studio |
| `GEMINI_MODEL` | Gemini model name |
| `GROQ_API_KEY` | key from the Groq console |
| `GROQ_MODEL` | Groq model name |

- The field uses TOML: one `NAME = "value"` per line, with the value in double quotes. This
  differs from `.env`, where quotes are optional.
- Put every name at the top level, not under a `[section]` heading. Only top-level names become
  environment variables, which is where the app reads its settings.
- Do **not** add `OLLAMA_HOST` or `OLLAMA_MODEL`. They belong to Pilot Mode.
- Paste values only into this field. Never put them in the repository, an issue, a pull request
  or a message. `.streamlit/secrets.toml` is git-ignored in case one is made locally.

## Check the deployed app

1. The home page opens, with the disclaimer at the bottom.
2. The Privacy & AI Notice page opens from the sidebar.
3. The log (**Manage app**, lower-right corner) shows no errors.
4. Once AI features are released: ask one question and confirm that it is answered with a
   citation. The first search takes longer, because the embedding model (about 67 MB) is
   downloaded when the app starts afresh.
5. Open the address in a private window to confirm that visitors do not need an account.

## Running it

- **Updates:** every push to `main` updates the app. A change to `requirements.txt` reinstalls it.
- **Sleep:** the app sleeps after 12 hours without visitors. Anyone can wake it with the button
  on the page.
- **Memory:** Community Cloud allows roughly 690 MB to 2.7 GB. Loading Streamlit, the search index
  and the embedding model together peaked at about 340 MB on a Mac; expect a similar figure, not
  an identical one, on the server.
- **Errors:** visitors see a generic message. Details appear only in the log.
- **Replacing a key:** create the new key, update the secret, check the app, then delete the old
  key at the provider.
- **Taking it offline:** workspace → **⋮ → Delete**. Then delete the keys at the providers.

## Know before publishing

- **Usage statistics.** Community Cloud turns on Streamlit's own usage statistics
  (`gatherUsageStats = true`) and ignores this repository's setting that turns them off. The
  Privacy & AI Notice says "No third-party analytics or trackers", so that sentence must be
  settled before the demo is announced.
- **Location.** Community Cloud hosts every app in the United States, and this cannot be changed.
  This is another reason to accept only fictional data.

## Sources

- [Deploy your app](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/deploy)
- [Secrets management](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/secrets-management)
- [Manage your app: limits and sleep](https://docs.streamlit.io/deploy/streamlit-community-cloud/manage-your-app)
- [Status and limitations](https://docs.streamlit.io/deploy/streamlit-community-cloud/status)
