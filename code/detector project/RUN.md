# How to run StressSense

## FastAPI entry point

```
backend/app.py
```

The file exposes the `app` FastAPI instance as the top-level `app` variable.
It is imported by uvicorn as the module path `backend.app:app`.

## Working directory

You **must** run uvicorn from the project root (the directory that contains both
`backend/` and `frontend/`), because:

* `backend/app.py` builds the frontend path as `Path(__file__).resolve().parent.parent / "frontend"` — that resolves correctly only when the project root is on `sys.path`.
* The package imports (`from backend.models.fusion import …`) require `backend/` to be a package visible from the working directory.

```
/Users/sinhaaditi/Downloads/detector project
```

## Exact uvicorn command

```bash
cd "/Users/sinhaaditi/Downloads/detector project"
venv/bin/python3 -m uvicorn backend.app:app --host 127.0.0.1 --port 8000 --reload
```

> **Note**: the venv wrapper scripts (`venv/bin/uvicorn` etc.) have a stale shebang
> pointing to a sibling folder `Detector 2` that no longer exists. Use
> `venv/bin/python3 -m uvicorn` instead — the Python binary symlink itself is valid
> and all packages are installed correctly.

### One-liner (copy-paste ready)

```bash
cd "/Users/sinhaaditi/Downloads/detector project" && \
  venv/bin/python3 -m uvicorn backend.app:app --host 127.0.0.1 --port 8000 --reload
```

## Environment variables required

Create a `.env` file in the project root (never commit it):

```
LLM_API_KEY=your_key_here
LLM_PROVIDER=anthropic          # or "openai"
LLM_MODEL=claude-haiku-5-5      # or any supported model
# If LLM_PROVIDER=openai, also set:
# LLM_BASE_URL=https://...
```

`python-dotenv` is already wired in `app.py` via `load_dotenv()`.

## Health check

```bash
curl http://127.0.0.1:8000/api/health
```
