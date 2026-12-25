# How the frontend works

Read this with the code open next to it, and with the website open in the
browser. Start with "The big picture", then follow one click, then read the
files in the order below. Don't try to do it all in one evening.

## The big picture

```text
Page (HTML)          its own code        shared code
index.html      ──►  js/report.js     ─┐
track.html      ──►  js/track.js      ─┤
map.html        ──►  js/map.js        ─┼──►  js/ui.js   header, toasts, cards, login
admin.html      ──►  js/admin.js      ─┤        │
duplicates.html ──►  js/duplicates.js ─┤        ▼
analytics.html  ──►  js/analytics.js  ─┴──►  js/api.js  ──►  server (FastAPI)
about.html      ──►  (only ui.js)

css/style.css   the look of all pages       img/logo.svg   logo and tab icon
```

Three rules keep it simple:

1. **HTML** says what is on the page. **CSS** says how it looks. **JavaScript**
   says what happens when someone clicks.
2. Only `api.js` talks to the server.
3. Things that two pages need are in `ui.js`. Everything else is in the file of
   its page.

We use three libraries from a CDN: **Leaflet** (map), **markercluster** (groups
of markers) and **Chart.js** (charts). They need internet. Everything else also
works without it.

## Follow one click: "Analyse photo"

Open `js/report.js` and search for `analyseButton.addEventListener`.

1. **You click the button.** The browser runs our function, because we told it
   to with `addEventListener("click", ...)`.
2. **`checkPhoto()`** looks at the file: is there one, is the type right, is it
   at most 10 MB? If not, `setFieldError` writes a message under the field, and
   we stop. Nothing was sent.
3. **`startWaiting()`** switches the button off and shows the spinner.
4. **`await detectProblems(file)`** goes to `api.js`. It puts the photo into a
   `FormData` and calls `request()`.
5. **`request()`** calls `fetch()`. Now the photo travels to the server. `await`
   means: wait here for the answer, but let the browser do other things.
6. **The server answers** with JSON. If the code is 200, `request()` returns it
   as an object. If not, it throws an `ApiError` with the server's sentence.
7. **`showAnalysis()`** builds the table and shows the picture with the boxes.
   Or, if the code in step 6 threw an error, `catch` shows a toast.
8. **`finally`** always runs. It brings the button back.

"Send report" works the same way, with more fields. The server then runs the AI
**again**, because it never trusts a result that comes from a browser.

**See it yourself:** open the developer tools (F12, or Cmd+Option+I on a Mac),
choose *Network*, and click the button. Click on the line `detect`: *Payload*
shows what we sent, *Response* shows what came back.

## The files

### `index.html`: what is in every page

```html
<script defer src="https://cdn.jsdelivr.net/npm/leaflet@1.9.4/..." integrity="sha384-..." crossorigin="anonymous"></script>
<script type="module" src="js/report.js"></script>
```

- `leaflet@1.9.4`: a fixed version. A new version can't surprise us on demo day.
- `integrity`: a fingerprint of the file. If someone changes the file on the
  CDN, the browser refuses to run it.
- `defer` and `type="module"`: wait until the HTML is ready, then run in this
  order. So the map library is there before our code needs it.
- `type="module"` also allows `import` and `export` between our files.

The header is empty in the HTML. `ui.js` fills it, so the menu exists only once
and not seven times.

### `js/api.js`: the only file that talks to the server

Read `request()` slowly. Every call uses it.

```javascript
const controller = new AbortController();
const timer = setTimeout(() => controller.abort(), TIMEOUT_SECONDS * 1000);
```

`fetch()` can wait for a very long time. The controller is a stop button, and
the timer presses it after 30 seconds.

```javascript
if (!response.ok) {
  throw new ApiError(await readDetail(response), response.status);
}
```

`fetch()` only fails if it can't reach the server. A 404 or 500 is a normal
answer for it. So we must look at `response.ok` ourselves.

```javascript
const headers = { ...options.headers, "X-Admin-Token": ... };
return await request(path, { ...options, headers });
```

`...` copies everything from an object. The order matters: what comes later
wins. So our `headers` replace the ones in `options`.

`logIn()` tries the password on a normal admin call, because the server has no
login address. The password stays in `sessionStorage`: only in this tab, and
gone when the tab closes.

### `js/ui.js`: the shared parts

`make()` creates one HTML element. All pages use it.

```javascript
make("a", { href: "map.html", text: "Open map" })
```

It puts text in with `textContent`. That is our protection against **XSS**: if
someone writes `<script>` in a description, you see the letters `<script>`, and
nothing runs. We never use `innerHTML`.

Other parts worth reading:

- `formatDate()`: the server sends UTC. `timeZone: "Asia/Kolkata"` shows Indian
  time, even if your computer is set to another country.
- `showToast()`: the box around it has `aria-live`, so screen readers read new
  messages out. Good news disappears after 6 seconds, errors stay.
- `showError()`: each `catch` calls it. An `ApiError` has a sentence for the
  user. Any other error is a bug in **our** code: the user sees a general
  message, and the details are in the console.
- `buildSeverityCard()`: the bar gets its width from JavaScript
  (`fill.style.width`), and CSS lets it grow from 0.
- `waitForServer()`: asks `/health` until the server answers. After 5 seconds it
  shows "Waking the server, about 1 minute…". Pages write `await serverReady`
  before they load their first data.

### `js/report.js`: the start page

- `analysis` remembers the answer of the AI. A new photo sets it back to `null`,
  so an old result can never belong to a new photo.
- `URL.createObjectURL(file)` gives the photo a temporary address, so we can show
  it before it is uploaded.
- There are three ways to choose the place, and we tell the server which one was
  used: `exif` (GPS in the photo), `map` (a click) or `manual` (typed numbers).
- `map?.on(...)`: the `?.` means "only if there is a map". Without internet
  `createMap()` returns `null`, and you can still type the numbers.
- `getDescriptionLength()` counts a line break as two characters, because the
  browser sends it as two. Otherwise the server could say "too long" while the
  page says it is fine.

### `js/track.js`: follow a report

The form has `method="get"`. So the browser itself opens
`track.html?id=CL-7F3K9Q`, and our code reads the ID from the address with
`URLSearchParams`. That is why the address can be shared, and why the Back
button works.

### `js/map.js`: all reports

We load all reports once. The checkboxes only filter what is already in memory:

```javascript
const visibleItems = items.filter(({ report }) =>
  choices.getAll("category").includes(report.category) && ...
```

Then the group layer is emptied and filled again. Each marker has a colour
**and** a letter, for people who can't tell the colours apart.

### `js/admin.js`: the dashboard

**One listener for the whole table** (event delegation):

```javascript
tableRows.addEventListener("click", (event) => {
  const row = event.target.closest("tr");
```

A click on a cell "bubbles up" to the table. `closest("tr")` finds the row
around the thing that was clicked. New rows work without any extra code.

**Two quick clicks:** you click row A, then row B, but the answer for A is slow
and comes last. `if (openId !== trackingId) return;` throws the late answer away.

**The filters are in the address** (`admin.html?status=submitted`), so they are
still there after a reload.

Hiding the page before the login is **not** the protection. Anyone can open the
developer tools. The server checks the password on each request that changes
something.

### `js/duplicates.js`: the same problem twice?

One card for each pair. While a decision is being saved, both buttons are off,
so nobody can send "yes" and "no". The card is only removed after the server
said OK.

### `js/analytics.js`: numbers and charts

The server counts, this file only draws. `Promise.all` sends both requests at
the same time. A chart is a picture that a screen reader can't read, so below
each chart there is a table with the same numbers. The colours come from
`style.css`, so the map and the charts always match.

### `css/style.css`: the look

- **Variables** at the top (`--color-primary`). Change one, and all pages change.
- **Mobile first:** the normal rules are for phones. `@media (min-width: 700px)`
  adds the rules for wider screens.
- **Flexbox** for things in a row (`.row`), **Grid** for columns (`.two-columns`).
- `:focus-visible` draws a ring when you use the Tab key. Never remove it.

## If something does not work

1. **Console first** (F12 → *Console*). Red text names the file and the line.
2. **Then Network.** Is the request there? Which status code? What is in
   *Response*?
3. **You changed a file but see no change?** The browser may use its old copy.
   Reload with Cmd+Shift+R (Mac) or Ctrl+F5 (Windows).
4. **Don't open the HTML file with a double click.** Modules only work through a
   server. Start `uvicorn` and open <http://127.0.0.1:8000/>.

## Check yourself

1. Why does `request()` check `response.ok`? Doesn't `fetch()` throw an error for
   a 404?
2. What happens to the button if the server is off, and which word in the code
   makes sure of it?
3. Why is there only one click listener in `admin.js` for 60 rows?
4. Where would you change the blue colour of all buttons?

<details>
<summary>Answers</summary>

1. No. For `fetch()`, a 404 is a normal answer. It only throws if there is no
   answer at all.
2. It comes back, because `stopWaiting()` is in `finally`, which also runs after
   an error.
3. Clicks bubble up from the cell to the table body. One listener there hears
   all of them, also for rows that are added later.
4. At the top of `css/style.css`: `--color-primary` and `--color-primary-dark`.

</details>
