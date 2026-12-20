// main.js: the code for index.html.
// It connects the "Check backend" button to the server, through api.js.
//
// Note: main.js is only for Day 1. In the Day 4 shell, each page gets its
// own script (report.js, map.js, ...) and this code moves there.

import { checkHealth } from "./api.js";


// ---------- 1. Find the parts of the page we need ----------
// "#check-backend-btn" means "the element whose id is check-backend-btn".
// These ids must match the ids in index.html exactly.
const checkButton = document.querySelector("#check-backend-btn");
const statusText = document.querySelector("#health-status");


// ---------- 2. Functions ----------

/**
 * Show a message next to the button.
 * state is "pending", "ok" or "error". style.css picks a colour for each.
 */
function showStatus(message, state) {
  // textContent shows the message as plain text. Unlike innerHTML, it never
  // runs HTML or scripts hidden in the message, so a bad server answer
  // can't attack the page (this attack is called XSS).
  statusText.textContent = message;
  statusText.dataset.state = state;  // sets data-state="..." on the <p>
}

/**
 * Runs every time the button is clicked.
 * `async` lets us use `await` inside, to wait for the server.
 */
async function handleCheckClick() {
  // Stop double clicks while we wait, and tell the user we're working.
  checkButton.disabled = true;
  showStatus("Checking…", "pending");

  try {
    // Wait here until api.js gets an answer (or gives up with an error).
    const data = await checkHealth();

    if (data.status === "ok") {
      showStatus(`Backend is running (${data.service} v${data.version}).`, "ok");
    } else {
      showStatus("The server answered, but did not say it is ok.", "error");
    }
  } catch (error) {
    // api.js threw an Error. Its message is already readable.
    showStatus(error.message, "error");
  } finally {
    // `finally` runs after success AND after failure, so the button
    // always comes back.
    checkButton.disabled = false;
  }
}


// ---------- 3. Connect the button to the function ----------
// "When this button is clicked, run handleCheckClick."
checkButton.addEventListener("click", handleCheckClick);
