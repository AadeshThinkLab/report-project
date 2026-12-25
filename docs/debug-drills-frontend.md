# 10 debugging drills (frontend)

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

1. Make it happen again. What exactly did you click?
2. Open the developer tools (F12) and look at the **Console**. Red text names the
   file and the line.
3. Look at **Network**. Was a request sent? Which status code? What is in
   *Payload* and *Response*?
4. Is the answer of the server right? Then the bug is in the frontend.
5. Reload with Cmd+Shift+R (Mac) or Ctrl+F5 (Windows) after each change.

For most drills you need demo data:
`python scripts/seed.py --lat 30.901 --lon 75.857`

---

### Drill 1: three dead pages

Report, Map and Duplicates have no header, and no button does anything. Track,
Admin, Analytics and About are fine.

### Drill 2: the form eats the report

You fill in everything and click "Send report". The page flashes, and the form is
empty again. No thank-you page, no tracking ID, no error. The address now ends
with `?`. The strange part: the new report is often in the admin list.

### Drill 3: the AI answers, the page complains

You click "Analyse photo". At once you see "Something went wrong on this page.
Please reload it." But in the Network tab, `detect` comes back a moment later with
status 200 and the right data.

### Drill 4: the endless spinner

Normally everything works. But if the server is off when you click "Analyse
photo", you see the error message, and the button says "Analysing…" forever.

### Drill 5: the report called "undefined"

In the admin list you click on a row. The side panel opens for a moment with
"Loading undefined…". Then it closes, and a message says "Report not found".

### Drill 6: the wrong message

You track an ID that does not exist. You should see "We found no report with this
ID". Instead you see "Something went wrong on this page". Real IDs work.

### Drill 7: potholes in the sea

The map page says "Showing 60 of 60 reports", but all markers are in the far
north, in the sea. The admin page shows the right numbers for the place.

### Drill 8: a pop-up from nowhere

Someone sends a report with this description:
`<img src=x onerror="alert('hello')">`
Since then, everyone who opens this report on the Track page gets a pop-up window
that says "hello".

### Drill 9: things that should be hidden

On the start page you see the words "Your photo" and the button "Use photo
location", although you haven't chosen a photo. If you click that button, nothing
happens.

### Drill 10: thrown out when saving

The login works, and so does the list. But each time you click "Save" in the side
panel, you are back at the login box: "Please log in again." The password is
right.

---

<details>
<summary><strong>Solutions (try first!)</strong></summary>

**Drill 1.** The Console says: *The requested module './ui.js' does not provide an
export named 'trackUrl'*. A function was renamed in `ui.js`, but not in the files
that import it. If one import is missing, the browser runs **nothing** of that
page, not even the header. Only pages that import this name are broken.
*Fix:* use the same name everywhere.
*Plant it:* in `ui.js`, change `export function trackUrl` to
`export function trackURL`.

**Drill 2.** `event.preventDefault()` is missing in the submit listener. A form's
normal job is to load a new page. That throws away our code while it is waiting,
so nobody shows the answer. The photo may already have reached the server, and
then the report is saved, but the citizen never gets the ID.
*Fix:* call `event.preventDefault()` first in the listener.
*Plant it:* delete that line in the `form.addEventListener("submit", ...)` part of
`report.js`.

**Drill 3.** An `await` is missing. `detectProblems(...)` returns a promise at
once. Without `await`, `analysis` is the promise and not the data. A promise has
no `detections`, so the next line crashes. The Console says: *Cannot read
properties of undefined*.
*Fix:* `analysis = await detectProblems(...)`.
*Plant it:* delete the word `await` in that line of `report.js`.

**Drill 4.** The line that brings the button back is in `try`, after the request.
If the request fails, JavaScript jumps straight to `catch`, and that line never
runs.
*Fix:* everything that must happen in **both** cases belongs in `finally`.
*Plant it:* in the Analyse part of `report.js`, move `stopWaiting(analyseButton);`
from `finally` to the line after `showAnalysis();`.

**Drill 5.** `event.target` is the exact thing you clicked: a cell, a button or a
badge. The ID is on the row around it (`data-id` on the `<tr>`). `closest("tr")`
goes up to that row.
*Fix:* `const row = event.target.closest("tr");`
*Plant it:* in `admin.js`, delete `.closest("tr")` in that line.

**Drill 6.** `response.ok` is not checked. For `fetch()`, a 404 is not an error. So
the page gets `{"detail": "Report not found"}` and treats it like a report. Then it
looks for the photo and the score, and crashes.
*Fix:* check `response.ok` in `request()` and throw an `ApiError`.
*Plant it:* in `api.js`, delete the three lines of `if (!response.ok) { ... }` in
`request()`.

**Drill 7.** Latitude and longitude are swapped. Leaflet wants
`[latitude, longitude]`. India is at about 31 north and 76 east. Swapped, that is
76 north and 31 east: in the sea, north of Norway.
*Fix:* latitude first. (Careful: some other tools want longitude first.)
*Plant it:* in `createMarker` in `map.js`, write
`L.marker([report.longitude, report.latitude], {`.

**Drill 8.** This is **XSS**. The text of a stranger was put into the page with
`innerHTML`, so the browser read it as HTML and ran the code in it. A real attacker
would not say hello but steal the admin password from `sessionStorage`.
*Fix:* `textContent`. It shows the letters and never runs anything.
*Plant it:* in `buildDetails()` in `ui.js`, replace the line that adds the
description with these two:

```javascript
addRow("Description", "");
list.lastChild.lastChild.innerHTML = report.description;
```

**Drill 9.** The rule `[hidden] { display: none !important; }` is missing in
`style.css`. `hidden` is a weak rule of the browser. As soon as a class says
`display: grid` or `display: inline-flex`, the class wins, and the element is
visible. The button then does nothing, because there is no photo result yet. The
Console says: *Cannot read properties of null (reading 'gps')*.
*Fix:* put the rule back.
*Plant it:* delete the `[hidden]` rule near the top of `style.css`.

**Drill 10.** The Network tab shows that the `PATCH` request has no `X-Admin-Token`
header. In `adminRequest`, the two parts are in the wrong order. With `...`, the
later one wins. "Save" brings its own headers (`Content-Type`), and they replace
ours, with the password. The list and the login send no headers of their own, so
they still work.
*Fix:* `{ ...options, headers }`, with `headers` last.
*Plant it:* in `adminRequest` in `api.js`, write
`request(path, { headers, ...options })`.

</details>
