# How the backend works

Read this with the code open next to it. Start with "The big picture", then
follow one request, then read the files in the order below. Don't try to do it
all in one evening.

## The big picture

```text
Browser (frontend/)
   │  HTTP: JSON, or a form with a photo
   ▼
main.py ─────────── puts everything together
   ├── routes_reports.py   detect, create, list, show, image     (public)
   ├── routes_admin.py     status, duplicate decisions           (password)
   └── routes_stats.py     totals and hotspots                   (public)
          │
          │ the routes use these helpers:
          ├── photos.py          check the upload, shrink it, turn it upright
          │      └── exif.py     GPS hidden in the photo
          ├── detector_onnx.py   run the AI model, draw the boxes
          ├── severity.py        score 0-100 with reasons
          ├── duplicates.py      find reports about the same problem
          └── tracking.py        make codes like CL-7F3K9Q
          ▼
db.py + models.py ── SQLite (laptop) or Postgres (Neon)

config.py   settings          schemas.py   the shape of all input and output
errors.py   every error becomes {"detail": "..."}
```

A rule we followed: the files in the middle (`severity.py`, `duplicates.py`,
`exif.py`, `detector_onnx.py`) know nothing about HTTP. The routes know about
HTTP and call them. That is why the middle files are so easy to test.

## Follow one request: a citizen creates a report

The browser sends `POST /api/v1/reports` with a form: the photo, the position
and a few answers. The function is `create_report` in `routes_reports.py`.

1. **FastAPI checks the form** before our code runs. No latitude? It answers
   422, and `errors.py` turns that into `{"detail": "latitude: Field required"}`.
2. **`analyse()`** does the next two steps, for one visitor at a time.
   **`read_photo()`** checks the size (413) and that it really is a photo (415),
   reads the GPS, makes the photo smaller and turns it upright.
3. **`detect()`** runs the AI and gives a list of detections, the most confident first.
4. **We choose the category.** The first detection wins. If there is none, we
   use `category_override`. If that is missing too, we answer 422.
5. **`calculate_severity()`** gives the score, the priority and the reasons.
6. **`new_tracking_id()`** makes a code that is not used yet.
7. **`session.add()` and `session.flush()`** send the report to the database, so
   that it gets its `id`. We need the `id` for the next two steps.
8. **A first history row** is added: nothing → `submitted`.
9. **`find_duplicates()`** compares it with older reports and saves likely pairs.
10. **`session.commit()`** makes everything final, all at once.
11. **We answer 201** ("created") with the report as JSON.

If the server crashes at step 9, nothing was saved, not even the report from
step 7. All or nothing: that is called a **transaction**.

Try it yourself: start the server, open <http://127.0.0.1:8000/docs>, open
`POST /api/v1/reports`, click *Try it out* and send a photo. Watch the terminal.

## The files

### `config.py`: all settings

Reads the environment variables, with defaults that work on a laptop.

```python
DATABASE_URL = fix_database_url(os.getenv("DATABASE_URL") or f"sqlite:///{...}")
```

`a or b` means: take `a`, but if it is empty, take `b`. So the same code uses
SQLite on your laptop and Postgres on Render. `fix_database_url` changes the
beginning of the address, because we installed the newer Postgres driver
(psycopg 3) and SQLAlchemy must be told so.

### `main.py`: the starting point

- `lifespan` runs once when the server starts. It creates the tables, loads the
  model, and warns you if something is not set up.
- `include_router` adds the routes of the other files.
- `app.mount("/", ...)` serves the website and **must be the last line**. It
  matches every address, and FastAPI takes the first match.

### `models.py`: the three tables

Each class is a table, each line in it is a column.

| Table | One row is | Connected by |
|---|---|---|
| `report` | one report, with both photos | |
| `status_history` | one change of status | `report_id` |
| `duplicate_candidate` | two reports that may be the same | `report_id` (new) and `candidate_id` (older) |

`foreign_key="report.id"` says: this number must be the `id` of a real report.
On SQLite this is only written down, on Postgres it is really enforced.

`without_photos()` leaves the two photo columns out of a query. A list of 200
reports would otherwise load 400 photos, and nobody would see them.

### `db.py`: the connection

`get_session` is a **dependency**. A route writes
`session: Session = Depends(get_session)`, and FastAPI runs `get_session` first
and hands over the result. The part after `yield` (closing the session) runs
when the request is done. The tests replace `get_session` to use a temporary
database, without changing any route.

### `schemas.py`: the contract

`models.py` is what we **store**, `schemas.py` is what we **send and receive**.

- `Literal["pothole", "crack", "garbage"]` allows exactly these words.
  Anything else becomes a 422, and we never had to write an `if`.
- `ReportOut(ReportSummary)` means "everything from ReportSummary, plus this".
- `UtcDateTime` makes sure that every date goes out as `2026-12-25T10:30:00Z`.

### `errors.py`: one error format

A bug anywhere becomes a 500 with `{"detail": "Internal error"}`. The visitor
sees no details, because they could contain secrets. You see everything in the
terminal.

### `photos.py`: from upload to usable photo

```python
data = upload.file.read(max_bytes + 1)
if len(data) > max_bytes:
```

We ask for one byte more than allowed. If we get it, the file is too big. This
way a 2 GB file never fills our memory.

```python
image = Image.open(BytesIO(data), formats=ALLOWED_FORMATS)
```

We don't trust the file name. `virus.exe` can be renamed to `photo.jpg`, but
then it doesn't open as a photo.

`image.draft(...)` unpacks a big JPEG directly at half size or less. A
48-megapixel photo needs about 270 MB of memory without this line and about
90 MB with it. Our server has 512 MB for everything.

`exif_transpose` turns the photo upright. Phones often save a photo lying on
its side, plus a note "please rotate". Browsers follow that note, so we must too.

### `exif.py`: GPS from the photo

Phones write the position as degrees, minutes and seconds. `to_decimal` turns
30° 54' 3.6" into 30.901. South and West become negative. If anything is
missing or strange, the answer is `None`, and the citizen uses the map.

### `detector_onnx.py`: the AI

```text
photo (any size)
  │ letterbox()    shrink it into 640x640, fill the rest with grey
  │ prepare()      BGR→RGB, colours first, numbers from 0 to 1
  ▼
model.run()        gives 300 rows: [x1, y1, x2, y2, confidence, class]
  │ read_output()  drop weak rows, undo the letterbox, sort
  ▼
[{"category": "pothole", "confidence": 0.87, "box": [...], "area_ratio": 0.12}]
```

The most important lines undo the letterbox:

```python
x1 = (x1 - left) / scale
```

The model saw a small photo with a grey border. So we first take away the
border (`left`), then make the box big again (`/ scale`). The order matters: it
is the reverse of what `letterbox()` did.

`area_ratio` is the area of the box divided by the area of the photo.
`severity.py` uses it for the size points.

If there is no model file, `detect` returns an empty list and writes a warning.
That is why the whole app already works before the training.

### `severity.py`: the score

A **pure function**: same input, same output, no database. Example:

| Reason | Points |
|---|---|
| It is a pothole | 30 |
| It covers 10% of the photo: 0.10 / 0.25 × 25 | 10 |
| Near a school | 15 |
| **Total: 55, so the priority is High** | **55** |

The `breakdown` is this table as a list. The points always add up to the score,
even when the score is cut at 100, because the cut gets its own line.

### `duplicates.py`: the same problem twice?

1. The database gives us candidates: same category, not closed, at most 30 days
   old, roughly nearby.
2. `haversine_m` measures the exact distance. More than 50 m: out.
3. `get_image_similarity` compares the photo fingerprints.
4. `0.6 × geo + 0.4 × img`. From 0.6 on, we save a **pending** pair.

A person decides. When the admin confirms, `recalculate_severity` works out the
original's score **again from the start**, instead of adding 3 to it. So a
double click can't add the points twice.

### `tracking.py`: the public code

`secrets.choice` picks 6 random characters. We left out I, O, 0 and 1 because
people mix them up. Before using a code, we check that no report has it.

### `routes_admin.py`: password needed

```python
router = APIRouter(..., dependencies=[Depends(require_admin)])
```

This one line protects every route in the file. If we add a new admin route
later, it is protected automatically.

### `routes_stats.py`: numbers for the charts

`GROUP BY` lets the database do the counting. For hotspots we round the
position to 3 decimals. Everything that rounds to the same point is one group,
a square of roughly 100 m.

### `scripts/` and `ml/`

`seed.py` makes invented demo reports, `smoke_test.py` checks a running server.
The `ml/` scripts prepare the dataset and convert the model. The server never
uses them. See "Train the model" in the [README](../../README.md).

## Follow a second request: the admin confirms a duplicate

`POST /api/v1/duplicates/7/decision` with `{"decision": "confirmed"}`

1. `require_admin` compares the header `X-Admin-Token`. Wrong: 401, and stop.
2. FastAPI checks the JSON. Only `confirmed` or `rejected` are allowed.
3. `session.get(DuplicateCandidate, 7)` finds the pair, or we answer 404.
4. The pair gets its decision.
5. The original's severity is worked out again, with the new number of
   confirmed duplicates.
6. `commit()`, then we send the pair back with both reports.

## The tests

`python -m pytest` runs everything in a few seconds. Three ideas to know:

- **Fixtures** (`conftest.py`) prepare something for a test. `client` is a
  pretend browser, `create` makes a report, `fake_ai` decides what the "AI" finds.
- Every test gets its **own empty database**, so tests can't disturb each other.
- `@pytest.mark.parametrize` runs one test with many values, for example all
  the priority boundaries: 29/30, 49/50 and 69/70.

Good exercise: change `>= 70` to `> 70` in `severity.py`, run pytest, read the
message, and change it back.

## Check questions

1. Why does `create_report` run the AI again, although `/detect` already did?
2. A photo is 1200 × 600. What are `scale`, `left` and `top` in `letterbox()`?
3. What happens to the report if `find_duplicates()` crashes?
4. Why do we store photos in the database and not in a folder?
5. The admin clicks "confirm" three times on the same pair. How many points
   does the original get?

---

<details>
<summary>Answers (open only after you've tried)</summary>

1. The browser belongs to the user, so its data can be changed. If we trusted
   it, anyone could send "pothole, 99%" with a photo of a cat.
2. `scale` = min(640/1200, 640/600) = 0.533. The photo becomes 640 × 320, so
   `left` = 0 and `top` = (640 − 320) / 2 = 160.
3. It is not saved. `commit()` comes after `find_duplicates()`, so the database
   forgets the `flush()`. The visitor gets a 500 and can try again.
4. Render's free disk is wiped at every restart. The database is on another
   server (Neon) and survives.
5. Three points, not nine. The score is worked out from the number of confirmed
   pairs, and that is still one.

</details>
