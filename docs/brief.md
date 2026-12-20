# CivicLens — project brief for Claude Code

## Your role
You write all the code for this project. We are two beginner students:
- Gurpreet owns the frontend.
- My partner owns the backend and AI.
We do NOT write the code ourselves; we run it, read it, debug it and explain it to judges.
So the code must be simple, well commented and beginner-readable. Clarity beats cleverness.
Deadline: demo on Thu 14 Jan 2027. Do not suggest moving it.

## The project
CivicLens: citizens upload a photo of a pothole, crack or garbage.
- YOLO detects the issue and a severity score (0–100) is computed.
- Reports appear on a public map.
- Officials use an admin dashboard (status updates, duplicate review, analytics).

## Stack (fixed — no frameworks, no build tools)
- Frontend: plain HTML, CSS (`:root` variables, Flexbox, Grid, media queries) and vanilla JavaScript ES modules.
  - Leaflet + Leaflet.markercluster and Chart.js, loaded from a CDN.
  - Every server call goes through `frontend/js/api.js`.
- Backend: FastAPI + Uvicorn, SQLModel.
  - SQLite locally; Neon Postgres when deployed.
  - FastAPI serves the frontend with `StaticFiles` mounted at "/" as the LAST line of `main.py` (same origin, no CORS).
- AI: Ultralytics YOLO26 (`yolo26s.pt`) fine-tuned on Kaggle (free GPU) with 3 classes: pothole, crack, garbage.
  - Data: RDD2022 India (VOC XML → YOLO; D40 → pothole, D00/D10/D20 → crack) plus the Roboflow datasets "pothole-detection-irkz9" and "garbage_detection-wvzwv".
  - Production runs the model with ONNX Runtime, with no PyTorch on the server.
  - YOLO26 end-to-end ONNX output is (1,300,6) = [x1,y1,x2,y2,conf,class_id].
  - Preprocessing: letterbox to 640, RGB, NCHW, scale 0–1.
- Deploy: Render free tier.
  - 512 MB RAM, sleeps after 15 min, and the disk is wiped on every restart, so photos are stored in the database.
  - The laptop is the fallback.
- Two requirements files: `requirements.txt` (server, no torch) and `requirements-train.txt` (ultralytics).

## Repo layout
- `frontend/`
  - pages: `index.html` (report), `track.html`, `map.html`, `about.html`, `admin.html`, `duplicates.html`, `analytics.html`
  - `css/style.css`
  - `js/`: `api.js`, `ui.js`, `report.js`, `track.js`, `map.js`, `admin.js`, `duplicates.js`, `analytics.js`
- `backend/`: `main.py`, `config.py`, `db.py`, `models.py`, `schemas.py`, `detector.py` / `detector_onnx.py`, `severity.py`, `duplicates.py`, `exif.py`, `tests/`
- `ml/`: conversion, merge, label-check, training and evaluation scripts/notebooks
- `models/`, `scripts/` (`smoke_test.py`, `seed.py`), `docs/`

## API contract (JSON, snake_case)
- Categories: pothole, crack, garbage.
- Status: submitted, verified, in_progress, resolved, rejected.
- Priority: Low, Medium, High, Critical.
- Tracking IDs look like CL-7F3K9Q. Dates are ISO 8601 UTC.
- `location_source`: exif, map, manual.
- Context flags: `near_sensitive`, `main_road`, `hazard_reported`.
- Errors are ALWAYS `{"detail": "..."}`.
- Admin auth: `X-Admin-Token` header compared with the `ADMIN_TOKEN` env var (demo-level only).

Endpoints:
- `GET /health`
- `POST /api/v1/detect`
- `POST /api/v1/reports` and `GET /api/v1/reports` (filters: status, category, priority)
- `GET /api/v1/reports/{tracking_id}`
- `GET /api/v1/reports/{tracking_id}/image?annotated=`
- `PATCH /api/v1/reports/{tracking_id}/status`
- `GET /api/v1/duplicates?decision=pending`
- `POST /api/v1/duplicates/{id}/decision`
- `GET /api/v1/stats/summary` and `GET /api/v1/stats/hotspots`

Tables: `report`, `status_history`, `duplicate_candidate`.

## Severity (0–100)
- Base by category: pothole 30, garbage 20, crack 15.
- Size: `min(area_ratio/0.25, 1) × 25`. A manual category gets 0 size points.
- 3 or more detections: +5.
- Context: near school/hospital +15, main road +10, accident/injury +10.
- Each confirmed duplicate: +3, up to +9.
- Cap the total at 100.
- Bands: 0–29 Low, 30–49 Medium, 50–69 High, 70–100 Critical.
- Confidence below 0.5 sets `needs_verification`.
- Return a breakdown list of {factor, points, reason}.

## Duplicates
- Candidates: same category, within 50 m (haversine), last 30 days, unresolved.
- `dup_score = 0.6·geo + 0.4·img`, where `geo = 1 − dist/50` and `img = 1 − hamming/32` (pHash via imagehash).
- A score of 0.6 or more saves a pending pair. An admin confirms or rejects.
- NEVER auto-merge or delete.

## How we work: "code drops"
When we say "Send Day N drop: …":
1. Create a branch `fe/<feature>` or `be/<feature>` from main. Never commit to main.
2. Write the code, with tests for any pure logic. Run `pytest` and make sure it passes.
3. Write `docs/walkthroughs/dayNN-<feature>.md` containing:
   - what each file does;
   - how a request flows through it;
   - the 3–5 most important lines explained;
   - 3 check questions (answers hidden at the bottom).
4. Create a separate branch `drill/dayNN` from the drop. Plant 1–2 realistic bugs there.
   Tell us ONLY the symptom and how to reproduce it. Give a hint only when asked; give the fix only when we ask for it.
5. Tell us which commands to run to try it. Stop there: we review and merge.

## Hard rules
- Never invent model accuracy or any result. Metrics come only from runs we did and saved in `docs/evaluation.md`.
- You cannot train the model. Write the scripts and notebooks; we run them on Kaggle and paste the results back.
- Never commit secrets, datasets, `runs/`, `*.db` or `.env`. Keep `.env.example` up to date.
- Don't change the API contract, a field name or the stack without asking first.
- Prefer free tools. Keep each drop small enough to understand in about an hour.

## Schedule (Day 1 = Fri 18 Dec 2026)
| Day | Frontend drop | Backend/AI drop |
| --- | --- | --- |
| 1 | First page + /health button | Server, /health, first test |
| 2 | — (study the contract) | `schemas.py` + mocks |
| 3 | — | DB, models, tracking IDs, create/get report |
| 4 | Shell: 7 pages, CSS, nav, `api.js`, `ui.js` | — (dataset download) |
| 5 | — | Conversion, merge, label check, Kaggle training notebook |
| 6 | Report form, validation, preview, upload | `/detect`, EXIF GPS, photo upload |
| 7 | Location picker, Track page, public map | List + filters, error handlers, smoke test → tag v0.1 |
| 8 | — | v1 evaluation notebook |
| 9 | Severity card | `severity.py` + tests |
| 10 | Admin page | Admin token, status PATCH, history |
| 11 | Duplicate notice + review page | Duplicate detection |
| 12 | Analytics (Chart.js) | Stats SQL + `seed.py` |
| 13 | Map clusters, filters, legend | ONNX export + ONNX detector + compare |
| 14 | — | — (gate: core flow works on main) |
| 15 | Error handling, timeouts, toasts | Logging, env config, v2 training notebook |
| 16 | Accessibility fixes | v1-vs-v2 comparison |
| 17 | Manual test script | Postgres support + fixtures |
| 18 | Waking-server banner | Render config, photos in DB |
| 19 | — | — (deploy + feature freeze, bug fixes only after this) |
| 20 | Debug exam: 5 planted bugs | Debug exam: 5 planted bugs |
| 21–28 | Bug fixes, docs, report, slides, demo script | Bug fixes, docs, report, slides, demo script |

## Start now
1. Read the repo and tell us what already exists and what's missing compared with this brief.
2. Then wait for our first "Send Day N drop" prompt.
