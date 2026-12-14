"use strict";
/* CRM (marca configurável em /brand.js) — interface sem dependências externas. */

const BRAND = window.BRAND || { company: "", product: "CRM", wordmark: [["CRM", "ink"]], symbol: "", tagline: "" };
function renderBrand() {
  const word = `<span class="wordmark" aria-label="${esc(BRAND.wordmark.map(w => w[0]).join(""))}">${BRAND.wordmark.map(([t, k]) => `<span class="w-${k === "accent" ? "accent" : "ink"}">${esc(t)}</span>`).join("")}</span>`;
  $$("[data-brand-logo]").forEach(el => {
    el.classList.toggle("letter", !!BRAND.symbol_is_letter);
    el.innerHTML = `${BRAND.symbol ? `<img src="${esc(BRAND.symbol)}" alt="">` : ""}${word}`;
  });
  $$("[data-brand-tagline]").forEach(el => { el.textContent = BRAND.tagline; });
}
const S = { user: null, meta: null, projects: [], users: [], view: "dashboard", projectId: "" };
const $ = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];

function esc(v) {
  return String(v ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}
function cookie(name) {
  const hit = document.cookie.split("; ").find(x => x.startsWith(name + "="));
  return hit ? decodeURIComponent(hit.split("=")[1]) : "";
}
function money(v) {
  if (v === null || v === undefined || v === "") return '<span class="muted">não informado</span>';
  return new Intl.NumberFormat("pt-BR", { style: "currency", currency: "BRL" }).format(Number(v));
}
function moneyText(v) {
  return new Intl.NumberFormat("pt-BR", { style: "currency", currency: "BRL", notation: "compact", maximumFractionDigits: 1 }).format(Number(v || 0));
}
function fmtDate(iso) {
  if (!iso) return '<span class="muted">—</span>';
  return esc(new Date(iso).toLocaleDateString("pt-BR"));
}
function fmtDateTime(iso) { return iso ? esc(new Date(iso).toLocaleString("pt-BR")) : ""; }
function toDateInput(iso) {
  if (!iso) return "";
  const d = new Date(iso);
  const p = n => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`;
}
function toDateTimeInput(iso) {
  if (!iso) return "";
  const d = new Date(iso);
  const p = n => String(n).padStart(2, "0");
  return `${toDateInput(iso)}T${p(d.getHours())}:${p(d.getMinutes())}`;
}
function fromDateInput(v) {
  // fim do dia no fuso do navegador, enviado em ISO com fuso
  return v ? new Date(`${v}T23:59:00`).toISOString() : null;
}
function toast(msg) {
  const t = $("#toast");
  t.textContent = msg;
  t.classList.remove("hidden");
  clearTimeout(toast._t);
  toast._t = setTimeout(() => t.classList.add("hidden"), 3200);
}
const canEdit = () => S.user && S.user.role !== "viewer";
const isAdmin = () => S.user && S.user.role === "admin";
const userName = id => (S.users.find(u => u.id === id) || {}).name || "";
const projectName = id => (S.projects.find(p => p.id === id) || {}).name || "";

async function api(path, options = {}) {
  const method = (options.method || "GET").toUpperCase();
  const headers = { ...(options.headers || {}) };
  if (options.body !== undefined) headers["Content-Type"] = "application/json";
  if (!["GET", "HEAD"].includes(method)) headers["X-CSRF-Token"] = cookie("csrf_token");
  const r = await fetch(path, {
    method, headers, credentials: "same-origin",
    body: options.body !== undefined ? JSON.stringify(options.body) : undefined,
  });
  if (r.status === 401 && !path.endsWith("/login")) { showLogin(); throw new Error("Sessão encerrada. Entre novamente."); }
  let data = null;
  try { data = await r.json(); } catch (_) { data = null; }
  if (!r.ok) {
    let msg = "Erro na solicitação.";
    if (data && typeof data.detail === "string") msg = data.detail;
    else if (data && Array.isArray(data.detail)) msg = data.detail.map(d => `${(d.loc || []).slice(1).join(".")}: ${d.msg}`).join("; ");
    throw new Error(msg);
  }
  return data;
}

/* ---------------- Tema ---------------- */
function setTheme(theme) {
  document.documentElement.setAttribute("data-theme", theme);
  try { localStorage.setItem("crm-theme", theme); } catch (_) { /* sem armazenamento */ }
  updateThemeButton();
}
function updateThemeButton() {
  const dark = document.documentElement.getAttribute("data-theme") === "dark";
  const b = $("#themeBtn");
  if (b) { b.textContent = dark ? "Tema claro" : "Tema escuro"; b.setAttribute("aria-pressed", String(dark)); }
}

/* ---------------- Sessão ---------------- */
function showLogin() {
  $("#app").classList.add("hidden");
  $("#topActions").classList.add("hidden");
  $("#login").classList.remove("hidden");
}
async function enter(user) {
  S.user = user;
  $("#identity").textContent = `${user.name} · ${user.role} · ${user.tenant || ""}`;
  $("#login").classList.add("hidden");
  $("#app").classList.remove("hidden");
  $("#topActions").classList.remove("hidden");
  $$(".admin-only").forEach(el => el.classList.toggle("hidden", !isAdmin()));
  [S.meta, S.projects, S.users] = await Promise.all([api("/api/meta"), api("/api/projects"), api("/api/users")]);
  renderProjectFilter();
  show(S.view);
}
function renderProjectFilter() {
  const sel = $("#projectFilter");
  sel.innerHTML = `<option value="">Todos os projetos</option>` +
    S.projects.map(p => `<option value="${p.id}">${esc(p.name)}</option>`).join("");
  sel.value = S.projectId;
}

/* ---------------- Diálogo genérico ---------------- */
let dialogHandler = null;
function field(f, value) {
  const req = f.required ? "required" : "";
  const help = f.help ? `<span class="help">${esc(f.help)}</span>` : "";
  const cls = f.full ? "full" : "";
  const v = value ?? f.default ?? "";
  if (f.type === "select") {
    const opts = (f.options || []).map(o => {
      const [val, lab] = Array.isArray(o) ? o : [o, o];
      return `<option value="${esc(val)}" ${String(val) === String(v) ? "selected" : ""}>${esc(lab)}</option>`;
    }).join("");
    return `<label class="${cls}">${esc(f.label)}<select name="${f.name}" ${req}>${opts}</select>${help}</label>`;
  }
  if (f.type === "textarea") return `<label class="${cls}">${esc(f.label)}<textarea name="${f.name}" class="${f.cls || ""}" ${req}>${esc(v)}</textarea>${help}</label>`;
  if (f.type === "checks") {
    const chosen = new Set(value || []);
    const boxes = (f.options || []).map(([val, lab]) =>
      `<label><input type="checkbox" name="${f.name}" value="${esc(val)}" ${chosen.has(val) ? "checked" : ""}> ${esc(lab)}</label>`).join("");
    return `<fieldset class="full"><legend class="help">${esc(f.label)}</legend><div class="checks">${boxes || '<span class="muted">Catálogo vazio.</span>'}</div>${help}</fieldset>`;
  }
  if (f.type === "checkbox") return `<label class="${cls}"><span><input type="checkbox" name="${f.name}" ${v ? "checked" : ""} class="inline-check"> ${esc(f.label)}</span>${help}</label>`;
  const extra = [f.min !== undefined ? `min="${f.min}"` : "", f.max !== undefined ? `max="${f.max}"` : "", f.step ? `step="${f.step}"` : "", f.minlength ? `minlength="${f.minlength}"` : "", f.placeholder ? `placeholder="${esc(f.placeholder)}"` : ""].join(" ");
  return `<label class="${cls}">${esc(f.label)}<input name="${f.name}" type="${f.type || "text"}" value="${esc(v)}" ${req} ${extra}>${help}</label>`;
}
function readForm(form, fields) {
  const out = {};
  for (const f of fields) {
    if (f.type === "checks") { out[f.name] = $$(`input[name="${f.name}"]:checked`, form).map(x => x.value); continue; }
    const el = form.elements[f.name];
    if (!el) continue;
    if (f.type === "checkbox") { out[f.name] = el.checked; continue; }
    let v = el.value.trim();
    if (f.type === "number") v = v === "" ? null : Number(v);
    else if (f.type === "date") v = fromDateInput(v);
    else if (f.type === "datetime-local") v = v ? new Date(v).toISOString() : null;
    else if (f.type === "list") v = v ? v.split(/[;,]/).map(x => x.trim()).filter(Boolean) : [];
    else if (f.type === "select" && f.numeric) v = v === "" ? null : Number(v);
    else if (v === "" && f.nullable !== false) v = null;
    if (f.skipEmpty && (v === null || v === "")) continue;
    out[f.name] = v;
  }
  return out;
}
function openDialog(title, fields, values, onSubmit, submitLabel = "Salvar") {
  $("#dialogTitle").textContent = title;
  $("#dialogBody").innerHTML = fields.map(f => {
    let v = values ? values[f.name] : undefined;
    if (f.type === "date") v = toDateInput(v);
    if (f.type === "list") v = (v || []).join("; ");
    return field(f, v);
  }).join("");
  $("#dialogError").textContent = "";
  $("#dialogSubmit").textContent = submitLabel;
  dialogHandler = async form => onSubmit(readForm(form, fields));
  dialogHandler.fields = fields;
  $("#dialog").showModal();
}

/* ---------------- Navegação ---------------- */
function show(view) {
  S.view = view;
  $$("#nav button").forEach(b => b.dataset.view === view ? b.setAttribute("aria-current", "page") : b.removeAttribute("aria-current"));
  render().catch(e => { $("#view").innerHTML = `<div class="card error">${esc(e.message)}</div>`; });
  refreshBadge();
}
async function refreshBadge() {
  try {
    const [a, f] = await Promise.all([api("/api/alerts?unread=true"), api("/api/followups?mine=true&status=pendente")]);
    const b = $("#alertBadge");
    b.textContent = a.length;
    b.classList.toggle("hidden", a.length === 0);
    const fb = $("#followBadge");
    fb.textContent = f.length;
    fb.classList.toggle("hidden", f.length === 0);
  } catch (_) { /* silencioso */ }
}
const views = {};
async function render() { await views[S.view](); }
const pq = () => (S.projectId ? `project_id=${S.projectId}` : "");

/* ---------------- Painel ---------------- */
function applyWidths(root = document) {
  // A CSP bloqueia atributos style no HTML; larguras são aplicadas via JS.
  $$("[data-w]", root).forEach(el => { el.style.width = el.dataset.w + "%"; });
}
function bars(obj, fmt, cls = "", offset = 0) {
  const entries = Object.entries(obj || {}).filter(([, v]) => Number(v) > 0);
  if (!entries.length) return '<p class="muted">Sem dados.</p>';
  const max = Math.max(...entries.map(([, v]) => Number(v)), 1);
  return `<div class="bars">${entries.map(([k, v], i) => `
    <div class="bar-row"><span>${esc(k)}</span>
      <div class="bar-track"><div class="bar-fill ${cls || "c" + (((i + offset) % 7) + 1)}" data-w="${(Number(v) / max) * 100}"></div></div>
      <b>${esc(fmt(v))}</b></div>`).join("")}</div>`;
}
function donut(obj, centerLabel) {
  const entries = Object.entries(obj || {}).filter(([, v]) => Number(v) > 0);
  const total = entries.reduce((a, [, v]) => a + Number(v), 0);
  if (!total) return '<p class="muted">Sem dados.</p>';
  const r = 50, c = 2 * Math.PI * r;
  let offset = 0;
  const arcs = entries.map(([, v], i) => {
    const len = (Number(v) / total) * c;
    const arc = `<circle class="st${(i % 7) + 1}" cx="65" cy="65" r="${r}" fill="none" stroke-width="18" stroke-dasharray="${len} ${c - len}" stroke-dashoffset="${-offset}" transform="rotate(-90 65 65)"></circle>`;
    offset += len;
    return arc;
  }).join("");
  return `<div class="donut-wrap"><svg class="donut" viewBox="0 0 130 130" role="img" aria-label="${esc(centerLabel)}">
    <circle class="track" cx="65" cy="65" r="${r}" fill="none" stroke-width="18"></circle>${arcs}
    <text x="65" y="72" text-anchor="middle">${total}</text></svg>
    <div class="legend">${entries.map(([k, v], i) => `<span><i class="sw${(i % 7) + 1}"></i>${esc(k)}: <b>${esc(v)}</b></span>`).join("")}</div></div>`;
}
function stacked(obj) {
  const entries = Object.entries(obj || {});
  if (!entries.length) return '<p class="muted">Nenhuma cobrança de retorno ainda.</p>';
  const max = Math.max(...entries.map(([, v]) => v.pendente + v.respondido), 1);
  return `<div class="bars">${entries.map(([k, v]) => {
    const late = v.atrasado, onTime = v.pendente - v.atrasado;
    return `<div class="bar-row"><span>${esc(k)}</span><div class="bar-track">
      <div class="bar-fill s-danger" data-w="${late / max * 100}"></div><div class="bar-fill s-warn" data-w="${onTime / max * 100}"></div><div class="bar-fill s-ok" data-w="${v.respondido / max * 100}"></div></div>
      <b>${v.pendente} pend.</b></div>`;
  }).join("")}</div><p class="help"><span class="pill danger">atrasado</span><span class="pill warn">pendente no prazo</span><span class="pill ok">respondido</span></p>`;
}
const DL_CLASS = { "atrasado": "danger", "próximos 30 dias": "warn", "sem prazo": "" };
const DL_ROW = { "atrasado": "row-danger", "próximos 30 dias": "row-warn", "sem prazo": "row-none" };
S.dlFilter = "";
function deadlinesTable(d) {
  const rows = d.deadlines.filter(x => !S.dlFilter || x.status === S.dlFilter);
  const c = d.deadline_counts;
  const chip = (k, label) => `<button class="btn small ${S.dlFilter === k ? "" : "ghost"}" data-action="dl-filter" data-k="${k}">${label}</button>`;
  return `<div class="card"><div class="row between"><h2>Prazos em destaque</h2>
    <div class="deadline-head">${chip("", `Todos (${d.deadlines.length})`)}${chip("atrasado", `Atrasados (${c["atrasado"]})`)}${chip("próximos 30 dias", `Próximos 30 dias (${c["próximos 30 dias"]})`)}${chip("sem prazo", `Sem prazo (${c["sem prazo"]})`)}</div></div>
    <div class="table-wrap"><table><thead><tr><th>Situação</th><th>Tipo</th><th>Item</th><th>Oportunidade</th><th>Prazo</th><th>Responsável</th></tr></thead>
    <tbody>${rows.map(x => `<tr class="${DL_ROW[x.status]}"><td><span class="pill ${DL_CLASS[x.status]}">${esc(x.status)}</span></td><td>${esc(x.kind)}</td><td><b>${esc(x.title)}</b></td>
      <td>${esc(x.opportunity || "—")}</td><td>${fmtDate(x.due_at)}</td><td>${esc(x.owner || "não informado")}</td></tr>`).join("") || '<tr><td colspan="6" class="muted">Nada aqui. Tudo em dia.</td></tr>'}</tbody></table></div>
    <p class="help">"Sem prazo" lista itens em aberto sem data informada: o sistema lembra o responsável toda semana até a data ser preenchida.</p></div>`;
}
views.dashboard = async () => {
  const d = await api(`/api/dashboard?${pq()}`);
  S._dash = d;
  const proj = S.projects.find(p => String(p.id) === String(S.projectId));
  const c = d.deadline_counts;
  $("#view").innerHTML = `
    <div class="grid">
      <div class="card kpi k1"><span>Oportunidades</span><b>${d.opportunities}</b></div>
      <div class="card kpi k2"><span>Soma dos valores informados</span><b title="${esc(d.pipeline_value_informed)}">${moneyText(d.pipeline_value_informed)}</b><span>${d.opportunities_without_amount} sem valor</span></div>
      <div class="card kpi ${c["atrasado"] ? "danger" : ""}"><span>Prazos atrasados</span><b>${c["atrasado"]}</b></div>
      <div class="card kpi ${c["próximos 30 dias"] ? "warn" : ""}"><span>Vencem em 30 dias</span><b>${c["próximos 30 dias"]}</b></div>
      <div class="card kpi ${c["sem prazo"] ? "none" : ""}"><span>Sem prazo informado</span><b>${c["sem prazo"]}</b></div>
      <div class="card kpi k6"><span>Cobranças em aberto</span><b>${d.open_charges}</b><span>${moneyText(d.charges_open_value)} informados</span></div>
      <div class="card kpi k3"><span>Alertas não lidos</span><b>${d.unread_alerts}</b></div>
    </div>
    ${proj && proj.reference_value ? `<div class="card"><b>Referência do projeto ${esc(proj.name)}:</b> ${money(proj.reference_value)} <span class="muted">${esc(proj.reference_note || "")}</span></div>` : ""}
    <div class="card"><div class="row between"><h2>Presença no Brasil ${proj ? "· " + esc(proj.name) : `· visão geral ${esc(BRAND.company)}`}</h2><button class="btn small ghost" data-action="goto-map">Abrir mapa completo</button></div>
      <div class="map-layout"><div id="dashMap"></div><div id="dashMapSide"></div></div></div>
    <div id="deadlines">${deadlinesTable(d)}</div>
    <div class="grid charts">
      <div class="card"><h3>Funil: oportunidades por etapa</h3>${bars(d.by_stage, v => v)}</div>
      <div class="card"><h3>Valor informado por etapa</h3>${bars(d.value_by_stage, moneyText, "", 2)}</div>
      <div class="card"><h3>Valor informado por estado</h3>${bars(d.value_by_state, moneyText, "c2")}</div>
      <div class="card"><h3>Valor informado por projeto</h3>${bars(d.value_by_project, moneyText, "", 1)}</div>
      <div class="card"><h3>Situação de validação</h3>${donut(d.by_validation, "Validação")}</div>
      <div class="card"><h3>Oportunidades por responsável</h3>${donut(d.by_owner, "Responsáveis")}</div>
      <div class="card"><h3>Marcos por situação</h3>${donut(d.milestones_by_status, "Marcos")}</div>
      <div class="card"><h3>Cobranças por situação</h3>${donut(d.charges_by_status, "Cobranças")}</div>
      <div class="card"><h3>Retornos por colaborador</h3>${stacked(d.followups_by_assignee)}</div>
      <div class="card"><h3>Módulos candidatos</h3>${bars(d.module_demand, v => v, "", 3)}</div>
    </div>
    <p class="help">A soma é aritmética sobre valores declarados; não representa receita contratada.</p>`;
  applyWidths();
  const m = await api(`/api/map?${pq()}`);
  S._map = m;
  drawMap($("#dashMap"), m, "sla", null, true);
  $("#dashMapSide").innerHTML = mapRanking(m, true);
};

/* ---------------- Mapa do Brasil ---------------- */
const SLA_CLS = { "atrasado": "sla-atrasado", "próximos 30 dias": "sla-prox", "sem prazo": "sla-sem", "em dia": "sla-ok" };
const SLA_PILL = { "atrasado": "danger", "próximos 30 dias": "warn", "sem prazo": "", "em dia": "ok" };
const SVGNS = "http://www.w3.org/2000/svg";
S.mapMode = "sla";
S.mapSel = null;
function projectColor(name) {
  const i = S.projects.findIndex(p => p.name === name);
  return "c" + (((i < 0 ? 6 : i) % 7) + 1);
}
function mapLegend(mode) {
  if (mode === "sla") return `<div class="map-legend"><span><i class="lg-atrasado"></i>Atrasado</span><span><i class="lg-prox"></i>Vence em 30 dias</span><span><i class="lg-sem"></i>Sem prazo informado</span><span><i class="lg-ok"></i>Em dia</span><span><i class="lg-empty"></i>Sem oportunidade</span></div>`;
  return `<div class="map-legend"><span>menos</span>${[1, 2, 3, 4, 5].map(q => `<i class="lg-q${q}"></i>`).join("")}<span>mais ${mode === "value" ? "valor informado" : "oportunidades"}</span><span><i class="lg-empty"></i>Sem oportunidade</span></div>`;
}
const TIP_SLA = { "atrasado": "s-atrasado", "próximos 30 dias": "s-prox", "sem prazo": "s-sem", "em dia": "s-ok" };
const UF_NAMES = { AC: "Acre", AL: "Alagoas", AP: "Amapá", AM: "Amazonas", BA: "Bahia", CE: "Ceará", DF: "Distrito Federal", ES: "Espírito Santo", GO: "Goiás", MA: "Maranhão", MT: "Mato Grosso", MS: "Mato Grosso do Sul", MG: "Minas Gerais", PA: "Pará", PB: "Paraíba", PR: "Paraná", PE: "Pernambuco", PI: "Piauí", RJ: "Rio de Janeiro", RN: "Rio Grande do Norte", RS: "Rio Grande do Sul", RO: "Rondônia", RR: "Roraima", SC: "Santa Catarina", SP: "São Paulo", SE: "Sergipe", TO: "Tocantins" };
function mapTip(data, uf) {
  const st = data.states[uf];
  if (!st) return `<b>${esc(UF_NAMES[uf] || uf)}</b><div class="tip-k">Sem oportunidade registrada</div>`;
  const row = (k, v) => `<div class="tip-row"><span class="tip-k">${k}</span><span>${v}</span></div>`;
  const stages = Object.entries(st.stages || {}).map(([k, v]) => `${esc(k)} (${v})`).join(", ");
  const top = st.opportunities.slice(0, 3).map(o => `<div>• ${esc(o.name)}${o.city ? ` <span class="tip-k">${esc(o.city)}</span>` : ""}</div>`).join("");
  return `<b>${esc(st.name)}</b> <span class="tip-sla ${TIP_SLA[st.sla]}">${esc(st.sla)}</span>
    ${row("Oportunidades", st.count)}${row("Valor informado", moneyText(st.value) + (st.without_amount ? ` <span class="tip-k">(+${st.without_amount} sem valor)</span>` : ""))}
    ${row("Negociação", stages)}${row("Projetos", Object.keys(st.projects).map(esc).join(", "))}
    ${Object.keys(st.cities).length ? row("Municípios", Object.keys(st.cities).map(esc).join(", ")) : ""}
    <div>${top}</div>${st.count > 3 ? `<div class="tip-k">e mais ${st.count - 3}…</div>` : ""}<div class="tip-k">Clique para ver detalhes</div>`;
}
function drawMap(host, data, mode, selected, compact = false) {
  const M = window.BRAZIL_MAP;
  if (!M) { host.innerHTML = '<p class="muted">Mapa indisponível.</p>'; return; }
  const metric = st => mode === "value" ? Number(st.value) : st.count;
  const max = Math.max(1, ...Object.values(data.states).map(metric));
  const cls = uf => {
    const st = data.states[uf];
    if (!st) return "empty";
    if (mode === "sla") return SLA_CLS[st.sla];
    const v = metric(st);
    return v > 0 ? "q" + Math.max(1, Math.ceil((v / max) * 5)) : "q1";
  };
  host.innerHTML = `<svg class="brmap" viewBox="${M.viewBox}" role="img" aria-label="Mapa do Brasil com oportunidades por estado">
    ${Object.entries(M.states).map(([uf, d]) => `<path d="${d}" data-uf="${uf}" class="${cls(uf)} ${uf === selected ? "sel" : ""}" aria-label="${esc(uf)}"></path>`).join("")}
  </svg><div class="map-tip hidden" role="tooltip"></div>${mapLegend(mode)}`;
  host.classList.add("map-host");
  const tip = $(".map-tip", host);
  host.addEventListener("mousemove", e => {
    const p = e.target.closest && e.target.closest("path[data-uf]");
    if (!p) { tip.classList.add("hidden"); return; }
    tip.innerHTML = mapTip(data, p.dataset.uf);
    tip.classList.remove("hidden");
    const r = host.getBoundingClientRect();
    let x = e.clientX - r.left + 14, y = e.clientY - r.top + 14;
    if (x + tip.offsetWidth > r.width) x = e.clientX - r.left - tip.offsetWidth - 14;
    if (y + tip.offsetHeight > r.height) y = Math.max(0, e.clientY - r.top - tip.offsetHeight - 14);
    tip.style.left = x + "px"; tip.style.top = y + "px";
  });
  host.addEventListener("mouseleave", () => tip.classList.add("hidden"));
  const svg = $("svg", host);
  const tiny = new Set(["DF", "SE", "AL", "PB", "RN", "PE", "ES", "RJ"]);
  $$("path", svg).forEach(p => {
    const uf = p.dataset.uf;
    const b = p.getBBox();
    let cx = b.x + b.width / 2, cy = b.y + b.height / 2;
    if (uf === "DF") { cy -= 1; }
    const st = data.states[uf];
    if (!st && (compact || tiny.has(uf))) return;
    const t = document.createElementNS(SVGNS, "text");
    t.setAttribute("x", cx); t.setAttribute("y", cy + 3); t.setAttribute("text-anchor", "middle");
    if (!st) t.setAttribute("class", "dim");
    t.textContent = st ? `${uf} ${st.count}` : uf;
    svg.appendChild(t);
    if (st && !S.projectId) {
      Object.keys(st.projects).forEach((name, i) => {
        const c = document.createElementNS(SVGNS, "circle");
        c.setAttribute("cx", cx - 6 + i * 7); c.setAttribute("cy", cy + 10); c.setAttribute("r", 3);
        c.setAttribute("class", "dot " + projectColor(name));
        svg.appendChild(c);
      });
    }
  });
  svg.addEventListener("click", e => {
    const p = e.target.closest("path[data-uf]");
    if (!p) return;
    S.mapSel = p.dataset.uf;
    if (compact) { show("map"); return; }
    drawMap(host, data, mode, S.mapSel);
    $("#mapSide").innerHTML = statePanel(data, S.mapSel);
    applyWidths($("#mapSide"));
  });
}
function mapRanking(data, compact = false) {
  const rows = Object.values(data.states).sort((a, b) => b.count - a.count || Number(b.value) - Number(a.value));
  const sm = data.summary;
  const sla = sm.sla_counts;
  return `<div class="stack">
    <div class="grid">
      <div class="card kpi k1"><span>Estados com presença</span><b>${sm.states}</b><span>de 27</span></div>
      <div class="card kpi k5"><span>Municípios informados</span><b>${sm.cities}</b></div>
      <div class="card kpi k2"><span>Projetos</span><b>${sm.projects.length}</b></div>
    </div>
    <div><b>Situação de prazo (SLA)</b><div class="chips-row">
      <span class="pill danger">atrasado ${sla["atrasado"]}</span><span class="pill warn">30 dias ${sla["próximos 30 dias"]}</span><span class="pill">sem prazo ${sla["sem prazo"]}</span><span class="pill ok">em dia ${sla["em dia"]}</span></div></div>
    ${!S.projectId && sm.projects.length ? `<div><b>Projetos</b><div class="legend">${sm.projects.map(p => `<span><i class="sw${projectColor(p).slice(1)}"></i>${esc(p)}</span>`).join("")}</div></div>` : ""}
    <div class="table-wrap"><table><thead><tr><th>UF</th><th>Oport.</th><th>Valor informado</th><th>SLA</th></tr></thead><tbody>
      ${rows.slice(0, compact ? 8 : 27).map(st => `<tr class="clickable" data-action="map-state" data-uf="${st.uf}"><td><b>${st.uf}</b> <span class="muted">${esc(st.name)}</span></td><td>${st.count}</td><td>${moneyText(st.value)}</td><td><span class="pill ${SLA_PILL[st.sla]}">${esc(st.sla)}</span></td></tr>`).join("") || '<tr><td colspan="4" class="muted">Nenhuma oportunidade com UF reconhecida.</td></tr>'}
    </tbody></table></div>
    ${data.unmapped.length ? `<p class="help">${data.unmapped.length} oportunidade(s) com UF não reconhecida: ${data.unmapped.map(u => esc(u.state)).join(", ")}. Use a sigla (ex.: GO) ou o nome do estado.</p>` : ""}
  </div>`;
}
function statePanel(data, uf) {
  const st = data.states[uf];
  const back = '<button class="btn small ghost" data-action="map-clear">Ver todos os estados</button>';
  if (!st) return `<div class="card state-panel"><div class="row between"><h3>${esc(uf)}</h3>${back}</div><p class="muted">Nenhuma oportunidade neste estado${S.projectId ? " para este projeto" : ""}.</p>${canEdit() ? `<button class="btn" data-action="new-opp-uf" data-uf="${uf}">Nova oportunidade em ${esc(uf)}</button>` : ""}</div>`;
  return `<div class="card state-panel"><div class="row between"><h3>${esc(st.name)} <span class="pill ${SLA_PILL[st.sla]}">${esc(st.sla)}</span></h3>${back}</div>
    <div class="grid"><div class="card kpi k1"><span>Oportunidades</span><b>${st.count}</b></div><div class="card kpi k2"><span>Valor informado</span><b>${moneyText(st.value)}</b><span>${st.without_amount} sem valor</span></div></div>
    <h3>Por projeto</h3>${bars(Object.fromEntries(Object.entries(st.projects).map(([k, v]) => [k, v.count])), v => v)}
    <h3>Municípios</h3><div class="chips-row">${Object.entries(st.cities).map(([c, n]) => `<span class="pill brand">${esc(c)}: ${n}</span>`).join("")}</div>
    <h3>Oportunidades</h3><div class="opp-list">${st.opportunities.map(o => `<div class="opp-item" data-action="open-opp" data-id="${o.id}">
      <div class="row between"><b>${esc(o.name)}</b><span class="pill ${SLA_PILL[o.sla]}">${esc(o.sla)}</span></div>
      <span class="help">${esc(o.city || "município não informado")} · ${esc(o.project || "")} · ${esc(o.stage)} · ${o.amount ? moneyText(o.amount) : "valor não informado"} · ${esc(o.owner || "sem responsável")}</span>
      ${o.summary ? `<p>${esc(o.summary)}</p>` : '<p class="muted">Sem descrição do trabalho. Abra a ficha para descrever.</p>'}</div>`).join("")}</div></div>`;
}
views.map = async () => {
  const data = await api(`/api/map?${pq()}`);
  S._map = data;
  const proj = S.projects.find(p => String(p.id) === String(S.projectId));
  const sm = data.summary;
  const mode = (k, l) => `<button data-action="map-mode" data-mode="${k}" aria-pressed="${S.mapMode === k}">${l}</button>`;
  $("#view").innerHTML = `
    <div class="card hero"><div class="row between"><div><h2>${proj ? `Mapa do projeto ${esc(proj.name)}` : `Visão geral ${esc(BRAND.company)} no Brasil`}</h2>
      <p class="muted">${sm.opportunities} oportunidade(s) em ${sm.states} estado(s) e ${sm.cities} município(s) · ${moneyText(sm.value_informed)} informados${proj ? "" : ` · ${sm.projects.length} projeto(s)`}</p>
      ${!proj ? `<div class="chips">${sm.projects.map(p => `<span class="chip"><i class="sw${projectColor(p).slice(1)}"></i>${esc(p)}</span>`).join("")}</div>` : ""}</div>
      <div class="seg" role="group" aria-label="Colorir o mapa por">${mode("sla", "Situação de prazo")}${mode("count", "Quantidade")}${mode("value", "Valor")}</div></div>
      <p class="help">Escolha o projeto no topo para ver o mapa de um projeto, ou "Todos os projetos" para a visão geral. Clique num estado para ver municípios e oportunidades.</p></div>
    <div class="map-layout"><div class="card"><div id="bigMap"></div></div><div id="mapSide"></div></div>`;
  drawMap($("#bigMap"), data, S.mapMode, S.mapSel);
  $("#mapSide").innerHTML = S.mapSel ? statePanel(data, S.mapSel) : `<div class="card">${mapRanking(data)}</div>`;
  applyWidths();
};

/* ---------------- Oportunidades ---------------- */
S.oppFilters = { q: "", state: "", stage: "", validation_status: "", owner_id: "" };
function oppQuery() {
  const p = new URLSearchParams();
  if (S.projectId) p.set("project_id", S.projectId);
  for (const [k, v] of Object.entries(S.oppFilters)) if (v) p.set(k, v);
  return p.toString();
}
async function modulesFor(projectId) {
  if (!projectId) return [];
  return api(`/api/projects/${projectId}/modules`);
}
async function oppFields(projectId) {
  const mods = (await modulesFor(projectId)).filter(m => m.active);
  return [
    { name: "project_id", label: "Projeto", type: "select", numeric: true, required: true, options: S.projects.filter(p => p.active).map(p => [p.id, p.name]), help: "Ao trocar de projeto, salve e reabra para ver o catálogo novo." },
    { name: "state", label: "UF / Estado", required: true, placeholder: "ex.: GO", help: "Use a sigla ou o nome do estado para aparecer no mapa." },
    { name: "city", label: "Município", placeholder: "ex.: Goiânia" },
    { name: "name", label: "Órgão / cliente", required: true },
    { name: "stage", label: "Etapa", type: "select", options: S.meta.stages },
    { name: "validation_status", label: "Validação", type: "select", options: S.meta.validation_statuses },
    { name: "amount", label: "Valor informado (R$)", type: "number", step: "0.01", min: 0, help: "Valor declarado, não validado." },
    { name: "duration_months", label: "Duração (meses)", type: "number", min: 1, max: 240 },
    { name: "probability", label: "Probabilidade (%)", type: "number", min: 0, max: 100, help: "Deixe em branco se não houver estimativa." },
    { name: "owner_id", label: "Responsável interno", type: "select", numeric: true, options: [["", "não informado"], ...S.users.filter(u => u.active).map(u => [u.id, u.name])] },
    { name: "contract_paths", label: "Vias de contratação", type: "list", full: true, help: "Separe por ponto e vírgula. Marque “(a validar)” o que não estiver confirmado." },
    { name: "modules", label: "Módulos candidatos (catálogo do projeto)", type: "checks", options: mods.map(m => [m.code, `${m.code} · ${m.name}`]), help: "Candidatura não é contratação. Cada módulo é independente." },
    { name: "contact_name", label: "Contato (nome)" },
    { name: "contact_email", label: "Contato (e-mail)", type: "email" },
    { name: "contact_phone", label: "Contato (telefone)" },
    { name: "description", label: "Descrição do trabalho", type: "textarea", full: true, help: "O que será feito para o cliente. Sem dados clínicos." },
    { name: "prospecting", label: "Como foi prospectada", type: "textarea", full: true, help: "Origem, contatos feitos, eventos, indicação. Marque “a validar” o que não estiver confirmado." },
    { name: "drive_url", label: "Pasta no Google Drive (link)", type: "url", full: true, placeholder: "https://drive.google.com/drive/folders/...", help: "Pasta de referência desta oportunidade. Os arquivos ficam no Drive; o CRM guarda o link." },
    { name: "progress", label: "Andamento da execução (%)", type: "number", min: 0, max: 100, help: "Usado depois de contratada." },
    { name: "next_action", label: "Próxima ação", full: true },
    { name: "next_action_at", label: "Data da próxima ação", type: "date" },
    { name: "source", label: "Fonte do dado" },
    { name: "notes", label: "Notas", type: "textarea", full: true, help: "Sem dados clínicos." },
  ];
}
async function editOpportunity(o, preset = {}) {
  const projectId = o ? o.project_id : (S.projectId ? Number(S.projectId) : (S.projects[0] || {}).id);
  if (!projectId) { toast("Cadastre um projeto antes."); return; }
  const fields = await oppFields(projectId);
  openDialog(o ? `Oportunidade #${o.id}` : "Nova oportunidade", fields, o || { project_id: projectId, ...preset }, async v => {
    if (o) await api(`/api/opportunities/${o.id}`, { method: "PATCH", body: v });
    else await api("/api/opportunities", { method: "POST", body: v });
    toast("Oportunidade salva.");
    refreshAfterChange();
  });
}
views.opportunities = async () => {
  const rows = await api(`/api/opportunities?${oppQuery()}`);
  const all = await api(`/api/opportunities?${pq()}`);
  const states = [...new Set(all.map(r => r.state))].sort();
  const f = S.oppFilters;
  const opt = (list, cur, empty) => `<option value="">${empty}</option>` + list.map(x => {
    const [v, l] = Array.isArray(x) ? x : [x, x];
    return `<option value="${esc(v)}" ${String(v) === String(cur) ? "selected" : ""}>${esc(l)}</option>`;
  }).join("");
  $("#view").innerHTML = `
    <div class="card">
      <div class="row between"><h2>Oportunidades <span class="muted">(${rows.length})</span></h2>
        <div class="row">
          <a class="btn ghost" href="/api/opportunities/export.csv?${oppQuery()}">Exportar CSV</a>
          ${canEdit() ? '<button class="btn" data-action="new-opp">Nova oportunidade</button>' : ""}
        </div></div>
      <form id="oppFilters" class="filters">
        <label>Buscar<input name="q" value="${esc(f.q)}" placeholder="órgão, nota, contato"></label>
        <label>Estado<select name="state">${opt(states, f.state, "Todos")}</select></label>
        <label>Etapa<select name="stage">${opt(S.meta.stages, f.stage, "Todas")}</select></label>
        <label>Validação<select name="validation_status">${opt(S.meta.validation_statuses, f.validation_status, "Todas")}</select></label>
        <label>Responsável<select name="owner_id">${opt(S.users.map(u => [u.id, u.name]), f.owner_id, "Todos")}</select></label>
      </form>
    </div>
    <div class="card table-wrap"><table>
      <thead><tr><th>Estado</th><th>Órgão / cliente</th><th>Etapa</th><th>Valor informado</th><th>Duração</th><th>Projeto</th><th>Módulos</th><th>Validação</th><th>Responsável</th><th></th></tr></thead>
      <tbody>${rows.map(r => `<tr class="clickable" data-action="open-opp" data-id="${r.id}">
        <td><b>${esc(r.state)}</b>${r.city ? `<div class="help">${esc(r.city)}</div>` : ""}</td><td>${esc(r.name)}</td><td>${esc(r.stage)}</td><td>${money(r.amount)}</td>
        <td>${r.duration_months ? r.duration_months + " meses" : '<span class="muted">—</span>'}</td>
        <td>${esc(projectName(r.project_id))}</td>
        <td>${(r.modules || []).map(m => `<span class="pill">${esc(m)}</span>`).join("") || '<span class="muted">—</span>'}</td>
        <td><span class="pill ${r.validation_status === "validado" ? "ok" : "warn"}">${esc(r.validation_status)}</span></td>
        <td>${esc(userName(r.owner_id)) || '<span class="muted">não informado</span>'}</td>
        <td>${canEdit() ? `<div class="row"><button class="btn small ghost" data-action="compose" data-opp="${r.id}">E-mail</button><button class="btn small ghost" data-action="new-followup" data-opp="${r.id}">Cobrar retorno</button><button class="btn small danger" data-action="del-opp" data-id="${r.id}">Excluir</button></div>` : ""}</td>
      </tr>`).join("") || '<tr><td colspan="10" class="muted">Nenhuma oportunidade encontrada.</td></tr>'}</tbody>
    </table></div>`;
  const form = $("#oppFilters");
  form.addEventListener("change", () => { Object.assign(S.oppFilters, Object.fromEntries(new FormData(form))); render(); });
  form.addEventListener("submit", e => { e.preventDefault(); Object.assign(S.oppFilters, Object.fromEntries(new FormData(form))); render(); });
  S._oppRows = rows;
};

/* ---------------- Ficha da oportunidade ---------------- */
S.sheetTab = "resumo";
function docList(docs) {
  if (!docs.length) return '<p class="muted">Nenhum documento vinculado.</p>';
  return docs.map(d => `<div class="doc-row"><div><a href="${esc(d.url)}" target="_blank" rel="noopener noreferrer">${esc(d.title)}</a>
    <div class="help"><span class="pill">${esc(d.category)}</span>${d.scope === "projeto" ? ' <span class="pill brand">do projeto</span>' : ""} ${fmtDate(d.created_at)}</div></div>
    ${canEdit() ? `<button class="btn small ghost" data-action="del-doc" data-id="${d.id}">Remover</button>` : ""}</div>`).join("");
}
function docDialog({ project_id, opportunity_id }) {
  const fields = [
    { name: "title", label: "Título", required: true, full: true, placeholder: "ex.: Proposta técnica v2" },
    { name: "url", label: "Link (Google Drive, OneDrive, SharePoint…)", type: "url", required: true, full: true, placeholder: "https://drive.google.com/file/d/...", help: "Envie o arquivo para o Drive, copie o link de compartilhamento e cole aqui. Confira se a equipe tem acesso no Drive." },
    { name: "category", label: "Categoria", type: "select", options: S.meta.document_categories },
  ];
  openDialog("Adicionar documento", fields, { category: "outro" }, async v => {
    await api("/api/documents", { method: "POST", body: { ...v, project_id: project_id ? Number(project_id) : null, opportunity_id: opportunity_id ? Number(opportunity_id) : null } });
    toast("Documento vinculado."); refreshAfterChange();
  });
}
function accountDialog(oppId, entry) {
  const fields = [
    { name: "kind", label: "Tipo", type: "select", options: S.meta.account_kinds },
    { name: "entry_date", label: "Data", type: "date", required: true },
    { name: "amount", label: "Valor (R$)", type: "number", step: "0.01", min: 0, required: true },
    { name: "category", label: "Categoria", placeholder: "ex.: viagem, licença, serviço" },
    { name: "description", label: "Descrição", required: true, full: true },
    { name: "document_url", label: "Comprovante (link do Drive)", type: "url", full: true, placeholder: "https://drive.google.com/file/d/..." },
    { name: "status", label: "Situação", type: "select", options: S.meta.account_statuses },
    { name: "notes", label: "Observações", type: "textarea", full: true },
  ];
  openDialog(entry ? "Editar lançamento" : "Novo lançamento de prestação de contas", fields, entry || { kind: "despesa", status: "lançado", entry_date: new Date().toISOString() }, async v => {
    if (v.amount !== null) v.amount = String(v.amount);
    if (entry) await api(`/api/accounts/${entry.id}`, { method: "PATCH", body: v });
    else await api("/api/accounts", { method: "POST", body: { ...v, opportunity_id: Number(oppId) } });
    toast("Lançamento salvo."); refreshAfterChange();
  });
}
function refreshAfterChange() {
  if ($("#sheet").open && S._sheetId) openSheet(S._sheetId, true);
  else render();
}
async function openSheet(id, keepTab = false) {
  S._sheetId = id;
  if (!keepTab) S.sheetTab = "resumo";
  S._sheet = await api(`/api/opportunities/${id}/sheet`);
  renderSheet();
  if (!$("#sheet").open) $("#sheet").showModal();
}
function renderSheet() {
  const d = S._sheet, o = d.opportunity, ex = d.execution, t = d.account_totals;
  const tab = (k, l, n) => `<button data-action="sheet-tab" data-tab="${k}" aria-pressed="${S.sheetTab === k}">${l}${n ? ` (${n})` : ""}</button>`;
  const fact = (k, v) => `<div class="fact"><span>${k}</span><b>${v}</b></div>`;
  const prog = ex.progress ?? ex.milestone_progress;
  const body = {
    resumo: () => `
      <div class="facts-grid">
        ${fact("Projeto", esc(o.project_name || ""))}${fact("Local", `${esc(o.state)}${o.city ? " · " + esc(o.city) : ""}`)}
        ${fact("Etapa", esc(o.stage))}${fact("Validação", esc(o.validation_status))}
        ${fact("Valor informado", money(o.amount))}${fact("Duração", o.duration_months ? o.duration_months + " meses" : '<span class="muted">—</span>')}
        ${fact("Responsável", esc(o.owner_name || "não informado"))}${fact("Situação de prazo", `<span class="pill ${SLA_PILL[o.sla]}">${esc(o.sla)}</span>`)}
      </div>
      <h3>Descrição do trabalho</h3><div class="text-block">${o.description ? esc(o.description) : '<span class="muted">Não descrito ainda.</span>'}</div>
      <h3>Como foi prospectada</h3><div class="text-block">${o.prospecting ? esc(o.prospecting) : '<span class="muted">Não registrado.</span>'}</div>
      <div class="facts-grid">
        ${fact("Próxima ação", `${esc(o.next_action || "—")}<div class="help">${o.next_action_at ? fmtDate(o.next_action_at) : "sem data"}</div>`)}
        ${fact("Contato", `${esc(o.contact_name || "—")}<div class="help">${esc(o.contact_email || "")} ${esc(o.contact_phone || "")}</div>`)}
        ${fact("Vias de contratação", (o.contract_paths || []).map(esc).join("; ") || "—")}
        ${fact("Módulos candidatos", (o.modules || []).map(m => `<span class="pill">${esc(m)}</span>`).join("") || "—")}
      </div>
      ${o.notes ? `<h3>Notas</h3><div class="text-block">${esc(o.notes)}</div>` : ""}`,
    execucao: () => `
      <div class="facts-grid">
        ${fact("Andamento informado", o.progress != null ? o.progress + "%" : '<span class="muted">—</span>')}
        ${fact("Entregas concluídas", `${ex.milestones_done} de ${ex.milestones_total}`)}
        ${fact("Receitas", money(t.receitas))}${fact("Despesas", money(t.despesas))}
      </div>
      ${prog != null ? `<div class="progress" aria-label="Andamento"><div data-w="${prog}"></div></div>` : ""}
      <div class="row between"><h3>Entregas e marcos</h3>${canEdit() ? `<button class="btn small" data-action="sheet-milestone" data-opp="${o.id}">Nova entrega</button>` : ""}</div>
      <table><thead><tr><th>Entrega</th><th>Prazo</th><th>Situação</th><th>Responsável</th></tr></thead><tbody>
      ${d.milestones.map(m => `<tr><td><b>${esc(m.title)}</b></td><td><span class="pill ${dueClass(m.due_at, ["concluido", "cancelado"].includes(m.status))}">${fmtDate(m.due_at)}</span></td><td>${esc(m.status)}</td><td>${esc(m.owner_name || "—")}</td></tr>`).join("") || '<tr><td colspan="4" class="muted">Nenhuma entrega.</td></tr>'}</tbody></table>
      <h3>Cobranças</h3><table><thead><tr><th>Descrição</th><th>Valor</th><th>Vencimento</th><th>Situação</th></tr></thead><tbody>
      ${d.charges.map(c => `<tr><td>${esc(c.description)}</td><td>${money(c.amount)}</td><td>${fmtDate(c.due_at)}</td><td>${esc(c.status)}</td></tr>`).join("") || '<tr><td colspan="4" class="muted">Nenhuma cobrança.</td></tr>'}</tbody></table>`,
    contas: () => `
      <div class="facts-grid">${fact("Receitas", money(t.receitas))}${fact("Despesas", money(t.despesas))}${fact("Saldo", money(t.saldo))}${fact("Glosado", money(t.glosado))}${fact("Aguardando aprovação", t.pendentes_aprovacao)}</div>
      <div class="row between"><h3>Lançamentos</h3>${canEdit() ? `<button class="btn small" data-action="new-account" data-opp="${o.id}">Novo lançamento</button>` : ""}</div>
      <div class="table-wrap"><table><thead><tr><th>Data</th><th>Tipo</th><th>Descrição</th><th>Valor</th><th>Situação</th><th>Comprovante</th><th></th></tr></thead><tbody>
      ${d.accounts.map(a => `<tr><td>${fmtDate(a.entry_date)}</td><td>${esc(a.kind)}</td><td>${esc(a.description)}${a.category ? `<div class="help">${esc(a.category)}</div>` : ""}</td><td>${money(a.amount)}</td>
        <td><span class="pill ${{ aprovado: "ok", glosado: "danger", enviado: "warn" }[a.status] || ""}">${esc(a.status)}</span></td>
        <td>${a.document_url ? `<a href="${esc(a.document_url)}" target="_blank" rel="noopener noreferrer">abrir</a>` : '<span class="muted">—</span>'}</td>
        <td>${canEdit() ? `<div class="row"><button class="btn small ghost" data-action="edit-account" data-id="${a.id}">Editar</button><button class="btn small danger" data-action="del-account" data-id="${a.id}">Excluir</button></div>` : ""}</td></tr>`).join("") || '<tr><td colspan="7" class="muted">Nenhum lançamento.</td></tr>'}</tbody></table></div>`,
    documentos: () => `
      <div class="row between"><h3>Documentos</h3><div class="row">
        ${o.drive_url ? `<a class="btn small" href="${esc(o.drive_url)}" target="_blank" rel="noopener noreferrer">Pasta da oportunidade no Drive</a>` : ""}
        ${o.project_drive_url ? `<a class="btn small ghost" href="${esc(o.project_drive_url)}" target="_blank" rel="noopener noreferrer">Pasta do projeto</a>` : ""}
        ${canEdit() ? `<button class="btn small ghost" data-action="new-doc" data-opp="${o.id}">Adicionar documento</button>` : ""}</div></div>
      ${o.drive_url ? "" : '<p class="help">Defina a pasta do Drive desta oportunidade em Editar.</p>'}
      ${docList(d.documents)}`,
    retornos: () => `<div class="row between"><h3>Cobranças de retorno</h3>${canEdit() ? `<button class="btn small" data-action="new-followup" data-opp="${o.id}">Cobrar retorno</button>` : ""}</div>
      ${d.followups.map(f => `<div class="doc-row"><div><b>${esc(f.assignee_name || "")}</b> · prazo ${fmtDate(f.due_at)} <span class="pill ${f.status === "respondido" ? "ok" : "warn"}">${esc(f.status)}</span><div class="help">${esc(f.request)}</div>${f.response ? `<div>${esc(f.response)}</div>` : ""}</div></div>`).join("") || '<p class="muted">Nenhuma.</p>'}`,
    comunicacao: () => `<div class="row between"><h3>E-mails</h3>${canEdit() ? `<button class="btn small" data-action="compose" data-opp="${o.id}">Escrever e-mail</button>` : ""}</div>
      ${d.communications.map(c => `<div class="doc-row"><div><b>${esc(c.subject)}</b> <span class="pill">${esc(c.status)}</span><div class="help">${fmtDateTime(c.sent_at || c.created_at)} · ${esc((c.recipients || []).join(", "))}</div></div></div>`).join("") || '<p class="muted">Nenhum e-mail.</p>'}`,
  };
  $("#sheetBody").innerHTML = `
    <div class="sheet-head"><div><h2 id="sheetTitle">${esc(o.name)}</h2>
      <span class="muted">${esc(o.state)}${o.city ? " · " + esc(o.city) : ""} · ${esc(o.project_name || "")}</span></div>
      <div class="row">${o.drive_url ? `<a class="btn small ghost" href="${esc(o.drive_url)}" target="_blank" rel="noopener noreferrer">Drive</a>` : ""}
        ${canEdit() ? `<button class="btn small" data-action="edit-opp" data-id="${o.id}">Editar</button>` : ""}
        <button class="btn small ghost" data-action="close-sheet">Fechar</button></div></div>
    <nav class="sheet-tabs">${tab("resumo", "Resumo")}${tab("execucao", "Execução", d.milestones.length)}${tab("contas", "Prestação de contas", d.accounts.length)}${tab("documentos", "Documentos", d.documents.length)}${tab("retornos", "Retornos", d.followups.length)}${tab("comunicacao", "Comunicação", d.communications.length)}</nav>
    ${body[S.sheetTab]()}`;
  applyWidths($("#sheetBody"));
}

/* ---------------- Execução (depois de contratada) ---------------- */
views.execution = async () => {
  const rows = await api(`/api/execution?${pq()}`);
  $("#view").innerHTML = `<div class="card"><h2>Execução dos contratos</h2>
    <p class="help">Oportunidades na etapa “Contratada”: entregas, andamento, prestação de contas e documentos. Clique para abrir a ficha.</p></div>
    <div class="card table-wrap"><table><thead><tr><th>Contrato</th><th>Projeto</th><th>Andamento</th><th>Entregas</th><th>Próxima entrega</th><th>Prestação de contas</th><th>Situação</th></tr></thead><tbody>
    ${rows.map(r => { const prog = r.progress ?? (r.milestones_total ? Math.round(r.milestones_done * 100 / r.milestones_total) : null); return `<tr class="clickable" data-action="open-opp" data-id="${r.id}">
      <td><b>${esc(r.state)} · ${esc(r.name)}</b>${r.city ? `<div class="help">${esc(r.city)}</div>` : ""}</td><td>${esc(r.project || "")}</td>
      <td>${prog != null ? `<div class="progress"><div data-w="${prog}"></div></div><span class="help">${prog}%</span>` : '<span class="muted">—</span>'}</td>
      <td>${r.milestones_done}/${r.milestones_total}</td>
      <td>${r.next_delivery ? `<span class="pill ${r.next_delivery.late ? "danger" : ""}">${fmtDate(r.next_delivery.due_at)}</span> ${esc(r.next_delivery.title)}` : '<span class="muted">—</span>'}</td>
      <td>${moneyText(r.accounts.despesas)} desp. · ${moneyText(r.accounts.receitas)} rec.${r.accounts.pendentes_aprovacao ? `<div class="help">${r.accounts.pendentes_aprovacao} aguardando aprovação</div>` : ""}</td>
      <td><span class="pill ${SLA_PILL[r.sla]}">${esc(r.sla)}</span></td></tr>`; }).join("") || '<tr><td colspan="7" class="muted">Nenhum contrato em execução. Quando uma oportunidade for para a etapa “Contratada”, ela aparece aqui.</td></tr>'}
    </tbody></table></div>`;
  applyWidths();
};

/* ---------------- Projetos e módulos ---------------- */
const projectFields = [
  { name: "name", label: "Nome do projeto", required: true },
  { name: "reference_value", label: "Valor de referência (R$)", type: "number", step: "0.01", min: 0 },
  { name: "description", label: "Descrição", type: "textarea", full: true },
  { name: "reference_note", label: "Nota sobre a referência", type: "textarea", full: true },
  { name: "drive_url", label: "Pasta do projeto no Google Drive (link)", type: "url", full: true, placeholder: "https://drive.google.com/drive/folders/..." },
];
const moduleFields = [
  { name: "code", label: "Código", required: true, placeholder: "ex.: M9" },
  { name: "name", label: "Nome", required: true },
  { name: "position", label: "Ordem", type: "number", min: 0 },
  { name: "summary", label: "Resumo", type: "textarea", full: true },
  { name: "prerequisite", label: "Pré-requisito", full: true },
];
views.projects = async () => {
  S.projects = await api("/api/projects");
  renderProjectFilter();
  const blocks = await Promise.all(S.projects.map(async p => {
    const [mods, docs] = await Promise.all([modulesFor(p.id), api(`/api/documents?project_id=${p.id}`)]);
    const pdocs = docs.filter(d => !d.opportunity_id);
    return `<div class="card">
      <div class="row between"><div><h2>${esc(p.name)} ${p.active ? "" : '<span class="pill">inativo</span>'}</h2>
        <p class="muted">${esc(p.description || "")}</p>
        ${p.reference_value ? `<p><b>Referência:</b> ${money(p.reference_value)} <span class="muted">${esc(p.reference_note || "")}</span></p>` : ""}</div>
        <div class="row">${p.drive_url ? `<a class="btn small" href="${esc(p.drive_url)}" target="_blank" rel="noopener noreferrer">Abrir pasta no Drive</a>` : ""}
        ${canEdit() ? `<button class="btn small ghost" data-action="new-doc" data-project="${p.id}">Adicionar documento</button>` : ""}
        ${isAdmin() ? `<button class="btn small ghost" data-action="edit-project" data-id="${p.id}">Editar projeto</button><button class="btn small" data-action="new-module" data-id="${p.id}">Novo módulo</button>` : ""}</div>
      </div>
      ${pdocs.length ? `<h3>Documentos do projeto</h3>${docList(pdocs)}` : `<p class="help">${p.drive_url ? "" : "Sem pasta do Drive definida. "}Nenhum documento do projeto ainda.</p>`}
      <div class="grid">${mods.map(m => `<article class="card module-card">
        <h3>${esc(m.code)} · ${esc(m.name)} ${m.active ? "" : '<span class="pill">inativo</span>'}</h3>
        <p>${esc(m.summary || "")}</p>
        ${m.prerequisite ? `<p class="help">Pré-requisito: ${esc(m.prerequisite)}</p>` : ""}
        <p class="help">Contratação independente; integração opcional.</p>
        ${isAdmin() ? `<button class="btn small ghost" data-action="edit-module" data-project="${p.id}" data-id="${m.id}">Editar</button>` : ""}
      </article>`).join("") || '<p class="muted">Sem módulos cadastrados.</p>'}</div></div>`;
  }));
  $("#view").innerHTML = `
    <div class="row between"><h2>Projetos da ${esc(BRAND.company)}</h2>${isAdmin() ? '<button class="btn" data-action="new-project">Novo projeto</button>' : ""}</div>
    ${blocks.join("") || '<p class="muted">Nenhum projeto.</p>'}`;
};

/* ---------------- Marcos e cobranças ---------------- */
async function oppOptions() {
  const opps = await api(`/api/opportunities?${pq()}`);
  return opps.map(o => [o.id, `${o.state} — ${o.name}`]);
}
S.trackOpp = "";
function trackHeader(title, opps, newAction) {
  return `<div class="card"><div class="row between"><h2>${title}</h2>
    <div class="row"><label>Oportunidade<select id="trackOpp"><option value="">Todas</option>${opps.map(([v, l]) => `<option value="${v}" ${String(v) === String(S.trackOpp) ? "selected" : ""}>${esc(l)}</option>`).join("")}</select></label>
    ${canEdit() ? `<button class="btn" data-action="${newAction}">Adicionar</button>` : ""}</div></div></div>`;
}
function bindTrackFilter() {
  $("#trackOpp").addEventListener("change", e => { S.trackOpp = e.target.value; render(); });
}
function dueClass(iso, done) {
  if (!iso || done) return "";
  const diff = new Date(iso) - new Date();
  if (diff < 0) return "danger";
  if (diff < 3 * 864e5) return "warn";
  return "";
}
async function milestoneFields() {
  return [
    { name: "opportunity_id", label: "Oportunidade", type: "select", numeric: true, required: true, options: await oppOptions() },
    { name: "title", label: "Marco", required: true, full: true, placeholder: "ex.: Definição dos módulos e critérios de aceite" },
    { name: "due_at", label: "Prazo", type: "date" },
    { name: "status", label: "Situação", type: "select", options: S.meta.milestone_statuses },
    { name: "owner_id", label: "Responsável", type: "select", numeric: true, options: [["", "não informado"], ...S.users.filter(u => u.active).map(u => [u.id, u.name])] },
    { name: "evidence", label: "Evidência", type: "textarea", full: true },
  ];
}
views.milestones = async () => {
  const opps = await oppOptions();
  const q = new URLSearchParams();
  if (S.projectId) q.set("project_id", S.projectId);
  if (S.trackOpp) q.set("opportunity_id", S.trackOpp);
  const rows = await api(`/api/milestones?${q}`);
  const oppLabel = Object.fromEntries(opps);
  S._milestones = rows;
  $("#view").innerHTML = trackHeader("Marcos", opps, "new-milestone") + `
    <div class="card table-wrap"><table><thead><tr><th>Marco</th><th>Oportunidade</th><th>Prazo</th><th>Situação</th><th>Responsável</th><th>Evidência</th><th></th></tr></thead>
    <tbody>${rows.map(m => {
      const done = ["concluido", "cancelado"].includes(m.status);
      return `<tr><td><b>${esc(m.title)}</b></td><td>${esc(oppLabel[m.opportunity_id] || "#" + m.opportunity_id)}</td>
      <td><span class="pill ${dueClass(m.due_at, done)}">${fmtDate(m.due_at)}</span></td><td>${esc(m.status)}</td>
      <td>${esc(userName(m.owner_id)) || '<span class="muted">—</span>'}</td><td>${esc(m.evidence || "")}</td>
      <td>${canEdit() ? `<div class="row"><button class="btn small ghost" data-action="edit-milestone" data-id="${m.id}">Editar</button><button class="btn small danger" data-action="del-milestone" data-id="${m.id}">Excluir</button></div>` : ""}</td></tr>`;
    }).join("") || '<tr><td colspan="7" class="muted">Nenhum marco. Marcos-modelo sugeridos: diagnóstico e escopo; módulos e critérios de aceite; validação de dados; pacote documental/jurídico; assinatura; ativação; homologação; aceite; início de operação.</td></tr>'}</tbody></table></div>`;
  bindTrackFilter();
};
async function chargeFields(opportunityId) {
  const ms = opportunityId ? await api(`/api/milestones?opportunity_id=${opportunityId}`) : [];
  return [
    { name: "opportunity_id", label: "Oportunidade", type: "select", numeric: true, required: true, options: await oppOptions() },
    { name: "description", label: "Descrição", required: true, full: true },
    { name: "kind", label: "Tipo", type: "select", options: S.meta.charge_kinds },
    { name: "amount", label: "Valor (R$)", type: "number", step: "0.01", min: 0 },
    { name: "due_at", label: "Vencimento", type: "date" },
    { name: "status", label: "Situação", type: "select", options: S.meta.charge_statuses },
    { name: "milestone_id", label: "Marco de aceite associado", type: "select", numeric: true, options: [["", "nenhum"], ...ms.map(m => [m.id, m.title])], help: opportunityId ? "" : "Salve e edite para associar a um marco da oportunidade." },
  ];
}
views.charges = async () => {
  const opps = await oppOptions();
  const q = new URLSearchParams();
  if (S.projectId) q.set("project_id", S.projectId);
  if (S.trackOpp) q.set("opportunity_id", S.trackOpp);
  const rows = await api(`/api/charges?${q}`);
  const oppLabel = Object.fromEntries(opps);
  S._charges = rows;
  $("#view").innerHTML = trackHeader("Cobranças", opps, "new-charge") + `
    <p class="help">Cobranças ficam em “rascunho” até haver contrato, cronograma, aceite, valor, responsável e vencimento confirmados.</p>
    <div class="card table-wrap"><table><thead><tr><th>Descrição</th><th>Oportunidade</th><th>Tipo</th><th>Valor</th><th>Vencimento</th><th>Situação</th><th></th></tr></thead>
    <tbody>${rows.map(c => {
      const done = ["pago", "cancelado"].includes(c.status);
      return `<tr><td><b>${esc(c.description)}</b></td><td>${esc(oppLabel[c.opportunity_id] || "#" + c.opportunity_id)}</td><td>${esc(c.kind)}</td>
      <td>${money(c.amount)}</td><td><span class="pill ${dueClass(c.due_at, done)}">${fmtDate(c.due_at)}</span></td><td>${esc(c.status)}</td>
      <td>${canEdit() ? `<div class="row"><button class="btn small ghost" data-action="edit-charge" data-id="${c.id}">Editar</button><button class="btn small danger" data-action="del-charge" data-id="${c.id}">Excluir</button></div>` : ""}</td></tr>`;
    }).join("") || '<tr><td colspan="7" class="muted">Nenhuma cobrança.</td></tr>'}</tbody></table></div>`;
  bindTrackFilter();
};

/* ---------------- Retornos (cobrança de retorno) ---------------- */
S.fuMine = false;
S.fuStatus = "pendente";
views.followups = async () => {
  const q = new URLSearchParams();
  if (S.fuMine || !canEdit()) q.set("mine", "true");
  if (S.fuStatus) q.set("status", S.fuStatus);
  const rows = await api(`/api/followups?${q}`);
  S._followups = rows;
  const statusOpt = [["pendente", "Pendentes"], ["respondido", "Respondidos"], ["cancelado", "Cancelados"], ["", "Todos"]]
    .map(([v, l]) => `<option value="${v}" ${v === S.fuStatus ? "selected" : ""}>${l}</option>`).join("");
  $("#view").innerHTML = `<div class="card"><div class="row between"><h2>Cobrança de retorno</h2>
      <div class="row">
        ${canEdit() ? `<label><span><input type="checkbox" id="fuMine" class="inline-check" ${S.fuMine ? "checked" : ""}> Só os meus</span></label>` : ""}
        <label>Situação<select id="fuStatus">${statusOpt}</select></label>
        ${canEdit() ? '<button class="btn" data-action="new-followup">Cobrar retorno</button>' : ""}
      </div></div>
      <p class="help">Peça um retorno a um colaborador com prazo. ${S.meta.email_configured ? "A pessoa recebe e-mail na hora e lembretes diários quando atrasa." : "E-mail ainda não configurado no servidor: o pedido aparece aqui e nos alertas."} A pessoa responde por aqui.</p></div>
    ${rows.map(f => {
      const cls = f.status === "respondido" ? "done" : (f.overdue ? "overdue" : "");
      const pill = f.status === "respondido" ? '<span class="pill ok">respondido</span>' : f.status === "cancelado" ? '<span class="pill">cancelado</span>' : (f.overdue ? '<span class="pill danger">atrasado</span>' : '<span class="pill warn">pendente</span>');
      const mine = S.user && f.assignee_id === S.user.id;
      return `<article class="card followup-card ${cls}"><div class="row between">
        <div>${pill} <b>${esc(f.assignee_name || "")}</b> <span class="muted">· pedido por ${esc(f.requested_by_name || "—")} · prazo ${fmtDate(f.due_at)}</span>
          ${f.opportunity_label ? `<div class="help">${esc(f.opportunity_label)}</div>` : ""}
          <p class="preview">${esc(f.request)}</p>
          ${f.response ? `<p><b>Resposta</b> <span class="help">${fmtDateTime(f.responded_at)}</span></p><p class="preview">${esc(f.response)}</p>` : ""}</div>
        <div class="row">
          ${f.status === "pendente" && (mine || canEdit()) ? `<button class="btn small" data-action="respond-followup" data-id="${f.id}">Responder</button>` : ""}
          ${f.status === "pendente" && canEdit() && S.meta.email_configured ? `<button class="btn small ghost" data-action="remind-followup" data-id="${f.id}">Enviar lembrete</button>` : ""}
          ${f.status === "pendente" && canEdit() ? `<button class="btn small ghost" data-action="edit-followup" data-id="${f.id}">Editar</button>` : ""}
          ${canEdit() ? `<button class="btn small danger" data-action="del-followup" data-id="${f.id}">Excluir</button>` : ""}
        </div></div></article>`;
    }).join("") || '<p class="muted card">Nenhuma cobrança de retorno aqui.</p>'}`;
  const mineBox = $("#fuMine");
  if (mineBox) mineBox.addEventListener("change", e => { S.fuMine = e.target.checked; render(); });
  $("#fuStatus").addEventListener("change", e => { S.fuStatus = e.target.value; render(); });
};
async function followupDialog(oppId) {
  const fields = [
    { name: "assignee_id", label: "Colaborador", type: "select", numeric: true, required: true, options: S.users.filter(u => u.active).map(u => [u.id, u.name]) },
    { name: "due_at", label: "Prazo para o retorno", type: "date", required: true },
    { name: "opportunity_id", label: "Oportunidade (opcional)", type: "select", numeric: true, options: [["", "nenhuma"], ...await oppOptions()] },
    { name: "request", label: "O que você precisa", type: "textarea", required: true, full: true, placeholder: "ex.: Atualizar a data da próxima reunião com o órgão e anexar a ata." },
    { name: "notify", label: "Avisar por e-mail agora", type: "checkbox", default: true, help: S.meta.email_configured ? "" : "E-mail não configurado: o aviso fica só no sistema." },
  ];
  openDialog("Cobrar retorno", fields, { opportunity_id: oppId || "", notify: true }, async v => {
    const r = await api("/api/followups", { method: "POST", body: v });
    toast(r.email_sent ? "Retorno cobrado e e-mail enviado." : "Retorno cobrado.");
    if ($("#sheet").open) refreshAfterChange(); else show("followups");
  }, "Cobrar");
}

/* ---------------- Comunicação: biblioteca de respostas e envios ---------------- */
views.comms = async () => {
  const [tpls, hist, opps] = await Promise.all([api("/api/templates"), api("/api/communications"), oppOptions()]);
  S._templates = tpls;
  S._comms = hist;
  const oppLabel = Object.fromEntries(opps);
  const ph = Object.keys(S.meta.placeholders || {}).map(k => `<code>{{${esc(k)}}}</code>`).join(" ");
  const tplCard = t => `<article class="card tpl-card"><div class="row between"><div>
      <h3>${esc(t.name)} ${t.active ? "" : '<span class="pill">inativo</span>'}</h3>
      <span class="pill ${t.audience === "cliente" ? "brand" : ""}">${esc(t.audience)}</span> <span class="muted">${esc(t.subject)}</span></div>
      <div class="row">${canEdit() && t.active ? `<button class="btn small" data-action="compose" data-tpl="${t.id}">Usar</button>` : ""}
      ${canEdit() ? `<button class="btn small ghost" data-action="edit-template" data-id="${t.id}">Editar</button><button class="btn small danger" data-action="del-template" data-id="${t.id}">Excluir</button>` : ""}</div></div></article>`;
  const statusCls = { enviado: "ok", falhou: "danger", agendado: "warn", rascunho: "", cancelado: "" };
  $("#view").innerHTML = `
    <div class="card"><div class="row between"><h2>Comunicação</h2>
      <div class="row">${canEdit() ? '<button class="btn ghost" data-action="new-template">Novo modelo</button><button class="btn" data-action="compose">Escrever e-mail</button>' : ""}</div></div>
      <p class="help">${S.meta.email_configured ? "E-mail configurado: envios saem na hora ou no horário agendado." : "E-mail ainda não configurado no servidor (SMTP): você pode montar rascunhos e agendar; o envio começa quando o administrador configurar."}
      Campos que o sistema preenche: ${ph}</p></div>
    <div class="grid charts">
      <div><h3>Modelos para colaboradores</h3>${tpls.filter(t => t.audience === "colaborador").map(tplCard).join("") || '<p class="muted">Nenhum.</p>'}</div>
      <div><h3>Modelos para clientes</h3>${tpls.filter(t => t.audience === "cliente").map(tplCard).join("") || '<p class="muted">Nenhum.</p>'}</div>
    </div>
    <div class="card table-wrap"><h3>Histórico de envios</h3><table><thead><tr><th>Quando</th><th>Situação</th><th>Assunto</th><th>Para</th><th>Oportunidade</th><th></th></tr></thead>
    <tbody>${hist.map(c => `<tr><td>${fmtDateTime(c.sent_at || c.send_at || c.created_at)}</td>
      <td><span class="pill ${statusCls[c.status] || ""}">${esc(c.status)}</span>${c.error ? `<div class="help">${esc(c.error.slice(0, 160))}</div>` : ""}</td>
      <td><b>${esc(c.subject)}</b> <span class="pill ${c.audience === "cliente" ? "brand" : ""}">${esc(c.audience)}</span></td>
      <td>${esc((c.recipients || []).join(", "))}</td><td>${esc(oppLabel[c.opportunity_id] || "—")}</td>
      <td><div class="row"><button class="btn small ghost" data-action="view-comm" data-id="${c.id}">Ver</button>
        ${canEdit() && ["rascunho", "agendado", "falhou"].includes(c.status) && S.meta.email_configured ? `<button class="btn small" data-action="send-comm" data-id="${c.id}">Enviar agora</button>` : ""}
        ${canEdit() && ["rascunho", "agendado"].includes(c.status) ? `<button class="btn small danger" data-action="cancel-comm" data-id="${c.id}">Cancelar</button>` : ""}</div></td></tr>`).join("") || '<tr><td colspan="6" class="muted">Nenhum envio ainda.</td></tr>'}</tbody></table></div>`;
};
const templateFields = () => [
  { name: "name", label: "Nome do modelo", required: true },
  { name: "audience", label: "Público", type: "select", options: S.meta.audiences },
  { name: "subject", label: "Assunto", required: true, full: true },
  { name: "body", label: "Texto", type: "textarea", required: true, full: true, cls: "tall",
    help: "Use os campos entre chaves duplas, ex.: {{contato}}, {{orgao}}, {{proxima_acao}}." },
  { name: "active", label: "Modelo ativo", type: "checkbox", default: true },
];
async function composeDialog({ oppId, tplId } = {}) {
  if (!S._templates) S._templates = await api("/api/templates");
  const opps = await oppOptions();
  const tpls = S._templates.filter(t => t.active);
  const now = new Date(Date.now() + 3600e3);
  const fields = [
    { name: "template_id", label: "Modelo", type: "select", numeric: true, options: [["", "sem modelo"], ...tpls.map(t => [t.id, `${t.audience}: ${t.name}`])] },
    { name: "opportunity_id", label: "Oportunidade", type: "select", numeric: true, options: [["", "nenhuma"], ...opps] },
    { name: "audience", label: "Público", type: "select", options: S.meta.audiences },
    { name: "recipient_user_ids", label: "Colaboradores", type: "checks", options: S.users.filter(u => u.active).map(u => [String(u.id), `${u.name} (${u.email})`]) },
    { name: "include_contact", label: "Enviar ao contato do cliente cadastrado na oportunidade", type: "checkbox", full: true },
    { name: "extra_emails", label: "Outros e-mails", type: "list", full: true, help: "Separe por ponto e vírgula." },
    { name: "subject", label: "Assunto", required: true, full: true },
    { name: "body", label: "Mensagem", type: "textarea", required: true, full: true, cls: "tall" },
    { name: "mode", label: "Quando", type: "select", options: [["agora", "Enviar agora"], ["agendar", "Agendar"], ["rascunho", "Salvar como rascunho"]], default: S.meta.email_configured ? "agora" : "rascunho" },
    { name: "send_at", label: "Data/hora do agendamento", type: "datetime-local", default: toDateTimeInput(now.toISOString()), help: "Usado só quando “Quando” = Agendar." },
  ];
  openDialog("Escrever e-mail", fields, { opportunity_id: oppId || "", template_id: tplId || "", audience: "colaborador" }, async v => {
    v.recipient_user_ids = (v.recipient_user_ids || []).map(Number);
    if (v.mode !== "agendar") v.send_at = null;
    const r = await api("/api/communications", { method: "POST", body: v });
    toast(r.status === "enviado" ? "E-mail enviado." : r.status === "falhou" ? `Falha no envio: ${r.error || ""}` : `Salvo como ${r.status}.`);
    if ($("#sheet").open || S.view === "comms") refreshAfterChange();
  }, "Confirmar");
  const form = $("#dialogForm");
  const fill = async () => {
    const tid = form.elements.template_id.value;
    if (!tid) return;
    const oid = form.elements.opportunity_id.value;
    const r = await api(`/api/templates/${tid}/render${oid ? `?opportunity_id=${oid}` : ""}`);
    form.elements.subject.value = r.subject;
    form.elements.body.value = r.body;
    form.elements.audience.value = r.audience;
    form.elements.include_contact.checked = r.audience === "cliente" && !!r.contact_email;
    if (r.audience === "colaborador" && r.owner_id) {
      const box = $(`input[name="recipient_user_ids"][value="${r.owner_id}"]`, form);
      if (box) box.checked = true;
    }
  };
  form.elements.template_id.addEventListener("change", () => fill().catch(e => toast(e.message)));
  form.elements.opportunity_id.addEventListener("change", () => fill().catch(e => toast(e.message)));
  if (tplId) fill().catch(e => toast(e.message));
}

/* ---------------- Alertas ---------------- */
const SEV = { atrasado: ["danger", "atrasado"], proximo: ["warn", "próximo"], sem_prazo: ["", "sem prazo"] };
views.alerts = async () => {
  const rows = await api("/api/alerts");
  const channels = [S.meta.email_configured ? "e-mail ligado (resumo por pessoa)" : "e-mail desligado", S.meta.whatsapp_configured ? "WhatsApp ligado para quem autorizou" : "WhatsApp desligado"];
  $("#view").innerHTML = `<div class="card"><div class="row between"><h2>Alertas</h2>${rows.some(a => !a.read_at) ? '<button class="btn small ghost" data-action="read-all">Marcar todos como lidos</button>' : ""}</div>
    <p class="help">Gerados automaticamente para marcos, cobranças, próximas ações e retornos vencendo em breve ou atrasados, e toda semana para itens sem prazo informado. Canais: ${esc(channels.join("; "))}.</p></div>
    ${rows.map(a => { const [cls, lab] = SEV[a.severity] || ["", a.severity]; return `<article class="card ${a.read_at ? "muted" : ""}"><div class="row between">
      <div><span class="pill ${cls}">${esc(lab)}</span> <b>${esc(a.title)}</b><p>${esc(a.body)}</p><span class="help">${fmtDateTime(a.created_at)}</span></div>
      ${a.read_at ? '<span class="help">lido</span>' : `<button class="btn small ghost" data-action="read-alert" data-id="${a.id}">Marcar como lido</button>`}
    </div></article>`; }).join("") || '<p class="muted">Sem alertas.</p>'}`;
  S._alerts = rows;
};

/* ---------------- Equipe ---------------- */
views.team = async () => {
  S.users = await api("/api/users");
  $("#view").innerHTML = `<div class="card"><div class="row between"><h2>Equipe</h2>
    ${isAdmin() ? '<button class="btn" data-action="new-user">Novo usuário</button>' : ""}</div>
    <p class="help">Perfis: <b>admin</b> gerencia equipe, projetos e auditoria; <b>editor</b> cria e altera oportunidades, marcos e cobranças; <b>viewer</b> apenas consulta.</p></div>
    <div class="card table-wrap"><table><thead><tr><th>Nome</th><th>E-mail</th><th>Perfil</th><th>Situação</th><th>WhatsApp</th><th></th></tr></thead>
    <tbody>${S.users.map(u => `<tr><td>${esc(u.name)}</td><td>${esc(u.email)}</td><td>${esc(u.role)}</td>
      <td>${u.active ? '<span class="pill ok">ativo</span>' : '<span class="pill">inativo</span>'}</td>
      <td>${u.whatsapp_opt_in ? "autorizado" : '<span class="muted">—</span>'}</td>
      <td>${isAdmin() ? `<button class="btn small ghost" data-action="edit-user" data-id="${u.id}">Editar</button>` : ""}</td></tr>`).join("")}</tbody></table></div>`;
};

/* ---------------- Auditoria ---------------- */
views.audit = async () => {
  const rows = await api("/api/audit?limit=300");
  $("#view").innerHTML = `<div class="card"><h2>Auditoria</h2><p class="help">Últimas 300 alterações do espaço de trabalho.</p></div>
    <div class="card table-wrap full-cols"><table><thead><tr><th>Quando</th><th>Quem</th><th>Ação</th><th>Registro</th><th>Detalhes</th></tr></thead>
    <tbody>${rows.map(r => `<tr><td>${fmtDateTime(r.created_at)}</td><td>${esc(r.user_name || "")}</td><td>${esc(r.action)}</td>
      <td>${esc(r.entity)} #${r.entity_id}</td><td><code>${esc(JSON.stringify(r.details)).slice(0, 400)}</code></td></tr>`).join("")}</tbody></table></div>`;
};

/* ---------------- Minha conta ---------------- */
views.account = async () => {
  const me = await api("/api/auth/me");
  $("#view").innerHTML = `<div class="grid">
    <div class="card"><h2>Perfil</h2><form id="profileForm" class="stack">
      <label>Nome<input name="full_name" value="${esc(me.name)}" required></label>
      <label>Telefone para WhatsApp<input name="whatsapp_phone" value="${esc(me.whatsapp_phone || "")}" placeholder="+55 62 90000-0000"></label>
      <label><span><input type="checkbox" name="whatsapp_opt_in" ${me.whatsapp_opt_in ? "checked" : ""} class="inline-check"> Autorizo receber alertas do CRM por WhatsApp</span>
        <span class="help">Você pode retirar a autorização a qualquer momento. Sem configuração do administrador, nada é enviado.</span></label>
      <label><span><input type="checkbox" name="email_alerts" ${me.email_alerts ? "checked" : ""} class="inline-check"> Receber alertas de prazo por e-mail (${esc(me.email)})</span>
        <span class="help">${S.meta.email_configured ? "Você recebe um resumo por e-mail quando surgem alertas para você." : "O envio de e-mail ainda não foi configurado no servidor."}</span></label>
      <button class="btn">Salvar perfil</button></form></div>
    <div class="card"><h2>Trocar senha</h2><form id="passwordForm" class="stack">
      <label>Senha atual<input name="current_password" type="password" autocomplete="current-password" required></label>
      <label>Nova senha (12+ caracteres)<input name="new_password" type="password" minlength="12" autocomplete="new-password" required></label>
      <button class="btn">Trocar senha</button></form></div></div>`;
  $("#profileForm").addEventListener("submit", async e => {
    e.preventDefault();
    const f = e.target;
    try {
      await api("/api/auth/me", { method: "PATCH", body: { full_name: f.full_name.value, whatsapp_phone: f.whatsapp_phone.value || null, whatsapp_opt_in: f.whatsapp_opt_in.checked, email_alerts: f.email_alerts.checked } });
      toast("Perfil salvo.");
    } catch (err) { toast(err.message); }
  });
  $("#passwordForm").addEventListener("submit", async e => {
    e.preventDefault();
    try { await api("/api/auth/password", { method: "POST", body: Object.fromEntries(new FormData(e.target)) }); e.target.reset(); toast("Senha alterada."); }
    catch (err) { toast(err.message); }
  });
};

/* ---------------- Ações (delegação de eventos) ---------------- */
const actions = {
  async logout() { try { await api("/api/auth/logout", { method: "POST" }); } catch (_) { /* ignora */ } showLogin(); },
  "close-dialog"() { $("#dialog").close(); },
  "goto-map"() { S.mapSel = null; show("map"); },
  "map-mode"(el) { S.mapMode = el.dataset.mode; render(); },
  "map-state"(el) { S.mapSel = el.dataset.uf; if (S.view !== "map") show("map"); else render(); },
  "map-clear"() { S.mapSel = null; render(); },
  async "new-opp-uf"(el) { await editOpportunity(null, { state: el.dataset.uf }); },
  "toggle-theme"() { setTheme(document.documentElement.getAttribute("data-theme") === "dark" ? "light" : "dark"); },
  "dl-filter"(el) {
    S.dlFilter = el.dataset.k;
    $("#deadlines").innerHTML = deadlinesTable(S._dash);
  },
  async "read-all"() {
    await Promise.all(S._alerts.filter(a => !a.read_at).map(a => api(`/api/alerts/${a.id}/read`, { method: "POST" })));
    render(); refreshBadge();
  },
  "new-followup"(el) { return followupDialog(el.dataset.opp); },
  "respond-followup"(el) {
    const f = S._followups.find(x => String(x.id) === el.dataset.id);
    openDialog("Responder retorno", [{ name: "response", label: "Sua resposta", type: "textarea", required: true, full: true, help: f.request }], null, async v => {
      await api(`/api/followups/${f.id}/respond`, { method: "POST", body: v }); toast("Resposta registrada."); render(); refreshBadge();
    }, "Responder");
  },
  async "remind-followup"(el) { await api(`/api/followups/${el.dataset.id}/remind`, { method: "POST" }); toast("Lembrete enviado por e-mail."); },
  "edit-followup"(el) {
    const f = S._followups.find(x => String(x.id) === el.dataset.id);
    const fields = [
      { name: "assignee_id", label: "Colaborador", type: "select", numeric: true, required: true, options: S.users.filter(u => u.active).map(u => [u.id, u.name]) },
      { name: "due_at", label: "Prazo", type: "date", required: true },
      { name: "status", label: "Situação", type: "select", options: [["pendente", "pendente"], ["cancelado", "cancelado"]] },
      { name: "request", label: "Pedido", type: "textarea", required: true, full: true },
    ];
    openDialog("Editar cobrança de retorno", fields, f, async v => { await api(`/api/followups/${f.id}`, { method: "PATCH", body: v }); toast("Atualizado."); render(); });
  },
  async "del-followup"(el) {
    if (!confirm("Excluir esta cobrança de retorno?")) return;
    await api(`/api/followups/${el.dataset.id}`, { method: "DELETE" }); render(); refreshBadge();
  },
  compose(el) { return composeDialog({ oppId: el.dataset.opp, tplId: el.dataset.tpl }); },
  "new-template"() {
    openDialog("Novo modelo", templateFields(), { audience: "colaborador", active: true }, async v => { await api("/api/templates", { method: "POST", body: v }); toast("Modelo criado."); render(); });
  },
  "edit-template"(el) {
    const t = S._templates.find(x => String(x.id) === el.dataset.id);
    openDialog(`Editar ${t.name}`, templateFields(), t, async v => { await api(`/api/templates/${t.id}`, { method: "PATCH", body: v }); toast("Modelo salvo."); render(); });
  },
  async "del-template"(el) {
    if (!confirm("Excluir este modelo?")) return;
    await api(`/api/templates/${el.dataset.id}`, { method: "DELETE" }); render();
  },
  "view-comm"(el) {
    const c = S._comms.find(x => String(x.id) === el.dataset.id);
    openDialog(c.subject, [{ name: "body", label: `Para: ${(c.recipients || []).join(", ")}`, type: "textarea", full: true, cls: "tall" }], c, async () => {}, "Fechar");
  },
  async "send-comm"(el) {
    const r = await api(`/api/communications/${el.dataset.id}/send`, { method: "POST" });
    toast(r.status === "enviado" ? "E-mail enviado." : `Falha: ${r.error || ""}`); render();
  },
  async "cancel-comm"(el) {
    if (!confirm("Cancelar este envio?")) return;
    await api(`/api/communications/${el.dataset.id}/cancel`, { method: "POST" }); render();
  },

  "new-opp"() { return editOpportunity(null); },
  async "open-opp"(el) { return openSheet(el.dataset.id); },
  async "edit-opp"(el) { const o = await api(`/api/opportunities/${el.dataset.id}`); return editOpportunity(o); },
  "sheet-tab"(el) { S.sheetTab = el.dataset.tab; renderSheet(); },
  "close-sheet"() { $("#sheet").close(); },
  "new-doc"(el) { return docDialog({ project_id: el.dataset.project, opportunity_id: el.dataset.opp }); },
  async "del-doc"(el) {
    if (!confirm("Remover este link? O arquivo no Drive não é apagado.")) return;
    await api(`/api/documents/${el.dataset.id}`, { method: "DELETE" }); toast("Link removido."); refreshAfterChange();
  },
  "new-account"(el) { return accountDialog(el.dataset.opp); },
  "edit-account"(el) { return accountDialog(null, S._sheet.accounts.find(a => String(a.id) === el.dataset.id)); },
  async "del-account"(el) {
    if (!confirm("Excluir este lançamento?")) return;
    await api(`/api/accounts/${el.dataset.id}`, { method: "DELETE" }); refreshAfterChange();
  },
  async "sheet-milestone"(el) {
    const fields = (await milestoneFields()).filter(f => f.name !== "opportunity_id");
    openDialog("Nova entrega / marco", fields, null, async v => { await api("/api/milestones", { method: "POST", body: { ...v, opportunity_id: Number(el.dataset.opp) } }); toast("Marco criado."); refreshAfterChange(); });
  },
  async "del-opp"(el) {
    if (!confirm("Excluir esta oportunidade? O histórico fica preservado na auditoria.")) return;
    await api(`/api/opportunities/${el.dataset.id}`, { method: "DELETE" }); toast("Oportunidade excluída."); render();
  },
  async "new-milestone"() {
    const fields = await milestoneFields();
    openDialog("Novo marco", fields, { opportunity_id: S.trackOpp || undefined }, async v => { await api("/api/milestones", { method: "POST", body: v }); toast("Marco criado."); render(); });
  },
  async "edit-milestone"(el) {
    const m = S._milestones.find(x => String(x.id) === el.dataset.id);
    const fields = (await milestoneFields()).filter(f => f.name !== "opportunity_id");
    openDialog("Editar marco", fields, m, async v => { await api(`/api/milestones/${m.id}`, { method: "PATCH", body: v }); toast("Marco atualizado."); render(); });
  },
  async "del-milestone"(el) {
    if (!confirm("Excluir este marco?")) return;
    await api(`/api/milestones/${el.dataset.id}`, { method: "DELETE" }); render();
  },
  async "new-charge"() {
    const fields = await chargeFields(S.trackOpp);
    openDialog("Nova cobrança", fields, { opportunity_id: S.trackOpp || undefined }, async v => { await api("/api/charges", { method: "POST", body: v }); toast("Cobrança criada."); render(); });
  },
  async "edit-charge"(el) {
    const c = S._charges.find(x => String(x.id) === el.dataset.id);
    const fields = (await chargeFields(c.opportunity_id)).filter(f => f.name !== "opportunity_id");
    openDialog("Editar cobrança", fields, c, async v => { await api(`/api/charges/${c.id}`, { method: "PATCH", body: v }); toast("Cobrança atualizada."); render(); });
  },
  async "del-charge"(el) {
    if (!confirm("Excluir esta cobrança?")) return;
    await api(`/api/charges/${el.dataset.id}`, { method: "DELETE" }); render();
  },
  async "read-alert"(el) { await api(`/api/alerts/${el.dataset.id}/read`, { method: "POST" }); render(); refreshBadge(); },
  "new-project"() {
    openDialog("Novo projeto", projectFields, null, async v => { await api("/api/projects", { method: "POST", body: v }); toast("Projeto criado."); render(); });
  },
  "edit-project"(el) {
    const p = S.projects.find(x => String(x.id) === el.dataset.id);
    const fields = [...projectFields, { name: "active", label: "Projeto ativo", type: "checkbox" }];
    openDialog(`Editar ${p.name}`, fields, p, async v => { await api(`/api/projects/${p.id}`, { method: "PATCH", body: v }); toast("Projeto salvo."); render(); });
  },
  "new-module"(el) {
    openDialog("Novo módulo", moduleFields, { position: 0 }, async v => { await api(`/api/projects/${el.dataset.id}/modules`, { method: "POST", body: v }); toast("Módulo criado."); render(); });
  },
  async "edit-module"(el) {
    const mods = await modulesFor(el.dataset.project);
    const m = mods.find(x => String(x.id) === el.dataset.id);
    const fields = [...moduleFields.filter(f => f.name !== "code"), { name: "active", label: "Módulo ativo", type: "checkbox" }];
    openDialog(`Editar ${m.code}`, fields, m, async v => { await api(`/api/projects/${el.dataset.project}/modules/${m.id}`, { method: "PATCH", body: v }); toast("Módulo salvo."); render(); });
  },
  "new-user"() {
    const fields = [
      { name: "full_name", label: "Nome", required: true },
      { name: "email", label: "E-mail", type: "email", required: true },
      { name: "password", label: "Senha inicial (12+ caracteres)", type: "password", minlength: 12, required: true, help: "Peça para a pessoa trocar no primeiro acesso." },
      { name: "role", label: "Perfil", type: "select", options: S.meta.roles, default: "editor" },
    ];
    openDialog("Novo usuário", fields, null, async v => { await api("/api/users", { method: "POST", body: v }); toast("Usuário criado."); S.users = await api("/api/users"); render(); });
  },
  "edit-user"(el) {
    const u = S.users.find(x => String(x.id) === el.dataset.id);
    const fields = [
      { name: "full_name", label: "Nome", required: true },
      { name: "role", label: "Perfil", type: "select", options: S.meta.roles },
      { name: "active", label: "Usuário ativo", type: "checkbox" },
      { name: "password", label: "Redefinir senha (opcional)", type: "password", minlength: 12, skipEmpty: true },
    ];
    openDialog(`Editar ${u.name}`, fields, { ...u, full_name: u.name }, async v => { await api(`/api/users/${u.id}`, { method: "PATCH", body: v }); toast("Usuário salvo."); S.users = await api("/api/users"); render(); });
  },
};

document.addEventListener("click", async e => {
  const nav = e.target.closest("#nav button[data-view]");
  if (nav) { show(nav.dataset.view); return; }
  const el = e.target.closest("[data-action]");
  if (!el || !actions[el.dataset.action]) return;
  if (el.tagName === "BUTTON" && el.closest("tr")) e.stopPropagation();
  e.preventDefault();
  try { await actions[el.dataset.action](el); } catch (err) { toast(err.message); }
}, true);

document.addEventListener("DOMContentLoaded", async () => {
  renderBrand();
  updateThemeButton();
  $("#dialogForm").addEventListener("submit", async e => {
    e.preventDefault();
    if (!dialogHandler) return;
    const btn = $("#dialogSubmit");
    btn.disabled = true;
    try { await dialogHandler(e.target); $("#dialog").close(); }
    catch (err) { $("#dialogError").textContent = err.message; }
    finally { btn.disabled = false; }
  });
  $("#projectFilter").addEventListener("change", e => { S.projectId = e.target.value; S.trackOpp = ""; show(S.view); });
  $("#loginForm").addEventListener("submit", async e => {
    e.preventDefault();
    $("#loginError").textContent = "";
    try { await enter(await api("/api/auth/login", { method: "POST", body: Object.fromEntries(new FormData(e.target)) })); e.target.reset(); }
    catch (err) { $("#loginError").textContent = err.message; }
  });
  try { await enter(await api("/api/auth/me")); } catch (_) { showLogin(); }
});
