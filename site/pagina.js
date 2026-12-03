// Comportamento da landing (fora do HTML para a CSP não precisar de script inline, LST-79).
document.documentElement.classList.add("js");
document.getElementById("copiar").addEventListener("click", async (e) => {
  const b = e.currentTarget, txt = document.getElementById("email-txt");
  try { await navigator.clipboard.writeText(txt.textContent); b.textContent = "copiado"; }
  catch { const r = document.createRange(); r.selectNodeContents(txt); const s = getSelection(); s.removeAllRanges(); s.addRange(r); b.textContent = "selecionado"; }
  setTimeout(() => (b.textContent = "copiar e-mail"), 1800);
});

// Tour dos módulos: abas com setas, Home e End (padrão WAI-ARIA). Sem JS, todos os módulos aparecem em sequência.
(() => {
  const lista = document.querySelector("[role=tablist]");
  const abas = [...lista.querySelectorAll("[role=tab]")];
  const mostrar = (aba, foco) => {
    abas.forEach((a) => {
      const ativa = a === aba;
      a.setAttribute("aria-selected", String(ativa));
      a.tabIndex = ativa ? 0 : -1;
      document.getElementById(a.getAttribute("aria-controls")).hidden = !ativa;
    });
    if (foco) aba.focus();
    aba.scrollIntoView({ block: "nearest", inline: "nearest" });
  };
  abas.forEach((a, i) => {
    a.addEventListener("click", () => mostrar(a, false));
    a.addEventListener("keydown", (e) => {
      const ir = { ArrowRight: i + 1, ArrowLeft: i - 1, Home: 0, End: abas.length - 1 }[e.key];
      if (ir === undefined) return;
      e.preventDefault();
      mostrar(abas[(ir + abas.length) % abas.length], true);
    });
  });
  lista.hidden = false;
  abas.forEach((a) => (document.getElementById(a.getAttribute("aria-controls")).hidden = a !== abas[0]));
})();

// Entrada suave ao rolar.
(() => {
  const els = document.querySelectorAll(".rev");
  if (!("IntersectionObserver" in window)) { els.forEach((el) => el.classList.add("visto")); return; }
  const io = new IntersectionObserver((itens) => itens.forEach((it) => {
    if (it.isIntersecting) { it.target.classList.add("visto"); io.unobserve(it.target); }
  }), { rootMargin: "0px 0px -8% 0px" });
  els.forEach((el) => io.observe(el));
})();
