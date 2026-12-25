// duplicates.js: the code for duplicates.html (are two reports the same?).

import { decideDuplicate, getDuplicates, getImageUrl } from "./api.js";
import {
  CATEGORY_NAMES, buildPriorityBadge, buildStatusBadge, formatDate, make,
  setUpLogin, showError, showToast, startWaiting, stopWaiting, trackUrl,
} from "./ui.js";

const pairStatus = document.querySelector("#pair-status");
const pairList = document.querySelector("#pairs");

async function loadPairs() {
  pairStatus.textContent = "Loading…";
  try {
    const pairs = await getDuplicates();
    pairList.replaceChildren(...pairs.map(createCard));
    showCount();
  } catch (error) {
    pairStatus.textContent = "The pairs could not be loaded.";
    showError(error);
  }
}

function showCount() {
  const count = pairList.children.length;
  if (count === 0) {
    pairStatus.textContent = "No duplicates to check. Well done!";
  } else {
    pairStatus.textContent = count === 1 ? "1 pair to check." : `${count} pairs to check.`;
  }
}

/** 0.873 -> "87%" */
function toPercent(number) {
  return `${Math.round(number * 100)}%`;
}

/** One of the two photos, with the most important facts below it. */
function createSide(title, report) {
  return make("div", {}, [
    make("h3", { text: title }),
    make("figure", { class: "photo" }, [
      make("img", {
        src: getImageUrl(report.tracking_id),
        alt: `Photo of the ${report.category} in report ${report.tracking_id}`,
      }),
      make("figcaption", { text: `Reported ${formatDate(report.created_at)}` }),
    ]),
    make("p", {}, [make("a", { href: trackUrl(report.tracking_id), text: `Track ${report.tracking_id}` })]),
    make("p", {}, [
      `Severity ${report.severity_score} `, buildPriorityBadge(report.priority),
      " ", buildStatusBadge(report.status),
    ]),
  ]);
}

function createFact(name, value) {
  return make("div", {}, [make("dt", { text: name }), make("dd", { text: value })]);
}

function createCard(pair) {
  const confirmButton = make("button", { type: "button", class: "btn", text: "Confirm: same problem" });
  const rejectButton = make("button", { type: "button", class: "btn btn-secondary", text: "Reject: different" });

  const card = make("article", { class: "panel pair", "aria-label": `${pair.candidate.tracking_id} and ${pair.report.tracking_id}` }, [
    make("h2", { text: `${CATEGORY_NAMES[pair.report.category]}, reported twice?` }),
    make("div", { class: "two-columns" }, [
      createSide("Older report", pair.candidate),
      createSide("Newer report", pair.report),
    ]),
    make("dl", { class: "facts" }, [
      createFact("Distance", `${Math.round(pair.distance_m)} m`),
      createFact("Photo similarity", toPercent(pair.image_similarity)),
      createFact("Total score", toPercent(pair.dup_score)),
    ]),
    make("div", { class: "row" }, [confirmButton, rejectButton]),
  ]);

  async function decide(decision, clickedButton) {
    // Switch both buttons off, so that nobody can send two answers.
    confirmButton.disabled = true;
    rejectButton.disabled = true;
    startWaiting(clickedButton, "Saving…");
    try {
      await decideDuplicate(pair.id, decision);
      card.remove();
      showCount();
      pairStatus.focus(); // the button is gone, so give the focus a new place
      showToast(decision === "confirmed"
        ? `Confirmed. ${pair.candidate.tracking_id} is more urgent now.`
        : "Rejected. The two reports stay separate.");
    } catch (error) {
      showError(error);
    } finally {
      stopWaiting(clickedButton);
      confirmButton.disabled = false;
      rejectButton.disabled = false;
    }
  }
  confirmButton.addEventListener("click", () => decide("confirmed", confirmButton));
  rejectButton.addEventListener("click", () => decide("rejected", rejectButton));
  return card;
}

setUpLogin(loadPairs);
