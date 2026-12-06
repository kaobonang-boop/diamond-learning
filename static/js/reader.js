// Protected reader. Pages arrive as watermarked images drawn by the server (never the PDF itself); video is
// streamed without a download control. Nothing here can stop a phone camera or a determined screen recorder:
// it removes the easy routes (save, print, copy, drag, right-click, Print Screen, window switching) and the
// student's name is printed across every page so a leaked copy can be traced.
(function () {
  var root = document.querySelector("[data-reader]");
  if (!root) return;
  document.documentElement.className = document.documentElement.className.replace("no-js", "js");
  var shield = root.querySelector('[data-role="shield"]');
  var stages = root.querySelectorAll('[data-role="stage"]');
  var zoomEl = root.querySelector('[data-role="zoom"]');
  var pageEl = root.querySelector('[data-role="page"]');
  var zoom = 1;

  var toast = root.querySelector('[data-role="toast"]'), toastTimer;
  function refuse() {
    if (!toast) return;
    toast.hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(function () { toast.hidden = true; }, 2200);
  }
  function hide() { if (shield) shield.hidden = false; root.classList.add("rd--hidden"); }
  function show() { if (shield) shield.hidden = true; root.classList.remove("rd--hidden"); }
  document.addEventListener("visibilitychange", function () { if (document.hidden) hide(); });
  window.addEventListener("blur", hide);
  if (shield) shield.addEventListener("click", function () { show(); window.focus(); });
  window.addEventListener("focus", function () { setTimeout(function () { if (document.hasFocus() && !document.hidden) show(); }, 150); });

  ["contextmenu", "dragstart", "copy", "cut", "selectstart"].forEach(function (ev) {
    document.addEventListener(ev, function (e) { e.preventDefault(); if (ev !== "selectstart" && ev !== "dragstart") refuse(); });
  });
  document.addEventListener("keydown", function (e) {
    var k = (e.key || "").toLowerCase();
    if (k === "printscreen" || k === "meta" && e.shiftKey) {
      hide(); refuse();
      try { navigator.clipboard.writeText(" "); } catch (_) {}
      return;
    }
    if ((e.ctrlKey || e.metaKey) && ["s", "p", "c", "a", "u", "x"].indexOf(k) > -1) { e.preventDefault(); refuse(); }
    if (e.metaKey && e.shiftKey && ["3", "4", "5", "s"].indexOf(k) > -1) { hide(); e.preventDefault(); }
  });
  document.addEventListener("keyup", function (e) {
    if ((e.key || "").toLowerCase() === "printscreen") { try { navigator.clipboard.writeText(" "); } catch (_) {} }
  });
  window.addEventListener("beforeprint", hide);

  // Pages: load an image only when it nears the screen; re-request sharper pixels when zoomed in.
  function width() { return zoom > 1.6 ? 2200 : zoom > 1.1 ? 1600 : 1100; }
  function load(img) {
    var src = img.getAttribute("data-src");
    if (!src) return;
    img.src = src + (src.indexOf("?") > -1 ? "&" : "?") + "w=" + width();
    img.setAttribute("data-w", width());
  }
  var io = "IntersectionObserver" in window ? new IntersectionObserver(function (items) {
    items.forEach(function (it) { if (it.isIntersecting) { load(it.target); io.unobserve(it.target); } });
  }, { rootMargin: "900px 0px" }) : null;
  root.querySelectorAll("img[data-src]").forEach(function (img) { io ? io.observe(img) : load(img); });

  function applyZoom() {
    root.style.setProperty("--rd-zoom", zoom);
    if (zoomEl) zoomEl.textContent = Math.round(zoom * 100) + "%";
    root.querySelectorAll("img[data-src]").forEach(function (img) {
      if (img.src && String(width()) !== img.getAttribute("data-w")) load(img);
    });
  }
  root.addEventListener("click", function (e) {
    var b = e.target.closest("[data-act]");
    if (!b) return;
    var act = b.getAttribute("data-act");
    if (act === "zoom-in") { zoom = Math.min(zoom + 0.25, 2.5); applyZoom(); }
    if (act === "zoom-out") { zoom = Math.max(zoom - 0.25, 0.5); applyZoom(); }
    if (act === "fullscreen") {
      var d = document;
      if (d.fullscreenElement) d.exitFullscreen(); else if (root.requestFullscreen) root.requestFullscreen();
    }
  });

  // Current page indicator.
  if (pageEl && stages[0] && "IntersectionObserver" in window) {
    var seen = new IntersectionObserver(function (items) {
      items.forEach(function (it) { if (it.isIntersecting) pageEl.textContent = it.target.getAttribute("data-n"); });
    }, { root: stages[0], threshold: 0.5 });
    root.querySelectorAll(".rd-page").forEach(function (p) { seen.observe(p); });
  }
  if (stages[0]) stages[0].focus({ preventScroll: true });
})();
