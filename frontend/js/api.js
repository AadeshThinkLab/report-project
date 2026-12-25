// api.js: the ONLY file that talks to the CivicLens server.
//
// The other files never call fetch() themselves. They import a function from
// here. If an address or the error format changes, we fix it in one place.
//
// All addresses are relative ("/api/v1/..."). The browser adds the name of the
// site the page came from. So the same code works on a laptop and on Render.

const API = "/api/v1";
const TIMEOUT_SECONDS = 30;

// The name under which the admin password is kept in sessionStorage.
// sessionStorage belongs to one browser tab and is emptied when it closes.
const TOKEN_KEY = "civiclens-admin-token";


// ---------- 1. Our own kind of error ----------

/**
 * Every function in this file throws an ApiError when something goes wrong.
 *   error.message   a sentence we can show to the user
 *   error.status    the HTTP code (404, 422, ...), or 0 if there was no answer
 */
export class ApiError extends Error {
  constructor(message, status) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}


// ---------- 2. The one helper that every call uses ----------

/**
 * Send a request and return the server's JSON answer.
 * `options` are the normal fetch() options: method, headers, body.
 */
async function request(path, options = {}) {
  // fetch() has no time limit of its own. An AbortController is a stop
  // button: after 30 seconds the timer presses it.
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), TIMEOUT_SECONDS * 1000);

  try {
    const response = await fetch(path, { ...options, signal: controller.signal });

    // fetch() does NOT throw for codes like 404 or 500, so we must look
    // ourselves. response.ok is true for the codes 200-299.
    if (!response.ok) {
      throw new ApiError(await readDetail(response), response.status);
    }
    return await response.json();
  } catch (error) {
    if (error instanceof ApiError) {
      throw error; // already a readable message
    }
    if (error.name === "AbortError") {
      throw new ApiError(
        `The server did not answer within ${TIMEOUT_SECONDS} seconds. Please try again.`, 0);
    }
    // Not JSON. (We compare the name, because Safari uses another class here.)
    if (error.name === "SyntaxError") {
      throw new ApiError("The server sent an answer we could not read.", 0);
    }
    // fetch() throws a TypeError if it can't reach the server at all.
    throw new ApiError("Could not reach the server. Check your internet connection.", 0);
  } finally {
    // `finally` always runs, after success and after an error.
    clearTimeout(timer);
  }
}

/** Our server sends every error as {"detail": "..."}. Get that sentence. */
async function readDetail(response) {
  try {
    const body = await response.json();
    if (typeof body.detail === "string") {
      return body.detail;
    }
  } catch {
    // Not JSON, for example an HTML error page from Render. Use the text below.
  }
  return `The server answered with an error (HTTP ${response.status}).`;
}


// ---------- 3. Public calls ----------

/** GET /health -> {status, service, version} */
export function checkHealth() {
  return request("/health");
}

/** Ask the AI what is in a photo. Nothing is saved. */
export function detectProblems(photoFile) {
  // FormData is the format for sending files. We never set the Content-Type
  // header for it: the browser does, and adds a "boundary" that the server
  // needs to find where each field starts.
  const formData = new FormData();
  formData.append("image", photoFile);
  return request(`${API}/detect`, { method: "POST", body: formData });
}

/** Save a new report. report.js puts all the fields into formData. */
export function createReport(formData) {
  return request(`${API}/reports`, { method: "POST", body: formData });
}

/**
 * The newest reports -> {items, total}.
 * filters is an object or URLSearchParams with any of:
 * status, category, priority, limit.
 */
export function getReports(filters = {}) {
  return request(`${API}/reports?${new URLSearchParams(filters)}`);
}

/** Everything about one report. */
export function getReport(trackingId) {
  // encodeURIComponent makes sure that characters like "/" or "?" can't
  // change the address.
  return request(`${API}/reports/${encodeURIComponent(trackingId)}`);
}

/** The address of a photo, for <img src="...">. */
export function getImageUrl(trackingId, annotated = false) {
  return `${API}/reports/${encodeURIComponent(trackingId)}/image?annotated=${annotated}`;
}

/** Totals for the analytics page. */
export function getStatsSummary() {
  return request(`${API}/stats/summary`);
}

/** The 10 places with the most reports. */
export function getHotspots() {
  return request(`${API}/stats/hotspots`);
}


// ---------- 4. Admin calls ----------

export function hasToken() {
  return sessionStorage.getItem(TOKEN_KEY) !== null;
}

export function clearToken() {
  sessionStorage.removeItem(TOKEN_KEY);
}

/** Like request(), but it also sends the admin password in a header. */
async function adminRequest(path, options = {}) {
  const headers = { ...options.headers, "X-Admin-Token": sessionStorage.getItem(TOKEN_KEY) ?? "" };
  try {
    return await request(path, { ...options, headers });
  } catch (error) {
    if (error.status === 401) {
      clearToken(); // wrong or old password: forget it
    }
    throw error;
  }
}

/**
 * Check a password and remember it if it is right.
 * There is no login address on the server. So we try the password on a normal
 * admin call and see if the server says 401.
 */
export async function logIn(token) {
  // A header can only hold simple characters, so others can't be right.
  if (!/^[\x20-\x7E]+$/.test(token)) {
    throw new ApiError("Wrong password", 401);
  }
  sessionStorage.setItem(TOKEN_KEY, token);
  try {
    await getDuplicates();
  } catch (error) {
    clearToken(); // not checked, so don't keep it
    throw error;
  }
}

/** Change the status of a report -> the updated report. */
export function changeStatus(trackingId, status, note) {
  return adminRequest(`${API}/reports/${encodeURIComponent(trackingId)}/status`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ status, note }),
  });
}

/** Pairs of reports that may be the same problem and wait for a decision. */
export function getDuplicates() {
  return adminRequest(`${API}/duplicates?decision=pending`);
}

/** decision is "confirmed" or "rejected". */
export function decideDuplicate(pairId, decision) {
  return adminRequest(`${API}/duplicates/${pairId}/decision`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ decision }),
  });
}
