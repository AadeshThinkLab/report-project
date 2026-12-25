// report.js: the code for index.html (report a problem).
//
// The order of things:
//   choose a photo -> "Analyse photo" -> choose the place -> "Send report"
//
// The server runs the AI again when the report is sent. It never trusts the
// result from the browser, because a visitor could change it.

import { createReport, detectProblems } from "./api.js";
import {
  CATEGORY_NAMES, buildSeverityCard, clearToast, createMap, make, setFieldError,
  showError, showToast, startWaiting, stopWaiting, trackUrl,
} from "./ui.js";

const MAX_PHOTO_MB = 10;
const PHOTO_TYPES = ["image/jpeg", "image/png", "image/webp"];
const MAX_DESCRIPTION = 500;


// ---------- 1. The parts of the page we need ----------
const form = document.querySelector("#report-form");
const photoInput = document.querySelector("#photo");
const annotatedFigure = document.querySelector("#annotated-figure");
const analyseButton = document.querySelector("#analyse-btn");
const analysisBox = document.querySelector("#analysis");
const categoryField = document.querySelector("#category-field");
const categorySelect = document.querySelector("#category");
const photoPlaceButton = document.querySelector("#photo-place-btn");
const findMeButton = document.querySelector("#find-me-btn");
const latitudeInput = document.querySelector("#latitude");
const longitudeInput = document.querySelector("#longitude");
const descriptionInput = document.querySelector("#description");
const submitButton = document.querySelector("#submit-btn");


// ---------- 2. What the page remembers ----------
let analysis = null;          // the answer of /detect for the current photo
let previewUrl = "";          // the temporary address of the current photo
let locationSource = "manual"; // "exif" (from the photo), "map" or "manual" (typed)
let marker = null;            // the pin on the map


// ---------- 3. The photo ----------

/** Returns what is wrong with the photo, or "" if it is fine. */
function checkPhoto(file) {
  if (!file) {
    return "Please choose a photo.";
  }
  if (!PHOTO_TYPES.includes(file.type)) {
    return "This file type does not work. Please use JPEG, PNG or WebP.";
  }
  if (file.size > MAX_PHOTO_MB * 1024 * 1024) {
    const size = (file.size / 1024 / 1024).toFixed(1);
    return `This photo has ${size} MB. The maximum is ${MAX_PHOTO_MB} MB.`;
  }
  return "";
}

/** Forget the result of the old photo. */
function clearAnalysis() {
  analysis = null;
  analysisBox.replaceChildren();
  annotatedFigure.hidden = true;
  categoryField.hidden = true;
  categorySelect.value = "";
  setFieldError(categorySelect, "");
  photoPlaceButton.hidden = true;
}

/** Runs each time another photo is chosen. */
function showPhoto() {
  clearAnalysis();
  const file = photoInput.files[0];
  const problem = checkPhoto(file);
  setFieldError(photoInput, file ? problem : "");

  // An object URL is a temporary address for a file on this computer. We can
  // show the photo with it before anything is uploaded.
  URL.revokeObjectURL(previewUrl); // free the memory of the old photo
  document.querySelector("#photos").hidden = problem !== "";
  if (!problem) {
    previewUrl = URL.createObjectURL(file);
    document.querySelector("#preview").replaceChildren(
      make("img", { src: previewUrl, alt: "The photo you chose" }));
  }
}

photoInput.addEventListener("change", showPhoto);
// On a slow connection someone can choose a photo before this file is loaded.
if (photoInput.files.length > 0) {
  showPhoto();
}

analyseButton.addEventListener("click", async () => {
  const problem = checkPhoto(photoInput.files[0]);
  setFieldError(photoInput, problem);
  if (problem) {
    photoInput.focus();
    return;
  }

  clearAnalysis();
  // Switch these off too: the photo must not change while the AI looks at it.
  photoInput.disabled = true;
  submitButton.disabled = true;
  startWaiting(analyseButton, "Analysing…");
  try {
    analysis = await detectProblems(photoInput.files[0]);
    showAnalysis();
  } catch (error) {
    showError(error);
  } finally {
    // Runs after success and after an error, so the page never gets stuck.
    stopWaiting(analyseButton);
    photoInput.disabled = false;
    submitButton.disabled = false;
  }
});

function showAnalysis() {
  // The photo may know where it was taken (GPS inside the file).
  photoPlaceButton.hidden = analysis.gps === null;

  if (analysis.detections.length === 0) {
    categoryField.hidden = false;
    analysisBox.replaceChildren(
      make("p", { class: "notice", text: "The AI found no problem in this photo. Please choose below what it shows, or try another photo." }));
    return;
  }

  // The picture arrives as base64: a photo written as text. A "data:" address
  // turns it back into a picture.
  document.querySelector("#annotated").replaceChildren(
    make("img", {
      src: `data:image/jpeg;base64,${analysis.annotated_image}`,
      alt: "Your photo with a box around each problem the AI found",
    }));
  annotatedFigure.hidden = false;

  const rows = analysis.detections.map((detection) => {
    const [left, top, right, bottom] = detection.box;
    const width = Math.round(right - left);
    const height = Math.round(bottom - top);
    return make("tr", {}, [
      make("th", { scope: "row", text: CATEGORY_NAMES[detection.category] }),
      make("td", { class: "number", text: `${Math.round(detection.confidence * 100)}%` }),
      make("td", { class: "number", text: `${width} × ${height} px` }),
    ]);
  });

  analysisBox.replaceChildren(
    make("table", { class: "table field" }, [
      make("caption", { text: "What the AI found" }),
      make("thead", {}, [
        make("tr", {}, [
          make("th", { scope: "col", text: "Problem" }),
          make("th", { scope: "col", class: "number", text: "Confidence" }),
          make("th", { scope: "col", class: "number", text: "Box size" }),
        ]),
      ]),
      make("tbody", {}, rows),
    ]));
  if (analysis.needs_verification) {
    analysisBox.append(
      make("p", { class: "notice", text: "The AI is not very sure. You can still send the report. An official will check it." }));
  }
}


// ---------- 4. The place ----------
const map = createMap("map"); // null if the map could not be loaded

/** Remember a place: fill the two fields and move the pin. */
function setPlace(latitude, longitude, source) {
  latitudeInput.value = latitude.toFixed(6);
  longitudeInput.value = longitude.toFixed(6);
  locationSource = source;
  setFieldError(latitudeInput, "");
  movePin(latitude, longitude);
}

function movePin(latitude, longitude) {
  if (!map) {
    return;
  }
  if (!marker) {
    marker = L.marker([latitude, longitude], { alt: "The place of the problem", keyboard: false }).addTo(map);
  }
  marker.setLatLng([latitude, longitude]);
}

/** Returns {latitude, longitude}, or null if the fields are empty or wrong. */
function readPlace() {
  const latitude = latitudeInput.valueAsNumber; // NaN ("not a number") if empty
  const longitude = longitudeInput.valueAsNumber;
  const isValid = Math.abs(latitude) <= 90 && Math.abs(longitude) <= 180;
  return isValid ? { latitude, longitude } : null;
}

map?.on("click", (event) => {
  // wrap(): after scrolling around the world the longitude can be 439 instead
  // of 79. This brings it back between -180 and 180.
  const place = event.latlng.wrap();
  setPlace(place.lat, place.lng, "map");
});

photoPlaceButton.addEventListener("click", () => {
  const { latitude, longitude } = analysis.gps;
  setPlace(latitude, longitude, "exif");
  map?.setView([latitude, longitude], 17);
  showToast("The place from your photo is set.");
});

// The browser asks the visitor for permission first. We only move the map
// there. A laptop's position can be wrong by some kilometres, so the visitor
// still clicks the exact place.
findMeButton.addEventListener("click", () => {
  if (!navigator.geolocation) {
    showToast("This browser can't find your position. Please use the map.", "error");
    return;
  }
  startWaiting(findMeButton, "Looking for you…");
  navigator.geolocation.getCurrentPosition(
    (position) => {
      stopWaiting(findMeButton);
      map?.setView([position.coords.latitude, position.coords.longitude], 16);
      showToast("The map shows your area. Now click the exact place.");
    },
    () => {
      stopWaiting(findMeButton);
      showToast("We could not get your position. Please move the map yourself.", "error");
    },
    { timeout: 10000 } // milliseconds
  );
});

// Someone types a number: that is a place by hand.
for (const input of [latitudeInput, longitudeInput]) {
  input.addEventListener("input", () => {
    locationSource = "manual";
    const place = readPlace();
    if (place) {
      setFieldError(latitudeInput, "");
      movePin(place.latitude, place.longitude);
      map?.setView([place.latitude, place.longitude]);
    }
  });
}


// ---------- 5. The description ----------

/**
 * The length as the server will count it. In a form, browsers send each line
 * break as two characters (\r\n), but in JavaScript it is only one (\n).
 */
function getDescriptionLength() {
  return descriptionInput.value.replaceAll("\n", "\r\n").length;
}

descriptionInput.addEventListener("input", () => {
  document.querySelector("#description-count").textContent = getDescriptionLength();
  if (getDescriptionLength() <= MAX_DESCRIPTION) {
    setFieldError(descriptionInput, "");
  }
});

categorySelect.addEventListener("change", () => setFieldError(categorySelect, ""));


// ---------- 6. Check everything and send ----------

/** Show a message under each wrong field. Returns true if all is fine. */
function checkForm() {
  let photoProblem = checkPhoto(photoInput.files[0]);
  if (!photoProblem && !analysis) {
    photoProblem = "Please press “Analyse photo” first.";
  }
  setFieldError(photoInput, photoProblem);

  const needsCategory = !categoryField.hidden && categorySelect.value === "";
  setFieldError(categorySelect, needsCategory ? "Please choose what the photo shows." : "");

  setFieldError(latitudeInput, readPlace()
    ? "" : "Please click the place on the map, or type a latitude (-90 to 90) and a longitude (-180 to 180).");

  setFieldError(descriptionInput, getDescriptionLength() > MAX_DESCRIPTION
    ? `Please use at most ${MAX_DESCRIPTION} characters.` : "");

  // Go to the first wrong field, so nobody has to search for it.
  const firstWrongField = form.querySelector("[aria-invalid]");
  firstWrongField?.focus();
  return firstWrongField === null;
}

form.addEventListener("submit", async (event) => {
  event.preventDefault(); // we send it ourselves, without reloading the page
  if (!checkForm()) {
    return;
  }

  const place = readPlace();
  const formData = new FormData();
  formData.append("image", photoInput.files[0]);
  formData.append("latitude", place.latitude);
  formData.append("longitude", place.longitude);
  formData.append("location_source", locationSource);
  formData.append("description", descriptionInput.value.trim());
  formData.append("near_sensitive", document.querySelector("#near-sensitive").checked);
  formData.append("main_road", document.querySelector("#main-road").checked);
  formData.append("hazard_reported", document.querySelector("#hazard-reported").checked);
  if (!categoryField.hidden) {
    formData.append("category_override", categorySelect.value);
  }

  analyseButton.disabled = true;
  startWaiting(submitButton, "Sending…");
  try {
    showSuccess(await createReport(formData));
  } catch (error) {
    showError(error); // the form keeps everything, so the visitor can try again
  } finally {
    stopWaiting(submitButton);
    analyseButton.disabled = false;
  }
});


// ---------- 7. After sending ----------

function showSuccess(report) {
  document.querySelector("#tracking-id").textContent = report.tracking_id;
  document.querySelector("#track-link").href = trackUrl(report.tracking_id);
  document.querySelector("#severity").replaceChildren(buildSeverityCard(report));

  if (report.possible_duplicates.length > 0) {
    const links = report.possible_duplicates.map((trackingId) =>
      make("li", {}, [make("a", { href: trackUrl(trackingId), text: `Track ${trackingId}` })]));
    document.querySelector("#duplicate-warning").replaceChildren(
      make("section", { class: "notice" }, [
        make("h2", { text: "Someone may have reported this already" }),
        make("p", { text: "Your report is saved. An official will check if it is the same problem as:" }),
        make("ul", {}, links),
      ]));
  }

  clearToast(); // an old message about the map no longer matters
  document.querySelector("#report-view").hidden = true;
  document.querySelector("#success-view").hidden = false;
  // Move the focus to the new heading. Screen readers then read it out, and
  // the page jumps to the top.
  document.querySelector("#success-title").focus();
  window.scrollTo(0, 0);
}
