// LST-84 · QA do portal nas telas corrigidas: rolagem lateral e axe (WCAG 2.1 AA) em 375 e 1440 px, console limpo.
// Uso: QA_DEMO_SENHA=<senha> AXE=<axe.min.js> node docs/testes/LST-84/qa_portal.cjs   (servidor semeado em 127.0.0.1:8002)
// Grava docs/testes/LST-84/resultado-portal.json.
const { chromium } = require("playwright");
const fs = require("fs"), path = require("path");
const URL = (process.env.QA_URL || "http://127.0.0.1:8002").replace(/\/$/, "");
if (!/^http:\/\/127\.0\.0\.1(:\d+)?$/.test(URL)) { console.error("recuso: só 127.0.0.1"); process.exit(1); }
const AXE = fs.readFileSync(process.env.AXE, "utf8");
const TELAS = [["inicio", 'ir("inicio")'], ["analise-1", 'ir("analises", 1)'], ["analise-2", 'ir("analises", 2)'], ["crm", 'ir("crm", "funil")'],
  ["financeiro", 'ir("financeiro", "resumo")'], ["indicadores", 'ir("indicadores")'], ["bi", 'ir("bi")']];
const testes = [];
const anota = (id, cenario, ok, resultado) => { testes.push({ id, cenario, situacao: ok ? "passou" : "falhou", resultado, evidencia: [] }); console.log(`${ok ? "ok " : "XX "} ${id}: ${resultado}`); };
(async () => {
  const r = await fetch(`${URL}/api/login`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ email: "admin@demo.lastro", senha: process.env.QA_DEMO_SENHA }) });
  if (!r.ok) throw new Error(`login ${r.status}`);
  const sessao = JSON.stringify(await r.json());
  const b = await chromium.launch();
  for (const w of [375, 1440]) for (const [nome, js] of TELAS) {
    const ctx = await b.newContext({ viewport: { width: w, height: 900 }, locale: "pt-BR" });
    await ctx.addInitScript((s) => { try { if (window === window.top) sessionStorage.setItem("lastro", s); } catch {} }, sessao);
    const p = await ctx.newPage(); const erros = [];
    p.on("pageerror", (e) => erros.push(e.message)); p.on("console", (m) => m.type() === "error" && erros.push(m.text().slice(0, 160)));
    await p.goto(`${URL}/`); await p.waitForFunction(() => typeof me !== "undefined" && me && me.menu);
    await p.evaluate(js); await p.waitForLoadState("networkidle"); await p.waitForTimeout(800);
    const rol = await p.evaluate(() => document.documentElement.scrollWidth - innerWidth);
    await p.evaluate(AXE + "\n;0")  // via CDP: a CSP (LST-79) barra script inline injetado;
    const axe = await p.evaluate(async () => (await axe.run(document, { runOnly: { type: "tag", values: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"] } })).violations.map((v) => `${v.id} (${v.nodes.length}): ${v.nodes[0].target.join(" ")}`));
    anota(`L84-${nome}-${w}`, `${nome} em ${w} px: sem rolagem lateral, axe limpo, console limpo`, rol <= 0 && !axe.length && !erros.length,
      `rolagem ${rol}; axe: ${axe.length ? axe.join("; ") : "0"}; console: ${erros.length ? erros.join(" | ") : "limpo"}`);
    await ctx.close();
  }
  await b.close();
  const passou = testes.filter((t) => t.situacao === "passou").length;
  fs.writeFileSync(path.join(__dirname, "resultado-portal.json"), JSON.stringify({ url: URL, quando: new Date().toISOString(), passou, total: testes.length, testes }, null, 1));
  console.log(`${passou}/${testes.length} passaram`); process.exit(passou === testes.length ? 0 : 1);
})().catch((e) => { console.error(e); process.exit(1); });
