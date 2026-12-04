function openDrawer() {
  document.getElementById("sideDrawer") && document.getElementById("sideDrawer").classList.add("open");
  document.getElementById("drawerOverlay") && document.getElementById("drawerOverlay").classList.add("show");
}
function closeDrawer() {
  document.getElementById("sideDrawer") && document.getElementById("sideDrawer").classList.remove("open");
  document.getElementById("drawerOverlay") && document.getElementById("drawerOverlay").classList.remove("show");
}
function requireAuth() {
  if (!localStorage.getItem("reccord_token")) {
    window.location.href = "/pages/login.html";
    return false;
  }
  return true;
}
function getDisplayName() {
  const t = localStorage.getItem("reccord_account_type") || "";
  const u = JSON.parse(localStorage.getItem("reccord_user") || "null");
  const o = JSON.parse(localStorage.getItem("reccord_organisation") || "null");
  if (t === "organisation" && o) return o.display_name || o.business_name || "Organisation";
  if (u) return u.name || u.username || "User";
  return "User";
}
function logout() {
  if (typeof clearSession === "function") clearSession();
  else localStorage.clear();
  window.location.href = "/pages/landing.html";
}

/* === ACCOUNT THEME LOADER (phase 1) === */
var RECCORD_ACCOUNT_TYPES = ["regular", "organisation", "worker", "host", "voter"];

function setAccountTheme(type) {
  if (RECCORD_ACCOUNT_TYPES.indexOf(type) === -1) return null;
  document.documentElement.setAttribute("data-account", type);
  return type;
}

// Priority: page's own <body data-account> (signup/login), then stored session type.
(function applyStoredAccountTheme() {
  function run() {
    var explicit = document.body && document.body.getAttribute("data-account");
    var stored = localStorage.getItem("reccord_account_type");
    setAccountTheme(explicit || stored || "");
  }
  if (document.body) run();
  else document.addEventListener("DOMContentLoaded", run);
})();
