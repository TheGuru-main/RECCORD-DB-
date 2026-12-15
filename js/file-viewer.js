/* File viewer: placed files open in place.
   Images full size. PDF inline, with an Open in PDF app fallback. Text inline.
   Audio and video playable. Download saves the file directly. */
(function () {
  var ICON = { image: "fa-image", pdf: "fa-file-pdf", audio: "fa-music", video: "fa-film", text: "fa-file-lines", other: "fa-file" };

  function kindOf(type, name) {
    type = (type || "").toLowerCase();
    name = (name || "").toLowerCase();
    if (type.indexOf("image/") === 0) return "image";
    if (type === "application/pdf" || /\.pdf$/.test(name)) return "pdf";
    if (type.indexOf("audio/") === 0) return "audio";
    if (type.indexOf("video/") === 0) return "video";
    if (type.indexOf("text/") === 0) return "text";
    return "other";
  }

  async function fetchFile(objectId, entry) {
    var token = localStorage.getItem("reccord_token") || "";
    var res = await fetch("/media/object/" + encodeURIComponent(objectId) + "/file?key=" + encodeURIComponent(entry.key),
      { headers: { Authorization: "Bearer " + token } });
    if (res.status === 401) throw new Error("Your session ended. Please sign in again.");
    if (!res.ok) throw new Error("Could not open this file");
    var blob = await res.blob();
    if (kindOf(entry.content_type, entry.filename) === "pdf" && blob.type !== "application/pdf") {
      blob = new Blob([blob], { type: "application/pdf" });
    }
    return blob;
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

  async function openFile(objectId, entry) {
    var blob;
    try { blob = await fetchFile(objectId, entry); }
    catch (e) { alert(e.message); return; }
    var url = URL.createObjectURL(blob);
    var kind = kindOf(entry.content_type, entry.filename);
    closeViewer();

    var wrap = document.createElement("div");
    wrap.id = "fvOverlay";
    wrap.className = "fv-overlay";

    var head = document.createElement("div");
    head.className = "fv-head";
    var title = document.createElement("strong");
    title.textContent = entry.filename || "File";

    var dl = document.createElement("button");
    dl.type = "button";
    dl.className = "fv-btn";
    dl.setAttribute("aria-label", "Download");
    dl.innerHTML = '<i class="fa fa-download"></i>';
    dl.onclick = function () { saveBlob(blob, entry.filename); };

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

    head.append(title, dl, ext, close);

    var body = document.createElement("div");
    body.className = "fv-body";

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
      var fallback = document.createElement("div");
      fallback.className = "fv-fallback";
      var msg = document.createElement("p");
      msg.textContent = "This phone cannot show the PDF here.";
      var openBtn = document.createElement("button");
      openBtn.type = "button";
      openBtn.className = "btn primary";
      openBtn.innerHTML = '<i class="fa fa-file-pdf"></i> Open PDF';
      openBtn.onclick = function () { window.open(url, "_blank"); };
      fallback.append(msg, openBtn);
      obj.appendChild(fallback);
      body.appendChild(obj);
    } else if (kind === "text") {
      var frame = document.createElement("iframe");
      frame.src = url;
      frame.className = "fv-frame";
      frame.title = entry.filename || "Document";
      body.appendChild(frame);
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
      var note = document.createElement("p");
      note.textContent = "This format opens in its own app. Use the Open button.";
      body.appendChild(note);
    }

    wrap.append(head, body);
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

  window.RECCORD_FILES = { renderList: renderList, openFile: openFile, downloadFile: downloadFile, mount: mount };
  document.addEventListener("DOMContentLoaded", mount);
})();
