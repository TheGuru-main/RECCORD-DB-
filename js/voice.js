/* Voice: text to speech (TTS), speech to text (STT) and insertion into the focused box.
   OCR is separate: it runs on the server in the reader. This module does no image work.
   TTS and STT use the browser's built-in voices and dictation. */
(function () {
  var Synth = window.speechSynthesis || null;
  var Rec = window.SpeechRecognition || window.webkitSpeechRecognition || null;

  function voiceFor(lang) {
    if (!Synth) return null;
    var list = Synth.getVoices() || [];
    var pre = String(lang || "en").toLowerCase().split("-")[0];
    return list.find(function (v) { return v.lang && v.lang.toLowerCase().indexOf(pre) === 0; }) || null;
  }

  function speak(text, opts) {
    opts = opts || {};
    if (!Synth) return { ok: false, reason: "This browser cannot read text aloud." };
    var clean = String(text || "").replace(/\s+/g, " ").trim();
    if (!clean) return { ok: false, reason: "Nothing to read." };
    Synth.cancel();
    var u = new SpeechSynthesisUtterance(clean.slice(0, 32000));
    u.lang = opts.lang || "en-US";
    var v = voiceFor(u.lang);
    if (v) u.voice = v;
    u.rate = opts.rate || 1;
    u.pitch = 1;
    Synth.speak(u);
    return { ok: true };
  }

  function stop() { if (Synth) Synth.cancel(); }

  function listen(opts) {
    opts = opts || {};
    if (!Rec) return { ok: false, reason: "This browser cannot dictate. Use the keyboard microphone instead." };
    var r = new Rec();
    r.lang = opts.lang || "en-US";
    r.continuous = false;
    r.interimResults = true;
    r.onresult = function (e) {
      var text = "", final = false;
      for (var i = e.resultIndex; i < e.results.length; i++) {
        text += e.results[i][0].transcript;
        if (e.results[i].isFinal) final = true;
      }
      if (opts.onText) opts.onText(text.trim(), final);
    };
    r.onerror = function (e) { if (opts.onError) opts.onError(e.error || "unknown"); };
    r.onend = function () { if (opts.onEnd) opts.onEnd(); };
    try { r.start(); } catch (e) { return { ok: false, reason: "Dictation could not start. Try again." }; }
    return { ok: true, stop: function () { r.stop(); } };
  }

  function insertInto(el, text) {
    if (!el || !text) return;
    el.focus();
    if (el.isContentEditable) {
      document.execCommand("insertText", false, text);
      return;
    }
    var s = el.selectionStart == null ? el.value.length : el.selectionStart;
    var e = el.selectionEnd == null ? s : el.selectionEnd;
    el.value = el.value.slice(0, s) + text + el.value.slice(e);
    el.setSelectionRange(s + text.length, s + text.length);
    el.dispatchEvent(new Event("input", { bubbles: true }));
  }

  window.RECCORD_VOICE = {
    speak: speak,
    stop: stop,
    listen: listen,
    insertInto: insertInto,
    supported: { tts: !!Synth, stt: !!Rec }
  };
})();
