/* Pill Refill card — served by the pill_refill integration. */
(() => {
  const DOMAIN = "pill_refill";
  const CARD_TYPE = "pill-refill-card";
  const VERSION = "0.2.1";
  const CRITICAL_DAYS = 3;
  const SHOW_MODES = new Set(["all", "due", "due_or_ordered"]);

  const COLOR = {
    ok: "var(--success-color, #43a047)",
    order: "var(--warning-color, #ffa600)",
    critical: "var(--error-color, #db4437)",
    ordered: "var(--info-color, #039be5)",
  };
  // Most urgent first.
  const RANK = { critical: 0, order: 1, ordered: 2, ok: 3 };
  const ICON = {
    ok: "mdi:pill",
    order: "mdi:cart-arrow-right",
    critical: "mdi:alert",
    ordered: "mdi:truck-delivery",
  };

  const STRINGS = {
    en: {
      days: "days",
      day: "day",
      pills: "{n} pills",
      pill: "1 pill",
      until: "lasts until {date}",
      ran_out: "ran out on {date}",
      ok: "Order on {date}",
      order: "Time to order",
      critical: "Order now",
      out: "Out of pills",
      ordered: "Ordered {when}",
      ordered_plain: "Ordered",
      btn_ordered: "Mark ordered",
      btn_received: "Received",
      btn_add: "Add",
      btn_cancel: "Cancel",
      undo_ordered: "Not ordered yet",
      received_early: "Refill received",
      add_label: "Pills received",
      empty: "No medications yet. Add one under Settings → Devices & services → Pill Refill Reminder.",
      empty_due: "Nothing to order right now — this card stays hidden until a medication is due.",
      empty_due_or_ordered: "All medications are stocked — this card stays hidden until one is due.",
      error: "Could not update: {error}",
      today: "today",
    },
    de: {
      days: "Tage",
      day: "Tag",
      pills: "{n} Tabletten",
      pill: "1 Tablette",
      until: "reicht bis {date}",
      ran_out: "aufgebraucht seit {date}",
      ok: "Bestellen am {date}",
      order: "Zeit zum Bestellen",
      critical: "Jetzt bestellen",
      out: "Vorrat aufgebraucht",
      ordered: "Bestellt {when}",
      ordered_plain: "Bestellt",
      btn_ordered: "Als bestellt markieren",
      btn_received: "Erhalten",
      btn_add: "Hinzufügen",
      btn_cancel: "Abbrechen",
      undo_ordered: "Doch nicht bestellt",
      received_early: "Nachschub erhalten",
      add_label: "Erhaltene Tabletten",
      empty: "Noch keine Medikamente. Füge eins unter Einstellungen → Geräte & Dienste → Pill Refill Reminder hinzu.",
      empty_due: "Aktuell nichts zu bestellen — diese Karte bleibt ausgeblendet, bis eine Nachbestellung fällig ist.",
      empty_due_or_ordered: "Alle Medikamente sind vorrätig — diese Karte bleibt ausgeblendet, bis eine Nachbestellung fällig ist.",
      error: "Aktualisieren fehlgeschlagen: {error}",
      today: "heute",
    },
  };

  const EDITOR_STRINGS = {
    en: {
      title: "Heading",
      entities: "Medications (empty = all)",
      show: "Show medications",
      show_all: "All medications",
      show_due: "Only when time to order (yellow / red)",
      show_due_or_ordered: "Time to order or ordered (hide green)",
    },
    de: {
      title: "Überschrift",
      entities: "Medikamente (leer = alle)",
      show: "Medikamente anzeigen",
      show_all: "Alle Medikamente",
      show_due: "Nur wenn fällig (gelb / rot)",
      show_due_or_ordered: "Fällig oder bestellt (grün ausblenden)",
    },
  };

  const langOf = (hass) => String(hass?.locale?.language || hass?.language || "en").replace(/_/g, "-");
  const pick = (table, hass) => table[langOf(hass).split("-")[0]] || table.en;
  const fill = (template, values) => template.replace(/\{(\w+)\}/g, (_, k) => values[k] ?? "");
  const esc = (value) =>
    String(value ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);

  const formatDate = (iso, lang) => {
    if (!iso || !/^\d{4}-\d{2}-\d{2}$/.test(iso)) return "";
    const d = new Date(`${iso}T00:00:00`);
    try {
      return new Intl.DateTimeFormat(lang, { weekday: "short", day: "numeric", month: "short" }).format(d);
    } catch {
      return iso;
    }
  };

  const relativeDays = (iso, lang, t) => {
    if (!iso) return "";
    const ms = new Date(iso).getTime();
    if (!Number.isFinite(ms)) return "";
    const days = Math.round((ms - Date.now()) / 86400000);
    if (days === 0) return t.today;
    try {
      return new Intl.RelativeTimeFormat(lang, { numeric: "auto" }).format(days, "day");
    } catch {
      return "";
    }
  };

  /** Group the integration's entities by device: one medication per device. */
  const findMedications = (hass) => {
    const meds = new Map();
    for (const [entityId, entry] of Object.entries(hass?.entities || {})) {
      if (entry.platform !== DOMAIN || !entry.device_id || !entry.translation_key) continue;
      if (!meds.has(entry.device_id)) {
        const device = hass.devices?.[entry.device_id];
        meds.set(entry.device_id, {
          deviceId: entry.device_id,
          name: device?.name_by_user || device?.name || "",
          ids: {},
        });
      }
      meds.get(entry.device_id).ids[entry.translation_key] = entityId;
    }
    return [...meds.values()]
      .filter((m) => m.ids.pills_on_hand && hass.states[m.ids.pills_on_hand])
      .sort((a, b) => a.name.localeCompare(b.name));
  };

  const readMedication = (hass, med) => {
    const st = (key) => hass.states[med.ids[key]];
    const stock = st("pills_on_hand");
    const attrs = stock?.attributes || {};
    const pills = Math.max(0, Math.round(Number(stock?.state) || 0));
    const days = Number(st("days_left")?.state);
    const capacity = Number(attrs.capacity_days) || 0;
    const ordered = st("ordered")?.state === "on";
    const reorder = st("reorder_needed")?.state === "on";
    let status = "ok";
    if (ordered) status = "ordered";
    else if (pills <= 0 || (Number.isFinite(days) && days <= CRITICAL_DAYS && reorder)) status = "critical";
    else if (reorder) status = "order";
    return {
      ...med,
      pills,
      days: Number.isFinite(days) ? days : null,
      fraction: capacity > 0 && Number.isFinite(days) ? Math.max(0, Math.min(1, days / capacity)) : 0,
      runOut: st("run_out_date")?.state,
      reorderDate: st("reorder_date")?.state,
      ordered,
      orderedAt: st("ordered")?.attributes?.ordered_at,
      status,
      entryId: attrs.config_entry_id,
      packSize: Number(attrs.pack_size) || 0,
      signature: [
        stock?.state, st("days_left")?.state, st("run_out_date")?.state, st("reorder_date")?.state,
        st("ordered")?.state, st("reorder_needed")?.state, attrs.capacity_days, attrs.pack_size,
      ].join("|"),
    };
  };

  const ring = (fraction, days, t) => {
    const r = 22;
    const c = 2 * Math.PI * r;
    const shown = days == null ? "–" : days > 999 ? "999+" : String(days);
    return `
      <div class="ring" aria-hidden="true">
        <svg viewBox="0 0 52 52">
          <circle class="track" cx="26" cy="26" r="${r}"></circle>
          <circle class="bar" cx="26" cy="26" r="${r}"
            stroke-dasharray="${(c * fraction).toFixed(2)} ${c.toFixed(2)}"></circle>
        </svg>
        <div class="ring-text"><span class="num">${esc(shown)}</span><span class="unit">${days === 1 ? t.day : t.days}</span></div>
      </div>`;
  };

  class PillRefillCard extends HTMLElement {
    constructor() {
      super();
      this.attachShadow({ mode: "open" });
      this._config = { title: "", entities: [], show: "all" };
      this._preview = false;
      this._visible = null;
      this._signature = "";
      this._receiving = null; // deviceId with the inline "received" form open
      this._busy = new Set();
      this._error = "";
      this.shadowRoot.addEventListener("click", (ev) => this._onClick(ev));
      this.shadowRoot.addEventListener("submit", (ev) => this._onSubmit(ev));
      this.shadowRoot.addEventListener("keydown", (ev) => {
        if (ev.key === "Escape" && this._receiving) this._closeForm();
      });
    }

    connectedCallback() {
      if (this._visible === false) {
        this.dispatchEvent(new CustomEvent("card-visibility-changed", {
          detail: { value: false }, bubbles: true, composed: true,
        }));
      }
    }

    set preview(value) {
      const next = Boolean(value);
      if (this._preview === next) return;
      this._preview = next;
      if (this._hass) this._render(true);
    }

    get preview() {
      return this._preview;
    }

    static getConfigElement() {
      return document.createElement(`${CARD_TYPE}-editor`);
    }

    static getStubConfig(hass) {
      return { title: langOf(hass).startsWith("de") ? "Medikamente" : "Medication" };
    }

    setConfig(config) {
      if (!config) throw new Error("Invalid configuration");
      if (config.entities != null && !Array.isArray(config.entities)) throw new Error("entities must be a list");
      if (config.show != null && !SHOW_MODES.has(config.show)) {
        throw new Error("show must be 'all', 'due', or 'due_or_ordered'");
      }
      this._config = { title: "", entities: [], show: "all", ...config };
      this._signature = "";
      if (this._hass) this._render();
    }

    set hass(hass) {
      this._hass = hass;
      this._render();
    }

    getCardSize() {
      if (this.hidden) return 0;
      return 1 + 2 * Math.max(1, this._meds?.length || 1);
    }

    getGridOptions() {
      return { columns: 12, min_columns: 6 };
    }

    _selectedMedications() {
      const all = findMedications(this._hass)
        .map((m) => readMedication(this._hass, m))
        .sort((a, b) => RANK[a.status] - RANK[b.status] || (a.days ?? 1e9) - (b.days ?? 1e9) || a.name.localeCompare(b.name));
      const wanted = this._config.entities || [];
      if (!wanted.length) return all;
      return all.filter((m) => Object.values(m.ids).some((id) => wanted.includes(id)));
    }

    _matchesFilter(med) {
      if (this._receiving === med.deviceId) return true;
      if (this._config.show === "due") return med.status === "order" || med.status === "critical";
      if (this._config.show === "due_or_ordered") return med.status !== "ok";
      return true;
    }

    _setVisible(visible) {
      this.hidden = !visible;
      if (this._visible === visible) return;
      this._visible = visible;
      this.dispatchEvent(new CustomEvent("card-visibility-changed", {
        detail: { value: visible }, bubbles: true, composed: true,
      }));
    }

    _render(force = false) {
      if (!this._hass) return;
      const selected = this._selectedMedications();
      const meds = selected.filter((m) => this._matchesFilter(m));
      this._meds = meds;
      const filtered = this._config.show !== "all";
      const hidden = !this._preview && !this._error && filtered && meds.length === 0;
      const lang = langOf(this._hass);
      const signature = [
        lang, this._config.title, this._config.show, this._preview, hidden, selected.length > 0,
        this._receiving, this._error, [...this._busy].join(","),
        ...meds.map((m) => `${m.deviceId}:${m.name}:${m.signature}`),
      ].join("#");
      // Re-rendering while the form is open would reset the input the user is typing in.
      if (!force && (signature === this._signature || (this._receiving && this._signature))) return;
      this._signature = signature;

      this._setVisible(!hidden);
      if (hidden) {
        this.shadowRoot.innerHTML = "";
        return;
      }

      const t = pick(STRINGS, this._hass);
      const header = this._config.title ? `<h1 class="card-header">${esc(this._config.title)}</h1>` : "";
      let body;
      if (meds.length) {
        body = meds.map((m) => this._row(m, t, lang)).join("");
      } else if (filtered && selected.length) {
        const msg = this._config.show === "due" ? t.empty_due : t.empty_due_or_ordered;
        body = `<div class="empty"><ha-icon icon="mdi:check-circle-outline"></ha-icon><span>${esc(msg)}</span></div>`;
      } else {
        body = `<div class="empty"><ha-icon icon="mdi:pill-off"></ha-icon><span>${esc(t.empty)}</span></div>`;
      }
      const error = this._error ? `<div class="error" role="alert">${esc(this._error)}</div>` : "";
      this.shadowRoot.innerHTML = `<style>${STYLE}</style><ha-card>${header}<div class="list">${body}</div>${error}</ha-card>`;

      if (this._receiving) {
        const input = this.shadowRoot.querySelector("form input");
        if (input) {
          input.focus();
          input.select();
        }
      }
    }

    _row(m, t, lang) {
      const color = COLOR[m.status];
      const busy = this._busy.has(m.deviceId);
      const pillsText = m.pills === 1 ? t.pill : fill(t.pills, { n: m.pills });
      const runOut = formatDate(m.runOut, lang);
      const lasts = m.pills > 0 ? fill(t.until, { date: runOut }) : fill(t.ran_out, { date: runOut });

      let statusText;
      if (m.status === "ordered") {
        const when = relativeDays(m.orderedAt, lang, t);
        statusText = when ? fill(t.ordered, { when }) : t.ordered_plain;
      } else if (m.status === "critical") statusText = m.pills > 0 ? t.critical : t.out;
      else if (m.status === "order") statusText = t.order;
      else statusText = fill(t.ok, { date: formatDate(m.reorderDate, lang) });

      let actions = "";
      if (m.status === "order" || m.status === "critical") {
        actions = `<button class="btn primary" data-action="ordered" data-id="${esc(m.deviceId)}" ${busy ? "disabled" : ""}>
            <ha-icon icon="mdi:cart-check"></ha-icon>${esc(t.btn_ordered)}</button>`;
      } else if (m.status === "ordered") {
        actions = `<button class="btn primary" data-action="receive" data-id="${esc(m.deviceId)}" ${busy ? "disabled" : ""}>
            <ha-icon icon="mdi:package-variant-closed-plus"></ha-icon>${esc(t.btn_received)}</button>
          <button class="icon-btn" data-action="unorder" data-id="${esc(m.deviceId)}" title="${esc(t.undo_ordered)}" aria-label="${esc(t.undo_ordered)}" ${busy ? "disabled" : ""}>
            <ha-icon icon="mdi:undo-variant"></ha-icon></button>`;
      } else {
        actions = `<button class="icon-btn" data-action="receive" data-id="${esc(m.deviceId)}" title="${esc(t.received_early)}" aria-label="${esc(t.received_early)}" ${busy ? "disabled" : ""}>
            <ha-icon icon="mdi:package-variant-closed-plus"></ha-icon></button>`;
      }

      const form =
        this._receiving === m.deviceId
          ? `<form class="receive" data-id="${esc(m.deviceId)}">
              <label><span>${esc(t.add_label)}</span>
                <input type="number" name="pills" min="1" max="10000" step="1" inputmode="numeric" required value="${esc(m.packSize || "")}">
              </label>
              <button class="btn primary" type="submit" ${busy ? "disabled" : ""}>${esc(t.btn_add)}</button>
              <button class="btn" type="button" data-action="cancel">${esc(t.btn_cancel)}</button>
            </form>`
          : "";

      return `
        <div class="med ${m.status}${m.status === "ok" ? "" : " wide"}" style="--c:${color}">
          <div class="main" role="button" tabindex="0" data-action="more" data-id="${esc(m.deviceId)}">
            ${ring(m.fraction, m.days, t)}
            <div class="info">
              <div class="name">${esc(m.name)}</div>
              <div class="sub"><span>${esc(pillsText)}</span> · <span>${esc(lasts)}</span></div>
              <div class="status"><ha-icon icon="${ICON[m.status]}"></ha-icon><span>${esc(statusText)}</span></div>
            </div>
          </div>
          <div class="actions">${actions}</div>
          ${form}
        </div>`;
    }

    _med(deviceId) {
      return (this._meds || []).find((m) => m.deviceId === deviceId);
    }

    _onClick(ev) {
      const el = ev.target.closest("[data-action]");
      if (!el) return;
      const action = el.dataset.action;
      const med = this._med(el.dataset.id);
      if (action === "cancel") return this._closeForm();
      if (!med) return;
      if (action === "more") {
        this.dispatchEvent(new CustomEvent("hass-more-info", {
          bubbles: true, composed: true, detail: { entityId: med.ids.days_left || med.ids.pills_on_hand },
        }));
      } else if (action === "ordered") {
        this._call(med, () => this._hass.callService("switch", "turn_on", { entity_id: med.ids.ordered }));
      } else if (action === "unorder") {
        this._call(med, () => this._hass.callService("switch", "turn_off", { entity_id: med.ids.ordered }));
      } else if (action === "receive") {
        this._receiving = med.deviceId;
        this._error = "";
        this._render(true);
      }
    }

    _onSubmit(ev) {
      ev.preventDefault();
      const form = ev.target;
      const med = this._med(form.dataset.id);
      const pills = Number(new FormData(form).get("pills"));
      if (!med || !Number.isFinite(pills) || pills <= 0) return;
      this._receiving = null;
      this._call(med, () => this._hass.callService(DOMAIN, "add_pills", { config_entry_id: med.entryId, pills }));
    }

    _closeForm() {
      this._receiving = null;
      this._render(true);
    }

    async _call(med, fn) {
      this._busy.add(med.deviceId);
      this._error = "";
      this._render(true);
      try {
        await fn();
      } catch (err) {
        this._error = fill(pick(STRINGS, this._hass).error, { error: err?.message || String(err) });
      } finally {
        this._busy.delete(med.deviceId);
        this._render(true);
      }
    }
  }

  const STYLE = `
    :host { display: block; container-type: inline-size; }
    :host([hidden]) { display: none !important; }
    ha-card { overflow: hidden; }
    .card-header { margin: 0; padding: 16px 16px 4px; font-size: var(--ha-card-header-font-size, 1.25rem); font-weight: 500;
                   color: var(--ha-card-header-color, var(--primary-text-color)); line-height: 1.4; }
    .list { display: flex; flex-direction: column; padding: 8px; gap: 4px; }
    .med { display: grid; grid-template-columns: 1fr auto; align-items: center; gap: 4px 8px; padding: 8px; border-radius: 12px;
           transition: background-color 150ms ease; }
    .med.order, .med.critical { background: color-mix(in srgb, var(--c) 9%, transparent); }
    .main { display: flex; align-items: center; gap: 14px; min-width: 0; cursor: pointer; border-radius: 10px; outline: none; }
    .main:focus-visible { box-shadow: 0 0 0 2px var(--primary-color); }
    .ring { position: relative; flex: none; width: 56px; height: 56px; }
    .ring svg { width: 100%; height: 100%; transform: rotate(-90deg); }
    .ring circle { fill: none; stroke-width: 5; }
    .ring .track { stroke: color-mix(in srgb, var(--c) 18%, transparent); }
    .ring .bar { stroke: var(--c); stroke-linecap: round; transition: stroke-dasharray 400ms ease; }
    .ring-text { position: absolute; inset: 0; display: flex; flex-direction: column; align-items: center; justify-content: center; line-height: 1; }
    .num { font-size: 1.05rem; font-weight: 600; color: var(--primary-text-color); font-variant-numeric: tabular-nums; }
    .unit { margin-top: 2px; font-size: 0.62rem; letter-spacing: 0.03em; text-transform: uppercase; color: var(--secondary-text-color); }
    .info { min-width: 0; display: flex; flex-direction: column; gap: 2px; }
    .name { font-size: 1rem; font-weight: 500; color: var(--primary-text-color); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
    .sub { font-size: 0.875rem; line-height: 1.3; color: var(--secondary-text-color); }
    .sub span { white-space: nowrap; }
    .status { display: inline-flex; align-items: center; gap: 4px; font-size: 0.8rem; font-weight: 500; color: var(--c); --mdc-icon-size: 16px; }
    .med.ok .status { color: var(--secondary-text-color); font-weight: 400; }
    .actions { display: flex; align-items: center; gap: 4px; }
    .btn { display: inline-flex; align-items: center; gap: 6px; height: 36px; padding: 0 14px; border-radius: 18px; cursor: pointer;
           font: inherit; font-size: 0.875rem; font-weight: 500; border: 1px solid var(--divider-color, #e0e0e0);
           background: transparent; color: var(--primary-text-color); --mdc-icon-size: 18px; white-space: nowrap; }
    .btn.primary { border-color: transparent; background: var(--c, var(--primary-color)); color: #fff; }
    .med.order .btn.primary { color: rgba(0, 0, 0, 0.87); }
    .receive .btn.primary { background: var(--primary-color); color: #fff; }
    .btn:hover:not([disabled]) { filter: brightness(1.08); }
    .btn:focus-visible, .icon-btn:focus-visible, input:focus-visible { outline: 2px solid var(--primary-color); outline-offset: 2px; }
    .btn[disabled], .icon-btn[disabled] { opacity: 0.5; cursor: default; }
    .icon-btn { display: inline-flex; align-items: center; justify-content: center; width: 40px; height: 40px; border-radius: 50%;
                border: none; background: transparent; color: var(--secondary-text-color); cursor: pointer; padding: 0; --mdc-icon-size: 22px; }
    .icon-btn:hover:not([disabled]) { background: color-mix(in srgb, var(--primary-text-color) 8%, transparent); color: var(--primary-text-color); }
    .receive { grid-column: 1 / -1; display: flex; flex-wrap: wrap; align-items: flex-end; gap: 8px; padding: 8px 0 2px 70px; }
    .receive label { display: flex; flex-direction: column; gap: 4px; font-size: 0.75rem; color: var(--secondary-text-color); }
    .receive input { width: 110px; height: 36px; box-sizing: border-box; padding: 0 10px; border-radius: 8px; font: inherit; font-size: 1rem;
                     color: var(--primary-text-color); background: var(--card-background-color, #fff);
                     border: 1px solid var(--divider-color, #e0e0e0); }
    .empty { display: flex; align-items: center; gap: 12px; padding: 16px; color: var(--secondary-text-color); --mdc-icon-size: 28px; }
    .error { margin: 0 16px 12px; padding: 8px 12px; border-radius: 8px; font-size: 0.875rem;
             color: var(--error-color, #db4437); background: color-mix(in srgb, var(--error-color, #db4437) 10%, transparent); }
    @container (max-width: 380px) {
      .med.wide { grid-template-columns: 1fr; }
      .actions { justify-content: flex-end; }
      .receive { padding-left: 0; }
    }
  `;

  class PillRefillCardEditor extends HTMLElement {
    setConfig(config) {
      this._config = { ...config };
      this._render();
    }

    set hass(hass) {
      this._hass = hass;
      this._render();
    }

    _render() {
      if (!this._hass || !this._config) return;
      if (!this._form) {
        this._form = document.createElement("ha-form");
        this._form.computeLabel = (s) => pick(EDITOR_STRINGS, this._hass)[s.name] || s.name;
        this._form.addEventListener("value-changed", (ev) => {
          const config = { ...this._config, ...ev.detail.value };
          if (!config.title) delete config.title;
          if (!config.entities?.length) delete config.entities;
          if (!config.show || config.show === "all") delete config.show;
          this._config = config;
          this.dispatchEvent(new CustomEvent("config-changed", { detail: { config }, bubbles: true, composed: true }));
        });
        this.appendChild(this._form);
      }
      const s = pick(EDITOR_STRINGS, this._hass);
      this._form.hass = this._hass;
      this._form.data = { title: "", entities: [], show: "all", ...this._config };
      this._form.schema = [
        { name: "title", selector: { text: {} } },
        {
          name: "show",
          selector: {
            select: {
              mode: "dropdown",
              options: [
                { value: "all", label: s.show_all },
                { value: "due", label: s.show_due },
                { value: "due_or_ordered", label: s.show_due_or_ordered },
              ],
            },
          },
        },
        { name: "entities", selector: { entity: { multiple: true, filter: { integration: DOMAIN, domain: "number" } } } },
      ];
    }
  }

  if (!customElements.get(CARD_TYPE)) customElements.define(CARD_TYPE, PillRefillCard);
  if (!customElements.get(`${CARD_TYPE}-editor`)) customElements.define(`${CARD_TYPE}-editor`, PillRefillCardEditor);

  window.customCards = window.customCards || [];
  if (!window.customCards.some((c) => c.type === CARD_TYPE)) {
    window.customCards.push({
      type: CARD_TYPE,
      name: "Pill Refill",
      description: "Pill supply, run-out dates and one-tap Ordered / Received buttons.",
      preview: true,
      documentationURL: "https://github.com/poesterlin/ha-chronik-calendar",
    });
  }
  console.info(`%c PILL-REFILL-CARD %c ${VERSION} `, "background:#0f766e;color:#fff", "");
})();
