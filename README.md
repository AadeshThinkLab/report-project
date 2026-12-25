# CivicLens

Citizens upload a photo of a pothole, a crack or garbage. An AI model finds the
problem, a severity score (0-100) says how serious it is, possible duplicates
are flagged, and everything appears on a map with an admin dashboard.

| Part | Made with |
|---|---|
| Frontend | plain HTML, CSS and JavaScript (`frontend/`) |
| Backend | Python, FastAPI, SQLModel (`backend/`) |
| Database | SQLite on a laptop, Postgres (Neon) when deployed |
| AI | YOLO26, fine-tuned on Kaggle, run with ONNX Runtime (`ml/`) |

**Status of the AI: not trained yet.** Until `models/best.onnx` exists, the app
runs normally but finds nothing, and the citizen chooses the category by hand.
There are no accuracy numbers yet; see [docs/evaluation.md](docs/evaluation.md).

## Set up in 5 commands

You need Python 3.12 or newer (`python3 --version`).

```bash
git clone https://github.com/AadeshThinkLab/report-project civiclens && cd civiclens
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

On Windows, use `python` instead of `python3`, and `.venv\Scripts\activate` for the third command.

Then open `.env` and choose your own `ADMIN_TOKEN`.

## Run

```bash
uvicorn backend.main:app --reload
```

- The app: <http://127.0.0.1:8000>
- Try every route by hand: <http://127.0.0.1:8000/docs>

In every new terminal, run `source .venv/bin/activate` first. If you see
`command not found: uvicorn`, that is what you forgot.

**Demo data** (about 60 invented reports around a place you choose):

```bash
python scripts/seed.py --lat 30.901 --lon 75.857
```

```bash
python scripts/seed.py --clear
```

The second command removes the demo reports again and leaves real ones alone.
Demo photos are drawings and their confidence numbers are random. Never show
them as results of the AI.

## Test

```bash
python -m pytest
```

This needs no server and never touches your database. To check a server that is
running (on your laptop or on Render), use the smoke test. It creates one real
report called "Smoke test".

```bash
python scripts/smoke_test.py --url http://127.0.0.1:8000
```

## Settings

All settings are environment variables. On a laptop they live in `.env`, on
Render in the *Environment* tab. **Never commit `.env`.**

| Name | Default | Meaning |
|---|---|---|
| `DATABASE_URL` | the SQLite file `civiclens.db` | Where reports are stored. On Render: the Neon address. |
| `ADMIN_TOKEN` | empty: nobody can be admin | The password for the admin routes (header `X-Admin-Token`). |
| `MODEL_PATH` | `models/best.onnx` | The trained model. |
| `MAX_UPLOAD_MB` | `10` | Bigger photos get error 413. |
| `CONF_THRESHOLD` | `0.25` | Boxes the AI is less sure about are dropped. |

## The pages

| Page | Who | What it does |
|---|---|---|
| `/` | citizens | Send a photo and the place, get a score and a tracking ID |
| `/track.html` | citizens | Follow one report |
| `/map.html` | everyone | All reports on a map, with filters |
| `/about.html` | everyone | What CivicLens is. **To do:** your names and your own test results |
| `/admin.html` | officials | List of reports, change the status (password: `ADMIN_TOKEN`) |
| `/duplicates.html` | officials | Decide if two reports are the same problem |
| `/analytics.html` | everyone | Numbers, charts and hotspots |

If you changed a file and see no difference, reload with Cmd+Shift+R (Mac) or
Ctrl+F5 (Windows). To test everything by hand, follow
[docs/manual_test.md](docs/manual_test.md).

## The API

| Method and path | What it does |
|---|---|
| `GET /health` | Is the server alive? |
| `POST /api/v1/detect` | Look at a photo, save nothing |
| `POST /api/v1/reports` | Create a report |
| `GET /api/v1/reports` | List, newest first (`status`, `category`, `priority`, `limit`) |
| `GET /api/v1/reports/{tracking_id}` | One report with its history |
| `GET /api/v1/reports/{tracking_id}/image` | The photo (`?annotated=true` = with boxes) |
| `PATCH /api/v1/reports/{tracking_id}/status` | Admin: change the status |
| `GET /api/v1/duplicates` | Admin: possible duplicates |
| `POST /api/v1/duplicates/{id}/decision` | Admin: confirm or reject a duplicate |
| `GET /api/v1/stats/summary` | Totals, and reports per day |
| `GET /api/v1/stats/hotspots` | The 10 places with the most reports |

Good to know for the frontend:

- `annotated_image` is only the base64 text. Write
  `img.src = "data:image/jpeg;base64," + result.annotated_image`.
- If the AI finds nothing and no `category_override` is sent, creating a report
  gives a 422 that asks for a category.
- If the AI does find something, `category_override` is ignored.
- Send photos and reports as `FormData`, and let the browser set the
  `Content-Type` header itself.

## Train the model

Training needs a graphics card, so it runs on Kaggle (free). You need a Kaggle
account with a verified phone number, and a Roboflow account.

1. **Download the two Roboflow datasets** in the format *YOLOv8*, as zip files:
   [pothole-detection-irkz9](https://universe.roboflow.com/imacs-pothole-detection-wo8mu/pothole-detection-irkz9)
   and [garbage_detection-wvzwv](https://universe.roboflow.com/garbage-detection-czeg5/garbage_detection-wvzwv).
   Write down the version, the licence and the number of photos. If there is a
   version without "augmentations", take that one: YOLO makes its own variations.
2. On Kaggle: *Create → New Dataset*, upload both zips, name it `civiclens-raw`,
   keep it private. (RDD2022 is downloaded by the notebook.)
3. *Create → New Notebook → File → Import Notebook* and choose
   `ml/train_kaggle.ipynb`. Follow the text in the notebook. The notebook
   downloads this repo from GitHub, so **merge the `ml/` folder into `main` first**.
4. Do the same with `ml/evaluate.ipynb` and put the numbers in `docs/evaluation.md`.
5. Download `best.onnx`, put it in `models/`, restart the server and commit it.
   The file is about 40 MB, and GitHub allows up to 100 MB.

The scripts, in the order the notebook runs them:

| Script | What it does |
|---|---|
| `ml/convert_rdd.py` | RDD2022 labels (XML) → YOLO labels |
| `ml/merge.py` | Combines the datasets, renumbers the classes, splits 70/15/15 |
| `ml/draw_labels.py` | Draws labels on photos, to check them by eye |
| `ml/export.py` | `best.pt` → `best.onnx`, and checks the output shape |
| `ml/compare.py` | Do PyTorch and our ONNX code give the same boxes? |

To run `export.py` or `compare.py` on a laptop, make a second environment with
`requirements-train.txt`. It installs PyTorch, which is very big.

## Deploy

**1. The database (Neon).** Make an account at <https://neon.tech>, create a
project, and copy the *connection string*. It starts with `postgresql://`.

**2. The server (Render).** Make an account at <https://render.com> and choose
*New → Blueprint*. Select this repo. Render reads `render.yaml` and asks for:

- `DATABASE_URL`: paste the Neon string
- `ADMIN_TOKEN`: a long random password. This command makes one:

```bash
python3 -c "import secrets; print(secrets.token_urlsafe(24))"
```

**3. Check it:**

```bash
python scripts/smoke_test.py --url https://YOUR-APP.onrender.com
```

**4. Check the memory** once the model is in. Send a few big photos and look at
*Metrics → Memory* in Render. The limit is 512 MB. On a Mac we measured a peak
of about 340 MB with a YOLO26s model, big photos and six uploads at once. We
could not measure it on Render yet, so do check it.

The start command, if you set it up by hand:
`uvicorn backend.main:app --host 0.0.0.0 --port $PORT`

**On demo day:** a free Render server falls asleep after 15 minutes without
visitors and needs about a minute to wake up. Open the site a few minutes early.

## Known limitations

- **The AI is not trained yet**, so nothing is known about its accuracy.
- The training data labels only some problems. A photo in the pothole dataset
  can show garbage that nobody marked, which can confuse the model.
- The size of a problem is measured in the photo, not in metres. A small
  pothole photographed from very close looks big.
- One shared admin password: no accounts, and no record of who changed what.
- No limit on how many reports one person can send, so spam is possible.
- Photos live in the database. That is simple and safe on Render, but it fills
  the free Neon storage after some hundreds of reports.
- Faces and number plates in photos are not blurred.
- The page gives up after 30 seconds. A big photo on a very slow connection can
  need longer (`TIMEOUT_SECONDS` in `frontend/js/api.js`).
- The map and the charts come from the internet. Without it you can still type the
  place as numbers, and the analytics page shows tables.
- There is no address search on the map.
- The detector handles one photo at a time. Several uploads at once must wait.
- There are no database migrations. If a table changes, old databases must be
  changed by hand or made again.
- GPS in photos is easy to fake, and many apps remove it.

## More to read

| | Frontend | Backend and AI |
|---|---|---|
| How it works | [frontend.md](docs/walkthroughs/frontend.md) | [backend.md](docs/walkthroughs/backend.md) |
| 30 judge questions | [questions-frontend.md](docs/questions-frontend.md) | [questions-backend.md](docs/questions-backend.md) |
| 10 debugging drills | [debug-drills-frontend.md](docs/debug-drills-frontend.md) | [debug-drills-backend.md](docs/debug-drills-backend.md) |
