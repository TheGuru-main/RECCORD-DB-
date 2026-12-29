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
    ["/pages/notifications.html", "Notifications"],
    ["/pages/lookup.html", "Lookup"],
    ["/pages/records.html", "Records"],
    ["/pages/profile.html", "Profile"]
  ],
  organisation: [
    ["/pages/dashboard.html", "Dashboard"],
    ["/pages/grid.html", "Organisation grid"],
    ["/pages/notifications.html", "Notifications"],
    ["/pages/lookup.html", "Lookup"],
    ["/pages/records.html", "Records"],
    ["/pages/profile.html", "Profile"]
  ],
  worker: [
    ["/pages/dashboard.html", "Dashboard"],
    ["/pages/commit.html", "Commit"],
    ["/pages/grid.html", "Organisation grid"],
    ["/pages/notifications.html", "Notifications"],
    ["/pages/lookup.html", "Lookup"],
    ["/pages/profile.html", "Profile"]
  ],
  host: [
    ["/pages/e-voting/host-dashboard.html", "Dashboard"],
    ["/pages/notifications.html", "Notifications"]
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

/* === BELL, UNREAD COUNT AND BEEP (notifications) === */
(function () {
  var lastCount = null;
  var audioCtx = null;
  function beep() {
    try {
      audioCtx = audioCtx || new (window.AudioContext || window.webkitAudioContext)();
      var o = audioCtx.createOscillator();
      var g = audioCtx.createGain();
      o.type = "sine";
      o.frequency.value = 880;
      g.gain.value = 0.08;
      o.connect(g);
      g.connect(audioCtx.destination);
      o.start();
      o.stop(audioCtx.currentTime + 0.18);
    } catch (e) { /* no audio yet: the browser needs a tap first */ }
    if (navigator.vibrate) navigator.vibrate([80, 40, 80]);
  }
  function paintBadge(n) {
    var b = document.getElementById("bellBadge");
    if (!b) return;
    b.textContent = n > 9 ? "9+" : String(n);
    b.style.display = n > 0 ? "inline-flex" : "none";
  }
  async function poll() {
    if (!localStorage.getItem("reccord_token") || typeof api !== "function") return;
    try {
      var data = await api("/notifications/unread-count");
      if (lastCount !== null && data.unread > lastCount) beep();
      lastCount = data.unread;
      paintBadge(data.unread);
    } catch (e) { /* keep the last count on a weak connection */ }
  }
  document.addEventListener("DOMContentLoaded", function () {
    document.querySelectorAll(".app-header").forEach(function (h) {
      if (h.querySelector(".bell-btn")) return;
      var bell = document.createElement("a");
      bell.href = "/pages/notifications.html";
      bell.className = "bell-btn";
      bell.setAttribute("aria-label", "Notifications");
      bell.innerHTML = '<span class="bell-glyph">🔔</span><span class="bell-badge" id="bellBadge" style="display:none"></span>';
      h.appendChild(bell);
    });
    poll();
    setInterval(poll, 30000);
  });
})();

/* === APP CHROME: bottom nav and back button on app screens === */
(function () {
  var page = location.pathname;
  var OPEN = ["/", "/index.html", "/pages/landing.html", "/pages/register-regular.html",
    "/pages/register-org.html", "/pages/login.html", "/pages/worker-login.html", "/pages/worker-join.html",
    "/pages/grid-setup.html", "/pages/org-credential.html", "/pages/form.html"];
  var NAV = [["/pages/home.html", "fa-home", "Home"], ["/pages/lookup.html", "fa-search", "Lookup"],
    ["/pages/messages.html", "fa-comments", "Messages"], ["/pages/records.html", "fa-folder-open", "Records"],
    ["/pages/profile.html", "fa-user", "Me"]];
  function isOpenScreen(p) { return OPEN.indexOf(p) !== -1 || p.indexOf("/pages/e-voting/") === 0; }
  document.addEventListener("DOMContentLoaded", function () {
    if (isOpenScreen(page)) return;
    if (!document.querySelector(".bottom-nav")) {
      var nav = document.createElement("nav");
      nav.className = "bottom-nav";
      NAV.forEach(function (n) {
        var a = document.createElement("a");
        a.href = n[0];
        if (page === n[0]) a.className = "active";
        a.innerHTML = '<i class="fa ' + n[1] + '"></i><span>' + n[2] + "</span>";
        nav.appendChild(a);
      });
      document.body.appendChild(nav);
    }
    if (page !== "/pages/home.html" && !document.querySelector(".back-link")) {
      document.querySelectorAll(".app-header").forEach(function (h) {
        if (h.querySelector(".hdr-back")) return;
        var b = document.createElement("button");
        b.type = "button";
        b.className = "icon-btn hdr-back";
        b.setAttribute("aria-label", "Back");
        b.innerHTML = '<i class="fa fa-arrow-left"></i>';
        b.onclick = function () {
          if (history.length > 1) history.back(); else window.location.href = "/pages/home.html";
        };
        h.insertBefore(b, h.firstChild);
      });
    }
  });
})();

/* === READ ALOUD: a read button on every card marked read-card === */
(function () {
  document.addEventListener("DOMContentLoaded", function () {
    document.querySelectorAll(".read-card").forEach(function (card) {
      if (card.querySelector(".read-btn") || !("speechSynthesis" in window)) return;
      var b = document.createElement("button");
      b.type = "button";
      b.className = "read-btn";
      b.setAttribute("aria-label", "Read for me");
      b.title = "Read for me";
      b.innerHTML = '<i class="fa fa-volume-high"></i>';
      b.onclick = function () {
        window.speechSynthesis.cancel();
        var text = card.innerText.replace(/Read for me/g, "").trim();
        window.speechSynthesis.speak(new SpeechSynthesisUtterance(text));
      };
      card.appendChild(b);
    });
  });
})();


/* === SESSION PANEL: drawer footer shows whether the sign-in is kept === */
(function () {
  function claims() {
    try {
      var p = (localStorage.getItem("reccord_token") || "").split(".")[1];
      if (!p) return null;
      return JSON.parse(atob(p.replace(/-/g, "+").replace(/_/g, "/")));
    } catch (e) { return null; }
  }
  function render(el) {
    var c = claims();
    var st = JSON.parse(localStorage.getItem("reccord_refresh_status") || "null");
    var hasKey = !!localStorage.getItem("reccord_refresh");
    var left = c && c.exp ? Math.round((c.exp * 1000 - Date.now()) / 60000) : null;
    el.innerHTML = "";
    [
      "Access: " + (c ? (left > 0 ? "valid, " + left + " min left" : "expired, renews on next use") : "not stored"),
      "Renewal key: " + (hasKey ? "stored" : "missing, sign in once more"),
      "Last renewal: " + (st ? new Date(st.at).toLocaleString() + " · " + st.outcome + (st.detail ? " (" + st.detail + ")" : "") : "none yet")
    ].forEach(function (t) {
      var d = document.createElement("div");
      d.textContent = t;
      el.appendChild(d);
    });
  }
  document.addEventListener("DOMContentLoaded", function () {
    var drawer = document.getElementById("sideDrawer");
    if (!drawer || drawer.querySelector(".drawer-session")) return;
    var box = document.createElement("div");
    box.className = "drawer-session";
    drawer.appendChild(box);
    render(box);
    setInterval(function () { render(box); }, 30000);
  });
})();

/* === HEADER: one hamburger (left), one logo (centre), notifications (right). Built on every screen. === */
(function () {
  function buildHeader(h) {
    h.innerHTML = "";
    h.classList.add("app-header");

    var menu = document.createElement("button");
    menu.type = "button";
    menu.className = "hdr-btn hdr-menu";
    menu.setAttribute("aria-label", "Menu");
    menu.innerHTML = '<i class="fa fa-bars"></i>';
    menu.onclick = function () { if (typeof window.openDrawer === "function") window.openDrawer(); };

    var logo = document.createElement("img");
    logo.className = "hdr-logo";
    logo.src = "/assets/icons/icon-192.png";
    logo.alt = "RECCORD";

    var bell = document.createElement("a");
    bell.className = "hdr-btn hdr-bell";
    bell.href = "/pages/notifications.html";
    bell.setAttribute("aria-label", "Notifications");
    bell.innerHTML = '<i class="fa fa-bell"></i>';
    var badge = document.createElement("span");
    badge.className = "hdr-badge";
    badge.hidden = true;
    bell.appendChild(badge);

    h.append(menu, logo, bell);

    if (typeof window.api === "function" && localStorage.getItem("reccord_token")) {
      window.api("/notifications/unread-count").then(function (d) {
        var n = (d && (d.count || d.unread || d.unread_count)) || 0;
        if (n > 0) {
          badge.textContent = n > 99 ? "99+" : String(n);
          badge.hidden = false;
        }
      }).catch(function () {});
    }
  }
  document.addEventListener("DOMContentLoaded", function () {
    document.querySelectorAll(".app-header").forEach(buildHeader);
  });
})();

/* === DRAWER VISION LINK: every drawer on every screen gets the Vision page === */
(function () {
  document.addEventListener("DOMContentLoaded", function () {
    var drawer = document.getElementById("sideDrawer");
    if (!drawer || drawer.querySelector('a[href="/pages/vision.html"]')) return;
    var a = document.createElement("a");
    a.href = "/pages/vision.html";
    a.innerHTML = '<i class="fa fa-eye"></i> Vision';
    var logout = drawer.querySelector('a[onclick*="logout"]');
    drawer.insertBefore(a, logout || null);
  });
})();

/* === KEEP-ALIVE PING: keeps the server warm while the app is open === */
(function () {
  function ping() {
    fetch("/ping", { cache: "no-store" }).catch(function () {});
  }
  ping();
  setInterval(ping, 5 * 60 * 1000);
})();

/* === FA INJECT: Font Awesome on every page, so nav and action icons render === */
(function () {
  if (!document.querySelector('link[href*="font-awesome"]')) {
    var l = document.createElement("link");
    l.rel = "stylesheet";
    l.href = "https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.5.0/css/all.min.css";
    document.head.appendChild(l);
  }
})();

/* === SERVICE WORKER REGISTRATION: the install prompt needs it === */
(function () {
  if ("serviceWorker" in navigator) {
    window.addEventListener("load", function () {
      navigator.serviceWorker.register("/sw.js").catch(function () {});
    });
  }
})();

/* === RESUME: remember the last app page; go back to it on relaunch === */
(function () {
  var p = location.pathname;
  var isAppPage = /^\/pages\//.test(p) && !/(login|register|signup|landing|entry|type|role|worker-join|e-voting\/(entry|type|role|voter-signup|host-signup|host-login))/.test(p);
  var token = localStorage.getItem("reccord_token");
  if (isAppPage && token) {
    localStorage.setItem("reccord_last_page", location.pathname + location.search);
  }
})();

/* === ACCOUNT SCOPE: work kept in this browser belongs to one account === */
function accountScope() {
  var s = localStorage.getItem("reccord_scope");
  if (s) return s;
  var o = JSON.parse(localStorage.getItem("reccord_organisation") || "null");
  if (o && o.phone) return "org:" + o.phone;
  var u = JSON.parse(localStorage.getItem("reccord_user") || "null");
  if (u && u.phone) return "user:" + u.phone;
  return "anon";
}
function scopedKey(k) { return accountScope() + "|" + k; }
window.scopedStore = {
  getItem: function (k) { return localStorage.getItem(scopedKey(k)); },
  setItem: function (k, v) { localStorage.setItem(scopedKey(k), v); },
  removeItem: function (k) { localStorage.removeItem(scopedKey(k)); }
};

/* === GRID RULE POPUP: shared by lookup, records and the grid === */
function ensureGridStyles() {
  if (document.getElementById("gridRuleStyles")) return;
  var st = document.createElement("style");
  st.id = "gridRuleStyles";
  st.textContent =
    ".gcell-pop{position:fixed;inset:0;z-index:550;background:rgba(0,0,0,0.55);display:flex;align-items:center;justify-content:center;padding:12px;}" +
    ".gcell-card{width:100%;max-width:560px;max-height:82vh;overflow:auto;border-radius:18px;padding:14px;background:linear-gradient(145deg,#eef0f3 0%,#d6dbe2 100%);border:2px solid #22d3ee;box-shadow:0 0 0 1px rgba(34,211,238,0.35),0 0 26px rgba(34,211,238,0.25);color:#111;}" +
    ".gcell-mark{text-align:center;font-size:0.72rem;font-style:italic;color:#0e7490;margin:0 0 6px;}" +
    ".gcell-head{display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;}" +
    ".gcell-x{background:transparent;border:0;font-size:18px;color:#7f1d1d;}" +
    ".gcell-item{background:#ffffff;border-left:4px solid #0891b2;border-radius:12px;padding:10px;margin-bottom:8px;font-size:0.9rem;}" +
    ".gcell-actions{display:flex;flex-wrap:wrap;gap:6px;margin-top:6px;}" +
    ".gcell-btn{min-height:40px;border-radius:10px;padding:0 12px;border:1px solid #0891b2;background:#ecfeff;color:#0e7490;font-weight:700;}";
  document.head.appendChild(st);
}

function ruleStatusText(rule) {
  if (rule === "mutable") return "Editable: earlier versions are kept. Only the author or the organisation admin can edit.";
  if (rule === "immutable") return "Locked: view only. No edits and no added revisions.";
  return "Append only: nothing is overwritten. Additions are linked revisions with a marker.";
}

function attachLongPressTo(el, onLong) {
  var timer = null, start = null;
  el.addEventListener("pointerdown", function (e) {
    el._lpFired = false;
    start = { x: e.clientX, y: e.clientY };
    clearTimeout(timer);
    timer = setTimeout(function () { el._lpFired = true; onLong(); }, 550);
  });
  el.addEventListener("pointermove", function (e) {
    if (start && Math.hypot(e.clientX - start.x, e.clientY - start.y) > 10) clearTimeout(timer);
  });
  ["pointerup", "pointercancel", "pointerleave"].forEach(function (t) {
    el.addEventListener(t, function () { clearTimeout(timer); });
  });
  el.addEventListener("click", function (e) {
    if (el._lpFired) { el._lpFired = false; e.stopImmediatePropagation(); e.preventDefault(); }
  }, true);
  el.addEventListener("contextmenu", function (e) { e.preventDefault(); });
}

async function gridRulePopup(objectId, opts) {
  opts = opts || {};
  ensureGridStyles();
  var old = document.getElementById("rulePop");
  if (old) old.remove();
  var pop = document.createElement("div");
  pop.id = "rulePop";
  pop.className = "gcell-pop";
  var card = document.createElement("div");
  card.className = "gcell-card";
  var mark = document.createElement("p");
  mark.className = "gcell-mark";
  mark.textContent = "Powered by GuruInnovations \uD83C\uDF00";
  var head = document.createElement("div");
  head.className = "gcell-head";
  var title = document.createElement("strong");
  title.textContent = "Grid rule and committer";
  var close = document.createElement("button");
  close.type = "button";
  close.className = "gcell-x";
  close.textContent = "\u2715";
  close.onclick = function () { pop.remove(); };
  head.append(title, close);
  var body = document.createElement("div");
  body.textContent = "Loading...";
  card.append(mark, head, body);
  pop.appendChild(card);
  document.body.appendChild(pop);
  pop.addEventListener("click", function (ev) { if (ev.target === pop) pop.remove(); });
  try {
    var p = await api("/objects/" + encodeURIComponent(objectId) + "/placement");
    body.textContent = "";
    var item = document.createElement("div");
    item.className = "gcell-item";
    var who = [p.committer.name, p.committer.role, p.committer.department].filter(Boolean).join(" \u00b7 ") || "Committer not recorded";
    [
      ["Name", p.name],
      ["Committed by", who],
      ["Rule for this record", p.rule],
      ["Status", ruleStatusText(p.rule)],
      ["Revision", p.revision + (p.marker ? " \u00b7 " + p.marker : "")]
    ].forEach(function (r) {
      var d = document.createElement("div");
      d.textContent = r[0] + ": " + r[1];
      item.appendChild(d);
    });
    body.appendChild(item);
    var actions = document.createElement("div");
    actions.className = "gcell-actions";
    var openBtn = document.createElement("button");
    openBtn.type = "button";
    openBtn.className = "gcell-btn";
    openBtn.textContent = "Open record";
    openBtn.onclick = function () {
      sessionStorage.setItem("detail_object_id", objectId);
      window.location.href = "/pages/commit-detail.html?id=" + encodeURIComponent(objectId);
    };
    actions.appendChild(openBtn);
    if (p.editable && opts.onEdit) {
      var editBtn = document.createElement("button");
      editBtn.type = "button";
      editBtn.className = "gcell-btn";
      editBtn.textContent = "Edit text";
      editBtn.onclick = function () { pop.remove(); opts.onEdit(); };
      actions.appendChild(editBtn);
    }
    body.appendChild(actions);
    if (p.editable) {
      var edRecBtn = document.createElement("button");
      edRecBtn.type = "button";
      edRecBtn.className = "gcell-btn";
      edRecBtn.textContent = "Edit record";
      edRecBtn.onclick = function () {
        window.location.href = "/pages/commit.html?edit=" + encodeURIComponent(objectId);
      };
      actions.appendChild(edRecBtn);
    }
    if (p.can_add_revision) {
      var revBtn = document.createElement("button");
      revBtn.type = "button";
      revBtn.className = "gcell-btn";
      revBtn.textContent = "Add revision";
      revBtn.onclick = function () {
        window.location.href = "/pages/commit.html?revision_of=" + encodeURIComponent(objectId);
      };
      actions.appendChild(revBtn);
    }
  } catch (e) {
    body.textContent = e.message;
  }
}
