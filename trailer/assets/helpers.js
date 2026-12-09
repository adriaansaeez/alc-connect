// Utilidades compartidas por las escenas. Todo determinista: nada de azar ni de tiempo real.
window.ALCH = {
  // Dibuja una cuadrícula de píxeles ("." = transparente) dentro de un <svg> y devuelve los <rect> por columna.
  pixels(svg, rows, colorOf, size) {
    const ns = "http://www.w3.org/2000/svg";
    const w = rows[0].length, h = rows.length;
    svg.setAttribute("viewBox", `0 0 ${w * size} ${h * size}`);
    svg.setAttribute("width", w * size);
    svg.setAttribute("height", h * size);
    const cols = Array.from({ length: w }, () => []);
    rows.forEach((row, y) => [...row].forEach((c, x) => {
      if (c === ".") return;
      const r = document.createElementNS(ns, "rect");
      r.setAttribute("x", x * size); r.setAttribute("y", y * size);
      r.setAttribute("width", size + 0.5); r.setAttribute("height", size + 0.5);
      r.setAttribute("fill", colorOf(c));
      svg.appendChild(r); cols[x].push(r);
    }));
    return cols;
  },
  banner(svg, size) { return this.pixels(svg, ALC.pixels, (c) => ALC.pal[c], size); },
  wordmark(svg, size, color) { return this.pixels(svg, ALC.wordmark, () => color, size); },
  // Contador numérico controlado por el timeline.
  count(tl, el, from, to, at, dur, fmt = (v) => Math.round(v)) {
    const o = { v: from };
    tl.fromTo(o, { v: from }, { v: to, duration: dur, ease: "power1.inOut", onUpdate: () => { el.textContent = fmt(o.v); } }, at);
    tl.set(el, { textContent: fmt(from) }, 0);
  },
  // Escribe un texto letra a letra (por pasos) en un elemento.
  type(tl, el, text, at, cps = 28) {
    const o = { n: 0 };
    tl.set(el, { textContent: "" }, 0);
    tl.fromTo(o, { n: 0 }, { n: text.length, duration: text.length / cps, ease: "none",
      onUpdate: () => { el.textContent = text.slice(0, Math.round(o.n)); } }, at);
  },
  // Barra de estado y barra de inicio de un iPhone dentro de .scr
  iphone(scr) {
    const sb = document.createElement("div"); sb.className = "sb";
    sb.innerHTML = '<span class="tm">9:41</span><i class="di"></i>' +
      '<svg width="96" height="18" viewBox="0 0 96 18"><g fill="#000"><rect x="0" y="12" width="4" height="6" rx="1"/><rect x="6" y="9" width="4" height="9" rx="1"/><rect x="12" y="5" width="4" height="13" rx="1"/><rect x="18" y="1" width="4" height="17" rx="1"/>' +
      '<path d="M38 4.5a14 14 0 0 1 18 0l-2 2.2a11 11 0 0 0-14 0zM41.5 8.4a9 9 0 0 1 11 0l-2 2.2a6 6 0 0 0-7 0zM45 12.3a3.5 3.5 0 0 1 4 0L47 15z"/>' +
      '<rect x="64" y="2" width="27" height="14" rx="4" fill="none" stroke="#000" stroke-opacity=".4" stroke-width="1.5"/><rect x="66.5" y="4.5" width="22" height="9" rx="2"/><rect x="92.5" y="7" width="2" height="5" rx="1" fill-opacity=".4"/></g></svg>';
    scr.appendChild(sb);
    const h = document.createElement("div"); h.className = "home"; scr.appendChild(h);
  },
  // Teclado de iOS en español
  keyboard(el, sug = ["el", "la", "de"]) {
    const row = (ks) => '<div class="row">' + ks.map((k) => {
      const c = k.length > 1 ? (k === "espacio" ? "k sp" : "k g") : "k";
      return '<i class="' + c + '" style="font-style:normal">' + k + "</i>"; }).join("") + "</div>";
    el.innerHTML = '<div class="sug">' + sug.map((w) => "<span>" + w + "</span>").join("") + "</div>" +
      row("qwertyuiop".split("")) + row("asdfghjklñ".split("")) + row(["⇧", ..."zxcvbnm".split(""), "⌫"]) + row(["123", "espacio", "intro"]);
  },
};
