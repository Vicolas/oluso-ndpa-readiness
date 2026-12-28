# Setting up Private Pilot Mode

Pilot Mode runs the app and its AI model on one computer, so that a real organisation's answers
do not leave it. This page sets up that computer.

> **Not ready for a real organisation yet.** Today `make run-pilot` starts the app in Pilot Mode,
> but the app does not use the local model yet: that arrives with Milestones 3 and 10. Until
> then this page prepares the machine and checks the model on its own.

## The model

| | |
|---|---|
| Model | `ministral-3:3b` (3.8 billion parameters, Apache 2.0 licence) |
| Download | 3.0 GB, once |
| Memory in use | **4.9 GB** with an 8,192-token context (`ollama ps`) |
| Speed | first answer 13 s including loading; about 23 tokens per second |

Measured on 2026-12-28 on a MacBook Air (M1, 16 GB) with Ollama 0.19.0. Two trial questions were
asked with NDPA s.40 and GAID Art. 33 supplied as the source text:

- "Someone hacked our customer email list. Who must we tell, and how quickly?" gave the 72-hour
  and immediate-notice rules and cited both provisions.
- "What is the VAT rate in Nigeria?" was correctly answered "NOT FOUND".

Two questions show that the model runs and follows instructions. They do not measure its quality;
that needs the evaluations. Its answers are drafts for review.

**Recommended computer:** 16 GB of memory and 5 GB of free disk space. With many other programs
open, the test Mac fell to 27% free memory, so close what you do not need. An 8 GB computer has
not been tested and is likely to struggle.

## Set up (once, online)

1. **Install the project.** Python 3.12 and `make` are needed.

   ```bash
   make setup
   make download-model   # the search model, about 67 MB
   ```

2. **Install Ollama** if `ollama --version` is not found, then open the app once so that it runs
   in the background.

   ```bash
   brew install --cask ollama
   open -a Ollama
   ```

3. **Keep Ollama local.** Ollama can also run models on its own servers. Turn that off by putting
   this in `~/.ollama/server.json` (if the file exists, add the setting to it), then quit and
   reopen Ollama:

   ```json
   { "disable_ollama_cloud": true }
   ```

4. **Download the model.**

   ```bash
   ollama pull ministral-3:3b
   ```

5. **Tell the app which model to use.** In `.env`:

   ```
   OLLAMA_HOST=http://localhost:11434
   OLLAMA_MODEL=ministral-3:3b
   ```

## Check

```bash
ollama run ministral-3:3b "Reply with one word: ready"
ollama ps      # memory in use; PROCESSOR should say 100% GPU on an Apple silicon Mac
make run-pilot # opens http://127.0.0.1:8501
```

The first time, Streamlit may ask for an email address in the terminal: leave it blank and press
Enter. The page should show the Private Pilot Mode notice. Then turn Wi-Fi off and repeat the first and
last commands: both should still work, which shows that they do not depend on the internet.

## What keeps it private

- **The app** in Pilot Mode accepts connections from this computer only, not from others on the
  same Wi-Fi.
- **Ollama** also listens on this computer only. Do not set `OLLAMA_HOST` to `0.0.0.0`.
- **Search** never downloads anything in Pilot Mode. If its model is missing, it stops and says so.
- **Updates:** the Ollama app checks for updates by itself. That sends no questions or answers,
  but for a session with no network traffic at all, turn Wi-Fi off.

## For the Milestone 3 and 10 code

Set the context size (`num_ctx`) on every request. Ollama's default can be as small as 4,096
tokens, and a longer prompt is cut without an error, which could silently drop the law text.

## Free the memory

Ollama unloads the model about five minutes after the last question. To do it at once:

```bash
ollama stop ministral-3:3b
```

To remove it from the disk: `ollama rm ministral-3:3b`.

Source for the Ollama settings: [Ollama FAQ](https://docs.ollama.com/faq).
