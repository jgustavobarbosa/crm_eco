"use strict";
/* CRM ECOIA — interface sem dependências externas. */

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
  if (f.type === "textarea") return `<label class="${cls}">${esc(f.label)}<textarea name="${f.name}" ${req}>${esc(v)}</textarea>${help}</label>`;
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
    const a = await api("/api/alerts?unread=true");
    const b = $("#alertBadge");
    b.textContent = a.length;
    b.classList.toggle("hidden", a.length === 0);
  } catch (_) { /* silencioso */ }
}
const views = {};
async function render() { await views[S.view](); }
const pq = () => (S.projectId ? `project_id=${S.projectId}` : "");

/* ---------------- Painel ---------------- */
function bars(obj, fmt) {
  const entries = Object.entries(obj);
  if (!entries.length) return '<p class="muted">Sem dados.</p>';
  const max = Math.max(...entries.map(([, v]) => Number(v)), 1);
  return `<div class="bars">${entries.map(([k, v]) => `
    <div class="bar-row"><span>${esc(k)}</span>
      <div class="bar-track"><div class="bar-fill" data-w="${(Number(v) / max) * 100}"></div></div>
      <b>${esc(fmt(v))}</b></div>`).join("")}</div>`;
}
views.dashboard = async () => {
  const d = await api(`/api/dashboard?${pq()}`);
  const proj = S.projects.find(p => String(p.id) === String(S.projectId));
  const barsHtml = bars;
  $("#view").innerHTML = `
    <div class="grid">
      <div class="card kpi"><span>Oportunidades</span><b>${d.opportunities}</b></div>
      <div class="card kpi"><span>Soma dos valores informados</span><b>${money(d.pipeline_value_informed)}</b><span>${d.opportunities_without_amount} sem valor</span></div>
      <div class="card kpi"><span>Marcos atrasados</span><b>${d.overdue_milestones}</b></div>
      <div class="card kpi"><span>Cobranças em aberto</span><b>${d.open_charges}</b></div>
      <div class="card kpi"><span>Alertas não lidos</span><b>${d.unread_alerts}</b></div>
    </div>
    ${proj && proj.reference_value ? `<div class="card"><b>Referência do projeto ${esc(proj.name)}:</b> ${money(proj.reference_value)} <span class="muted">${esc(proj.reference_note || "")}</span></div>` : ""}
    <div class="grid charts">
      <div class="card"><h3>Valor informado por estado</h3>${barsHtml(d.value_by_state, moneyText)}</div>
      <div class="card"><h3>Oportunidades por etapa</h3>${barsHtml(d.by_stage, v => v)}</div>
      <div class="card"><h3>Situação de validação</h3>${barsHtml(d.by_validation, v => v)}</div>
      <div class="card"><h3>Módulos candidatos</h3>${barsHtml(d.module_demand, v => v)}</div>
    </div>
    <p class="help">A soma é aritmética sobre valores declarados; não representa receita contratada.</p>`;
  // A CSP bloqueia atributos style; a largura das barras é aplicada via JS.
  $$("[data-w]").forEach(el => { el.style.width = el.dataset.w + "%"; });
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
    { name: "state", label: "UF / Estado", required: true, placeholder: "ex.: GO" },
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
    { name: "next_action", label: "Próxima ação", full: true },
    { name: "next_action_at", label: "Data da próxima ação", type: "date" },
    { name: "source", label: "Fonte do dado" },
    { name: "notes", label: "Notas", type: "textarea", full: true, help: "Sem dados clínicos." },
  ];
}
async function editOpportunity(o) {
  const projectId = o ? o.project_id : (S.projectId ? Number(S.projectId) : (S.projects[0] || {}).id);
  if (!projectId) { toast("Cadastre um projeto antes."); return; }
  const fields = await oppFields(projectId);
  openDialog(o ? `Oportunidade #${o.id}` : "Nova oportunidade", fields, o || { project_id: projectId }, async v => {
    if (o) await api(`/api/opportunities/${o.id}`, { method: "PATCH", body: v });
    else await api("/api/opportunities", { method: "POST", body: v });
    toast("Oportunidade salva.");
    render();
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
        <td><b>${esc(r.state)}</b></td><td>${esc(r.name)}</td><td>${esc(r.stage)}</td><td>${money(r.amount)}</td>
        <td>${r.duration_months ? r.duration_months + " meses" : '<span class="muted">—</span>'}</td>
        <td>${esc(projectName(r.project_id))}</td>
        <td>${(r.modules || []).map(m => `<span class="pill">${esc(m)}</span>`).join("") || '<span class="muted">—</span>'}</td>
        <td><span class="pill ${r.validation_status === "validado" ? "ok" : "warn"}">${esc(r.validation_status)}</span></td>
        <td>${esc(userName(r.owner_id)) || '<span class="muted">não informado</span>'}</td>
        <td>${canEdit() ? `<button class="btn small danger" data-action="del-opp" data-id="${r.id}">Excluir</button>` : ""}</td>
      </tr>`).join("") || '<tr><td colspan="10" class="muted">Nenhuma oportunidade encontrada.</td></tr>'}</tbody>
    </table></div>`;
  const form = $("#oppFilters");
  form.addEventListener("change", () => { Object.assign(S.oppFilters, Object.fromEntries(new FormData(form))); render(); });
  form.addEventListener("submit", e => { e.preventDefault(); Object.assign(S.oppFilters, Object.fromEntries(new FormData(form))); render(); });
  S._oppRows = rows;
};

/* ---------------- Projetos e módulos ---------------- */
const projectFields = [
  { name: "name", label: "Nome do projeto", required: true },
  { name: "reference_value", label: "Valor de referência (R$)", type: "number", step: "0.01", min: 0 },
  { name: "description", label: "Descrição", type: "textarea", full: true },
  { name: "reference_note", label: "Nota sobre a referência", type: "textarea", full: true },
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
    const mods = await modulesFor(p.id);
    return `<div class="card">
      <div class="row between"><div><h2>${esc(p.name)} ${p.active ? "" : '<span class="pill">inativo</span>'}</h2>
        <p class="muted">${esc(p.description || "")}</p>
        ${p.reference_value ? `<p><b>Referência:</b> ${money(p.reference_value)} <span class="muted">${esc(p.reference_note || "")}</span></p>` : ""}</div>
        ${isAdmin() ? `<div class="row"><button class="btn small ghost" data-action="edit-project" data-id="${p.id}">Editar projeto</button><button class="btn small" data-action="new-module" data-id="${p.id}">Novo módulo</button></div>` : ""}
      </div>
      <div class="grid">${mods.map(m => `<article class="card module-card">
        <h3>${esc(m.code)} · ${esc(m.name)} ${m.active ? "" : '<span class="pill">inativo</span>'}</h3>
        <p>${esc(m.summary || "")}</p>
        ${m.prerequisite ? `<p class="help">Pré-requisito: ${esc(m.prerequisite)}</p>` : ""}
        <p class="help">Contratação independente; integração opcional.</p>
        ${isAdmin() ? `<button class="btn small ghost" data-action="edit-module" data-project="${p.id}" data-id="${m.id}">Editar</button>` : ""}
      </article>`).join("") || '<p class="muted">Sem módulos cadastrados.</p>'}</div></div>`;
  }));
  $("#view").innerHTML = `
    <div class="row between"><h2>Projetos da ECOIA</h2>${isAdmin() ? '<button class="btn" data-action="new-project">Novo projeto</button>' : ""}</div>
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

/* ---------------- Alertas ---------------- */
views.alerts = async () => {
  const rows = await api("/api/alerts");
  $("#view").innerHTML = `<div class="card"><h2>Alertas internos</h2>
    <p class="help">Gerados pelo worker para marcos, cobranças e próximas ações vencendo em breve ou atrasados. ${S.meta.whatsapp_configured ? "WhatsApp configurado: quem deu consentimento também recebe." : "WhatsApp desligado: nenhuma mensagem externa é enviada."}</p></div>
    ${rows.map(a => `<article class="card ${a.read_at ? "muted" : ""}"><div class="row between">
      <div><span class="pill ${a.severity === "atrasado" ? "danger" : "warn"}">${esc(a.severity)}</span> <b>${esc(a.title)}</b><p>${esc(a.body)}</p><span class="help">${fmtDateTime(a.created_at)}</span></div>
      ${a.read_at ? '<span class="help">lido</span>' : `<button class="btn small ghost" data-action="read-alert" data-id="${a.id}">Marcar como lido</button>`}
    </div></article>`).join("") || '<p class="muted">Sem alertas.</p>'}`;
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
      <button class="btn">Salvar perfil</button></form></div>
    <div class="card"><h2>Trocar senha</h2><form id="passwordForm" class="stack">
      <label>Senha atual<input name="current_password" type="password" autocomplete="current-password" required></label>
      <label>Nova senha (12+ caracteres)<input name="new_password" type="password" minlength="12" autocomplete="new-password" required></label>
      <button class="btn">Trocar senha</button></form></div></div>`;
  $("#profileForm").addEventListener("submit", async e => {
    e.preventDefault();
    const f = e.target;
    try {
      await api("/api/auth/me", { method: "PATCH", body: { full_name: f.full_name.value, whatsapp_phone: f.whatsapp_phone.value || null, whatsapp_opt_in: f.whatsapp_opt_in.checked } });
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
  "new-opp"() { return editOpportunity(null); },
  async "open-opp"(el) { const o = await api(`/api/opportunities/${el.dataset.id}`); return editOpportunity(o); },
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
