/* Hold-to-record voice note for Oga Said. The file input stays as fallback:
   a recorded clip is placed into the same form's file input via DataTransfer,
   so the server still receives one multipart "audio" upload. */
(function () {
  "use strict";
  var form = document.getElementById("voice-form");
  if (!form) { return; }
  var button = document.getElementById("rec-btn");
  var status = document.getElementById("rec-status");
  var preview = document.getElementById("rec-audio");
  var input = document.getElementById("audio-file");
  if (!button || !status || !preview || !input) { return; }

  var recorder = null;
  var stream = null;
  var chunks = [];
  var startedAt = 0;
  var holding = false;
  var pendingStop = false;
  var previewUrl = null;

  function setStatus(text) { status.textContent = text; }

  function pickExtension(mime) {
    var value = String(mime || "").toLowerCase();
    if (value.indexOf("ogg") >= 0) { return "ogg"; }
    if (value.indexOf("mp4") >= 0 || value.indexOf("m4a") >= 0 || value.indexOf("aac") >= 0) { return "m4a"; }
    if (value.indexOf("mpeg") >= 0 || value.indexOf("mp3") >= 0) { return "mp3"; }
    if (value.indexOf("wav") >= 0) { return "wav"; }
    return "webm";
  }

  function releaseStream() {
    if (stream) {
      try { stream.getTracks().forEach(function (t) { t.stop(); }); } catch (err) {}
      stream = null;
    }
  }

  function stopRecording() {
    holding = false;
    button.textContent = "Hold to record";
    button.classList.remove("recording");
    if (recorder && recorder.state !== "inactive") {
      try { recorder.stop(); } catch (err) { releaseStream(); }
    } else if (!recorder) {
      pendingStop = false;
    }
  }

  function startRecording() {
    if (holding) { return; }
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia || !window.MediaRecorder) {
      setStatus("Recording is not available in this browser; upload a voice note file below.");
      return;
    }
    holding = true;
    pendingStop = false;
    chunks = [];
    button.textContent = "Recording... release to stop";
    button.classList.add("recording");
    setStatus("Recording...");
    navigator.mediaDevices.getUserMedia({ audio: true }).then(function (mediaStream) {
      stream = mediaStream;
      if (!holding) { releaseStream(); return; }
      try {
        recorder = new MediaRecorder(stream);
      } catch (err) {
        releaseStream();
        holding = false;
        button.textContent = "Hold to record";
        button.classList.remove("recording");
        setStatus("Recording is not available here; upload a voice note file below.");
        return;
      }
      recorder.ondataavailable = function (event) {
        if (event.data && event.data.size > 0) { chunks.push(event.data); }
      };
      recorder.onstop = function () {
        var seconds = (Date.now() - startedAt) / 1000;
        var mime = recorder.mimeType || (chunks[0] && chunks[0].type) || "audio/webm";
        recorder = null;
        releaseStream();
        pendingStop = false;
        if (seconds < 0.4 || chunks.length === 0) {
          setStatus("Too short - hold the button while you speak, then release.");
          return;
        }
        var blob = new Blob(chunks, { type: mime });
        var name = "voice-note." + pickExtension(mime);
        try {
          var file = new File([blob], name, { type: mime });
          var transfer = new DataTransfer();
          transfer.items.add(file);
          input.files = transfer.files;
        } catch (err) {
          setStatus("Could not attach the recording; upload a voice note file below.");
          return;
        }
        if (previewUrl) { try { URL.revokeObjectURL(previewUrl); } catch (err) {} }
        previewUrl = URL.createObjectURL(blob);
        preview.src = previewUrl;
        preview.hidden = false;
        setStatus("Recorded " + seconds.toFixed(1) + "s. Listen, then press Upload voice note.");
      };
      startedAt = Date.now();
      recorder.start();
      setStatus("Recording... release to stop.");
      if (pendingStop || !holding) { stopRecording(); }
    }).catch(function () {
      holding = false;
      releaseStream();
      button.textContent = "Hold to record";
      button.classList.remove("recording");
      setStatus("Microphone not available here. Upload a voice note file below instead.");
    });
  }

  button.addEventListener("pointerdown", function (event) {
    if (event.button !== undefined && event.button !== 0) { return; }
    event.preventDefault();
    startRecording();
  });
  ["pointerup", "pointercancel", "pointerleave"].forEach(function (name) {
    button.addEventListener(name, function () {
      if (!holding) { return; }
      if (!recorder) { pendingStop = true; holding = false; button.textContent = "Hold to record"; button.classList.remove("recording"); return; }
      stopRecording();
    });
  });
  button.addEventListener("keydown", function (event) {
    if ((event.key === " " || event.key === "Enter") && !event.repeat) {
      event.preventDefault();
      startRecording();
    }
  });
  button.addEventListener("keyup", function (event) {
    if (event.key === " " || event.key === "Enter") {
      event.preventDefault();
      stopRecording();
    }
  });
  button.addEventListener("contextmenu", function (event) { event.preventDefault(); });
})();
