/* Diamond Learning: shared behaviour for every page. No dependencies, no inline script. */
(function () {
  "use strict";
  var root = document.documentElement;
  var reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  /* ---- scroll reveal: in on entry, out on exit, replays in both directions ---- */
  function setupReveal() {
    document.querySelectorAll("[data-stagger]").forEach(function (group) {
      Array.prototype.forEach.call(group.children, function (child, i) {
        if (!child.hasAttribute("data-reveal")) child.setAttribute("data-reveal", "");
        if (!child.style.getPropertyValue("--reveal-delay")) {
          child.style.setProperty("--reveal-delay", Math.min(i, 8) * 80 + "ms");
        }
      });
    });
    var items = document.querySelectorAll("[data-reveal]");
    if (!items.length) return;
    if (reduceMotion || !("IntersectionObserver" in window)) {
      items.forEach(function (el) { el.classList.add("visible"); fillBars(el, true); });
      return;
    }
    var io = new IntersectionObserver(function (entries) {
      entries.forEach(function (entry) {
        // very tall elements can never reach a high ratio, so also accept "a good chunk of the screen"
        var show = entry.isIntersecting &&
          (entry.intersectionRatio >= 0.12 || entry.intersectionRect.height >= window.innerHeight * 0.35);
        entry.target.classList.toggle("visible", show);
        fillBars(entry.target, show);
      });
    }, { threshold: [0, 0.12, 0.35], rootMargin: "0px 0px -5% 0px" });
    items.forEach(function (el) { io.observe(el); });
  }

  /* progress bars grow when they scroll into view (width comes from data-progress) */
  function fillBars(scope, on) {
    var bars = scope.matches && scope.matches("[data-progress]") ? [scope] : [];
    if (scope.querySelectorAll) bars = bars.concat(Array.prototype.slice.call(scope.querySelectorAll("[data-progress]")));
    bars.forEach(function (bar) { bar.style.width = on ? bar.getAttribute("data-progress") + "%" : "0"; });
  }
  function setupBars() {
    var bars = document.querySelectorAll("[data-progress]");
    bars.forEach(function (bar) {
      if (bar.closest("[data-reveal]")) return; // the reveal observer drives it
      bar.style.width = bar.getAttribute("data-progress") + "%";
    });
  }

  /* ---- header: shadow on scroll, mobile menu ---- */
  function setupHeader() {
    var header = document.querySelector(".site-header");
    if (header) {
      var onScroll = function () { header.classList.toggle("is-scrolled", window.scrollY > 8); };
      window.addEventListener("scroll", onScroll, { passive: true });
      onScroll();
    }
    var toggle = document.querySelector(".menu-toggle");
    var nav = document.getElementById("site-nav");
    if (!toggle || !nav) return;
    function setOpen(open) {
      toggle.setAttribute("aria-expanded", open ? "true" : "false");
      nav.classList.toggle("is-open", open);
    }
    toggle.addEventListener("click", function () { setOpen(toggle.getAttribute("aria-expanded") !== "true"); });
    document.addEventListener("keydown", function (e) { if (e.key === "Escape") setOpen(false); });
    nav.addEventListener("click", function (e) { if (e.target.closest("a")) setOpen(false); });
  }

  /* ---- confirm dialogs without inline handlers: <form data-confirm="Are you sure?"> ---- */
  function setupConfirm() {
    document.addEventListener("submit", function (e) {
      var msg = e.target.getAttribute && e.target.getAttribute("data-confirm");
      if (msg && !window.confirm(msg)) e.preventDefault();
    });
  }

  /* ---- library filters: submit when a select changes (the form still works without JS) ---- */
  function setupAutoSubmit() {
    document.querySelectorAll("form[data-autosubmit]").forEach(function (form) {
      form.querySelectorAll("select").forEach(function (s) { s.addEventListener("change", function () { form.submit(); }); });
    });
  }

  /* ---- show/hide on every password field (progressive enhancement) ---- */
  function setupPasswordToggles() {
    document.querySelectorAll('input[type="password"]').forEach(function (input) {
      var wrap = document.createElement("span");
      wrap.className = "pw-wrap";
      input.parentNode.insertBefore(wrap, input);
      wrap.appendChild(input);
      var btn = document.createElement("button");
      btn.type = "button";
      btn.className = "pw-toggle";
      btn.textContent = "Show";
      btn.setAttribute("aria-label", "Show password");
      btn.setAttribute("aria-pressed", "false");
      btn.addEventListener("click", function () {
        var show = input.type === "password";
        input.type = show ? "text" : "password";
        btn.textContent = show ? "Hide" : "Show";
        btn.setAttribute("aria-label", show ? "Hide password" : "Show password");
        btn.setAttribute("aria-pressed", show ? "true" : "false");
      });
      wrap.appendChild(btn);
    });
  }

  function setupSlides() {
    var box = document.querySelector("[data-slides]");
    if (!box) return;
    var slides = box.querySelectorAll(".hero-slide");
    if (slides.length < 2) return;
    if (window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    var i = 0;
    setInterval(function () {
      var old = slides[i];
      i = (i + 1) % slides.length;
      old.classList.remove("is-active");
      old.classList.add("is-prev");
      slides[i].classList.remove("is-prev");
      slides[i].classList.add("is-active");
      setTimeout(function () { old.classList.remove("is-prev"); }, 2600);
    }, 5000);
  }

  root.classList.remove("no-js");
  root.classList.add("js");
  document.addEventListener("DOMContentLoaded", function () {
    setupHeader();
    setupConfirm();
    setupPasswordToggles();
    setupAutoSubmit();
    setupBars();
    setupReveal();
    setupSlides();
  });
})();
