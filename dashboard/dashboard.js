"use strict";

const $ = (id) => document.getElementById(id);
const route = $("route");
const stop = $("stop");
const day = $("date");
const clock = $("time");
const submit = $("submit");
const labels = {
  "morning-peak": "Morning peak",
  midday: "Midday",
  "evening-peak": "Evening peak",
  off: "Off hours",
};
const messages = {
  service_break: "This time falls in a scheduled service break.",
  no_more_departures: "No further departures on this date.",
  no_service: "No scheduled service for this route and stop on this date.",
  outside_coverage: "No departures here. This date is outside the dataset calendar.",
};
let dataset;
let stopRequest;
let activeRequest;

async function get(path, params = {}, signal) {
  const query = new URLSearchParams(params).toString();
  const response = await fetch(path + (query ? "?" + query : ""), { signal });
  const body = await response.json();
  if (!response.ok) {
    throw new Error(typeof body.detail === "string" ? body.detail : "Check the date, time and stop.");
  }
  return body;
}

function element(tag, content, className) {
  const node = document.createElement(tag);
  if (content !== undefined) node.textContent = content;
  if (className) node.className = className;
  return node;
}

function setOptions(select, options, id, empty) {
  select.replaceChildren(...options.map((option) => new Option(option.name, option[id])));
  if (!options.length) select.append(new Option(empty, ""));
  select.disabled = options.length === 0;
}

function showDataset(info) {
  const state = { historical: "Historical timetable", current: "Current timetable", upcoming: "Upcoming timetable" };
  $("dataset-tag").textContent = state[info.status];
  $("dataset-tag").dataset.state = info.status;
  $("dataset-credit").hidden = info.source !== "delhi-buses.zip";
  const rows = [
    ["Feed", info.source], ["Timezone", info.timezone],
    ["Service from", info.service_start], ["Service through", info.service_end],
    ["Routes / stops", info.routes + " / " + info.stops],
    ["Trips / stop times", info.trips + " / " + info.usable_stop_times.toLocaleString()],
    ["Data quality flags", Object.values(info.issues).reduce((total, count) => total + count, 0)],
  ];
  $("dataset-info").replaceChildren(...rows.map(([name, value]) => {
    const row = element("div");
    row.append(element("dt", name), element("dd", value));
    return row;
  }));
}

function clearResults(message, selection = "") {
  $("results-status").textContent = message;
  $("selection").textContent = selection || "Select a route, stop, date and time.";
  $("selection-tag").hidden = true;
  for (const key of ["next", "scheduled", "expected"]) $(key).textContent = "—";
  $("next-context").textContent = "Local departure time";
  for (const key of ["chart-wrap", "departure-table", "headway-table", "reliability-caption"]) $(key).hidden = true;
  for (const key of ["chart-empty", "departures-empty", "headways-empty"]) $(key).hidden = false;
  $("breaks").replaceChildren();
}

function localClock(iso) {
  const text = iso.slice(11, 19);
  return text.endsWith(":00") ? text.slice(0, 5) : text;
}

function localDateTime(iso) {
  return iso.slice(0, 10) + " " + localClock(iso);
}

function minutes(value) {
  return value === null ? "—" : value.toFixed(1) + " min";
}

function fillTable(id, rows) {
  $(id).tBodies[0].replaceChildren(...rows.map((row) => {
    const tr = element("tr");
    tr.append(...row.map((cell) => element("td", cell)));
    return tr;
  }));
  $(id).hidden = !rows.length;
}

function showResults(eta, stats, chosenDate) {
  const first = eta.departures[0];
  $("results-status").textContent = messages[eta.status] || "";
  $("selection-tag").hidden = false;
  $("selection-tag").textContent = (chosenDate < dataset.today ? "Past date" : chosenDate > dataset.today ? "Future date" : "Today") + " · " + labels[eta.daypart];
  if (first) {
    $("next").textContent = localClock(first.departure_at);
    if (first.service_date !== chosenDate) $("next-context").textContent = "Service day " + first.service_date;
  }
  $("scheduled").textContent = minutes(eta.scheduled_wait_min);
  $("expected").textContent = minutes(eta.expected_wait_min);
  fillTable("departure-table", eta.departures.map((departure) => [localClock(departure.departure_at), departure.trip_id]));
  $("departures-empty").hidden = eta.departures.length > 0;

  const max = Math.max(1, ...stats.hours.map(({ departures }) => departures));
  $("chart").replaceChildren(...stats.hours.map(({ hour, departures, is_peak }) => {
    const bar = element("div");
    bar.classList.toggle("peak", is_peak);
    bar.style.height = (100 * departures / max) + "%";
    bar.title = String(hour).padStart(2, "0") + ":00 · " + departures + " scheduled";
    bar.setAttribute("aria-label", bar.title);
    bar.setAttribute("role", "img");
    return bar;
  }));
  $("chart-empty").hidden = stats.total_departures > 0;
  $("chart-wrap").hidden = !stats.total_departures;

  const available = stats.dayparts.some(({ intervals }) => intervals > 0);
  const fixed = (value) => value === null ? "—" : value.toFixed(2);
  fillTable("headway-table", available ? stats.dayparts.map((part) => [
    labels[part.daypart], fixed(part.departures_per_hour), fixed(part.std_headway_min),
    fixed(part.cv), fixed(part.expected_wait_min),
  ]) : []);
  $("headways-empty").hidden = available;
  $("reliability-caption").hidden = !available;
  $("breaks").replaceChildren(...stats.breaks.map((gap) => element("li",
    (gap.overnight ? "Overnight break · " : "Service break · ") +
    localDateTime(gap.starts_at) + " to " + localDateTime(gap.ends_at) +
    " (" + Math.round(gap.duration_min) + " min)"
  )));
}

async function loadResults() {
  if (!route.value || !stop.value || !$("filters").reportValidity()) return;
  activeRequest?.abort();
  const control = new AbortController();
  activeRequest = control;
  const params = { route_id: route.value, stop_id: stop.value, date: day.value };
  clearResults("Loading schedule…", [
    route.selectedOptions[0].text, stop.selectedOptions[0].text, day.value, clock.value,
  ].join(" · "));
  submit.disabled = true;
  try {
    const [eta, stats] = await Promise.all([
      get("/eta", { ...params, time: clock.value }, control.signal),
      get("/analytics", params, control.signal),
    ]);
    if (!control.signal.aborted) showResults(eta, stats, params.date);
  } catch (error) {
    if (!control.signal.aborted) $("results-status").textContent = "Could not load schedule. " + error.message;
  } finally {
    if (!control.signal.aborted) submit.disabled = false;
  }
}

async function loadStops() {
  stopRequest?.abort();
  activeRequest?.abort();
  const control = new AbortController();
  stopRequest = control;
  setOptions(stop, [], "stop_id", "Loading stops…");
  $("controls-status").textContent = "";
  submit.disabled = true;
  clearResults("Loading stops…");
  try {
    const stops = await get("/stops", { route_id: route.value }, control.signal);
    if (control.signal.aborted) return;
    setOptions(stop, stops, "stop_id", "No boarding stops");
    if (stops.length) await loadResults();
    else clearResults("This route has no stops with regular scheduled pickup.");
  } catch (error) {
    if (control.signal.aborted) return;
    setOptions(stop, [], "stop_id", "Stops unavailable");
    clearResults("Could not load boarding stops. " + error.message);
    $("retry").hidden = false;
  }
}

async function initialize() {
  $("retry").hidden = true;
  $("controls-status").textContent = "";
  try {
    const [info, routes] = await Promise.all([get("/dataset/info"), get("/routes")]);
    dataset = info;
    showDataset(info);
    day.value = info.status === "historical" ? info.service_end : info.status === "upcoming" ? info.service_start : info.today;
    if (info.status === "current") {
      clock.value = new Intl.DateTimeFormat("en-GB", {
        timeZone: info.timezone, hour: "2-digit", minute: "2-digit", hourCycle: "h23",
      }).format();
    }
    setOptions(route, routes, "route_id", "No routes");
    if (routes.length) await loadStops();
    else clearResults("The dataset contains no routes.");
  } catch (error) {
    $("dataset-tag").textContent = "Dataset unavailable";
    $("controls-status").textContent = error.message;
    $("retry").hidden = false;
    clearResults("Schedule data could not be loaded.");
  }
}

route.addEventListener("change", loadStops);
for (const field of [stop, day, clock]) {
  field.addEventListener("change", () => {
    activeRequest?.abort();
    clearResults("Show the schedule to apply your changes.");
    submit.disabled = !stop.value;
  });
}
$("retry").addEventListener("click", initialize);
$("filters").addEventListener("submit", (event) => {
  event.preventDefault();
  loadResults();
});
initialize();
