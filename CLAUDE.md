# PK_WhatsApp_Demo

Pakistan WhatsApp demo-site pipeline. The plan is `docs/PK_WhatsApp_Demo_Pipeline_Plan.md`: work through its
phases in order and stop at each "Check".

## Where code lives
- All pipeline code lives in this repo (package `pk_pipeline/`), with its own SQLite DB (`PK_DB_PATH`,
  default `data/pk.db`). Where the plan says "Sales_Workflow" or "demo-builder", build the equivalent here.
- Sales_Workflow (`murtazaarasheed/Sales_Workflow`) and `~/Documents/demo-builder` are read for reuse only.
  Never write to Sales_Workflow's DB; `SALES_WORKFLOW_DB` is opened read-only so UK Google searches share the cap.
- Demo builds (`claude -p`, launchd, caffeinate, git push to Nodeform_demos) run on Murtaza's Mac, not in the cloud.

## Layout
- `pk_pipeline/usage.py` caps · `places.py` Google client · `leads.py` discovery · `builder.py` one demo build
  (+ `build_prompt_pk.md`, per-lead `product_pk.md`, and the `skills/impeccable/` design skill vendored from
  NodeForm_Labs_Website, without its Mac binary) · `runner.py` continuous builder · `sheet.py` Google Sheet · `expire.py` expiry and
  retention · `dashboard.py` Streamlit page · `__main__.py` CLI (`python -m pk_pipeline --help`).
- `run_pk.sh`, `start_dashboard.sh`, `launchd/` run on the Mac. Mac setup steps: `docs/SETUP.md`.

## Rules
- Run tests with `python -m pytest`. Add tests in `tests/` for new logic.
- Every Google request goes through `PlacesClient`, which calls `GoogleUsage.take()` first. Hard caps are
  constants in `pk_pipeline/usage.py`; nothing may raise them.
- Never use Anthropic API credits: builds go through the Claude Pro login only (plan §7.5). Nothing in this
  repo calls an AI model.
- Never commit secrets (`.env`, `secrets/`). No Google key in cloud sessions: real API checks run on the Mac.
- Ask before deleting anything in `Nodeform_demos`.
