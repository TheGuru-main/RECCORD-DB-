/* File viewer: placed files open in place, by type.
   Images full size. PDF inline. Audio and video playable.
   Text and data inline. Source code inline. Zip listed from its index.
   Other formats show type and size, with Open and Download. */
(function () {
  var TEXT = ["txt", "md", "csv", "tsv", "log", "json", "xml", "yaml", "yml", "ini", "cfg", "conf", "env", "rtf"];
  var CODE = ["js", "ts", "jsx", "tsx", "py", "html", "htm", "css", "scss", "java", "kt", "c", "h", "cpp", "cc", "cs",
    "go", "rs", "rb", "php", "sh", "bash", "sql", "swift", "dart", "r", "lua", "toml", "gradle", "dockerfile", "vue", "svelte"];
  var ARCHIVE = ["zip"];
  var OFFICE = ["doc", "docx", "xls", "xlsx", "ppt", "pptx", "odt", "ods", "odp", "pages", "numbers", "key"];
  var IMAGE = ["png", "jpg", "jpeg", "gif", "webp", "bmp", "svg", "heic"];
  var ICON = { image: "fa-image", pdf: "fa-file-pdf", audio: "fa-music", video: "fa-film",
    text: "fa-file-lines", code: "fa-file-code", archive: "fa-file-zipper", office: "fa-file-word", other: "fa-file" };
  var TEXT_LIMIT = 2 * 1024 * 1024;

  function extOf(name) {
    var m = /\.([a-z0-9]+)$/i.exec(name || "");
    return m ? m[1].toLowerCase() : "";
  }

  function kindOf(type, name) {
    type = (type || "").toLowerCase();
    var ext = extOf(name);
    if (type.indexOf("image/") === 0 || IMAGE.indexOf(ext) !== -1) return "image";
    if (type === "application/pdf" || ext === "pdf") return "pdf";
    if (type.indexOf("audio/") === 0) return "audio";
    if (type.indexOf("video/") === 0) return "video";
    if (ARCHIVE.indexOf(ext) !== -1 || type === "application/zip") return "archive";
    if (CODE.indexOf(ext) !== -1) return "code";
    if (TEXT.indexOf(ext) !== -1 || type.indexOf("text/") === 0) return "text";
    if (OFFICE.indexOf(ext) !== -1) return "office";
    return "other";
  }

  function mimeFor(kind, entry) {
    var t = (entry.content_type || "").toLowerCase();
    if (kind === "pdf") return "application/pdf";
    if (kind === "image" && t.indexOf("image/") === 0) return t;
    return t || "application/octet-stream";
  }

  async function fetchFile(objectId, entry) {
    var token = localStorage.getItem("reccord_token") || "";
    var res = await fetch("/media/object/" + encodeURIComponent(objectId) + "/file?key=" + encodeURIComponent(entry.key),
      { headers: { Authorization: "Bearer " + token } });
    if (res.status === 401) throw new Error("Your session ended. Please sign in again.");
    if (!res.ok) throw new Error("Could not open this file");
    var blob = await res.blob();
    return new Blob([blob], { type: mimeFor(kindOf(entry.content_type, entry.filename), entry) });
  }

  function closeViewer() {
    var old = document.getElementById("fvOverlay");
    if (old) old.remove();
  }

  function saveBlob(blob, name) {
    var url = URL.createObjectURL(blob);
    var a = document.createElement("a");
    a.href = url;
    a.download = name || "file";
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(function () { URL.revokeObjectURL(url); }, 4000);
  }

  async function downloadFile(objectId, entry) {
    try { saveBlob(await fetchFile(objectId, entry), entry.filename); }
    catch (e) { alert(e.message); }
  }

  function readZipIndex(buf) {
    var dv = new DataView(buf);
    var eocd = -1;
    for (var i = buf.byteLength - 22; i >= Math.max(0, buf.byteLength - 65557); i--) {
      if (dv.getUint32(i, true) === 0x06054b50) { eocd = i; break; }
    }
    if (eocd < 0) throw new Error("This zip index could not be read");
    var count = dv.getUint16(eocd + 10, true);
    var offset = dv.getUint32(eocd + 16, true);
    var out = [];
    var p = offset;
    var td = new TextDecoder("utf-8");
    for (var n = 0; n < count && p + 46 <= buf.byteLength; n++) {
      if (dv.getUint32(p, true) !== 0x02014b50) break;
      var method = dv.getUint16(p + 10, true);
      var csize = dv.getUint32(p + 20, true);
      var usize = dv.getUint32(p + 24, true);
      var nlen = dv.getUint16(p + 28, true);
      var xlen = dv.getUint16(p + 30, true);
      var clen = dv.getUint16(p + 32, true);
      var name = td.decode(new Uint8Array(buf, p + 46, nlen));
      out.push({ name: name, size: usize, packed: csize, method: method });
      p += 46 + nlen + xlen + clen;
    }
    return out;
  }

  function formatSize(n) {
    if (n < 1024) return n + " B";
    if (n < 1048576) return (n / 1024).toFixed(1) + " KB";
    return (n / 1048576).toFixed(1) + " MB";
  }

  function headBar(name, blob, url) {
    var head = document.createElement("div");
    head.className = "fv-head";
    var title = document.createElement("strong");
    title.textContent = name || "File";
    var dl = document.createElement("button");
    dl.type = "button";
    dl.className = "fv-btn";
    dl.setAttribute("aria-label", "Download");
    dl.innerHTML = '<i class="fa fa-download"></i>';
    dl.onclick = function () { saveBlob(blob, name); };
    var ext = document.createElement("button");
    ext.type = "button";
    ext.className = "fv-btn";
    ext.setAttribute("aria-label", "Open in another app");
    ext.innerHTML = '<i class="fa fa-arrow-up-right-from-square"></i>';
    ext.onclick = function () { window.open(url, "_blank"); };
    var close = document.createElement("button");
    close.type = "button";
    close.className = "fv-btn";
    close.setAttribute("aria-label", "Close");
    close.innerHTML = '<i class="fa fa-xmark"></i>';
    close.onclick = function () { URL.revokeObjectURL(url); closeViewer(); };
    var mark = document.createElement("span");
    mark.className = "fv-mark";
    mark.textContent = "Powered by GuruInnovations 🌀";
    head.append(title, mark, dl, ext, close);
    return head;
  }

  function note(text) {
    var p = document.createElement("p");
    p.className = "fv-note";
    p.textContent = text;
    return p;
  }

  async function openFile(objectId, entry) {
    var blob;
    try { blob = await fetchFile(objectId, entry); }
    catch (e) { alert(e.message); return; }
    var kind = kindOf(entry.content_type, entry.filename);
    var url = URL.createObjectURL(blob);
    closeViewer();

    var wrap = document.createElement("div");
    wrap.id = "fvOverlay";
    wrap.className = "fv-overlay";
    var body = document.createElement("div");
    body.className = "fv-body fv-framed";

    try {
      if (kind === "image") {
        var img = document.createElement("img");
        img.src = url;
        img.alt = entry.filename || "Image";
        img.className = "fv-image";
        body.appendChild(img);
      } else if (kind === "pdf") {
        var obj = document.createElement("object");
        obj.data = url;
        obj.type = "application/pdf";
        obj.className = "fv-frame";
        var fb = document.createElement("div");
        fb.className = "fv-fallback";
        var btn = document.createElement("button");
        btn.type = "button";
        btn.className = "btn primary";
        btn.innerHTML = '<i class="fa fa-file-pdf"></i> Open PDF';
        btn.onclick = function () { window.open(url, "_blank"); };
        fb.append(note("This phone cannot show the PDF here."), btn);
        obj.appendChild(fb);
        body.appendChild(obj);
      } else if (kind === "text" || kind === "code") {
        var text = await blob.slice(0, TEXT_LIMIT).text();
        var pre = document.createElement("pre");
        pre.className = "fv-code" + (kind === "code" ? " fv-code-src" : "");
        pre.textContent = text;
        body.appendChild(pre);
        if (blob.size > TEXT_LIMIT) body.appendChild(note("Showing the first 2 MB. Download for the full file."));
      } else if (kind === "archive") {
        var rows = readZipIndex(await blob.arrayBuffer());
        var table = document.createElement("div");
        table.className = "fv-zip";
        table.appendChild(note(rows.length + " entries · " + formatSize(blob.size) + " archive"));
        rows.forEach(function (r) {
          var row = document.createElement("div");
          row.className = "fv-zip-row";
          var n = document.createElement("span");
          n.className = "fv-zip-name";
          n.textContent = r.name;
          var s = document.createElement("span");
          s.className = "fv-zip-size";
          s.textContent = r.name.slice(-1) === "/" ? "folder" : formatSize(r.size);
          row.append(n, s);
          table.appendChild(row);
        });
        body.appendChild(table);
      } else if (kind === "audio") {
        var audio = document.createElement("audio");
        audio.controls = true;
        audio.src = url;
        audio.className = "fv-media";
        body.appendChild(audio);
      } else if (kind === "video") {
        var video = document.createElement("video");
        video.controls = true;
        video.src = url;
        video.className = "fv-media";
        body.appendChild(video);
      } else {
        body.appendChild(note((kind === "office" ? "Word, Excel and PowerPoint files" : "This file type") +
          " cannot be shown in the browser. Use Open or Download. · " + formatSize(blob.size)));
      }
    } catch (e) {
      body.appendChild(note("This file could not be shown: " + e.message));
    }

    wrap.append(headBar(entry.filename, blob, url), body);
    document.body.appendChild(wrap);
  }

  function renderList(objectId, files, box) {
    var grid = document.createElement("div");
    grid.className = "fv-grid";
    if (!files.length) {
      var none = document.createElement("p");
      none.textContent = "No placed files yet.";
      grid.appendChild(none);
    }
    files.forEach(function (entry) {
      var kind = kindOf(entry.content_type, entry.filename);
      var tile = document.createElement("div");
      tile.className = "fv-tile";
      tile.setAttribute("role", "button");
      tile.tabIndex = 0;
      var art = document.createElement("div");
      art.className = "fv-art";
      var icon = document.createElement("i");
      icon.className = "fa " + (ICON[kind] || ICON.other) + " fv-glyph";
      art.appendChild(icon);
      var name = document.createElement("span");
      name.className = "fv-tile-name";
      name.textContent = entry.filename || "File";
      var meta = document.createElement("span");
      meta.className = "fv-tile-meta";
      meta.textContent = kind.toUpperCase();
      var dl = document.createElement("button");
      dl.type = "button";
      dl.className = "fv-btn fv-tile-dl";
      dl.setAttribute("aria-label", "Download " + (entry.filename || "file"));
      dl.innerHTML = '<i class="fa fa-download"></i>';
      dl.onclick = function (ev) { ev.stopPropagation(); downloadFile(objectId, entry); };
      tile.append(art, name, meta, dl);
      tile.onclick = function () { openFile(objectId, entry); };
      tile.onkeydown = function (ev) { if (ev.key === "Enter") openFile(objectId, entry); };
      if (kind === "image") {
        fetchFile(objectId, entry).then(function (blob) {
          var img = document.createElement("img");
          img.className = "fv-thumb";
          img.alt = entry.filename || "Image";
          img.src = URL.createObjectURL(blob);
          art.innerHTML = "";
          art.appendChild(img);
        }).catch(function () { });
      }
      grid.appendChild(tile);
    });
    box.appendChild(grid);
  }

  function mount() {
    var params = new URLSearchParams(window.location.search);
    var objectId = params.get("id") || params.get("object_id") || params.get("objectId") || sessionStorage.getItem("detail_object_id");
    var box = document.getElementById("mediaBox") || (function () {
      var d = document.createElement("section");
      d.id = "mediaBox";
      (document.querySelector(".page") || document.body).appendChild(d);
      return d;
    })();
    if (!objectId || typeof api !== "function") return;
    var busy = false;
    async function paint() {
      if (busy) return;
      busy = true;
      try {
        var manifest = await api("/media/object/" + encodeURIComponent(objectId));
        box.innerHTML = "";
        renderList(objectId, manifest.files || [], box);
      } catch (e) {
        box.textContent = e.message;
      } finally {
        busy = false;
      }
    }
    new MutationObserver(function () {
      if (!busy && !box.querySelector(".fv-grid")) paint();
    }).observe(box, { childList: true });
    paint();
  }

  window.RECCORD_FILES = { renderList: renderList, openFile: openFile, downloadFile: downloadFile, mount: mount, kindOf: kindOf };
  document.addEventListener("DOMContentLoaded", function () {
    if (document.getElementById("mediaBox")) mount();
  });
})();
