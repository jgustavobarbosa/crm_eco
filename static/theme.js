/* Aplica o tema antes de desenhar a página (evita "piscar" claro ao abrir no escuro). */
(function () {
  var saved = null;
  try { saved = localStorage.getItem("crm-theme"); } catch (e) { /* sem armazenamento */ }
  var dark = saved ? saved === "dark" : window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches;
  document.documentElement.setAttribute("data-theme", dark ? "dark" : "light");
})();
