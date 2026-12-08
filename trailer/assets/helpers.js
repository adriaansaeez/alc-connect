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
};
