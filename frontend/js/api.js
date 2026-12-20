// api.js: the ONLY file that talks to the CivicLens server.
//
// Pages never call fetch() themselves. They import a function from here.
// Why? If the server's address or its error format changes, we fix it in
// this one file instead of in every page.

// Where the server is. An empty string means "the same server that sent us
// this page". FastAPI serves both the pages and the API, so that is enough.
const API_BASE = "";


/**
 * Ask the server if it is alive.
 *
 * On success it returns the server's JSON, for example:
 *   { status: "ok", service: "civiclens-api", version: "0.1.0" }
 * If anything goes wrong it throws an Error with a message a person can read.
 */
export async function checkHealth() {
  let response;

  try {
    // Send GET /health and wait for the answer.
    response = await fetch(`${API_BASE}/health`);
  } catch (networkError) {
    // fetch() only throws when it can't reach any server at all
    // (the server is off, or there is no internet).
    throw new Error("Could not reach the server. Is it running?");
  }

  // The server answered. response.ok is true for codes 200–299.
  // A code like 404 (not found) or 500 (server crashed) means trouble.
  if (!response.ok) {
    const message = await readErrorMessage(response);
    throw new Error(message);
  }

  // Turn the answer's text into a JavaScript object.
  return response.json();
}


/**
 * Get a readable message out of an error answer.
 * Our backend always sends errors as JSON like {"detail": "Report not found"}.
 * Other servers may send an HTML page instead, so we have a fallback.
 */
async function readErrorMessage(response) {
  try {
    const body = await response.json();
    if (body.detail) {
      return body.detail;
    }
  } catch (parseError) {
    // The answer was not JSON (for example an HTML "404" page). Ignore it
    // and use the fallback message below.
  }
  return `The server answered with an error (HTTP ${response.status}).`;
}
