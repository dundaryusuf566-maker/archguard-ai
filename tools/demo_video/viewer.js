/* The Android viewer's screens rebuilt in HTML from the app's own sources: strings.xml (English, Turkish), the colours
   of Theme.kt, the vector drawables and the bundled sample reports; sizes are the dp and sp values of ViewerApp.kt.
   Used for the demo video's phone scene and by rehearse.py, which walks ScreenshotTest's steps on the same layout.
   It is a rebuild, not a recording: Compose, Android and Robolectric are not involved. 1 dp = 1 CSS px, 411 x 891. */
const Viewer = (() => {
  const W = 411, H = 891, STATUS = 24, BAR = 64, NAV = 24;
  const esc = s => String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
  // Android 14+ scales fonts non-linearly (AOSP FontScaleConverterFactory, 1.5 table); 1.0 is the identity.
  const TABLE = [[8, 12], [10, 15], [12, 18], [14, 22], [18, 24], [20, 26], [24, 28], [30, 30], [100, 100]];
  const sp = (v, scale) => {
    if (scale === 1) return v;
    const i = Math.max(1, TABLE.findIndex(([a]) => a >= v)), [a, x] = TABLE[i - 1], [b, y] = TABLE[i];
    return x + (y - x) * (v - a) / (b - a);
  };
  const TYPE = {headlineMedium: [28, 36, 400], headlineSmall: [24, 32, 400], titleLarge: [22, 28, 400], titleMedium: [16, 24, 500],
    titleSmall: [14, 20, 500], bodyMedium: [14, 20, 400], bodySmall: [12, 16, 400], labelLarge: [14, 20, 500], labelMedium: [12, 16, 500]};
  // Roles Theme.kt leaves out keep Material 3's baseline values (cards: surfaceContainerHighest, chips: secondaryContainer).
  const BASE = {light: {card: "#E6E0E9", chip: "#E8DEF8", onChip: "#4A4458", warning: "#99600A"},
    dark: {card: "#36343B", chip: "#4A4458", onChip: "#E8DEF8", warning: "#F5BF62"}};

  function create(host, data, {lang = "en", dark = false, scale = 1, saved = []} = {}) {
    const S = data.strings[lang], c = {...data.theme[dark ? "dark" : "light"], ...BASE[dark ? "dark" : "light"]};
    const s = (key, ...args) => S[key].replace(/%(\d)\$[sd]/g, (_, n) => args[n - 1]).replace(/%%/g, "%");
    const plural = (key, n) => (n === 1 && S[key + ".one"] || S[key + ".other"]).replace("%d", n);
    const t = (style, text, more = "") => {
      const [size, line, weight] = TYPE[style], px = sp(size, scale);
      return `<div style="font-size:${px}px;line-height:${line * px / size}px;font-weight:${weight};${more}">${esc(text)}</div>`;
    };
    const icon = (name, size = 24, color = "currentColor") =>
      `<svg width="${size}" height="${size}" viewBox="0 0 24 24" style="flex:none;display:block"><path fill="${color}" fill-rule="evenodd" d="${data.icons[name]}"/></svg>`;
    const muted = `color:${c.onSurfaceVariant};`, bold = "font-weight:600;";
    const card = (inner, radius = 16, pad = 16, gap = 8, bg = c.card, fg = c.onSurface) =>
      `<div style="background:${bg};color:${fg};border-radius:${radius}px;padding:${pad}px;display:flex;flex-direction:column;gap:${gap}px">${inner}</div>`;
    const code = text => {
      const px = sp(12, scale);
      return `<div style="align-self:flex-start;background:${c.surfaceVariant};color:${c.onSurface};border-radius:8px;padding:4px 8px;font:400 ${px}px/${px * 16 / 12}px 'Roboto Mono',monospace;overflow-wrap:anywhere">${esc(text)}</div>`;
    };
    const badge = r => `<div style="align-self:flex-start;border-radius:99px;padding:3px 10px;background:${r === "PASSED" ? c.secondary : c.errorContainer};color:${r === "PASSED" ? c.onSecondary : c.onErrorContainer}">${t("labelMedium", s(r === "PASSED" ? "result_passed" : "result_failed"))}</div>`;
    const button = (key, filled, name) => `<div data-node="${key}" data-text="${esc(s(key))}" style="min-height:40px;border-radius:99px;padding:8px 24px;display:flex;align-items:center;gap:8px;${name ? "flex:none;white-space:nowrap;" : "text-align:center;"}${filled ? `background:${c.primary};color:${c.onPrimary}` : `border:1px solid ${c.outline};color:${c.primary}`}">${name ? icon(name) : ""}${t("labelLarge", s(key))}</div>`;
    const item = (inner, text = "", key = "") => `<div class="v-item" data-text="${esc(text)}" data-key="${key}">${inner}</div>`;

    function home() {
      const out = [item(card(t("headlineSmall", s("home_title"), bold) + t("bodyMedium", s("home_text")) +
        `<div style="display:flex;gap:8px">${button("open_report", true, "ic_open")}${button("open_samples", false)}</div>`, 20, 20, 10, c.primaryContainer, c.onPrimaryContainer), s("open_samples"), "intro"),
        item(t("titleMedium", s("saved_reports"), "padding-top:8px;"), s("saved_reports"))];
      if (!state.saved.length) out.push(item(t("bodyMedium", s("no_reports"), muted)));
      state.saved.forEach(name => {
        const r = data.reports[name];
        out.push(item(`<div style="background:${c.card};color:${c.onSurface};border-radius:16px;padding:12px 0 12px 16px;display:flex;align-items:center"><div style="flex:1;min-width:0;display:flex;flex-direction:column;gap:4px">${t("titleSmall", name, "white-space:nowrap;overflow:hidden;text-overflow:ellipsis;")}<div style="display:flex;gap:8px;align-items:center">${badge(r.result)}${t("bodySmall", plural("findings", r.findings.length) + " · " + plural("violations", r.violations), muted)}</div>${t("bodySmall", data.opened[lang], muted)}</div><div style="width:48px;height:48px;display:flex;align-items:center;justify-content:center">${icon("ic_delete")}</div></div>`, name, name));
      });
      out.push(item(t("bodySmall", s("privacy_note"), muted + "padding-top:12px;"), s("privacy_note")));
      return out.join("");
    }
    const metric = (key, value) => `<div style="flex:1">${card(t("labelMedium", s(key), muted) + t("headlineMedium", value, bold), 16, 16, 0)}</div>`;
    function overview(r) {
      const rows = [["detail_decision", r.decision], ["detail_policy", r.policy], ["detail_affected", r.affected.join(", ")]].filter(x => x[1]);
      return `<div style="display:flex;flex-direction:column;gap:12px"><div style="display:flex;gap:12px">${metric("metric_findings", r.findings.length)}${metric("metric_score", r.score)}</div><div style="display:flex;gap:12px">${metric("metric_affected", r.affected.length)}${metric("metric_violations", r.violations)}</div>${card(rows.map(([k, v], i) => (i ? `<div style="height:1px;background:${c.outline}"></div>` : "") + t("labelMedium", s(k), muted) + t("bodyMedium", v)).join(""), 16, 16, 10)}</div>`;
    }
    const CHANGE = {"type-changed": "change_type", "enum-narrowed": "change_enum_narrowed", optional: "change_optional"};
    function finding(f) {
      const label = s(CHANGE[f.change] ?? "change_unverified");
      return item(card(t("titleMedium", s("finding_title", f.field, label), bold) + code(f.contract) + (f.detail ? code(f.detail) : "") +
        f.breaks.map(b => t("labelLarge", s(b === "replay" ? "breaks_replay" : "breaks_consumers"), `color:${c.error};`)).join("") +
        t("bodyMedium", s("finding_rule", f.rule)) + t("bodyMedium", s("finding_advice", f.advice)) + t("bodyMedium", s("finding_direct", f.direct.join(", "))) +
        t("labelLarge", s("finding_path")) + f.degrees.map(([name, d]) => `<div style="display:flex;align-items:center">${t("labelMedium", s("degree", d), `min-width:72px;padding-right:8px;color:${d === 1 ? c.error : c.onSurfaceVariant};`)}${t("bodyMedium", name)}</div>`).join("") +
        t("labelLarge", s("evidence")) + f.evidence.map(code).join("")), `${f.field} · ${label}`, f.field);
    }
    function team(m) {
      const color = {P1: c.error, P2: c.warning}[m.risk] ?? c.primary;
      return item(card(`<div style="display:flex;align-items:center">${t("titleMedium", m.team, bold + "flex:1;")}${t("labelLarge", `${m.risk} · ${m.priority} / 100`, `color:${color};`)}</div><div style="height:6px;border-radius:3px;background:${c.chip};overflow:hidden"><div style="height:6px;border-radius:3px;width:${m.priority}%;background:${color}"></div></div>` +
        m.services.map(x => t("bodyMedium", s("team_service", x.service, x.score, s("criticality_" + x.criticality)))).join("")), m.team, m.team);
    }
    const SECTIONS = ["overview", "findings", "architecture", "teams", "coverage"];
    function report(name) {
      const r = data.reports[name];
      const hero = card(badge(r.result) + t("titleLarge", plural("headline_findings", r.findings.length), bold) + t("bodyMedium", s("highest_risk", r.teams[0].risk)), 20, 20, 8, c.errorContainer, c.onErrorContainer);
      const chips = `<div class="v-row"><div class="v-chips">${SECTIONS.map(k => {
        const on = k === state.section;
        return `<div data-node="chip-${k}" data-text="${esc(s("section_" + k))}" style="height:max(32px,${sp(14, scale) * 20 / 14}px);border-radius:8px;padding:0 16px;display:flex;align-items:center;white-space:nowrap;${on ? `background:${c.chip};color:${c.onChip};border:1px solid transparent` : `border:1px solid ${c.outline};color:${c.onSurfaceVariant}`}">${t("labelLarge", s("section_" + k))}</div>`;
      }).join("")}</div></div>`;
      const body = {overview: () => item(overview(r)), findings: () => r.findings.map(finding).join(""), teams: () => r.teams.map(team).join("")}[state.section];
      return item(hero) + item(chips, "", "chips") + (body ? body() : "");
    }

    const state = {screen: "home", section: "overview", saved: [...saved], y: 0, x: 0};
    host.classList.add("v-phone");
    host.style.cssText += `;width:${W}px;height:${H}px;position:relative;overflow:hidden;background:${c.background};color:${c.onBackground};font-family:Roboto,sans-serif`;
    host.innerHTML = `<div class="v-top" style="position:absolute;left:0;right:0;top:0;height:${STATUS + BAR}px;background:${c.surface};color:${c.onSurface};z-index:2"><div style="height:${STATUS}px;display:flex;align-items:center;justify-content:space-between;padding:4px 40px 0;font-size:12px;font-weight:500"><span>9:41</span><span>5G</span></div><div class="v-bar" style="height:${BAR}px;display:flex;align-items:center"></div></div><div class="v-list" style="position:absolute;left:0;right:0;top:${STATUS + BAR}px;bottom:0;overflow:hidden"><div class="v-inner" style="position:absolute;left:0;right:0;top:0;padding:16px 16px ${16 + NAV}px;display:flex;flex-direction:column;gap:12px"></div></div><div style="position:absolute;left:50%;bottom:8px;width:120px;height:4px;margin-left:-60px;border-radius:2px;background:${c.onSurface};opacity:.7;z-index:2"></div>`;
    const list = host.querySelector(".v-list"), inner = host.querySelector(".v-inner");
    let drawn = "";
    const api = {
      state, W, H, list, inner,
      draw() {
        const key = state.screen + "|" + state.section + "|" + state.saved.join();
        if (key !== drawn) {
          drawn = key;
          host.querySelector(".v-bar").innerHTML = state.screen === "home"
            ? `<div style="padding-left:16px;display:flex;align-items:center;gap:10px">${icon("ic_shield", 28, c.primary)}${t("titleLarge", s("app_name"), bold)}</div>`
            : `<div data-node="back" style="width:48px;height:48px;margin-left:4px;display:flex;align-items:center;justify-content:center">${icon("ic_back")}</div>${t("titleLarge", state.screen, "margin-left:4px;")}`;
          inner.innerHTML = state.screen === "home" ? home() : report(state.screen);
        }
        const y = Math.max(0, Math.min(state.y, api.max()));
        inner.style.transform = `translateY(${-y}px)`;
        const chips = host.querySelector(".v-chips");
        if (chips) chips.style.transform = `translateX(${-Math.max(0, Math.min(state.x, api.maxX()))}px)`;
        return y;
      },
      max: () => Math.max(0, inner.offsetHeight - list.offsetHeight),
      maxX: () => { const row = host.querySelector(".v-row"), chips = host.querySelector(".v-chips"); return chips ? Math.max(0, chips.scrollWidth - row.offsetWidth) : 0; },
      set(next) { Object.assign(state, next); return api.draw(); },
      item: key => [...inner.children].find(e => e.dataset.key === key),
      itemTop: key => api.item(key).offsetTop - 16,
      /** Centre of a control in the phone's own pixels, whatever transform the phone is shown with. */
      centre(node) {
        const e = host.querySelector(`[data-node="${node}"]`) ?? api.item(node), a = e.getBoundingClientRect(), b = host.getBoundingClientRect(), k = b.width / W;
        return [(a.left + a.width / 2 - b.left) / k, (a.top + a.height / 2 - b.top) / k];
      },
    };
    api.draw();
    return api;
  }
  const CSS = ".v-phone *{box-sizing:border-box}.v-row{overflow:hidden}.v-chips{display:flex;gap:8px;width:max-content}.v-item{min-width:0}";
  return {create, CSS, W, H};
})();
