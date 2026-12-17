/* Local dashboard. Model text is inserted with textContent on purpose. */

const state = {
  runs: [],
  baselines: [],
  detail: null,
  openKey: null,
  view: "run",
};

const runList = document.querySelector("#run-list");
const baselineList = document.querySelector("#baseline-list");
const runEmpty = document.querySelector("#run-empty");
const runDetail = document.querySelector("#run-detail");
const cards = document.querySelector("#summary-cards");
const caseBody = document.querySelector("#cases tbody");
const filterCount = document.querySelector("#filter-count");
const pageError = document.querySelector("#page-error");
const compareResult = document.querySelector("#compare-result");

document.querySelector("#theme-toggle").addEventListener("click", toggleTheme);
document.querySelector("#tab-run").addEventListener("click", () => setView("run"));
document.querySelector("#tab-compare").addEventListener("click", () => setView("compare"));
document.querySelector("#compare-go").addEventListener("click", loadCompare);
for (const id of ["filter-status", "filter-locale", "filter-tag", "filter-evaluator"]) {
  document.querySelector("#" + id).addEventListener("change", renderCases);
}

syncThemeButton();
loadIndex();

async function loadIndex() {
  clearError();
  try {
    const [runsPayload, baselinePayload] = await Promise.all([
      getJson("/api/runs"),
      getJson("/api/baselines"),
    ]);
    state.runs = runsPayload.runs || [];
    state.baselines = baselinePayload.baselines || [];
    renderRunList();
    renderBaselines();
    fillCompareSelects();
    if (state.runs.length) {
      await selectRun(state.runs[0].id);
    } else {
      runEmpty.hidden = false;
      runDetail.hidden = true;
    }
  } catch (err) {
    showError(err.message || "Could not load runs.");
  }
}

async function selectRun(id) {
  clearError();
  state.openKey = null;
  try {
    state.detail = await getJson("/api/runs/" + id);
    runEmpty.hidden = true;
    runDetail.hidden = false;
    renderRunList();
    renderSummary(state.detail);
    fillFilters(state.detail);
    renderCases();
  } catch (err) {
    showError(err.message || "Could not load that run.");
  }
}

function renderRunList() {
  runList.replaceChildren();
  if (!state.runs.length) {
    runList.append(el("p", { class: "muted", text: "Nothing stored yet." }));
    return;
  }
  const names = baselineNamesByRun();
  for (const run of state.runs) {
    const selected = state.detail && state.detail.id === run.id;
    const button = el("button", {
      type: "button",
      class: "run-button" + (selected ? " is-selected" : ""),
    });
    button.append(
      el("div", { class: "rate", text: percent(run.pass_rate) + "  ·  #" + run.id }),
      el("div", { text: run.adapter + " · " + run.model }),
      el("div", { class: "meta", text: formatTime(run.started_at) + " · " + run.total + " cases" })
    );
    const linked = names.get(run.id);
    if (linked && linked.length) {
      button.append(el("div", { class: "meta", text: "baseline " + linked.join(", ") }));
    }
    button.addEventListener("click", () => selectRun(run.id));
    runList.append(button);
  }
}

function renderBaselines() {
  baselineList.replaceChildren();
  if (!state.baselines.length) {
    baselineList.append(el("p", { class: "muted", text: "No named baselines." }));
    return;
  }
  for (const baseline of state.baselines) {
    const button = el("button", { type: "button", class: "baseline-button" });
    button.append(
      el("div", { text: baseline.name }),
      el("div", {
        class: "meta",
        text: "run #" + baseline.run_id + " · " + percent(baseline.pass_rate),
      })
    );
    button.addEventListener("click", () => {
      setView("run");
      selectRun(baseline.run_id);
    });
    baselineList.append(button);
  }
}

function renderSummary(run) {
  const failed = run.failed || 0;
  const cardsData = [
    ["Pass rate", percent(run.pass_rate), failed ? "fail" : "pass"],
    ["Passed", String(run.passed), "pass"],
    ["Failed", String(failed), failed ? "fail" : ""],
    ["p50", ms(run.p50_latency_ms), ""],
    ["p95", ms(run.p95_latency_ms), ""],
    ["Est. cost", money(run.estimated_cost_gbp, run.estimated_cost_usd), ""],
  ];
  cards.replaceChildren();
  for (const [label, value, tone] of cardsData) {
    const card = el("div", { class: "card" });
    card.append(
      el("div", { class: "label", text: label }),
      el("div", { class: "value" + (tone ? " " + tone : ""), text: value })
    );
    cards.append(card);
  }
}

function fillFilters(run) {
  const locales = new Set();
  const tags = new Set();
  const evaluators = new Set();
  for (const item of run.cases || []) {
    if (item.locale) locales.add(item.locale);
    for (const tag of item.tags || []) tags.add(tag);
    for (const check of item.checks || []) evaluators.add(evaluatorName(check.name));
  }
  fillSelect(document.querySelector("#filter-locale"), [...locales].sort());
  fillSelect(document.querySelector("#filter-tag"), [...tags].sort());
  fillSelect(document.querySelector("#filter-evaluator"), [...evaluators].sort());
  document.querySelector("#filter-status").value = "";
}

function renderCases() {
  const run = state.detail;
  caseBody.replaceChildren();
  if (!run) return;
  const filtered = (run.cases || []).filter(matchesFilters);
  filterCount.textContent = "Showing " + filtered.length + " of " + (run.cases || []).length;
  if (!filtered.length) {
    const row = el("tr");
    row.append(el("td", { colspan: "6", text: "No cases match these filters." }));
    caseBody.append(row);
    return;
  }
  for (const item of filtered) {
    const key = item.suite_name + "\n" + item.case_id;
    const open = state.openKey === key;
    const row = el("tr", { class: "case-row" + (item.passed ? "" : " fail") + (open ? " is-open" : "") });
    const passedChecks = (item.checks || []).filter((check) => check.passed).length;
    const totalChecks = (item.checks || []).length;
    row.append(
      cell(item.case_id),
      cell(item.locale || ""),
      cell((item.tags || []).join(", ")),
      cell(passedChecks + "/" + totalChecks),
      pillCell(item.passed ? "PASS" : "FAIL", item.passed ? "pass" : "fail"),
      cell(ms(item.latency_ms))
    );
    row.addEventListener("click", () => {
      state.openKey = open ? null : key;
      renderCases();
    });
    caseBody.append(row);
    if (open) caseBody.append(detailRow(item, 6));
  }
}

function detailRow(item, columns) {
  const row = el("tr");
  const cellNode = el("td", { colspan: String(columns), class: "detail" });
  if (item.rubric) cellNode.append(el("p", { class: "rubric", text: item.rubric }));
  const grid = el("div", { class: "detail-grid" });
  grid.append(block("Prompt", item.prompt || ""), block("Output", item.output || ""));
  cellNode.append(grid);
  if (item.system) cellNode.append(block("System prompt", item.system));
  cellNode.append(el("div", { class: "label", text: "Assertions" }));
  const list = el("ul", { class: "checks" });
  for (const check of item.checks || []) {
    let tone = "";
    let mark = "PASS";
    if (!check.passed) {
      tone = "fail";
      mark = "FAIL";
    } else if (check.severity === "warning") {
      tone = "warn";
      mark = "WARN";
    }
    list.append(el("li", { class: tone, text: mark + "  " + check.name + ": " + check.message }));
  }
  if (!(item.checks || []).length) {
    list.append(el("li", { text: "No checks were recorded." }));
  }
  cellNode.append(list);
  if (item.error) cellNode.append(el("p", { class: "error", text: item.error }));
  row.append(cellNode);
  return row;
}

function fillCompareSelects() {
  const base = document.querySelector("#compare-base");
  const head = document.querySelector("#compare-head");
  const options = state.runs.map((run) => {
    const option = el("option", {
      value: String(run.id),
      text: "#" + run.id + "  " + run.adapter + " (" + run.model + ")  " + percent(run.pass_rate),
    });
    return option;
  });
  base.replaceChildren(...options.map((node) => node.cloneNode(true)));
  head.replaceChildren(...options.map((node) => node.cloneNode(true)));
  if (state.runs.length >= 2) {
    base.value = String(state.runs[1].id);
    head.value = String(state.runs[0].id);
  } else if (state.runs.length === 1) {
    base.value = String(state.runs[0].id);
    head.value = String(state.runs[0].id);
  }
}

async function loadCompare() {
  clearError();
  const base = document.querySelector("#compare-base").value;
  const head = document.querySelector("#compare-head").value;
  if (!base || !head) {
    compareResult.replaceChildren(el("p", { class: "empty", text: "Store two runs, then pick them here." }));
    return;
  }
  const drop = document.querySelector("#compare-drop").value || "0";
  const p95 = document.querySelector("#compare-p95").value || "0.2";
  const query = new URLSearchParams({
    base: base,
    head: head,
    max_pass_rate_drop: drop,
    max_p95_increase: p95,
  });
  try {
    const payload = await getJson("/api/compare?" + query.toString());
    renderCompare(payload);
  } catch (err) {
    showError(err.message || "Compare failed.");
  }
}

function renderCompare(payload) {
  compareResult.replaceChildren();
  const banner = el("div", { class: "banner " + (payload.regressed ? "fail" : "pass") });
  banner.append(el("strong", { text: payload.regressed ? "Regressions" : "No regressions" }));
  const lines = payload.regressions || [];
  if (lines.length) {
    const list = el("ul");
    for (const item of lines) list.append(el("li", { text: item.message }));
    banner.append(list);
  }
  if ((payload.notes || []).length) {
    const details = el("details");
    details.append(el("summary", { text: payload.notes.length + " notes" }));
    const notes = el("ul");
    for (const note of payload.notes) notes.append(el("li", { text: note }));
    details.append(notes);
    banner.append(details);
  }
  compareResult.append(banner);

  const base = payload.base || {};
  const head = payload.head || {};
  const summary = el("div", { class: "cards" });
  summary.append(
    statCard("Base pass rate", percent(base.pass_rate)),
    statCard("Head pass rate", percent(head.pass_rate)),
    statCard("Base p95", ms(base.p95_latency_ms)),
    statCard("Head p95", ms(head.p95_latency_ms))
  );
  compareResult.append(summary);

  const wrap = el("div", { class: "table-wrap" });
  const table = el("table");
  const thead = el("thead");
  const headRow = el("tr");
  for (const label of ["Case", "Suite", "Base", "Head", "Status"]) {
    headRow.append(el("th", { text: label }));
  }
  thead.append(headRow);
  const body = el("tbody");
  const cases = payload.cases || [];
  if (!cases.length) {
    const row = el("tr");
    row.append(el("td", { colspan: "5", text: "No cases to compare." }));
    body.append(row);
  }
  for (const item of cases) {
    const row = el("tr", { class: "case-row" + (item.status === "regression" ? " regression" : "") });
    row.append(
      cell(item.case_id),
      cell(item.suite_name),
      cell(passLabel(item.base_passed)),
      cell(passLabel(item.head_passed)),
      pillCell(item.status, item.status)
    );
    row.addEventListener("click", () => {
      const next = row.nextElementSibling;
      if (next && next.classList.contains("diff-row")) {
        next.remove();
        return;
      }
      row.after(diffRow(item));
    });
    body.append(row);
  }
  table.append(thead, body);
  wrap.append(table);
  compareResult.append(wrap);
}

function diffRow(item) {
  const row = el("tr", { class: "diff-row" });
  const cellNode = el("td", { colspan: "5", class: "detail" });
  if (item.prompt) cellNode.append(block("Prompt", item.prompt));
  const diff = el("div", { class: "diff" });
  diff.append(
    block("Base output", item.base_output == null ? "(not in the base run)" : item.base_output),
    block("Head output", item.head_output == null ? "(not in the head run)" : item.head_output)
  );
  cellNode.append(diff);
  const latency = el("p", {
    class: "muted",
    text: "Latency " + ms(item.base_latency_ms) + " → " + ms(item.head_latency_ms),
  });
  cellNode.append(latency);
  row.append(cellNode);
  return row;
}

function matchesFilters(item) {
  const status = document.querySelector("#filter-status").value;
  const locale = document.querySelector("#filter-locale").value;
  const tag = document.querySelector("#filter-tag").value;
  const evaluator = document.querySelector("#filter-evaluator").value;
  if (status === "pass" && !item.passed) return false;
  if (status === "fail" && item.passed) return false;
  if (locale && item.locale !== locale) return false;
  if (tag && !(item.tags || []).includes(tag)) return false;
  if (evaluator) {
    const hit = (item.checks || []).some((check) => evaluatorName(check.name) === evaluator);
    if (!hit) return false;
  }
  return true;
}

function setView(view) {
  state.view = view;
  document.querySelector("#view-run").hidden = view !== "run";
  document.querySelector("#view-compare").hidden = view !== "compare";
  document.querySelector("#tab-run").classList.toggle("is-active", view === "run");
  document.querySelector("#tab-compare").classList.toggle("is-active", view === "compare");
  if (view === "compare" && !compareResult.childElementCount && state.runs.length) {
    loadCompare();
  }
}

function toggleTheme() {
  const next = document.documentElement.getAttribute("data-theme") === "dark" ? "light" : "dark";
  document.documentElement.setAttribute("data-theme", next);
  try {
    localStorage.setItem("ai-eval-qa-theme", next);
  } catch (err) {
    /* private mode can refuse storage; the toggle still works for this page */
  }
  syncThemeButton();
}

function syncThemeButton() {
  const dark = document.documentElement.getAttribute("data-theme") === "dark";
  document.querySelector("#theme-toggle").textContent = dark ? "Light" : "Dark";
}

function fillSelect(select, values) {
  const current = select.value;
  select.replaceChildren(el("option", { value: "", text: "All" }));
  for (const value of values) {
    select.append(el("option", { value: value, text: value }));
  }
  if (values.includes(current)) select.value = current;
}

function baselineNamesByRun() {
  const map = new Map();
  for (const baseline of state.baselines) {
    const list = map.get(baseline.run_id) || [];
    list.push(baseline.name);
    map.set(baseline.run_id, list);
  }
  return map;
}

function evaluatorName(checkName) {
  const dot = String(checkName || "").indexOf(".");
  return dot === -1 ? checkName : checkName.slice(0, dot);
}

function statCard(label, value) {
  const card = el("div", { class: "card" });
  card.append(el("div", { class: "label", text: label }), el("div", { class: "value", text: value }));
  return card;
}

function block(title, text) {
  const wrap = el("div");
  wrap.append(el("div", { class: "label", text: title }), el("pre", { text: text }));
  return wrap;
}

function cell(text) {
  return el("td", { text: text });
}

function pillCell(text, tone) {
  const td = el("td");
  td.append(el("span", { class: "pill " + tone, text: text }));
  return td;
}

function passLabel(value) {
  if (value === true) return "PASS";
  if (value === false) return "FAIL";
  return "—";
}

function percent(value) {
  if (typeof value !== "number") return "—";
  return (value * 100).toFixed(1) + "%";
}

function ms(value) {
  if (typeof value !== "number") return "—";
  return Math.round(value) + " ms";
}

function money(gbp, usd) {
  const pounds = typeof gbp === "number" ? gbp : 0;
  const dollars = typeof usd === "number" ? usd : 0;
  return "£" + pounds.toFixed(4) + " ($" + dollars.toFixed(4) + ")";
}

function formatTime(value) {
  if (!value) return "";
  return String(value).replace("T", " ").replace("Z", " UTC");
}

async function getJson(url) {
  const response = await fetch(url, { headers: { Accept: "application/json" } });
  const payload = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(payload.error || "Request failed (" + response.status + ").");
  }
  return payload;
}

function showError(message) {
  pageError.hidden = false;
  pageError.textContent = message;
}

function clearError() {
  pageError.hidden = true;
  pageError.textContent = "";
}

function el(tag, props) {
  const node = document.createElement(tag);
  const values = props || {};
  if (values.class) node.className = values.class;
  if (values.text != null) node.textContent = String(values.text);
  if (values.type) node.type = values.type;
  if (values.value != null) node.value = String(values.value);
  if (values.colspan) node.colSpan = Number(values.colspan);
  return node;
}
