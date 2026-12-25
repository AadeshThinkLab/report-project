# Day 1 (frontend): the first page and the "Check backend" button

> **Old:** this is about the page from Day 1. The button and `main.js` are gone.
> Today every page calls `/health` by itself. Read [frontend.md](frontend.md) for
> the website as it is now.

Today's drop is one page with one button. When you click it, the browser asks
the server "are you alive?" (`GET /health`) and shows the answer under the button.
It is small, but it is the same path every CivicLens feature will use:
**page → api.js → server → api.js → page**.

## Try it

Run these from the project folder:

```bash
cd ~/Desktop/civiclens
git switch fe/first-page
python3 -m http.server 8000 --directory frontend
```

Open <http://localhost:8000> and click **Check backend**. Then try all three cases:

| What you do | What you should see |
| --- | --- |
| Click while `python3 -m http.server` is running | Red: *The server answered with an error (HTTP 404).* This server only sends files, and there is no `/health` file. That's expected today. |
| Stop the server (Ctrl+C in the terminal), then click again | Red: *Could not reach the server. Is it running?* |
| Once the backend drop is merged, start it with `uvicorn backend.main:app --reload`, open <http://127.0.0.1:8000> and click | Green: *Backend is running (civiclens-api v0.1.0).* |

Open DevTools (Cmd+Option+I on Mac, F12 on Windows) and watch the **Network** tab
while you click. You will see the `health` request and its status code (404 or 200).

Why not just double-click `index.html`? The page would open as `file://...`, and
Chrome (like most browsers) refuses to load JavaScript modules from `file://`. The button would do nothing.
Always open the page through a server (`http://localhost...`).

## What each file does

| File | Job |
| --- | --- |
| `frontend/index.html` | The page: header, intro text, the card with the button (`id="check-backend-btn"`) and the message line (`id="health-status"`). Loads `style.css` and `main.js`. |
| `frontend/css/style.css` | All the looks. Colours and spacing are `:root` variables at the top. Flexbox lays out the page and the card row. A media query stacks the button and message on phones. |
| `frontend/js/api.js` | The only file that talks to the server. `checkHealth()` sends `GET /health` and turns every kind of failure into an `Error` with a readable message. |
| `frontend/js/main.js` | The page's logic. It finds the button and the message line, and on a click calls `checkHealth()` and shows the result. Only for Day 1: the Day 4 shell moves this into each page's own script. |

The empty `index.html` that sat at the top of the repo is deleted. Pages live in `frontend/`.

## How a click flows through the code

```text
You click "Check backend"
  │
  ▼
main.js   handleCheckClick()   disables the button, shows "Checking…" (amber)
  │       await checkHealth()  waits here for api.js
  ▼
api.js    checkHealth()        fetch("/health") sends a GET request
  │
  ▼
server    FastAPI answers      200 {"status": "ok", "service": "civiclens-api", "version": "0.1.0"}
  │
  ▼
api.js    response.ok is true  response.json() turns the text into an object and returns it
  │
  ▼
main.js   showStatus(...)      writes the message with textContent, sets data-state="ok"
  │       finally { ... }      turns the button back on
  ▼
style.css .status[data-state="ok"] colours the message green
```

If something fails, `api.js` **throws** an Error. The `catch` in `main.js` catches it,
and `showStatus(error.message, "error")` shows it in red.

## The 5 most important lines

1. **`<script type="module" src="js/main.js"></script>`** (index.html)
   `type="module"` lets `main.js` use `import { checkHealth } from "./api.js"`.
   Module scripts also wait for the whole HTML to load before they run, so the button
   already exists when `main.js` looks for it.

2. **`checkButton.addEventListener("click", handleCheckClick);`** (main.js)
   This connects the button to the function. Note there are no `()` after
   `handleCheckClick`: we hand over the function itself, and the browser calls it on
   each click. With `()` it would run once, immediately, before anyone clicked.

3. **`const data = await checkHealth();`** (main.js)
   A server answer takes time. `await` pauses *this function* until the answer
   arrives, while the rest of the page keeps working. `await` only works inside an
   `async` function, which is why `handleCheckClick` is `async`.

4. **`if (!response.ok) { ... throw new Error(message); }`** (api.js)
   A surprise for beginners: `fetch()` does **not** throw for 404 or 500. It only
   throws when it can't reach any server. A 404 is still "an answer", so we must check
   `response.ok` ourselves. Our backend always sends errors as `{"detail": "..."}`,
   and `readErrorMessage()` pulls that text out.

5. **`statusText.textContent = message;`** (main.js)
   `textContent` puts the message on the page as plain text. If we used `innerHTML`
   and a message ever contained `<img src=x onerror=...>`, the browser would run it.
   That attack is called XSS. Rule for the whole project: show server data with
   `textContent`.

## Check questions

Try to answer before you open the answers.

1. A friend double-clicks `frontend/index.html`, the page opens, but clicking
   **Check backend** does nothing at all, not even "Checking…". What is wrong, and how
   do they fix it?
2. The server crashes and answers `500` with `{"detail": "Database is down"}`. Does
   `fetch()` throw? What exact message appears under the button, and in which colour?
3. Someone moves `checkButton.disabled = false;` from the `finally` block to the end of
   the `try` block. What goes wrong, and when?

---

<details>
<summary>Answers (open only after you've tried)</summary>

1. The page was opened as `file://`. Browsers won't load JavaScript modules from
   `file://`, so `main.js` never runs and no click handler exists. The Console shows a
   CORS error for `main.js`. Fix: serve the folder with
   `python3 -m http.server 8000 --directory frontend` (or the FastAPI server) and open
   `http://localhost:8000`.
2. No, `fetch()` doesn't throw. It returns a response with `response.ok === false`.
   `api.js` reads the JSON and throws `new Error("Database is down")`. `main.js` catches
   it and shows **Database is down** in red (`data-state="error"`).
3. When a request fails, the code jumps from the `try` straight to `catch` and skips
   the rest of the `try`. The button stays disabled forever, and the user can't check
   again until they reload the page. `finally` runs in both cases, which is why the
   line belongs there.

</details>
