/* Rich text for long-text fields.
   RICH.attach(el): a compact bar sits inside the box, and a popup appears over any selected text.
   RICH.clean(html): keeps only the formatting we store, with text alignment. */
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

  var BAR = [
    { cmd: "bold", icon: "fa-bold", label: "Bold" },
    { cmd: "italic", icon: "fa-italic", label: "Italic" },
    { cmd: "underline", icon: "fa-underline", label: "Underline" },
    { block: "h3", icon: "fa-heading", label: "Heading" },
    { cmd: "insertUnorderedList", icon: "fa-list-ul", label: "Bulleted list" },
    { cmd: "insertOrderedList", icon: "fa-list-ol", label: "Numbered list" },
    { cmd: "justifyLeft", icon: "fa-align-left", label: "Align left" },
    { cmd: "justifyCenter", icon: "fa-align-center", label: "Centre" },
    { cmd: "justifyRight", icon: "fa-align-right", label: "Align right" },
    { cmd: "justifyFull", icon: "fa-align-justify", label: "Justify" }
  ];
  var POPUP = [BAR[0], BAR[1], BAR[2], BAR[3], BAR[7]];

  function button(editor, a) {
    var b = document.createElement("button");
    b.type = "button";
    b.className = "rt-btn";
    b.title = a.label;
    b.setAttribute("aria-label", a.label);
    b.innerHTML = '<i class="fa ' + a.icon + '"></i>';
    b.addEventListener("mousedown", function (ev) { ev.preventDefault(); });
    b.onclick = function () {
      editor.focus();
      if (a.block) document.execCommand("formatBlock", false, a.block);
      else document.execCommand(a.cmd, false, null);
    };
    return b;
  }

  function attach(editor) {
    if (!editor || editor.dataset.rich === "1") return;
    editor.dataset.rich = "1";
    var wrap = document.createElement("div");
    wrap.className = "rt-wrap";
    editor.parentNode.insertBefore(wrap, editor);
    var bar = document.createElement("div");
    bar.className = "rt-bar";
    bar.setAttribute("role", "toolbar");
    BAR.forEach(function (a) { bar.appendChild(button(editor, a)); });
    wrap.appendChild(bar);
    wrap.appendChild(editor);

    var pop = document.createElement("div");
    pop.className = "rt-pop";
    pop.hidden = true;
    POPUP.forEach(function (a) { pop.appendChild(button(editor, a)); });
    document.body.appendChild(pop);

    document.addEventListener("selectionchange", function () {
      var sel = window.getSelection();
      if (!sel || sel.rangeCount === 0 || sel.isCollapsed || !editor.contains(sel.anchorNode)) {
        pop.hidden = true;
        return;
      }
      var rect = sel.getRangeAt(0).getBoundingClientRect();
      pop.hidden = false;
      var left = rect.left + rect.width / 2 - pop.offsetWidth / 2;
      pop.style.left = Math.max(8, Math.min(left, window.innerWidth - pop.offsetWidth - 8)) + "px";
      pop.style.top = Math.max(8, rect.top - pop.offsetHeight - 8) + "px";
    });
  }

  window.RICH = { attach: attach, clean: clean };
})();
