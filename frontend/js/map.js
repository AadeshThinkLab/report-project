// map.js: the code for map.html (all reports on a map).
//
// We load all reports once and keep them in memory. The checkboxes then only
// hide and show markers, so a click works at once, without the server.

import { getReports } from "./api.js";
import {
  CATEGORY_NAMES, buildPriorityBadge, buildStatusBadge, createMap, formatDate,
  make, serverReady, showError, trackUrl,
} from "./ui.js";

const MAX_REPORTS = 1000; // the server never sends more than this at once

const statusText = document.querySelector("#map-status");
const filterForm = document.querySelector("#filter-form");

let items = [];      // one {report, marker} for each report
let clusterGroup;    // the Leaflet layer that joins markers close together


// ---------- 1. Markers and popups ----------

function createMarker(report) {
  const name = CATEGORY_NAMES[report.category];
  const icon = L.divIcon({
    className: `pin pin-${report.category}`, // the colour comes from style.css
    html: make("span", { text: name[0] }),   // P, C or G: not only a colour
    iconSize: [28, 28],
  });
  const marker = L.marker([report.latitude, report.longitude], {
    icon,
    title: `${name}, ${report.priority} priority, ${report.tracking_id}`,
  });
  // Leaflet calls this function when the popup opens.
  marker.bindPopup(() => createPopup(report));
  return marker;
}

/** Built with createElement and textContent (see make), never with HTML text. */
function createPopup(report) {
  return make("div", {}, [
    make("p", {}, [make("strong", { text: CATEGORY_NAMES[report.category] })]),
    make("p", {}, [buildPriorityBadge(report.priority), " ", buildStatusBadge(report.status)]),
    make("p", { text: `Severity: ${report.severity_score} out of 100` }),
    make("p", { text: `Reported: ${formatDate(report.created_at)}` }),
    make("p", {}, [make("a", { href: trackUrl(report.tracking_id), text: `Track ${report.tracking_id}` })]),
  ]);
}

/** The round marker with a number, for several reports. */
function createGroupIcon(cluster) {
  const count = cluster.getChildCount();
  return L.divIcon({
    className: "pin pin-group",
    html: make("span", { text: count }),
    iconSize: [40, 40],
  });
}


// ---------- 2. Filters ----------

function applyFilters() {
  // getAll("status") gives the values of all checked boxes with that name.
  const choices = new FormData(filterForm);
  const visibleItems = items.filter(({ report }) =>
    choices.getAll("category").includes(report.category) &&
    choices.getAll("status").includes(report.status) &&
    choices.getAll("priority").includes(report.priority)
  );

  clusterGroup.clearLayers();
  clusterGroup.addLayers(visibleItems.map((item) => item.marker));

  if (items.length === 0) {
    statusText.textContent = "No reports yet.";
  } else if (visibleItems.length === 0) {
    statusText.textContent = "No reports match these filters.";
  } else {
    statusText.textContent = `Showing ${visibleItems.length} of ${items.length} reports.`;
  }
}


// ---------- 3. Start ----------

/** Open the map at ?lat= and ?lon=, or so that all reports fit in. */
function moveToStart(map) {
  const params = new URLSearchParams(window.location.search);
  const latitude = parseFloat(params.get("lat"));
  const longitude = parseFloat(params.get("lon"));
  if (Number.isFinite(latitude) && Number.isFinite(longitude)) {
    map.setView([latitude, longitude], 17);
  } else if (items.length > 0) {
    map.fitBounds(clusterGroup.getBounds(), { padding: [30, 30], maxZoom: 16 });
  }
}

async function start() {
  // On a phone the open filters would push the map off the screen.
  if (window.matchMedia("(max-width: 899px)").matches) {
    document.querySelector("#filters").open = false;
  }

  const map = createMap("map");
  if (!map || !L.markerClusterGroup) {
    statusText.textContent = "";
    return; // no internet: createMap already shows a message
  }

  try {
    await serverReady;
    const { items: reports, total } = await getReports({ limit: MAX_REPORTS });
    items = reports.map((report) => ({ report, marker: createMarker(report) }));

    clusterGroup = L.markerClusterGroup({ iconCreateFunction: createGroupIcon });
    map.addLayer(clusterGroup);
    applyFilters();
    moveToStart(map);
    filterForm.addEventListener("change", applyFilters);

    if (total > reports.length) {
      statusText.append(` Only the newest ${MAX_REPORTS} of ${total} are loaded.`);
    }
  } catch (error) {
    statusText.textContent = "The reports could not be loaded.";
    showError(error);
  }
}

start();
