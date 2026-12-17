// Local, authenticated Home Assistant panel. No external scripts or data services.
const escapeText = (value) =>
  String(value).replace(
    /[&<>"']/g,
    (c) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[
        c
      ],
  );
const fmt = (n) => (n == null ? "—" : String(Math.round(n * 100) / 100));
const shift = (day, offset) =>
  new Date(Date.parse(day + "T00:00:00Z") + offset * 86400000)
    .toISOString()
    .slice(0, 10);
function localToday(zone) {
  const parts = new Intl.DateTimeFormat("en-CA", {
    timeZone: zone,
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).formatToParts(new Date());
  return ["year", "month", "day"]
    .map((type) => parts.find((p) => p.type === type).value)
    .join("-");
}
function totals(rows) {
  const sum = (key) => {
    const values = rows.map((r) => r[key]).filter((n) => n != null);
    return values.length ? values.reduce((a, b) => a + b, 0) : null;
  };
  const days = rows.filter((r) => r.estimate != null).length;
  return {
    days,
    coverage: rows.filter((r) => r.feeder != null || r.diary != null).length,
    grams: sum("grams"),
    averageGrams: rows.some(r => r.grams != null) ? sum("grams")/rows.filter(r => r.grams != null).length : null,
    feeder: sum("feeder"),
    dry: sum("dry"),
    wet: sum("wet"),
    treat: sum("treat"),
    kcal: sum("estimate"),
    average: days ? sum("estimate") / days : null,
    overlap: rows.filter((r) => r.overlap).length,
  };
}
function grouped(data,mode) {
  if (mode === "day") return data.rows.map(r => [r.day,totals([r]),1]);
  return data.periods[mode].map(p => [
    p.start === p.end ? p.start : p.start + " – " + p.end,
    {...p,coverage:p.included,kcal:p.estimate,average:p.avg_kcal,averageGrams:p.avg_g},p.days
  ]);
}
const columns = [
  "Date",
  "Feeder g",
  "Diary dry g",
  "Wet g",
  "Treats g",
  "Total g",
  "Est. kcal",
  "Weight kg",
  "Diary foods",
];
const cells = (r) => [
  r.day,
  fmt(r.feeder),
  fmt(r.dry),
  fmt(r.wet),
  fmt(r.treat),
  fmt(r.grams),
  r.overlap ? "Overlap" : fmt(r.estimate),
  fmt(r.weight),
  r.foods || "—",
];
function table(labels, records) {
  return `<div class="scroll"><table><thead><tr>${labels.map((h) => `<th scope="col">${escapeText(h)}</th>`).join("")}</tr></thead><tbody>${records.map((row) => "<tr>" + row.map((v) => `<td>${escapeText(v)}</td>`).join("") + "</tr>").join("")}</tbody></table></div>`;
}
function exportCSV(rows) {
  const quote = (v) => {
    let s = String(v ?? "");
    if (/^\s*[=+@-]/.test(s)) s = "'" + s;
    return '"' + s.replaceAll('"', '""') + '"';
  };
  return [
    columns.concat([
      "Feeder meals",
      "Feeder kcal",
      "Diary kcal",
      "Dry overlap",
      "Feeder source",
    ]),
    ...rows.map((r) => [
      r.day,
      r.feeder,
      r.dry,
      r.wet,
      r.treat,
      r.grams,
      r.estimate,
      r.weight,
      r.foods,
      r.count,
      r.feeder_kcal,
      r.diary,
      r.overlap,
      r.source,
    ]),
  ]
    .map((row) => row.map(quote).join(","))
    .join("\r\n");
}
function save(name, content, type) {
  const url = URL.createObjectURL(
    new Blob([content], { type: type + ";charset=utf-8" }),
  );
  const link = document.createElement("a");
  link.download = name;
  link.href = url;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 30000);
}
const style = `
:host{display:block;height:100%;overflow:auto;background:var(--primary-background-color);color:var(--primary-text-color);font:16px/1.45 system-ui}
*{box-sizing:border-box}main{max-width:980px;margin:auto;padding:16px 16px 60px}h1,h2,p{margin:0 0 12px}h1{font-size:26px}h2{font-size:19px}
section,details{margin:14px 0;background:var(--card-background-color,#fff);padding:16px;border:1px solid var(--divider-color,#ddd);border-radius:18px}
summary{cursor:pointer;font-weight:600;line-height:44px}
.row{display:flex;flex-wrap:wrap;gap:10px;align-items:end;margin:10px 0}
label{flex:1 1 124px;font-size:14px;min-width:0}button,input,select{font:inherit;min-height:44px;border-radius:12px;padding:8px 12px;color:inherit;background:var(--secondary-background-color,#eee);border:1px solid var(--divider-color,#ddd)}
button,a{cursor:pointer;font-weight:600}a{color:inherit;display:inline-block;padding:10px 0}button.primary{color:white;background:#096353;border-color:transparent}button:disabled{opacity:.55}
input,select{display:block;width:100%;margin-top:5px;font-size:16px}output{display:block;font-weight:600;padding:6px 0}
.tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(125px,1fr));gap:12px;margin:12px 0}.tiles strong{display:block;font-size:22px}
.scroll{overflow:auto}table{width:100%;border-collapse:collapse;font-size:14px;font-variant-numeric:tabular-nums}th,td{text-align:right;border-bottom:1px solid var(--divider-color,#ddd);padding:9px 7px}th:first-child,td:first-child{text-align:left;white-space:nowrap}td:last-child{overflow-wrap:anywhere}p,small{font-size:14px;overflow-wrap:anywhere}small{display:block;margin:10px 0}button:focus-visible,select:focus-visible,input:focus-visible{outline:3px solid var(--primary-color,#007aff)}
`;
function summary(data, mode) {
  const rows = data.rows,
    t = totals(rows);
  const metric = (value, name) => `<div><strong>${value}</strong>${name}</div>`;
  return `<h2>${escapeText(data.pet)} · Nutrition report</h2><p>${rows[0].day} – ${rows.at(-1).day} · ${escapeText(data.timezone)}</p>
 <div class="tiles">${metric(t.coverage + " / " + rows.length, "Days with food records")}${metric(fmt(t.grams) + " g", "Total food")}${metric(fmt(t.feeder) + " g", "Feeder dry")}${metric(fmt(t.wet) + " g", "Wet food")}${metric(fmt(t.treat) + " g", "Treats")}${metric(fmt(t.dry) + " g", "Manual dry")}${metric(fmt(t.kcal) + " kcal", "Estimated subtotal")}${metric(fmt(t.average) + " kcal", "Average per included day")}</div>
 <p>${t.days} days included in calorie estimates. Partial days count. Missing values (—) are never treated as zero. ${t.overlap ? `<b>${t.overlap} days excluded from combined grams and calories because dry food may overlap.</b>` : ""}</p>
 <p>Feeder estimates use today’s dry food setting of ${fmt(data.density)} kcal/100 g. Diary entries use saved label values. Consumption is unverified. Weight is the daily median of dated weigh-ins. Target ${fmt(data.target)} kg.</p>
 ${rows.some(r => r.source === "counter") ? "<p>Days without meal logs use reported consumption increases. Meal counts are unavailable for those days.</p>" : ""}
 ${["recorder_checked","consumption_counter"].includes(data.status) ? "" : `<p><b>Meal history may be incomplete · ${escapeText(data.status.replaceAll("_", " "))}</b></p>`}
 ${table(
   [
     "Period",
     "Days included",
     "Total g",
     "g/day",
     "Est. kcal",
     "kcal/day",
     "Feeder g",
     "Manual dry g",
     "Wet g",
     "Treats g",
   ],
   grouped(data, mode).map(([label, g, n]) => [
     label,
     (mode === "day" ? g.days : g.coverage) + "/" + n,
     fmt(g.grams),
     fmt(g.averageGrams),
     fmt(g.kcal),
     fmt(g.average),
     fmt(g.feeder),
     fmt(g.dry),
     fmt(g.wet),
     fmt(g.treat),
   ]),
 )}`;
}
class PetNutritionReport extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
  }
  set hass(v) {
    this.h = v;
    this.start();
  }
  set panel(v) {
    this.p = v;
    this.start();
  }
  connectedCallback() {
    this.start();
  }
  getEl(id) {
    return this.shadowRoot.getElementById(id);
  }
  start() {
    if (!this.isConnected || !this.h || !this.p?.config) return;
    const { entry_id, dashboard } = this.p.config;
    if (this.entry === entry_id) return;
    this.entry = entry_id;
    this.data = null;
    const today = localToday(this.h.config.time_zone);
    this.shadowRoot.innerHTML = `<style>${style}</style><main><a href="/${escapeText(dashboard)}/overview">‹ Back to dashboard</a>
 <h1>Reports and foods</h1>
 <details id="foods"><summary>Food picker and diary</summary>
 <form id="meal"><label>Saved food<select id="pick" required></select></label>
 <div class="row"><label>Grams eaten<input id="grams" type="number" step="0.1" min="0.1" max="10000" required></label><button class="primary">Log meal now</button></div>
 <output id="preview"></output><small>Log only what was eaten. Skip dry meals already reported by the feeder. This action only records food.</small></form>
 <details id="add"><summary>Add a food</summary><form id="profile">
 <label>Food name<input id="name" maxlength="100" required placeholder="Brand and variety"></label>
 <div class="row"><label>Type<select id="kind"><option value="wet">Wet food</option><option value="dry">Dry food</option><option value="treat">Treats</option></select></label>
 <label>Label kcal per 100 g<input id="density" type="number" min="0.1" max="1000" step="0.1" required></label></div><button>Save food</button></form></details>
 <output id="feedback" aria-live="polite"></output></details>
 <section><div class="row"><label>Date range<select id="range"><option value="7">Last 7 days</option><option value="30" selected>Last 30 days</option><option value="90">Last 90 days</option><option value="365">Last year</option><option value="custom">Custom dates</option></select></label>
 <label>Group by<select id="group"><option value="day">Day</option><option value="week" selected>Week · Monday</option><option value="month">Month</option></select></label></div>
 <form id="dates"><div class="row"><label>From<input type="date" id="from" required value="${shift(today, -29)}" max="${today}"></label><label>Through<input type="date" required id="to" value="${today}" max="${today}"></label><button>Refresh</button></div></form>
 <output id="status" aria-live="polite"></output>
 <div id="actions" hidden><div class="row"><button id="pdf" class="primary">Download PDF</button><button id="print">Open PDF to print</button><button id="csv">CSV</button></div><div><label><input style="display:inline;width:20px;min-height:20px;vertical-align:middle" type="checkbox" id="appendix" checked> Include monthly, weekly and daily history in PDF</label></div></div></section>
 <div id="result"></div></main>`;
    const el = (id) => this.getEl(id);
    el("foods").open = location.hash === "#foods";
    el("range").onchange = () => {
      const days = el("range").value;
      if (days === "custom") {
        el("from").focus();
        return;
      }
      const end = localToday(this.h.config.time_zone);
      el("to").value = end;
      el("from").value = shift(end, 1 - Number(days));
      this.load();
    };
    for (const key of ["from", "to"])
      el(key).oninput = () => {
        el("range").value = "custom";
        this.seq++;
        this.data = null;
        el("result").replaceChildren();
        el("actions").hidden = true;
        el("status").textContent = "Refresh to apply these dates.";
      };
    el("dates").onsubmit = (e) => {
      e.preventDefault();
      this.load();
    };
    el("group").onchange = () => this.draw();
    el("pick").onchange = el("grams").oninput = () => this.preview();
    for (const kind of ["meal", "profile"])
      el(kind).onsubmit = (e) => {
        e.preventDefault();
        this.submit(kind);
      };
    const generate = async (open) => {
      const preview = open ? window.open("about:blank", "_blank") : null;
      if (preview) {
        preview.opener = null;
        preview.document.body.textContent = "Preparing PDF…";
      }
      const filename = this.filename(),
        data = this.data;
      el("print").disabled = el("pdf").disabled = true;
      el("status").textContent = "Preparing PDF…";
      try {
        const result = await this.h.callWS({
          type: "pet_nutrition/report",
          entry_id: this.entry,
          start: data.rows[0].day,
          end: data.rows.at(-1).day,
          pdf: el("appendix").checked ? "details" : "summary",
        });
        const bytes = Uint8Array.from(atob(result.pdf), (c) => c.charCodeAt(0));
        if (preview && !preview.closed) {
          const url = URL.createObjectURL(
            new Blob([bytes], { type: "application/pdf" }),
          );
          preview.location.replace(url);
          setTimeout(() => URL.revokeObjectURL(url), 120000);
        } else save(filename + ".pdf", bytes, "application/pdf");
        if (this.data === data) el("status").textContent = "";
      } catch (error) {
        preview?.close();
        el("status").textContent = error.message || "Unable to generate PDF.";
      } finally {
        el("print").disabled = el("pdf").disabled = false;
      }
    };
    el("csv").onclick = () =>
      save(
        this.filename() + ".csv",
        "\uFEFF" + exportCSV(this.data.rows),
        "text/csv",
      );
    el("pdf").onclick = () => generate(false);
    el("print").onclick = () => generate(true);
    this.seq = this.seq || 0;
    this.load();
  }
  filename() {
    return (
      "nutrition-" + this.data.rows[0].day + "-" + this.data.rows.at(-1).day
    );
  }
  async load(selected) {
    const seq = ++this.seq,
      el = (id) => this.getEl(id);
    el("status").textContent = "Loading records…";
    el("actions").hidden = true;
    el("result").replaceChildren();
    this.data = null;
    try {
      const data = await this.h.callWS({
        type: "pet_nutrition/report",
        entry_id: this.entry,
        start: el("from").value,
        end: el("to").value,
      });
      if (seq !== this.seq) return;
      this.data = data;
      this.shadowRoot.querySelector("h1").textContent =
        data.pet + " · Reports and foods";
      const pick = el("pick"),
        keep = selected || pick.value;
      pick.replaceChildren(new Option("Choose a food", ""));
      for (const p of data.profiles)
        pick.add(
          new Option(
            `${p.name} · ${p.food_type} · ${p.kcal_per_100g} kcal/100 g`,
            p.profile_id,
          ),
        );
      if (keep) pick.value = keep;
      if (!data.profiles.length) el("add").open = true;
      this.preview();
      this.draw();
      el("status").textContent = "";
      el("actions").hidden = false;
    } catch (error) {
      if (seq === this.seq)
        el("status").textContent =
          error.message || "Unable to load records. Refresh to retry.";
    }
  }
  draw() {
    if (!this.data) return;
    this.getEl("result").innerHTML =
      `<section>${summary(this.data, this.getEl("group").value)}</section><details><summary>Daily records and food names</summary>${table(columns, this.data.rows.slice().reverse().map(cells))}</details>`;
  }
  preview() {
    const p = this.data?.profiles.find(
        (x) => x.profile_id === this.getEl("pick").value,
      ),
      grams = this.getEl("grams").valueAsNumber;
    this.getEl("preview").textContent =
      p && grams > 0 ? fmt((grams * p.kcal_per_100g) / 100) + " kcal" : "";
  }
  async submit(kind) {
    if (this.busy) return;
    if (!this.data) {
      this.getEl("feedback").textContent = "Refresh the report dates first.";
      return;
    }
    const el = (id) => this.getEl(id),
      meal = kind === "meal",
      name = el("name").value.trim();
    if (!meal && !name) {
      el("feedback").textContent = "Enter a food name.";
      return;
    }
    const id = Array.from(crypto.getRandomValues(new Uint32Array(4)), (x) =>
      x.toString(16).padStart(8, "0"),
    ).join("");
    const data = meal
      ? {
          meal_id: id,
          profile_id: el("pick").value,
          grams: el("grams").valueAsNumber,
          timestamp: new Date().toISOString(),
        }
      : {
          profile_id: id,
          name,
          food_type: el("kind").value,
          kcal_per_100g: el("density").valueAsNumber,
        };
    this.busy = true;
    const fields = this.shadowRoot.querySelectorAll(
      "form input, form select, form button",
    );
    fields.forEach((x) => (x.disabled = true));
    el("feedback").textContent = "Saving…";
    try {
      await this.h.callWS({
        type: "call_service",
        domain: "pet_nutrition",
        service: meal ? "log_food" : "add_food_profile",
        service_data: { entry_id: this.entry, ...data },
      });
      if (meal) {
        el("grams").value = "";
        el("feedback").textContent = "Meal saved for today.";
      } else {
        el("profile").reset();
        el("add").open = false;
        el("feedback").textContent =
          "Food saved. Enter grams eaten to record a meal.";
      }
      await this.load(data.profile_id);
    } catch (error) {
      el("feedback").textContent =
        error.message ||
        "Save unconfirmed. Check daily records before retrying.";
    } finally {
      this.busy = false;
      fields.forEach((x) => (x.disabled = false));
    }
  }
}
if (!customElements.get("pet-nutrition-report"))
  customElements.define("pet-nutrition-report", PetNutritionReport);
