// track.js: the code for track.html (follow one report).

import { getReport } from "./api.js";
import {
  CATEGORY_NAMES, buildDetails, buildHistory, buildPhoto, buildSeverityCard,
  serverReady, setFieldError, showError,
} from "./ui.js";

// "CL-" and then 6 characters. I, O, 0 and 1 are never used, because they
// look too much alike.
const ID_PATTERN = /^CL-[A-HJ-NP-Z2-9]{6}$/;

const input = document.querySelector("#tracking-id");
const loading = document.querySelector("#loading");

/** " cl-7f3k9q " -> "CL-7F3K9Q" */
function cleanId(text) {
  return text.trim().toUpperCase();
}

/** Show a message under the field if this can't be an ID. */
function checkId(trackingId) {
  const isValid = ID_PATTERN.test(trackingId);
  setFieldError(input, isValid ? "" : "Please type an ID like CL-7F3K9Q.");
  return isValid;
}

async function showReport(trackingId) {
  loading.textContent = "Loading the report…";
  try {
    await serverReady;
    const report = await getReport(trackingId);
    document.title = `${report.tracking_id} | CivicLens`;
    document.querySelector("#result-title").textContent =
      `${report.tracking_id}: ${CATEGORY_NAMES[report.category]}`;
    document.querySelector("#photo").replaceChildren(buildPhoto(report));
    document.querySelector("#details").replaceChildren(buildDetails(report));
    document.querySelector("#severity").replaceChildren(buildSeverityCard(report));
    document.querySelector("#history").replaceChildren(buildHistory(report.history));
    document.querySelector("#result").hidden = false;
  } catch (error) {
    if (error.status === 404) {
      setFieldError(input, "We found no report with this ID. Please check each character.");
    } else {
      showError(error);
    }
  } finally {
    loading.textContent = "";
  }
}

// Stop the form if the ID can't be right. Otherwise the browser opens
// track.html?id=... by itself, and the code below runs on the new page.
document.querySelector("#track-form").addEventListener("submit", (event) => {
  input.value = cleanId(input.value);
  if (!checkId(input.value)) {
    event.preventDefault();
    input.focus();
  }
});

// Is there an ?id= in the address?
const idFromAddress = new URLSearchParams(window.location.search).get("id");
if (idFromAddress) {
  input.value = cleanId(idFromAddress);
  if (checkId(input.value)) {
    showReport(input.value);
  }
}
