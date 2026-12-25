// analytics.js: the code for analytics.html (numbers, charts, hotspots).
// The server does the counting. This file only shows the results.

import { getHotspots, getStatsSummary } from "./api.js";
import { CATEGORY_NAMES, PRIORITIES, make, serverReady, showError } from "./ui.js";

const statusText = document.querySelector("#stats-status");


// ---------- 1. Helpers ----------

/** Read a colour from the :root variables in style.css. */
function getColor(name) {
  return getComputedStyle(document.documentElement).getPropertyValue(`--color-${name}`).trim();
}

/** Fill the table below a chart: the same numbers as text. */
function fillTable(selector, firstHeading, labels, values) {
  document.querySelector(selector).replaceChildren(
    make("thead", {}, [
      make("tr", {}, [
        make("th", { scope: "col", text: firstHeading }),
        make("th", { scope: "col", class: "number", text: "Reports" }),
      ]),
    ]),
    make("tbody", {}, labels.map((label, index) =>
      make("tr", {}, [
        make("th", { scope: "row", text: label }),
        make("td", { class: "number", text: values[index] }),
      ])
    )));
}

/** "2026-12-25" -> "25 Dec". The server counts days in UTC, so we stay in UTC. */
function formatDay(text) {
  return new Date(text).toLocaleDateString("en-IN", { day: "numeric", month: "short", timeZone: "UTC" });
}


// ---------- 2. The numbers at the top ----------

function showKpis(stats) {
  const { by_status: status, by_priority: priority } = stats;
  document.querySelector("#kpi-total").textContent = stats.total;
  document.querySelector("#kpi-pending").textContent = status.submitted + status.verified + status.in_progress;
  document.querySelector("#kpi-resolved").textContent = status.resolved;
  document.querySelector("#kpi-urgent").textContent = priority.High + priority.Critical;
}


// ---------- 3. Charts ----------

// The colours of High and Critical look alike, and some people can't tell red
// from green. So this small Chart.js plugin writes the name on each part of
// the ring, and the legend below also shows the numbers.
// Chart.js calls afterDatasetsDraw each time it has drawn the chart.
const ringLabels = {
  id: "ringLabels",
  afterDatasetsDraw(chart) {
    const values = chart.data.datasets[0].data;
    const total = values.reduce((sum, value) => sum + value, 0);
    const pen = chart.ctx;
    pen.save();
    pen.fillStyle = "white";
    pen.font = `600 13px ${Chart.defaults.font.family}`;
    pen.textAlign = "center";
    pen.textBaseline = "middle";
    chart.getDatasetMeta(0).data.forEach((part, index) => {
      if (values[index] / total >= 0.1) { // no room on a very small part
        const { x, y } = part.tooltipPosition();
        pen.fillText(PRIORITIES[index], x, y);
      }
    });
    pen.restore();
  },
};

function showCharts(stats) {
  const categories = Object.keys(CATEGORY_NAMES); // pothole, crack, garbage
  const categoryLabels = Object.values(CATEGORY_NAMES);
  const categoryCounts = categories.map((name) => stats.by_category[name]);
  const priorityCounts = PRIORITIES.map((name) => stats.by_priority[name]);
  const dayLabels = stats.per_day.map((day) => formatDay(day.date));
  const dayCounts = stats.per_day.map((day) => day.count);

  fillTable("#category-table", "Category", categoryLabels, categoryCounts);
  fillTable("#priority-table", "Priority", PRIORITIES, priorityCounts);
  fillTable("#day-table", "Day (UTC)", dayLabels, dayCounts);

  // The <script> tag creates one global object called Chart. Without internet
  // it is missing. Then we open the tables instead.
  if (!window.Chart) {
    document.querySelectorAll(".chart-box").forEach((box) => { box.hidden = true; });
    document.querySelectorAll("#stats details").forEach((details) => { details.open = true; });
    return;
  }

  // Settings for all charts
  Chart.defaults.font.family = getComputedStyle(document.body).fontFamily;
  Chart.defaults.font.size = 13;
  Chart.defaults.color = getColor("muted");
  Chart.defaults.borderColor = getColor("border");
  Chart.defaults.maintainAspectRatio = false; // use the height from style.css
  if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
    Chart.defaults.animation = false;
  }

  // precision: 0 means whole numbers. There is no half report.
  const countAxis = { beginAtZero: true, ticks: { precision: 0 }, title: { display: true, text: "Number of reports" } };
  const noLegend = { legend: { display: false } };

  new Chart(document.querySelector("#category-chart"), {
    type: "bar",
    data: {
      labels: categoryLabels,
      datasets: [{
        label: "Reports",
        data: categoryCounts,
        backgroundColor: categories.map(getColor), // same colours as on the map
        borderRadius: 4,
        maxBarThickness: 64,
      }],
    },
    options: {
      plugins: noLegend, // the names are already below the bars
      scales: {
        x: { grid: { display: false }, title: { display: true, text: "Category" } },
        y: countAxis,
      },
    },
  });

  new Chart(document.querySelector("#priority-chart"), {
    type: "doughnut",
    data: {
      labels: PRIORITIES.map((name, index) => `${name}: ${priorityCounts[index]}`),
      datasets: [{
        label: "Reports",
        data: priorityCounts,
        backgroundColor: PRIORITIES.map((name) => getColor(name.toLowerCase())),
        borderColor: "white",
        borderWidth: 2,
      }],
    },
    options: { cutout: "45%", plugins: { legend: { position: "bottom" } } },
    plugins: [ringLabels],
  });

  new Chart(document.querySelector("#day-chart"), {
    type: "line",
    data: {
      labels: dayLabels,
      datasets: [{
        label: "New reports",
        data: dayCounts,
        borderColor: getColor("primary"),
        backgroundColor: getColor("primary"),
        borderWidth: 2,
        pointRadius: 3,
      }],
    },
    options: {
      // Show the number for a day even if the mouse is not exactly on the dot.
      interaction: { mode: "index", intersect: false },
      plugins: noLegend,
      scales: {
        x: { grid: { display: false }, ticks: { maxRotation: 0, autoSkipPadding: 16 }, title: { display: true, text: "Day (UTC)" } },
        y: countAxis,
      },
    },
  });
}


// ---------- 4. Hotspots ----------

function showHotspots(hotspots) {
  document.querySelector("#hotspot-rows").replaceChildren(...hotspots.map((spot) =>
    make("tr", {}, [
      make("td", {}, [
        make("div", { text: `${spot.latitude}, ${spot.longitude}` }),
        make("a", { href: `map.html?lat=${spot.latitude}&lon=${spot.longitude}`, text: "View on map" }),
      ]),
      make("td", { class: "number", text: spot.count }),
      make("td", { class: "number", text: spot.avg_severity }),
    ])
  ));
}


// ---------- 5. Start ----------

async function start() {
  try {
    await serverReady;
    // Both requests run at the same time. Promise.all waits for both.
    const [stats, hotspots] = await Promise.all([getStatsSummary(), getHotspots()]);
    if (stats.total === 0) {
      statusText.textContent = "No reports yet.";
      return;
    }
    statusText.textContent = "";
    // Show the box first: Chart.js can't measure a hidden element.
    document.querySelector("#stats").hidden = false;
    showKpis(stats);
    showCharts(stats);
    showHotspots(hotspots);
  } catch (error) {
    statusText.textContent = "The numbers could not be loaded.";
    showError(error);
  }
}

start();
