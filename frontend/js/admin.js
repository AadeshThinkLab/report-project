// admin.js: the code for admin.html (list of reports, side panel, status).

import { changeStatus, getReport, getReports } from "./api.js";
import {
  CATEGORY_NAMES, buildDetails, buildHistory, buildPhoto, buildPriorityBadge,
  buildSeverityCard, buildStatusBadge, formatDate, make, setUpLogin, showError,
  showToast, startWaiting, stopWaiting,
} from "./ui.js";

const filterForm = document.querySelector("#filter-form");
const listStatus = document.querySelector("#list-status");
const table = document.querySelector("#report-table");
const tableRows = document.querySelector("#report-rows");
const layout = document.querySelector("#admin-layout");
const panel = document.querySelector("#side-panel");
const panelContent = document.querySelector("#panel-content");
const statusForm = document.querySelector("#status-form");
const statusSelect = document.querySelector("#new-status");
const noteInput = document.querySelector("#note");
const saveButton = document.querySelector("#save-btn");

let openId = null; // the tracking ID in the side panel, or null if it is closed


// ---------- 1. Filters ----------
// The filters are also in the address: admin.html?status=submitted
// So they are still there after a reload, and the address can be shared.

/** The chosen filters as text, for example "status=submitted&priority=High". */
function readFilters() {
  const params = new URLSearchParams();
  for (const [name, value] of new FormData(filterForm)) {
    if (value !== "") { // "All" means: leave it out
      params.set(name, value);
    }
  }
  return params.toString();
}

/** When the page opens: address -> dropdowns. */
function restoreFilters() {
  for (const [name, value] of new URLSearchParams(window.location.search)) {
    const select = filterForm.querySelector(`#filter-${CSS.escape(name)}`);
    const isKnown = select && [...select.options].some((option) => option.value === value);
    if (isKnown) {
      select.value = value;
    }
  }
}

filterForm.addEventListener("change", () => {
  // replaceState changes the address without loading the page again.
  const filters = readFilters();
  window.history.replaceState(null, "", filters ? `?${filters}` : window.location.pathname);
  loadReports();
});


// ---------- 2. The table ----------

async function loadReports() {
  const filters = readFilters();
  listStatus.textContent = "Loading reports…";
  try {
    const { items, total } = await getReports(filters);
    if (filters !== readFilters()) {
      return; // the filters changed while we waited: a newer answer will come
    }
    tableRows.replaceChildren(...items.map(createRow));
    table.hidden = items.length === 0;
    if (total === 0) {
      listStatus.textContent = filters ? "No reports match these filters." : "No reports yet.";
    } else {
      listStatus.textContent = `Showing ${items.length} of ${total} reports, newest first.`;
    }
  } catch (error) {
    listStatus.textContent = "The reports could not be loaded.";
    showError(error);
  }
}

function createRow(report) {
  // data-id remembers which report belongs to the row.
  const row = make("tr", { "data-id": report.tracking_id }, [
    make("td", {}, [
      // A real button, so that the row also works with the keyboard.
      make("button", { type: "button", class: "link-btn", text: report.tracking_id }),
      make("span", { class: "muted", text: CATEGORY_NAMES[report.category] }),
    ]),
    make("td", {}, [`${report.severity_score} `, buildPriorityBadge(report.priority)]),
    make("td", {}, [buildStatusBadge(report.status)]),
    make("td", { class: "wide-only", text: formatDate(report.created_at) }),
  ]);
  row.classList.toggle("is-open", report.tracking_id === openId);
  return row;
}

function findRow(trackingId) {
  return tableRows.querySelector(`[data-id="${trackingId}"]`);
}

// Event delegation: ONE listener for the whole table, not one for each row.
// A click on a row "bubbles up" to the table body. closest() then finds the
// row that was clicked. It also works for rows that are added later.
tableRows.addEventListener("click", (event) => {
  const row = event.target.closest("tr");
  if (row) {
    openPanel(row.dataset.id);
  }
});


// ---------- 3. The side panel ----------

async function openPanel(trackingId) {
  markOpenRow(trackingId);
  panel.hidden = false;
  panelContent.hidden = true; // don't show the old report under the new title
  layout.classList.add("has-panel");
  const title = document.querySelector("#panel-title");
  title.textContent = `Loading ${trackingId}…`;
  title.focus();

  try {
    const report = await getReport(trackingId);
    if (openId !== trackingId) {
      return; // another row was clicked while we waited
    }
    title.textContent = trackingId;
    fillPanel(report);
  } catch (error) {
    if (openId === trackingId) {
      closePanel();
    }
    showError(error);
  }
}

function fillPanel(report) {
  statusSelect.value = report.status;
  noteInput.value = "";
  document.querySelector("#panel-photo").replaceChildren(buildPhoto(report));
  document.querySelector("#panel-details").replaceChildren(buildDetails(report));
  document.querySelector("#panel-severity").replaceChildren(buildSeverityCard(report));
  document.querySelector("#panel-history").replaceChildren(buildHistory(report.history));
  panelContent.hidden = false;
}

/** Remember the open report and highlight its row. null: nothing is open. */
function markOpenRow(trackingId) {
  tableRows.querySelector(".is-open")?.classList.remove("is-open");
  openId = trackingId;
  if (trackingId) {
    findRow(trackingId)?.classList.add("is-open");
  }
}

function closePanel() {
  const row = findRow(openId);
  markOpenRow(null);
  panel.hidden = true;
  layout.classList.remove("has-panel");
  row?.querySelector("button").focus(); // go back to where we came from
}

document.querySelector("#close-panel-btn").addEventListener("click", closePanel);
panel.addEventListener("keydown", (event) => {
  if (event.key === "Escape") {
    closePanel();
  }
});

statusForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const trackingId = openId;
  startWaiting(saveButton, "Saving…");
  try {
    const note = noteInput.value.trim() || null; // no text: send null
    const report = await changeStatus(trackingId, statusSelect.value, note);
    // The server answers with the changed report. We use it to renew the row
    // and the panel, so we don't have to load the whole list again.
    findRow(trackingId)?.replaceWith(createRow(report));
    if (openId === trackingId) {
      fillPanel(report);
    }
    showToast(`${trackingId} is saved.`);
  } catch (error) {
    showError(error);
  } finally {
    stopWaiting(saveButton);
  }
});


// ---------- 4. Start ----------
restoreFilters();
setUpLogin(loadReports); // loads the reports as soon as we are logged in
