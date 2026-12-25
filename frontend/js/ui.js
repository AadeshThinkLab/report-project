// ui.js: the parts that several pages share.
//
// Every page loads this file. As soon as it is loaded it builds the header and
// the footer and checks if the server is awake (see the end of the file).
//
// SECURITY: we never use innerHTML. All text goes in with textContent, which
// shows it as plain text. If someone writes <script> in a description, the page
// shows those letters and does not run them. (That attack is called XSS.)

import { ApiError, checkHealth, clearToken, hasToken, logIn } from "./api.js";


// ---------- 1. Words and small helpers ----------

// The server sends short code words. These are the words people see.
export const CATEGORY_NAMES = { pothole: "Pothole", crack: "Crack", garbage: "Garbage" };
export const STATUS_NAMES = {
  submitted: "Submitted",
  verified: "Verified",
  in_progress: "In progress",
  resolved: "Resolved",
  rejected: "Rejected",
};
export const PRIORITIES = ["Low", "Medium", "High", "Critical"];

const FACTOR_NAMES = {
  category: "Type of problem",
  size: "Size",
  count: "Several problems",
  near_sensitive: "Sensitive place",
  main_road: "Main road",
  hazard_reported: "Danger",
  confirmed_duplicates: "Other reports",
  cap: "Maximum",
};

/**
 * Create an HTML element.
 *   make("a", { class: "btn", href: "map.html", text: "Open map" })
 *   make("ul", {}, [item1, item2])
 * "text" becomes textContent. Everything else becomes an attribute.
 */
export function make(tag, options = {}, children = []) {
  const { text, ...attributes } = options;
  const element = document.createElement(tag);
  if (text !== undefined) {
    element.textContent = text;
  }
  for (const [name, value] of Object.entries(attributes)) {
    element.setAttribute(name, value);
  }
  element.append(...children);
  return element;
}

// Dates arrive in UTC, for example "2026-12-25T10:30:00Z". We always show
// Indian time, even if the visitor's computer is set to another time zone.
const indianTime = new Intl.DateTimeFormat("en-IN", {
  timeZone: "Asia/Kolkata",
  dateStyle: "medium",
  timeStyle: "short",
});

export function formatDate(utcText) {
  return indianTime.format(new Date(utcText));
}

/** 30.9010001, 75.8573 -> "30.90100, 75.85730" (5 decimals is about 1 metre) */
export function formatPlace(latitude, longitude) {
  return `${latitude.toFixed(5)}, ${longitude.toFixed(5)}`;
}

/** The address of the Track page for one report. */
export function trackUrl(trackingId) {
  return `track.html?id=${encodeURIComponent(trackingId)}`;
}


// ---------- 2. Messages: toasts, waiting buttons, field errors ----------

/**
 * Show a small message in the corner. type is "success" or "error".
 * Screen readers read it out, because the box around it has aria-live.
 */
export function showToast(message, type = "success") {
  const closeButton = make("button", { type: "button", class: "toast-close", text: "Close" });
  const toast = make("div", { class: `toast toast-${type}` }, [make("p", { text: message }), closeButton]);
  closeButton.addEventListener("click", () => toast.remove());

  // Only one toast at a time: the new one replaces the old one.
  document.querySelector("#toasts").replaceChildren(toast);

  // Good news disappears by itself. An error stays until it is closed, so
  // that nobody misses it.
  if (type === "success") {
    setTimeout(() => toast.remove(), 6000);
  }
}

export function clearToast() {
  document.querySelector("#toasts").replaceChildren();
}

/** Every page calls this in its catch block. */
export function showError(error) {
  if (!(error instanceof ApiError)) {
    // Not a problem with the server but a bug in our own code. The details
    // are in the browser's console (F12).
    console.error(error);
    showToast("Something went wrong on this page. Please reload it.", "error");
    return;
  }
  const loginBox = document.querySelector("#login-box");
  if (error.status === 401 && loginBox) {
    showLoginBox();
    showToast("Please log in again.", "error");
    return;
  }
  showToast(error.message, "error");
}

/** Switch a button off and show a spinner while we wait for the server. */
export function startWaiting(button, waitingText) {
  button.dataset.normalText = button.textContent;
  button.disabled = true; // no double clicks
  button.replaceChildren(make("span", { class: "spinner", "aria-hidden": "true" }), waitingText);
}

/** Bring the button back. Always call this in `finally`. */
export function stopWaiting(button) {
  button.textContent = button.dataset.normalText;
  button.disabled = false;
}

/**
 * Show a message under a form field, or remove it with an empty message.
 * The HTML must have an element with the id "<id of the input>-error".
 */
export function setFieldError(input, message) {
  document.querySelector(`#${input.id}-error`).textContent = message;
  if (message) {
    input.setAttribute("aria-invalid", "true"); // red border + screen readers
  } else {
    input.removeAttribute("aria-invalid");
  }
}


// ---------- 3. Pieces that show a report ----------

/** A coloured label. The word is always there, so colour is never alone. */
export function buildPriorityBadge(priority) {
  return make("span", { class: `badge badge-${priority.toLowerCase()}`, text: priority });
}

export function buildStatusBadge(status) {
  return make("span", { class: "badge badge-status", text: STATUS_NAMES[status] });
}

/** Big score, bar, priority and the table with the reasons. */
export function buildSeverityCard(report) {
  const score = report.severity_score;

  const fill = make("div", { class: `severity-fill fill-${report.priority.toLowerCase()}` });
  fill.style.width = `${score}%`; // style.css lets the bar grow to this width

  const rows = report.severity_breakdown.map((item) =>
    make("tr", {}, [
      make("th", { scope: "row", text: FACTOR_NAMES[item.factor] ?? item.factor }),
      make("td", { text: item.reason }),
      make("td", { class: "number", text: item.points > 0 ? `+${item.points}` : item.points }),
    ])
  );

  return make("section", { class: "severity", "aria-label": "Severity" }, [
    make("div", { class: "severity-top" }, [
      make("p", { class: "severity-score" }, [
        make("strong", { text: score }),
        make("span", { text: " out of 100" }),
      ]),
      buildPriorityBadge(report.priority),
    ]),
    // The bar repeats the number above, so screen readers can skip it.
    make("div", { class: "severity-bar", "aria-hidden": "true" }, [fill]),
    make("div", { class: "severity-scale", "aria-hidden": "true" },
      PRIORITIES.map((name) => make("span", { text: name }))),
    make("table", { class: "table" }, [
      make("caption", { text: "Why this score?" }),
      make("thead", {}, [
        make("tr", {}, [
          make("th", { scope: "col", text: "Factor" }),
          make("th", { scope: "col", text: "Reason" }),
          make("th", { scope: "col", class: "number", text: "Points" }),
        ]),
      ]),
      make("tbody", {}, rows),
    ]),
  ]);
}

/** Status, place, dates and answers of a report, as a list of pairs. */
export function buildDetails(report) {
  const mapLink = make("a", {
    href: `map.html?lat=${report.latitude}&lon=${report.longitude}`,
    text: formatPlace(report.latitude, report.longitude),
  });
  const flags = [
    report.near_sensitive && "Near a school or hospital",
    report.main_road && "On a main road",
    report.hazard_reported && "Accident or injury reported",
  ].filter(Boolean); // keep only the ones that are true

  const list = make("dl", { class: "details" });
  function addRow(name, value) {
    // value can be a text or an element: append() accepts both.
    list.append(make("div", {}, [make("dt", { text: name }), make("dd", {}, [value])]));
  }
  addRow("Status", buildStatusBadge(report.status));
  addRow("Category", CATEGORY_NAMES[report.category]);
  addRow("Found by", report.confidence > 0
    ? `AI, ${Math.round(report.confidence * 100)}% sure`
    : "Chosen by the citizen");
  if (report.needs_verification) {
    addRow("Check", "An official should check the category");
  }
  addRow("Place", mapLink);
  addRow("Reported", formatDate(report.created_at));
  addRow("Last change", formatDate(report.updated_at));
  if (flags.length > 0) {
    addRow("Situation", flags.join("\n")); // one per line
  }
  addRow("Description", report.description || "No description");
  return list;
}

/** The photo with the AI's boxes, and a link to the photo without them. */
export function buildPhoto(report) {
  const boxes = report.confidence > 0 ? ", with a box around what the AI found" : "";
  return make("figure", { class: "photo" }, [
    make("img", {
      src: report.annotated_image_url,
      alt: `Photo of the reported ${report.category}${boxes}`,
    }),
    make("figcaption", {}, [
      make("a", { href: report.image_url, text: "Open the original photo" }),
    ]),
  ]);
}

/** Every status change, oldest first. */
export function buildHistory(history) {
  return make("ol", { class: "timeline" }, history.map((step) =>
    make("li", {}, [
      make("strong", { text: STATUS_NAMES[step.new_status] }),
      make("span", { class: "muted", text: formatDate(step.changed_at) }),
      ...(step.note ? [make("p", { text: step.note })] : []),
    ])
  ));
}


// ---------- 4. Maps ----------

export const INDIA = { center: [22.5, 79.0], zoom: 5 };

/**
 * Start a Leaflet map in the element with this id.
 * Returns null if Leaflet could not be loaded (no internet). The page must
 * then still work without a map.
 */
export function createMap(elementId) {
  // The <script> tag in the HTML creates one global object called L.
  if (!window.L) {
    document.querySelector(`#${elementId}`).replaceChildren(
      make("p", { class: "empty", text: "The map could not be loaded. Check your internet connection." }));
    return null;
  }
  const map = L.map(elementId).setView(INDIA.center, INDIA.zoom);
  // The map is made of small square pictures ("tiles") from OpenStreetMap.
  // The licence says that we must show where they come from.
  L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
    maxZoom: 19,
    attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
  }).addTo(map);
  return map;
}


// ---------- 5. Login box (admin.html and duplicates.html) ----------

export function showLoginBox() {
  document.querySelector("#admin-content").hidden = true;
  document.querySelector("#login-box").hidden = false;
  document.querySelector("#token").focus();
}

/**
 * Show the login box, or the page itself if we already have a password.
 * loadContent is the page's function that gets the data from the server.
 */
export function setUpLogin(loadContent) {
  const form = document.querySelector("#login-form");
  const input = document.querySelector("#token");
  const button = form.querySelector("button");

  function openContent() {
    document.querySelector("#login-box").hidden = true;
    document.querySelector("#admin-content").hidden = false;
    loadContent();
  }

  form.addEventListener("submit", async (event) => {
    event.preventDefault(); // don't let the browser reload the page
    setFieldError(input, "");
    startWaiting(button, "Checking…");
    try {
      await logIn(input.value.trim());
      input.value = "";
      openContent();
    } catch (error) {
      if (error.status === 401) {
        setFieldError(input, "This password is not right.");
        input.focus();
      } else {
        showError(error);
      }
    } finally {
      stopWaiting(button);
    }
  });

  document.querySelector("#logout-btn").addEventListener("click", () => {
    clearToken();
    window.location.reload(); // also removes the loaded reports from the page
  });

  if (hasToken()) {
    openContent();
  } else {
    showLoginBox();
  }
}


// ---------- 6. Header, footer and the "waking up" message ----------

const PUBLIC_LINKS = [
  ["index.html", "Report"],
  ["track.html", "Track"],
  ["map.html", "Map"],
  ["about.html", "About"],
];
const OFFICIAL_LINKS = [
  ["admin.html", "Admin"],
  ["duplicates.html", "Duplicates"],
  ["analytics.html", "Analytics"],
];

function buildHeader() {
  // "/map.html" -> "map.html". The start page is also just "/".
  const currentPage = window.location.pathname.split("/").pop() || "index.html";

  function buildLinks(links, label) {
    return make("ul", { "aria-label": label }, links.map(([href, text]) => {
      const link = make("a", { href, text });
      if (href === currentPage) {
        link.setAttribute("aria-current", "page"); // style.css highlights it
      }
      return make("li", {}, [link]);
    }));
  }

  const nav = make("nav", { id: "site-nav", "aria-label": "Main" }, [
    buildLinks(PUBLIC_LINKS, "For citizens"),
    buildLinks(OFFICIAL_LINKS, "For officials"),
  ]);

  // Phones only: this button opens and closes the menu.
  const menuButton = make("button", {
    type: "button", class: "menu-btn", "aria-expanded": "false", "aria-controls": "site-nav", text: "Menu",
  });
  menuButton.addEventListener("click", () => {
    const isOpen = nav.classList.toggle("is-open");
    menuButton.setAttribute("aria-expanded", isOpen);
  });

  document.querySelector("#site-header").append(
    make("div", { class: "container" }, [
      make("a", { class: "logo", href: "index.html" }, [
        make("img", { src: "img/logo.svg", alt: "", width: "32", height: "32" }),
        "CivicLens",
      ]),
      menuButton,
      nav,
    ]));
}

function buildFooter() {
  document.querySelector("#site-footer").append(
    make("div", { class: "container" }, [
      make("p", { text: "CivicLens, a student project, 2026–27. Not an official government service." }),
    ]));
}

/** Empty boxes for messages. They must exist before the first message. */
function buildMessageBoxes() {
  document.querySelector("#site-header").after(make("div", { id: "server-banner", role: "status" }));
  document.body.append(make("div", { id: "toasts", "aria-live": "polite" }));
}

function showBanner(text) {
  document.querySelector("#server-banner").replaceChildren(
    make("p", {}, [make("span", { class: "spinner", "aria-hidden": "true" }), text]));
}

/**
 * Ask /health again and again until the server answers.
 * The free Render server sleeps after 15 quiet minutes and needs about a
 * minute to wake up. After 5 seconds we tell the visitor why it is slow.
 */
async function waitForServer() {
  const startTime = Date.now();
  const timer = setTimeout(() => showBanner("Waking the server, about 1 minute…"), 5000);

  let isAwake = false;
  while (!isAwake) {
    try {
      await checkHealth();
      isAwake = true;
    } catch {
      if (Date.now() - startTime > 2 * 60 * 1000) {
        showBanner("The server still does not answer. We keep trying…");
      }
      await new Promise((resolve) => setTimeout(resolve, 3000)); // wait 3 s
    }
  }
  clearTimeout(timer);
  document.querySelector("#server-banner").replaceChildren();
}


// ---------- 7. This runs once on every page ----------

buildHeader();
buildFooter();
buildMessageBoxes();

/** Pages write `await serverReady` before they load their first data. */
export const serverReady = waitForServer();
