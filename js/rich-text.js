/* Rich text for every editable box.
   RICH.attach(el): formatting bar inside the box, plus the selection popup.
   RICH.bindEditable(el): popup, own undo and redo history, device long-press menu replaced.
   The popup offers bold, italic, underline, heading, centre, copy, cut, paste, select all, undo, redo,
   and a close (X) button. Closing it keeps it hidden until the selection changes.
   RICH.clean(html): keeps only stored formats (bold, italic, underline, headings, lists, alignment). */
(function () {
  var ALLOWED = { B: 1, STRONG: 1, I: 1, EM: 1, U: 1, H3: 1, UL: 1, OL: 1, LI: 1, BR: 1, DIV: 1, P: 1, SPAN: 1 };

  function clean(html) {
    var doc = new DOMParser().parseFromString("<div>" + (html || "") + "</div>", "text/html");
    var root = doc.body.firstChild;
    (function walk(node) {
      Array.from(node.childNodes).forEach(function (c) {
        if (c.nodeType !== 1) return;
        if (!ALLOWED[c.tagName]) { c.replaceWith.apply(c, Array.from(c.childNodes)); return; }
        var align = /text-align:\s*(left|center|right|justify)/.exec(c.getAttribute("style") || "");
        Array.from(c.attributes).forEach(function (a) { c.removeAttribute(a.name); });
        if (align) c.setAttribute("style", "text-align: " + align[1]);
        walk(c);
      });
    })(root);
    return root.innerHTML;
  }

  var histories = new WeakMap();
  var current = null;
  var pop = null;
  var dismissedText = null;

  function caretEnd(el) {
    var r = document.createRange();
    r.selectNodeContents(el);
    r.collapse(false);
    var s = window.getSelection();
    s.removeAllRanges();
    s.addRange(r);
  }
  function snapshot(el) {
    var h = histories.get(el);
    if (!h) return;
    var cur = el.innerHTML;
    if (h.stack[h.index] === cur) return;
    h.stack = h.stack.slice(0, h.index + 1);
    h.stack.push(cur);
    if (h.stack.length > 200) h.stack.shift(); else h.index++;
  }
  function undo(el) {
    var h = histories.get(el);
    if (!h || h.index <= 0) return;
    h.index--;
    el.innerHTML = h.stack[h.index];
    caretEnd(el);
  }
  function redo(el) {
    var h = histories.get(el);
    if (!h || h.index >= h.stack.length - 1) return;
    h.index++;
    el.innerHTML = h.stack[h.index];
    caretEnd(el);
  }

  function run(name) {
    if (!current) return;
    current.focus();
    document.execCommand(name, false, null);
    snapshot(current);
  }
  async function pasteHere() {
    if (!current) return;
    current.focus();
    try {
      var text = await navigator.clipboard.readText();
      document.execCommand("insertText", false, text);
      snapshot(current);
    } catch (e) {
      alert("Paste needs clipboard permission. Press and hold in the box and choose Paste.");
    }
  }
  function selectAll() {
    if (!current) return;
    current.focus();
    document.execCommand("selectAll", false, null);
    show(current, null, null);
  }
  function closePop() {
    var s = window.getSelection();
    dismissedText = s ? s.toString() : "";
    hide();
  }

  function ensurePopup() {
    if (pop) return pop;
    pop = document.createElement("div");
    pop.className = "rt-pop";
    pop.hidden = true;
    var items = [
      ["fa-bold", "Bold", function () { run("bold"); }],
      ["fa-italic", "Italic", function () { run("italic"); }],
      ["fa-underline", "Underline", function () { run("underline"); }],
      ["fa-heading", "Heading", function () { if (current) { current.focus(); document.execCommand("formatBlock", false, "h3"); snapshot(current); } }],
      ["fa-align-center", "Centre", function () { run("justifyCenter"); }],
      ["fa-copy", "Copy", function () { if (current) { current.focus(); document.execCommand("copy"); } }],
      ["fa-scissors", "Cut", function () { if (current) { current.focus(); document.execCommand("cut"); snapshot(current); } }],
      ["fa-paste", "Paste", pasteHere],
      ["fa-object-group", "Select all", selectAll],
      ["fa-rotate-left", "Undo", function () { if (current) undo(current); }],
      ["fa-rotate-right", "Redo", function () { if (current) redo(current); }],
      ["fa-xmark", "Close", closePop]
    ];
    items.forEach(function (it) {
      var b = document.createElement("button");
      b.type = "button";
      b.className = "rt-pop-btn" + (it[1] === "Close" ? " rt-pop-close" : "");
      b.title = it[1];
      b.setAttribute("aria-label", it[1]);
      b.innerHTML = '<i class="fa ' + it[0] + '"></i>';
      b.addEventListener("mousedown", function (e) { e.preventDefault(); });
      b.onclick = it[2];
      pop.appendChild(b);
    });
    document.body.appendChild(pop);
    document.addEventListener("pointerdown", function (e) {
      if (!pop || pop.hidden) return;
      if (pop.contains(e.target) || (current && current.contains(e.target))) return;
      hide();
    }, true);
    window.addEventListener("scroll", hide, true);
    document.addEventListener("selectionchange", function () {
      if (!current) return;
      var s = window.getSelection();
      if (!s) return;
      if (s.isCollapsed) { dismissedText = null; return; }
      var t = s.toString();
      if (dismissedText !== null && t === dismissedText) return;
      dismissedText = null;
      if (current.contains(s.anchorNode)) show(current, null, null);
    });
    return pop;
  }

  function show(el, x, y) {
    current = el;
    var p = ensurePopup();
    var sel = window.getSelection();
    var rect;
    if (sel && !sel.isCollapsed && el.contains(sel.anchorNode)) rect = sel.getRangeAt(0).getBoundingClientRect();
    else if (x != null) rect = { left: x, right: x, top: y, bottom: y, width: 0, height: 0 };
    else rect = el.getBoundingClientRect();
    p.hidden = false;
    var left = rect.left + rect.width / 2 - p.offsetWidth / 2;
    p.style.left = Math.max(8, Math.min(left, window.innerWidth - p.offsetWidth - 8)) + "px";
    var top = rect.top - p.offsetHeight - 8;
    if (top < 8) top = rect.bottom + 8;
    p.style.top = Math.max(8, top) + "px";
  }
  function hide() { if (pop) pop.hidden = true; }

  function bindEditable(el) {
    if (!el || el.dataset.richBound === "1") return;
    el.dataset.richBound = "1";
    histories.set(el, { stack: [el.innerHTML], index: 0, timer: null });
    el.addEventListener("input", function () {
      var h = histories.get(el);
      clearTimeout(h.timer);
      h.timer = setTimeout(function () { snapshot(el); }, 400);
    });
    el.addEventListener("keydown", function (e) {
      if (!(e.ctrlKey || e.metaKey)) return;
      var k = e.key.toLowerCase();
      if (k === "z" && !e.shiftKey) { e.preventDefault(); undo(el); }
      else if (k === "y" || (k === "z" && e.shiftKey)) { e.preventDefault(); redo(el); }
      else if (k === "a") { e.preventDefault(); current = el; selectAll(); }
    });
    el.addEventListener("contextmenu", function (e) {
      e.preventDefault();
      dismissedText = null;
      show(el, e.clientX, e.clientY);
    });
    el.addEventListener("keyup", function () {
      var s = window.getSelection();
      if (s && !s.isCollapsed && el.contains(s.anchorNode) && s.toString() !== dismissedText) show(el, null, null);
    });
  }

  function attach(el) {
    if (!el || el.dataset.richBar === "1") return;
    el.dataset.richBar = "1";
    var wrap = document.createElement("div");
    wrap.className = "rt-wrap";
    el.parentNode.insertBefore(wrap, el);
    var bar = document.createElement("div");
    bar.className = "rt-bar";
    bar.setAttribute("role", "toolbar");
    [["bold", "fa-bold", "Bold"], ["italic", "fa-italic", "Italic"], ["underline", "fa-underline", "Underline"],
     ["block:h3", "fa-heading", "Heading"], ["insertUnorderedList", "fa-list-ul", "Bulleted list"],
     ["insertOrderedList", "fa-list-ol", "Numbered list"], ["justifyLeft", "fa-align-left", "Align left"],
     ["justifyCenter", "fa-align-center", "Centre"], ["justifyRight", "fa-align-right", "Align right"],
     ["justifyFull", "fa-align-justify", "Justify"]].forEach(function (a) {
      var b = document.createElement("button");
      b.type = "button";
      b.className = "rt-btn";
      b.title = a[2];
      b.setAttribute("aria-label", a[2]);
      b.innerHTML = '<i class="fa ' + a[1] + '"></i>';
      b.addEventListener("mousedown", function (e) { e.preventDefault(); });
      b.onclick = function () {
        el.focus();
        if (a[0].indexOf("block:") === 0) document.execCommand("formatBlock", false, a[0].slice(6));
        else document.execCommand(a[0], false, null);
        snapshot(el);
      };
      bar.appendChild(b);
    });
    wrap.appendChild(bar);
    wrap.appendChild(el);
    bindEditable(el);
  }

  window.RICH = { clean: clean, attach: attach, bindEditable: bindEditable, show: show, hide: hide };
})();
