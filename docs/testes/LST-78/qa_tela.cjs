// LST-78 · Tempo até a tela Início aparecer no portal (login já feito), com o banco a 120 ms de ida e volta,
// em 375 e 1440 px (média de 3), console limpo; e 20 pedidos simultâneos de /api/inicio.
// Uso: QA_URL=http://127.0.0.1:8010 QA_ROTULO=antes|depois node docs/testes/LST-78/qa_tela.cjs
// Produção: QA_URL=<url> QA_ROTULO=producao QA_EMAIL=<e-mail> QA_SENHA=<senha> (grava em producao/)
const { chromium } = require("playwright");
const fs = require("fs"), path = require("path");
const URL = process.env.QA_URL, ROT = process.env.QA_ROTULO || "depois";
const SAIDA = ROT === "producao" ? path.join(__dirname, "producao") : __dirname;
const CAP = path.join(SAIDA, "capturas"); fs.mkdirSync(CAP, { recursive: true });
(async () => {
  const r = await fetch(`${URL}/api/login`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ email: process.env.QA_EMAIL || "adm@acme", senha: process.env.QA_SENHA || "senha-longa-de-teste" }) });
  const sessao = await r.json(); const out = { rotulo: ROT, telas: [], simultaneos: null };
  const b = await chromium.launch();
  for (const w of [375, 1440]) {
    const tempos = []; let erros = [];
    for (let i = 0; i < 3; i++) {
      const ctx = await b.newContext({ viewport: { width: w, height: 900 }, locale: "pt-BR" });
      await ctx.addInitScript((s) => { try { if (window === window.top) sessionStorage.setItem("lastro", s); } catch {} }, JSON.stringify(sessao));
      const p = await ctx.newPage(); erros = [];
      p.on("pageerror", (e) => erros.push(e.message)); p.on("console", (m) => m.type() === "error" && erros.push(m.text().slice(0, 160)));
      const t0 = Date.now();
      await p.goto(`${URL}/`);
      await p.waitForSelector("#cockpit:not([aria-busy]) section", { timeout: 120000 });
      await p.waitForLoadState("networkidle");
      tempos.push((Date.now() - t0) / 1000);
      if (i === 2) await p.screenshot({ path: path.join(CAP, `inicio-${ROT}-${w}.png`) });
      await ctx.close();
    }
    const media = +(tempos.reduce((a, x) => a + x, 0) / tempos.length).toFixed(2);
    out.telas.push({ largura: w, tempos, media, console: erros });
    console.log(`${ROT} ${w}px: Início em ${media} s (${tempos.join(", ")}); console ${erros.length ? erros.join(" | ") : "limpo"}`);
  }
  await b.close();
  const t0 = Date.now();
  const lat = await Promise.all(Array.from({ length: 20 }, async () => { const s = Date.now(); const x = await fetch(`${URL}/api/inicio`, { headers: { Authorization: `Bearer ${sessao.token}` } }); return [x.status, (Date.now() - s) / 1000]; }));
  const ord = lat.map((x) => x[1]).sort((a, b) => a - b);
  out.simultaneos = { pedidos: 20, ok: lat.filter((x) => x[0] === 200).length, p50: ord[9], p95: ord[18], total_s: (Date.now() - t0) / 1000 };
  console.log(`${ROT} 20 simultâneos: ${out.simultaneos.ok}/20 ok; p50 ${ord[9]} s; p95 ${ord[18]} s`);
  fs.writeFileSync(path.join(SAIDA, `tela-${ROT}.json`), JSON.stringify(out, null, 1));
})().catch((e) => { console.error(e); process.exit(1); });
