# 10 debugging drills (backend)

Each drill describes only what you **see**, like a real bug. Try to find the
cause before you open the solution at the end.

**First commit your own work** (`git status` must say "nothing to commit").

**How to practise together:** one of you opens the solution, plants the bug on a
new branch and starts the server. The other one gets only the symptom. Swap for
the next drill.

```bash
git switch -c drill/practice
```

When you are done, throw the bug away. This deletes all changes that you
haven't committed, so run it only on the drill branch:

```bash
git restore . && git switch -
```

**How to look for a bug**

1. Make it happen again. What exactly did you do?
2. Read the **last** lines of the error in the terminal first.
3. Which status code? 4xx: something about the request. 5xx: a bug in our code.
4. Try the same route in `/docs`. If it works there, look at the frontend.
5. Run `python -m pytest`. The name of the failing test is often the answer.

---

### Drill 1: the website works, the API is gone

The start page opens normally. But `/health` and `/api/v1/reports` answer 404
with `{"detail": "Not Found"}`. Sending a photo gives 405 "Method Not Allowed".
The server started without any error.

### Drill 2: the boxes are next to the pothole

The AI finds potholes, but the boxes are in the wrong place. On photos taken in
landscape format they are too low. On portrait photos they are too far to the
right. On square photos they are perfect.

### Drill 3: the right password is wrong

You wrote a new `ADMIN_TOKEN` into `.env` and saved it. The dashboard sends
exactly this token, but every admin request answers 401. Your partner has the
same code, and there it works.

### Drill 4: empty every morning

On your laptops everything is fine. On Render you create reports, and they
appear on the map. The next morning all of them are gone. There is no error.

### Drill 5: the score keeps growing

The admin confirms a duplicate and the severity goes from 40 to 43. Correct.
The internet is slow, so they click again. Now it is 46, then 49, then 52.

### Drill 6: the report that never existed

Creating a report works: status 201, with a tracking ID. But when the citizen
opens that tracking ID, the answer is 404 "Report not found". The list is empty.

### Drill 7: "Field required", but it is there

The new upload page sends a photo to `/api/v1/detect`. The answer is 422:
`image: Field required`. In `/docs`, the same photo works.

### Drill 8: the new model stops the server

You trained a better model and exported it by hand in a notebook. With the new
`best.onnx`, the server doesn't even start. The error says that the output shape
is `[1, 7, 8400]`.

### Drill 9: slower every day

This happens on Render, with real photos. With 10 reports the map opens at once. With 200 reports it takes much longer,
and the memory on Render jumps up each time someone opens the map. The JSON
answer itself is small.

### Drill 10: reports from the past

You create a report and look at it at once. The page says "5 hours ago". Your
clock is right. Your partner, who is visiting family in London, sees "just now".

---

<details>
<summary>Solutions (open only after you've tried)</summary>

**Drill 1.** In `backend/main.py`, `app.mount("/", ...)` comes before the
routes. The mount matches every address, so it looks for a *file* called
`health` and doesn't find one. It only knows how to read files, so POST gives 405.
*Fix:* the mount must be the last line.
*Plant it:* move the `app.mount` line to just under `add_error_handlers(app)`.

**Drill 2.** In `read_output()` in `backend/detector_onnx.py`, the grey border
is not subtracted. A landscape photo has its border above and below, a portrait
photo left and right, and a square photo has none. That is the clue.
*Fix:* `(x1 - left) / scale` and `(y1 - top) / scale`, for all four values.
*Plant it:* remove `- left` and `- top`. You need a trained model to see it in
the browser, but `test_read_output_undoes_the_letterbox` fails without one.

**Drill 3.** `.env` is read only once, when the server starts. `--reload` only
watches Python files, so saving `.env` changes nothing.
*Fix:* stop the server with Ctrl+C and start it again.
*Plant it:* start the server first, then change `ADMIN_TOKEN` in `.env`.
*Also check:* is there a real environment variable `ADMIN_TOKEN` in this
terminal (`echo $ADMIN_TOKEN`)? It wins over `.env`.

**Drill 4.** `DATABASE_URL` is missing on Render, so the app uses the SQLite
file. Render wipes its disk at every restart, and a free server restarts often.
The log has a warning: "SQLite on Render: ALL REPORTS ARE LOST on restart".
*Fix:* add the Neon address as `DATABASE_URL` in Render's *Environment* tab.
*Plant it:* can't be done on a laptop. Explain it to each other instead.

**Drill 5.** Someone replaced `recalculate_severity(session, original)` in
`backend/routes_admin.py` by adding points: `original.severity_score += 3`.
Every click adds 3 again, and the maximum of 9 is ignored as well.
*Fix:* always work out the score from the start, with the number of confirmed
pairs. Then it doesn't matter how often someone clicks.
*Plant it:* make exactly that replacement.

**Drill 6.** `session.commit()` is missing in `create_report`. `flush()` sent
the report to the database, so it got an id and the answer looks perfect. But
without a commit the database forgets everything when the request ends.
*Fix:* put `session.commit()` back after `find_duplicates(...)`.
*Plant it:* delete that line in `backend/routes_reports.py`.

**Drill 7.** Two common causes, both in the frontend. Either the field has
another name, for example `formData.append("photo", file)`, but the contract
says `image`. Or the code sets the header `Content-Type: multipart/form-data`
itself. Then the "boundary" is missing, the text that separates the fields, and
the server answers 400 or finds no fields.
*Fix:* `formData.append("image", file)`, and never set `Content-Type` yourself
when you send `FormData`.
*See it without a frontend:*
`curl -F "photo=@some.jpg" http://127.0.0.1:8000/api/v1/detect`

**Drill 8.** The model was exported without `nms=False`, so it has the older
kind of output with 8400 raw guesses instead of 300 finished boxes. 7 means
4 numbers for the box plus 3 classes.
*Fix:* always export with `ml/export.py`. It sets the options and checks the shape.
*Why is it good that the server refuses to start?* It would otherwise read the
numbers in the wrong way and draw nonsense boxes, without any error.

**Drill 9.** `.options(*without_photos())` is missing in `list_reports`. Every
row then brings both photos from the database, and we throw them away.
*Fix:* put the line back. In general: load only the columns that you need.
*Plant it:* delete the line in `backend/routes_reports.py`. On a laptop you
won't feel it, because the demo drawings are tiny and the database is on the
same disk. So look at the SQL: write `echo=True` inside `create_engine(...)` in
`backend/db.py`, and the terminal prints every query. Open `/api/v1/reports`
and search the output for `photo_jpeg`. All tests pass with this bug!

**Drill 10.** The `Z` at the end of the date is missing. `2026-12-25T10:30:00Z`
means 10:30 in UTC. Without the `Z`, JavaScript thinks it is 10:30 in *your*
time zone. India is 5½ hours ahead of UTC, so everything looks 5½ hours old. In
winter, London has the same time as UTC, so nobody there sees the bug.
*Fix:* `to_iso_z` in `backend/schemas.py` must end with `Z`.
*Plant it:* remove the `Z` from the text in `strftime`. `test_create_report` fails.

</details>
