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

/* === DRAWER BY ACCOUNT KIND (M4a) === */
var DRAWER_LINKS = {
  regular: [
    ["/pages/dashboard.html", "Dashboard"],
    ["/pages/grid.html", "My grid"],
    ["/pages/polls.html", "Polls and surveys"],
    ["/pages/polls.html", "Polls and surveys"],
    ["/pages/lookup.html", "Lookup"],
    ["/pages/records.html", "Records"],
    ["/pages/profile.html", "Profile"]
  ],
  organisation: [
    ["/pages/dashboard.html", "Dashboard"],
    ["/pages/grid.html", "Organisation grid"],
    ["/pages/polls.html", "Polls and surveys"],
    ["/pages/polls.html", "Polls and surveys"],
    ["/pages/workers.html", "Workers"],
    ["/pages/roles.html", "Roles"],
    ["/pages/lookup.html", "Lookup"],
    ["/pages/records.html", "Records"],
    ["/pages/profile.html", "Profile"]
  ],
  worker: [
    ["/pages/dashboard.html", "Dashboard"],
    ["/pages/commit.html", "Commit"],
    ["/pages/grid.html", "Organisation grid"],
    ["/pages/polls.html", "Polls and surveys"],
    ["/pages/polls.html", "Polls and surveys"],
    ["/pages/lookup.html", "Lookup"],
    ["/pages/profile.html", "Profile"]
  ],
  host: [
    ["/pages/e-voting/host-dashboard.html", "Dashboard"]
  ]
};

function renderDrawerFor(type) {
  var drawer = document.getElementById("sideDrawer");
  if (!drawer) return;
  var links = DRAWER_LINKS[type] || DRAWER_LINKS.regular;
  drawer.innerHTML = "";
  links.forEach(function (pair) {
    var a = document.createElement("a");
    a.href = pair[0];
    a.textContent = pair[1];
    drawer.appendChild(a);
  });
  var out = document.createElement("a");
  out.href = "#";
  out.style.color = "#fecaca";
  out.textContent = "Logout";
  out.onclick = function (e) { e.preventDefault(); logout(); };
  drawer.appendChild(out);
}

/* === BRAND IN HEADER === */
document.addEventListener("DOMContentLoaded", function () {
  document.querySelectorAll(".app-header").forEach(function (h) {
    if (h.querySelector(".brand")) return;
    var a = document.createElement("a");
    a.href = "/pages/dashboard.html";
    a.className = "brand";
    a.style.display = "inline-flex";
    a.style.alignItems = "center";
    var img = document.createElement("img");
    img.src = "/assets/logo.svg";
    img.alt = "RECCORD DB";
    img.height = 34;
    a.appendChild(img);
    var word = document.createElement("span");
    word.className = "brand-text";
    word.textContent = "RECCORD DB";
    a.appendChild(word);
    h.insertBefore(a, h.firstChild);
  });
});

/* === WHO IS SIGNED IN (ux pass) === */
var ORG_TYPE_LABELS = {
  school: "School", records: "Records office", association: "Association",
  merchant: "Merchant or shop", eatery: "Eatery or restaurant", filling_station: "Filling station",
  hotel: "Hotel", other: "Other"
};
function whoLabel() {
  var kind = localStorage.getItem("reccord_account_type") || "";
  var worker = JSON.parse(localStorage.getItem("reccord_worker") || "null") || {};
  if (kind === "organisation") {
    var t = ORG_TYPE_LABELS[localStorage.getItem("reccord_org_type") || ""] || "Type not set";
    return "Organisation · " + t;
  }
  if (kind === "worker") return "Worker · " + (worker.role || "role not set");
  if (kind === "host") return "Election host";
  if (kind === "regular") return "Regular user";
  return "";
}
document.addEventListener("DOMContentLoaded", function () {
  var drawer = document.getElementById("sideDrawer");
  var label = whoLabel();
  if (!drawer || !label || drawer.querySelector(".drawer-who")) return;
  var who = document.createElement("div");
  who.className = "drawer-who";
  who.textContent = label;
  drawer.insertBefore(who, drawer.firstChild);
});
