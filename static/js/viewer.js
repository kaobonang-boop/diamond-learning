// PDF viewer built on a self-hosted PDF.js. Documents are streamed from an access-checked Django view.
const viewers = document.querySelectorAll("[data-viewer]");
if (viewers.length) {
  const first = viewers[0].dataset;
  const pdfjs = await import(first.pdfjs);
  pdfjs.GlobalWorkerOptions.workerSrc = first.worker;
  viewers.forEach((el) => init(el, pdfjs));
}

function init(root, pdfjs) {
  const $ = (s) => root.querySelector(s);
  const stage = $('[data-role="stage"]');
  const wrap = $('[data-role="wrap"]');
  const message = $('[data-role="message"]');
  const pageEl = $('[data-role="page"]');
  const pagesEl = $('[data-role="pages"]');
  const zoomEl = $('[data-role="zoom"]');
  let pdf = null, scale = 1, fitScale = 1, current = 1, token = 0;
  const canvases = [];

  const fail = (text) => { message.textContent = text; message.hidden = false; };

  async function load() {
    try {
      const task = pdfjs.getDocument({
        url: root.dataset.src, isEvalSupported: false, disableRange: true, disableStream: true,
        standardFontDataUrl: root.dataset.fonts, withCredentials: true,
      });
      pdf = await task.promise;
    } catch (e) {
      fail("This document could not be opened. Please refresh, or sign in again.");
      return;
    }
    pagesEl.textContent = pdf.numPages;
    message.hidden = true;
    await fit();
  }

  async function fit() {
    const page = await pdf.getPage(1);
    const base = page.getViewport({ scale: 1 });
    fitScale = Math.max(0.3, (stage.clientWidth - 32) / base.width);
    scale = fitScale;
    render();
  }

  async function render() {
    const mine = ++token;
    wrap.querySelectorAll("canvas").forEach((c) => c.remove());
    canvases.length = 0;
    zoomEl.textContent = Math.round((scale / fitScale) * 100) + "%";
    const dpr = window.devicePixelRatio || 1;
    for (let n = 1; n <= pdf.numPages; n++) {
      if (mine !== token) return;
      const page = await pdf.getPage(n);
      const vp = page.getViewport({ scale: scale * dpr });
      const canvas = document.createElement("canvas");
      canvas.width = vp.width; canvas.height = vp.height;
      canvas.style.width = vp.width / dpr + "px";   // CSSOM, allowed under the strict CSP
      canvas.style.height = vp.height / dpr + "px";
      canvas.dataset.page = n;
      wrap.appendChild(canvas);
      canvases.push(canvas);
      await page.render({ canvasContext: canvas.getContext("2d"), viewport: vp }).promise;
    }
  }

  function go(n) {
    current = Math.min(Math.max(1, n), pdf.numPages);
    pageEl.textContent = current;
    const c = canvases[current - 1];
    if (c) stage.scrollTo({ top: c.offsetTop - wrap.offsetTop - 8, behavior: "smooth" });
  }

  stage.addEventListener("scroll", () => {
    const mid = stage.scrollTop + stage.clientHeight / 3;
    for (let i = canvases.length - 1; i >= 0; i--) {
      if (canvases[i].offsetTop - wrap.offsetTop <= mid) { current = i + 1; pageEl.textContent = current; break; }
    }
  }, { passive: true });

  root.addEventListener("click", (e) => {
    const act = e.target.closest("[data-act]")?.dataset.act;
    if (!act || !pdf) return;
    if (act === "prev") go(current - 1);
    if (act === "next") go(current + 1);
    if (act === "zoom-in") { scale = Math.min(scale * 1.2, fitScale * 4); render(); }
    if (act === "zoom-out") { scale = Math.max(scale / 1.2, fitScale * 0.4); render(); }
    if (act === "fit") { scale = fitScale; render(); }
    if (act === "fullscreen") { document.fullscreenElement ? document.exitFullscreen() : root.requestFullscreen?.(); }
  });

  stage.addEventListener("keydown", (e) => {
    if (!pdf) return;
    if (e.key === "ArrowRight" || e.key === "PageDown") { go(current + 1); }
    if (e.key === "ArrowLeft" || e.key === "PageUp") { go(current - 1); }
  });

  load();
}
