# Opportunity Engine (v1)

A lightweight, local-first event detection pipeline for market-moving news on Bluesky. The system ingests posts, classifies events, resolves entities, builds second-order impacts, validates market reactions, and presents an event tape in Streamlit.

## Quickstart

### Windows (PowerShell)

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python run.py
```

### Windows (Command Prompt)

```bat
python -m venv .venv
.venv\Scripts\activate.bat
pip install -r requirements.txt
python run.py
```

### macOS / Linux

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python run.py
```

You can also launch only the UI with `streamlit run app.py` if you are running ingestion separately.

### PyCharm (all OS)

1. **Open the project**: `File → Open…` and choose the repo folder.
2. **Configure a virtualenv**:
   - `File → Settings → Project → Python Interpreter` (macOS: `PyCharm → Settings`)
   - Click **Add Interpreter** → **Virtualenv** → create `.venv` in the project root.
3. **Install dependencies**:
   - Open the built-in Terminal (bottom panel) and run:
     ```bash
     pip install -r requirements.txt
     ```
4. **Set environment variables**:
   - `Run → Edit Configurations…` → select your run config → **Environment variables**.
   - Add keys like `FACTSET_API_KEY` and `MASSIVE_API_KEY` (or use a `.env` file).
5. **Create a run configuration**:
   - `Run → Edit Configurations…` → **+** → **Python**.
   - Script path: `run.py` (start ingestion + UI).
   - Working directory: project root.
   - Then click **Run**.

## Environment Variables

- `FACTSET_API_KEY` (or `FACTSET_USERNAME` + `FACTSET_PASSWORD` if your SDK requires it)
- `MASSIVE_API_KEY` (Polygon/Massive key)
- `BLUESKY_WS_URL` (optional; defaults to ATProto firehose URL)
- `BLUESKY_HANDLE` + `BLUESKY_APP_PASSWORD` (optional if using authenticated endpoints)
- `SAMPLE_MODE=true` and `SAMPLE_PATH=sample_posts.jsonl` to replay samples
- `DB_PATH=tradealert.db`

Create a `.env` if you want (loaded automatically by `python-dotenv` in `config.py`).

### Setting env vars on Windows

PowerShell (current session):

```powershell
$env:FACTSET_API_KEY="your_factset_key"
$env:MASSIVE_API_KEY="your_massive_key"
$env:SAMPLE_MODE="false"
```

Command Prompt (current session):

```bat
set FACTSET_API_KEY=your_factset_key
set MASSIVE_API_KEY=your_massive_key
set SAMPLE_MODE=false
```

Alternatively, place the keys in a `.env` file in the repo root:

```dotenv
FACTSET_API_KEY=your_factset_key
MASSIVE_API_KEY=your_massive_key
SAMPLE_MODE=false
```

## What It Does

1. **Ingests** Bluesky posts (firehose/Jetstream-compatible WebSocket). 
2. **Filters** spam and non-relevant text with allowlist keywords.
3. **Classifies** events (M&A, activist, earnings, regulation, macro, crypto, distress).
4. **Resolves** entities to canonical instruments with FactSet (fallback to heuristics).
5. **Maps** second-order impacts (peers, ETFs, acquirers, sympathy names).
6. **Validates** reactions using Massive/Polygon intraday aggregates.
7. **Stores** everything in SQLite.

## Sample Mode

Put JSONL payloads in `sample_posts.jsonl` with `record.text` fields. Enable with:

```bash
export SAMPLE_MODE=true
python run.py
```

## Notes

- FactSet calls are modular; if entitlements are missing, the system falls back to heuristic resolution.
- The Streamlit UI reads from SQLite; run the ingestion worker in `run.py` for real-time updates.
