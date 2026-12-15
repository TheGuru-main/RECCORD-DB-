/* File viewer: placed files open in place.
   Images full size. PDF and text inline. Audio and video playable. Download beside each.
   Word and other formats open through download, because browsers cannot show them inline. */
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
    if (!res.ok) throw new Error("Could not open this file");
    return res.blob();
  }

  function closeViewer() {
    var old = document.getElementById("fvOverlay");
    if (old) old.remove();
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
    var download = document.createElement("a");
    download.className = "fv-btn";
    download.href = url;
    download.download = entry.filename || "file";
    download.innerHTML = '<i class="fa fa-download"></i> Download';
    var close = document.createElement("button");
    close.type = "button";
    close.className = "fv-btn";
    close.setAttribute("aria-label", "Close");
    close.innerHTML = '<i class="fa fa-xmark"></i>';
    close.onclick = function () { URL.revokeObjectURL(url); closeViewer(); };
    head.append(title, download, close);
    var body = document.createElement("div");
    body.className = "fv-body";
    if (kind === "image") {
      var img = document.createElement("img");
      img.src = url; img.alt = entry.filename || "Image"; img.className = "fv-image";
      body.appendChild(img);
    } else if (kind === "pdf" || kind === "text") {
      var frame = document.createElement("iframe");
      frame.src = url; frame.className = "fv-frame"; frame.title = entry.filename || "Document";
      body.appendChild(frame);
    } else if (kind === "audio") {
      var audio = document.createElement("audio");
      audio.controls = true; audio.src = url; audio.className = "fv-media";
      body.appendChild(audio);
    } else if (kind === "video") {
      var video = document.createElement("video");
      video.controls = true; video.src = url; video.className = "fv-media";
      body.appendChild(video);
    } else {
      var note = document.createElement("p");
      note.textContent = "This format opens in its own app. Use Download.";
      body.appendChild(note);
    }
    wrap.append(head, body);
    document.body.appendChild(wrap);
  }

  function renderList(objectId, files, box) {
    var list = document.createElement("div");
    list.className = "fv-list";
    if (!files.length) {
      var none = document.createElement("p");
      none.textContent = "No media files";
      list.appendChild(none);
    }
    files.forEach(function (entry) {
      var kind = kindOf(entry.content_type, entry.filename);
      var card = document.createElement("div");
      card.className = "fv-card";
      card.setAttribute("role", "button");
      card.tabIndex = 0;
      var icon = document.createElement("i");
      icon.className = "fa " + (ICON[kind] || ICON.other) + " fv-icon";
      var name = document.createElement("span");
      name.className = "fv-name";
      name.textContent = entry.filename || "File";
      var dl = document.createElement("a");
      dl.className = "fv-btn";
      dl.innerHTML = '<i class="fa fa-download"></i>';
      dl.setAttribute("aria-label", "Download");
      dl.onclick = function (ev) { ev.stopPropagation(); openFile(objectId, entry).then(function () {
        var o = document.getElementById("fvOverlay"); if (o) o.querySelector(".fv-btn[download]") && o.querySelector(".fv-btn[download]").click(); }); };
      card.append(icon, name, dl);
      card.onclick = function () { openFile(objectId, entry); };
      card.onkeydown = function (ev) { if (ev.key === "Enter") openFile(objectId, entry); };
      list.appendChild(card);
    });
    box.appendChild(list);
  }

  function mount() {
    var box = document.getElementById("mediaBox");
    var params = new URLSearchParams(window.location.search);
    var objectId = params.get("id") || params.get("object_id") || params.get("objectId") || sessionStorage.getItem("detail_object_id");
    if (!box || !objectId || typeof api !== "function") return;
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
      if (!busy && !box.querySelector(".fv-list")) paint();
    }).observe(box, { childList: true });
    paint();
  }

  window.RECCORD_FILES = { renderList: renderList, openFile: openFile, mount: mount };
  document.addEventListener("DOMContentLoaded", mount);
})();
