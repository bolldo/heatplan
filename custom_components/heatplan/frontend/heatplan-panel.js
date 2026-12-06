/* Heatplan – Heizplan-Panel für Home Assistant (ohne Build-Schritt). */

const DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"];
const DAY_SHORT = ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"];
const DAY_LONG = ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag"];
const SLOT_MIN = 15;
const SLOTS = (24 * 60) / SLOT_MIN;

const MODE_LABELS = {
  comfort: "Komfort",
  eco: "Absenkung",
  override: "Manuell bis Schaltpunkt",
  manual: "Manuell (dauerhaft)",
  boost: "Boost",
  window_open: "Fenster offen",
  holiday: "Urlaub",
  vacation: "Urlaubsmodus",
  away: "Abwesend",
  summer: "Sommerpause",
  off: "Aus",
};

const toMin = (s) => {
  const [h, m] = String(s).split(":").map(Number);
  return h * 60 + m;
};
const fmt = (m) =>
  `${String(Math.floor(m / 60)).padStart(2, "0")}:${String(m % 60).padStart(2, "0")}`;
const esc = (s) =>
  String(s ?? "").replace(
    /[&<>"']/g,
    (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]
  );
const pad = (n) => String(n).padStart(2, "0");
const localIso = (d) =>
  `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;

function periodsToSlots(periods) {
  const slots = new Array(SLOTS).fill(false);
  for (const p of periods) {
    const s = Math.floor(toMin(p.start) / SLOT_MIN);
    const e = Math.ceil(toMin(p.end) / SLOT_MIN);
    for (let i = s; i < e && i < SLOTS; i++) slots[i] = true;
  }
  return slots;
}

function slotsToPeriods(slots) {
  const result = [];
  let start = null;
  for (let i = 0; i <= SLOTS; i++) {
    const on = i < SLOTS && slots[i];
    if (on && start === null) start = i;
    if (!on && start !== null) {
      result.push({ start: fmt(start * SLOT_MIN), end: fmt(i * SLOT_MIN) });
      start = null;
    }
  }
  return result;
}

const TIME_OPTIONS = Array.from({ length: SLOTS + 1 }, (_, i) => fmt(i * SLOT_MIN));

const STYLE = `
  :host {
    display: block;
    min-height: 100vh;
    background: var(--primary-background-color);
    color: var(--primary-text-color);
    font-family: var(--paper-font-body1_-_font-family, Roboto, sans-serif);
    --hp-comfort: var(--state-climate-heat-color, #ff8100);
    --hp-eco: var(--state-climate-cool-color, #2b9af9);
    --hp-card: var(--ha-card-background, var(--card-background-color, #fff));
    --hp-radius: var(--ha-card-border-radius, 12px);
  }
  * { box-sizing: border-box; }
  .toolbar {
    display: flex; align-items: center; gap: 8px;
    height: var(--header-height, 56px); padding: 0 12px;
    background: var(--app-header-background-color, var(--primary-color));
    color: var(--app-header-text-color, #fff);
    border-bottom: var(--app-header-border-bottom, none);
    position: sticky; top: 0; z-index: 2;
  }
  .toolbar .title { font-size: 20px; font-weight: 400; flex: 1; }
  .content { max-width: 1000px; margin: 0 auto; padding: 16px; display: flex; flex-direction: column; gap: 16px; }
  .card {
    background: var(--hp-card); border-radius: var(--hp-radius);
    box-shadow: var(--ha-card-box-shadow, none);
    border: 1px solid var(--divider-color, #e0e0e0);
    padding: 16px;
  }
  .card h2 { margin: 0 0 12px; font-size: 18px; font-weight: 500; }
  .muted { color: var(--secondary-text-color); font-size: 14px; }
  .rooms { display: flex; flex-wrap: wrap; gap: 8px; }
  .chip {
    border: 1px solid var(--divider-color); background: var(--hp-card); color: var(--primary-text-color);
    border-radius: 18px; padding: 6px 14px; font-size: 14px; cursor: pointer;
  }
  .chip.active { background: var(--primary-color); border-color: var(--primary-color); color: var(--text-primary-color, #fff); }
  .status { display: grid; grid-template-columns: repeat(auto-fit, minmax(140px, 1fr)); gap: 12px; }
  .status .v { font-size: 20px; margin-top: 2px; }
  .legend { display: flex; gap: 16px; align-items: center; flex-wrap: wrap; margin-bottom: 12px; font-size: 14px; }
  .sw { display: inline-block; width: 14px; height: 14px; border-radius: 3px; vertical-align: -2px; margin-right: 6px; }
  .grid { display: grid; grid-template-columns: 44px 1fr; row-gap: 6px; column-gap: 8px; align-items: center; user-select: none; }
  .scale { position: relative; height: 16px; font-size: 11px; color: var(--secondary-text-color); }
  .scale span { position: absolute; transform: translateX(-50%); }
  .scale span:first-child { transform: none; }
  .scale span:last-child { transform: translateX(-100%); }
  .day {
    font-size: 14px; cursor: pointer; padding: 6px 4px; border-radius: 6px; text-align: center;
    background: none; border: none; color: inherit; font: inherit;
  }
  .day.active { background: var(--primary-color); color: var(--text-primary-color, #fff); }
  .bar {
    position: relative; display: flex; height: 34px; border-radius: 6px; overflow: hidden;
    cursor: crosshair; touch-action: none;
  }
  .bar .c { flex: 1; background: var(--hp-eco); opacity: .35; }
  .bar .c.on { background: var(--hp-comfort); opacity: 1; }
  .bar .c:nth-child(4n+1) { box-shadow: inset 1px 0 0 rgba(0,0,0,.12); }
  .bar .c:nth-child(24n+1) { box-shadow: inset 1px 0 0 rgba(0,0,0,.35); }
  .bar .now { position: absolute; top: 0; bottom: 0; width: 2px; background: var(--primary-text-color); pointer-events: none; }
  .editor { margin-top: 16px; border-top: 1px solid var(--divider-color); padding-top: 12px; }
  .editor h3 { margin: 0 0 8px; font-size: 16px; font-weight: 500; }
  .row { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; margin-bottom: 8px; }
  select, input {
    font: inherit; font-size: 14px; padding: 6px 8px; border-radius: 6px;
    border: 1px solid var(--divider-color); background: var(--hp-card); color: var(--primary-text-color);
  }
  input[type="number"] { width: 80px; }
  .btn {
    font: inherit; font-size: 14px; padding: 7px 14px; border-radius: 18px; cursor: pointer;
    border: 1px solid var(--primary-color); background: transparent; color: var(--primary-color);
  }
  .btn.primary { background: var(--primary-color); color: var(--text-primary-color, #fff); }
  .btn:disabled { opacity: .5; cursor: default; }
  .btn.icon { padding: 4px 10px; border-color: var(--divider-color); color: var(--secondary-text-color); }
  .actions { display: flex; gap: 8px; flex-wrap: wrap; justify-content: flex-end; margin-top: 16px; align-items: center; }
  .grow { flex: 1; }
  .hol { display: grid; grid-template-columns: 1.2fr 1fr 1fr 90px auto; gap: 8px; align-items: center; margin-bottom: 8px; }
  .hol.past { opacity: .5; }
  .hol input { width: 100%; }
  .error { color: var(--error-color, #db4437); }
  .dirty { color: var(--warning-color, #ffa600); font-size: 14px; }
  @media (max-width: 600px) {
    .content { padding: 8px; gap: 8px; }
    .scale span.minor { display: none; }
    .hol { grid-template-columns: 1fr 1fr; }
    .hol .name { grid-column: 1 / -1; }
  }
`;

class HeatplanPanel extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._rooms = null;
    this._sel = 0;
    this._slots = null;
    this._holidays = [];
    this._dirty = false;
    this._holDirty = false;
    this._editDay = null;
    this._busy = false;
    this._error = null;
    this._paint = null;
  }

  set hass(hass) {
    const first = !this._hass;
    this._hass = hass;
    if (this._menuButton) this._menuButton.hass = hass;
    if (first) this._load();
    else this._renderStatus();
  }

  set narrow(narrow) {
    this._narrow = narrow;
    if (this._menuButton) this._menuButton.narrow = narrow;
  }

  set panel(panel) {
    this._panel = panel;
  }

  get _room() {
    return this._rooms ? this._rooms[this._sel] : undefined;
  }

  async _load() {
    this._render();
    try {
      const res = await this._hass.callWS({ type: "heatplan/rooms" });
      this._rooms = res.rooms;
      this._error = null;
      if (this._sel >= this._rooms.length) this._sel = 0;
      this._resetDraft();
    } catch (err) {
      this._error = err.message || String(err);
    }
    this._render();
  }

  _resetDraft() {
    const room = this._room;
    if (!room) return;
    this._slots = DAYS.map((d) => periodsToSlots(room.schedule[d] || []));
    this._holidays = (room.holidays || []).map((h) => ({ ...h }));
    this._dirty = false;
    this._holDirty = false;
  }

  _toast(message) {
    this.dispatchEvent(
      new CustomEvent("hass-notification", { detail: { message }, bubbles: true, composed: true })
    );
  }

  _scheduleFromSlots() {
    const schedule = {};
    DAYS.forEach((d, i) => (schedule[d] = slotsToPeriods(this._slots[i])));
    return schedule;
  }

  /* ------------------------------------------------------------------ */
  /* Rendering                                                          */
  /* ------------------------------------------------------------------ */
  _render() {
    const root = this.shadowRoot;
    root.innerHTML = `<style>${STYLE}</style>
      <div class="toolbar"><span id="menu"></span><div class="title">Heizplan</div></div>
      <div class="content">${this._renderBody()}</div>`;

    this._menuButton = document.createElement("ha-menu-button");
    this._menuButton.hass = this._hass;
    this._menuButton.narrow = this._narrow;
    root.getElementById("menu").appendChild(this._menuButton);

    this._bind();
    this._renderStatus();
  }

  _renderBody() {
    if (this._error) return `<div class="card error">Fehler: ${esc(this._error)}</div>`;
    if (!this._rooms) return `<div class="card muted">Lade …</div>`;
    if (!this._rooms.length) {
      return `<div class="card">
        <h2>Noch keine Räume</h2>
        <p class="muted">Lege unter <a href="/config/integrations/integration/heatplan">Einstellungen → Geräte &amp; Dienste → Heatplan</a>
        einen Raum an und wähle die Thermostate aus.</p></div>`;
    }
    const room = this._room;
    const others = this._rooms.filter((_, i) => i !== this._sel);
    return `
      <div class="rooms">${this._rooms
        .map(
          (r, i) =>
            `<button class="chip ${i === this._sel ? "active" : ""}" data-room="${i}">${esc(r.name)}</button>`
        )
        .join("")}</div>

      <div class="card">
        <h2>${esc(room.name)}</h2>
        <div class="status" id="status"></div>
        <div class="actions"><button class="btn" id="more-info">Raumthermostat öffnen</button></div>
      </div>

      <div class="card">
        <h2>Wochenplan</h2>
        <div class="legend">
          <span><span class="sw" style="background:var(--hp-comfort)"></span>Komfort ${room.comfort} °C</span>
          <span><span class="sw" style="background:var(--hp-eco);opacity:.35"></span>Absenkung ${room.eco} °C</span>
          <span class="muted">Zeiten mit Maus oder Finger einzeichnen · Tag antippen für genaue Zeiten</span>
        </div>
        <div class="grid">
          <div></div>
          <div class="scale">${[0, 3, 6, 9, 12, 15, 18, 21, 24]
            .map(
              (h) =>
                `<span class="${h % 6 ? "minor" : ""}" style="left:${(h / 24) * 100}%">${h}</span>`
            )
            .join("")}</div>
          ${DAYS.map(
            (_, d) => `
            <button class="day ${this._editDay === d ? "active" : ""}" data-day-label="${d}" title="${DAY_LONG[d]}">${DAY_SHORT[d]}</button>
            <div class="bar" data-day="${d}">${this._cells(d)}</div>`
          ).join("")}
        </div>
        <div id="editor">${this._renderEditor()}</div>
        <div class="actions">
          ${
            others.length
              ? `<select id="copy-target">${others
                  .map((r) => `<option value="${esc(r.entry_id)}">${esc(r.name)}</option>`)
                  .join("")}</select>
                 <button class="btn" id="copy">Plan kopieren</button>`
              : ""
          }
          <span class="grow"></span>
          <span class="dirty" id="dirty">${this._dirty ? "Nicht gespeichert" : ""}</span>
          <button class="btn" id="discard">Verwerfen</button>
          <button class="btn primary" id="save" ${this._busy ? "disabled" : ""}>Speichern</button>
        </div>
      </div>

      <div class="card">
        <h2>Urlaub &amp; Ferien</h2>
        <p class="muted">In diesen Zeiträumen gilt statt des Wochenplans die angegebene Temperatur.</p>
        <div id="holidays">${this._renderHolidays()}</div>
        <div class="actions">
          <button class="btn" id="hol-add">Zeitraum hinzufügen</button>
          <span class="grow"></span>
          <span class="dirty" id="hol-dirty">${this._holDirty ? "Nicht gespeichert" : ""}</span>
          <button class="btn primary" id="hol-save" ${this._busy ? "disabled" : ""}>Speichern</button>
        </div>
      </div>`;
  }

  _cells(day) {
    let html = "";
    for (let i = 0; i < SLOTS; i++) {
      html += `<span class="c ${this._slots[day][i] ? "on" : ""}"></span>`;
    }
    const now = new Date();
    if ((now.getDay() + 6) % 7 === day) {
      const pct = ((now.getHours() * 60 + now.getMinutes()) / 1440) * 100;
      html += `<span class="now" style="left:${pct}%"></span>`;
    }
    return html;
  }

  _renderEditor() {
    const d = this._editDay;
    if (d === null) return "";
    const periods = slotsToPeriods(this._slots[d]);
    const opts = (sel, from, to) =>
      TIME_OPTIONS.slice(from, to + 1)
        .map((t) => `<option ${t === sel ? "selected" : ""}>${t}</option>`)
        .join("");
    return `<div class="editor">
      <h3>${DAY_LONG[d]} – Komfortzeiten</h3>
      ${
        periods.length
          ? periods
              .map(
                (p, i) => `<div class="row">
              <select data-p="${i}" data-f="start">${opts(p.start, 0, SLOTS - 1)}</select>
              <span>bis</span>
              <select data-p="${i}" data-f="end">${opts(p.end, 1, SLOTS)}</select>
              <button class="btn icon" data-del="${i}" title="Entfernen">✕</button>
            </div>`
              )
              .join("")
          : `<p class="muted">Ganztägig Absenkung.</p>`
      }
      <div class="row">
        <button class="btn" id="p-add">Zeitraum hinzufügen</button>
        <span class="grow"></span>
        <span class="muted">Übertragen auf:</span>
        <button class="btn" data-copy="0,1,2,3,4">Mo–Fr</button>
        <button class="btn" data-copy="5,6">Sa–So</button>
        <button class="btn" data-copy="0,1,2,3,4,5,6">Alle Tage</button>
      </div>
    </div>`;
  }

  _renderHolidays() {
    if (!this._holidays.length) return `<p class="muted">Keine Zeiträume eingetragen.</p>`;
    const now = localIso(new Date());
    return this._holidays
      .map(
        (h, i) => `<div class="hol ${h.end && h.end < now ? "past" : ""}">
          <input class="name" data-h="${i}" data-f="name" placeholder="Bezeichnung" value="${esc(h.name)}">
          <input type="datetime-local" data-h="${i}" data-f="start" value="${esc(h.start)}">
          <input type="datetime-local" data-h="${i}" data-f="end" value="${esc(h.end)}">
          <input type="number" data-h="${i}" data-f="temperature" min="5" max="30" step="0.5" value="${esc(h.temperature)}">
          <button class="btn icon" data-hdel="${i}" title="Entfernen">✕</button>
        </div>`
      )
      .join("");
  }

  _renderStatus() {
    const el = this.shadowRoot.getElementById("status");
    const room = this._room;
    if (!el || !room || !this._hass) return;
    const st = room.climate_entity_id ? this._hass.states[room.climate_entity_id] : undefined;
    if (!st) {
      el.innerHTML = `<div class="muted">Raumthermostat nicht verfügbar.</div>`;
      return;
    }
    const a = st.attributes;
    const temp = (v) => (v === null || v === undefined ? "–" : `${Number(v).toFixed(1)} °C`);
    const when = (iso) =>
      iso
        ? new Date(iso).toLocaleString("de-DE", {
            weekday: "short",
            day: "2-digit",
            month: "2-digit",
            hour: "2-digit",
            minute: "2-digit",
          })
        : "–";
    const items = [
      ["Modus", MODE_LABELS[a.heatplan_mode] || a.heatplan_mode || "–"],
      ["Soll", a.temperature === null || a.temperature === undefined ? "Aus" : temp(a.temperature)],
      ["Ist", temp(a.current_temperature)],
      [a.mode_until ? "Gilt bis" : "Nächster Schaltpunkt", when(a.mode_until || a.next_switch)],
    ];
    el.innerHTML = items
      .map(([k, v]) => `<div><div class="muted">${k}</div><div class="v">${esc(v)}</div></div>`)
      .join("");
  }

  _refreshSchedule() {
    const root = this.shadowRoot;
    root.querySelectorAll(".bar").forEach((bar) => {
      bar.innerHTML = this._cells(Number(bar.dataset.day));
    });
    root.getElementById("editor").innerHTML = this._renderEditor();
    root.querySelectorAll(".day").forEach((b) =>
      b.classList.toggle("active", Number(b.dataset.dayLabel) === this._editDay)
    );
    root.getElementById("dirty").textContent = this._dirty ? "Nicht gespeichert" : "";
    this._bindEditor();
  }

  _refreshHolidays() {
    const root = this.shadowRoot;
    root.getElementById("holidays").innerHTML = this._renderHolidays();
    root.getElementById("hol-dirty").textContent = this._holDirty ? "Nicht gespeichert" : "";
    this._bindHolidays();
  }

  /* ------------------------------------------------------------------ */
  /* Events                                                             */
  /* ------------------------------------------------------------------ */
  _bind() {
    const root = this.shadowRoot;
    const on = (id, fn) => root.getElementById(id)?.addEventListener("click", fn);

    root.querySelectorAll("[data-room]").forEach((b) =>
      b.addEventListener("click", () => {
        const idx = Number(b.dataset.room);
        if (idx === this._sel) return;
        if ((this._dirty || this._holDirty) && !confirm("Ungespeicherte Änderungen verwerfen?")) return;
        this._sel = idx;
        this._editDay = null;
        this._resetDraft();
        this._render();
      })
    );

    on("more-info", () =>
      this.dispatchEvent(
        new CustomEvent("hass-more-info", {
          detail: { entityId: this._room.climate_entity_id },
          bubbles: true,
          composed: true,
        })
      )
    );

    root.querySelectorAll("[data-day-label]").forEach((b) =>
      b.addEventListener("click", () => {
        const d = Number(b.dataset.dayLabel);
        this._editDay = this._editDay === d ? null : d;
        this._refreshSchedule();
      })
    );

    root.querySelectorAll(".bar").forEach((bar) => this._bindBar(bar));

    on("save", () => this._saveSchedule());
    on("discard", () => {
      this._resetDraft();
      this._render();
    });
    on("copy", () => this._copySchedule());
    on("hol-add", () => {
      const start = new Date();
      start.setDate(start.getDate() + 1);
      start.setHours(0, 0, 0, 0);
      const end = new Date(start);
      end.setDate(end.getDate() + 7);
      this._holidays.push({
        name: "",
        start: localIso(start),
        end: localIso(end),
        temperature: this._room.eco,
      });
      this._holDirty = true;
      this._refreshHolidays();
    });
    on("hol-save", () => this._saveHolidays());

    this._bindEditor();
    this._bindHolidays();
  }

  _slotAt(bar, ev) {
    const rect = bar.getBoundingClientRect();
    const x = Math.min(Math.max(ev.clientX - rect.left, 0), rect.width - 1);
    return Math.floor((x / rect.width) * SLOTS);
  }

  _bindBar(bar) {
    const day = Number(bar.dataset.day);
    const paintRange = (a, b) => {
      const [from, to] = a <= b ? [a, b] : [b, a];
      const cells = bar.querySelectorAll(".c");
      for (let i = from; i <= to; i++) {
        this._slots[day][i] = this._paint.value;
        cells[i].classList.toggle("on", this._paint.value);
      }
    };
    bar.addEventListener("pointerdown", (ev) => {
      if (ev.button !== undefined && ev.button !== 0) return;
      ev.preventDefault();
      const slot = this._slotAt(bar, ev);
      this._paint = { value: !this._slots[day][slot], last: slot };
      bar.setPointerCapture(ev.pointerId);
      paintRange(slot, slot);
    });
    bar.addEventListener("pointermove", (ev) => {
      if (!this._paint) return;
      const slot = this._slotAt(bar, ev);
      paintRange(this._paint.last, slot);
      this._paint.last = slot;
    });
    const end = () => {
      if (!this._paint) return;
      this._paint = null;
      this._dirty = true;
      this._refreshSchedule();
    };
    bar.addEventListener("pointerup", end);
    bar.addEventListener("pointercancel", end);
  }

  _setDayPeriods(day, periods) {
    this._slots[day] = periodsToSlots(periods.filter((p) => toMin(p.start) < toMin(p.end)));
    this._dirty = true;
    this._refreshSchedule();
  }

  _bindEditor() {
    const root = this.shadowRoot;
    const d = this._editDay;
    if (d === null) return;
    const periods = () => slotsToPeriods(this._slots[d]);

    root.querySelectorAll("#editor select[data-p]").forEach((sel) =>
      sel.addEventListener("change", () => {
        const list = periods();
        const p = list[Number(sel.dataset.p)];
        p[sel.dataset.f] = sel.value;
        if (toMin(p.start) >= toMin(p.end)) {
          if (sel.dataset.f === "start") p.end = fmt(Math.min(toMin(p.start) + SLOT_MIN, 1440));
          else p.start = fmt(Math.max(toMin(p.end) - SLOT_MIN, 0));
        }
        // shrinking a period must not keep its old slots → rebuild from list
        this._setDayPeriods(d, list);
      })
    );
    root.querySelectorAll("#editor [data-del]").forEach((b) =>
      b.addEventListener("click", () => {
        const list = periods();
        list.splice(Number(b.dataset.del), 1);
        this._setDayPeriods(d, list);
      })
    );
    root.getElementById("p-add")?.addEventListener("click", () => {
      const slots = this._slots[d];
      let start = slots.findIndex((on, i) => !on && i >= 24); // ab 06:00
      if (start < 0) start = slots.findIndex((on) => !on);
      if (start < 0) return;
      let end = start;
      while (end < SLOTS && !slots[end] && end - start < 4) end++;
      this._setDayPeriods(d, [
        ...periods(),
        { start: fmt(start * SLOT_MIN), end: fmt(end * SLOT_MIN) },
      ]);
    });
    root.querySelectorAll("#editor [data-copy]").forEach((b) =>
      b.addEventListener("click", () => {
        b.dataset.copy
          .split(",")
          .map(Number)
          .forEach((t) => (this._slots[t] = [...this._slots[d]]));
        this._dirty = true;
        this._refreshSchedule();
      })
    );
  }

  _bindHolidays() {
    const root = this.shadowRoot;
    root.querySelectorAll("#holidays [data-h]").forEach((inp) =>
      inp.addEventListener("input", () => {
        const h = this._holidays[Number(inp.dataset.h)];
        h[inp.dataset.f] = inp.dataset.f === "temperature" ? parseFloat(inp.value) : inp.value;
        this._holDirty = true;
        root.getElementById("hol-dirty").textContent = "Nicht gespeichert";
      })
    );
    root.querySelectorAll("#holidays [data-hdel]").forEach((b) =>
      b.addEventListener("click", () => {
        this._holidays.splice(Number(b.dataset.hdel), 1);
        this._holDirty = true;
        this._refreshHolidays();
      })
    );
  }

  /* ------------------------------------------------------------------ */
  /* Saving                                                             */
  /* ------------------------------------------------------------------ */
  async _call(msg) {
    this._busy = true;
    try {
      return await this._hass.callWS(msg);
    } catch (err) {
      this._toast(`Fehler: ${err.message || err}`);
      return null;
    } finally {
      this._busy = false;
    }
  }

  async _saveSchedule() {
    const room = this._room;
    const res = await this._call({
      type: "heatplan/schedule/set",
      entry_id: room.entry_id,
      schedule: this._scheduleFromSlots(),
    });
    if (!res) return;
    room.schedule = res.schedule;
    this._dirty = false;
    this._refreshSchedule();
    this._toast(`Wochenplan für ${room.name} gespeichert`);
  }

  async _copySchedule() {
    const target = this.shadowRoot.getElementById("copy-target").value;
    const targetRoom = this._rooms.find((r) => r.entry_id === target);
    if (!targetRoom) return;
    if (!confirm(`Wochenplan von „${this._room.name}“ nach „${targetRoom.name}“ kopieren? Der dortige Plan wird überschrieben.`)) return;
    const res = await this._call({
      type: "heatplan/schedule/set",
      entry_id: target,
      schedule: this._scheduleFromSlots(),
    });
    if (!res) return;
    targetRoom.schedule = res.schedule;
    this._toast(`Wochenplan nach ${targetRoom.name} kopiert`);
  }

  async _saveHolidays() {
    const room = this._room;
    for (const h of this._holidays) {
      if (!h.start || !h.end || h.end <= h.start || Number.isNaN(h.temperature)) {
        this._toast(`Bitte Zeitraum „${h.name || "ohne Namen"}“ prüfen`);
        return;
      }
    }
    const res = await this._call({
      type: "heatplan/holidays/set",
      entry_id: room.entry_id,
      holidays: this._holidays,
    });
    if (!res) return;
    room.holidays = res.holidays;
    this._holidays = res.holidays.map((h) => ({ ...h }));
    this._holDirty = false;
    this._refreshHolidays();
    this._toast(`Urlaubszeiten für ${room.name} gespeichert`);
  }
}

if (!customElements.get("heatplan-panel")) {
  customElements.define("heatplan-panel", HeatplanPanel);
}
