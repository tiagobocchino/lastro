// LST-80 · QA contra o servidor real: leitura por papel (fontes, cargas, saas, bi/erros), tamanho do Pergunte e
// do corpo JSON, e o módulo Análises desligado (API 403 e portal sem o menu, console limpo em 375 e 1440 px).
// Uso: QA_SENHA=... QA_DEMO_SENHA=... node docs/testes/LST-80/qa.cjs   (vitrine semeada em 127.0.0.1:8002)
const { chromium } = require("playwright");
const fs = require("fs"), path = require("path");
const URL = (process.env.QA_URL || "http://127.0.0.1:8002").replace(/\/$/, "");
if (!/^http:\/\/127\.0\.0\.1(:\d+)?$/.test(URL)) { console.error("recuso: só 127.0.0.1 (o roteiro liga e desliga módulo)"); process.exit(1); }
const S = process.env.QA_SENHA, D = process.env.QA_DEMO_SENHA;
const CONTAS = { admin: ["admin@demo.lastro", D], gestor: ["gestor@qa.lastro", S], analista: ["analista@qa.lastro", S], revisor: ["rui@demo.lastro", D],
  demandante: ["ana@demo.lastro", D], operador: ["operador@qa.lastro", S], leitor: ["leitor@qa.lastro", S] };
const LEITURAS = { "/api/fontes": ["admin", "gestor", "analista", "demandante"], "/api/cargas": ["admin", "gestor", "analista"],
  "/api/saas": ["admin", "gestor", "analista"], "/api/bi/erros?texto=refresh": ["admin", "analista"] };
const testes = [];
const anota = (id, cenario, ok, resultado, evidencia = []) => { testes.push({ id, cenario, situacao: ok ? "passou" : "falhou", resultado, evidencia }); console.log(`${ok ? "ok " : "XX "} ${id}: ${resultado}`); };
const sessoes = {};
async function entrar(papel) {
  const [email, senha] = CONTAS[papel];
  const r = await fetch(`${URL}/api/login`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ email, senha }) });
  if (!r.ok) throw new Error(`login ${papel} ${r.status}`);
  return (sessoes[papel] = await r.json());
}
const get = (papel, rota) => fetch(URL + rota, { headers: { Authorization: `Bearer ${sessoes[papel].token}` } });
const enviar = (papel, rota, metodo, corpo) => fetch(URL + rota, { method: metodo, headers: { Authorization: `Bearer ${sessoes[papel].token}`, "Content-Type": "application/json" }, body: typeof corpo === "string" ? corpo : JSON.stringify(corpo) });

(async () => {
  for (const p of Object.keys(CONTAS)) await entrar(p);
  // 1) leitura por papel
  for (const p of Object.keys(CONTAS)) {
    const obtido = {}; let ok = true;
    for (const [rota, quem] of Object.entries(LEITURAS)) {
      const st = (await get(p, rota)).status; obtido[rota.split("?")[0]] = st;
      if (st !== (quem.includes(p) ? 200 : 403)) ok = false;
    }
    anota(`L80-papel-${p}`, `${p}: lê só o que o catálogo de módulos permite`, ok, Object.entries(obtido).map(([r, s]) => `${r} ${s}`).join("; "));
  }
  // 2) tamanho
  const longa = "valor vendido por vendedor ".repeat(12);
  const a = (await enviar("admin", "/api/demandas/1/pergunte", "POST", { pergunta: longa })).status;
  const b = (await enviar("admin", "/api/demandas/1/conversa", "POST", { pergunta: longa })).status;
  const c = (await enviar("admin", "/api/demandas/1/pergunte", "POST", { pergunta: "valor vendido por vendedor" })).status;
  anota("L80-pergunte-300", "Pergunte e conversa recusam mais de 300 caracteres; pergunta curta segue", a === 422 && b === 422 && c === 200, `324 caracteres: pergunte ${a}, conversa ${b}; pergunta curta: ${c}`);
  const g = await enviar("admin", "/api/demandas/1/pergunte", "POST", JSON.stringify({ pergunta: "a".repeat(1_100_000) }));
  anota("L80-json-1mb", "corpo JSON acima de 1 MB recusado antes de ser lido", g.status === 413 && g.headers.get("x-frame-options") === "DENY", `HTTP ${g.status}; X-Frame-Options ${g.headers.get("x-frame-options")}`);
  // 3) Análises desligado (sempre religa no fim)
  const rotas = ["/api/demandas", "/api/demandas/1", "/api/demandas/1/arquivo/pipeline", "/api/demandas/1/painel", "/api/demandas/1/dashboard", "/api/demandas/1/conversa", "/api/demandas/1/relatorio/looker"];
  const b0 = await chromium.launch();
  try {
    const off = await enviar("admin", "/api/modulos/analises", "PUT", { ligado: false });
    const st = {}; for (const r of rotas) st[r] = (await get("gestor", r)).status;
    anota("L80-desligado-api", "Análises desligado: listar, ver, arquivo, painel, dashboard, conversa e Looker respondem 403", off.ok && Object.values(st).every((v) => v === 403),
      `desligar ${off.status}; ${Object.entries(st).map(([r, s]) => `${r.replace("/api/demandas", "…")} ${s}`).join("; ")}`);
    for (const w of [375, 1440]) {
      const ctx = await b0.newContext({ viewport: { width: w, height: 900 }, locale: "pt-BR" });
      await ctx.addInitScript((s) => { try { if (window === window.top) sessionStorage.setItem("lastro", s); } catch {} }, JSON.stringify(sessoes.gestor));
      const pg = await ctx.newPage(); const erros = [];
      pg.on("pageerror", (e) => erros.push(e.message)); pg.on("console", (m) => m.type() === "error" && erros.push(m.text().slice(0, 160)));
      await pg.goto(`${URL}/`); await pg.waitForFunction(() => typeof me !== "undefined" && me && me.menu); await pg.waitForLoadState("networkidle"); await pg.waitForTimeout(600);
      const menu = await pg.evaluate(() => me.menu.map((m) => m.id));
      const arq = `gestor-sem-analises-${w}.png`; await pg.screenshot({ path: path.join(__dirname, "capturas", arq) });
      anota(`L80-desligado-portal-${w}`, `gestor com Análises desligado em ${w} px: portal abre sem o menu Análises e sem erro no console`, !menu.includes("analises") && !erros.length,
        `menu: ${menu.join(", ")}; console: ${erros.length ? erros.join(" | ") : "limpo"}`, [`capturas/${arq}`]);
      await ctx.close();
    }
  } finally {
    const on = await enviar("admin", "/api/modulos/analises", "PUT", { ligado: true });
    anota("L80-religado", "Análises religado: a lista volta a responder", on.ok && (await get("gestor", "/api/demandas")).status === 200, `religar ${on.status}`);
    await b0.close();
  }
  // 4) papéis sem Conectores na lista de análises: o portal não pede /api/cargas (console limpo)
  const nav = await chromium.launch();
  for (const p of ["demandante", "revisor", "leitor"]) for (const w of [375, 1440]) {
    const ctx = await nav.newContext({ viewport: { width: w, height: 900 }, locale: "pt-BR" });
    await ctx.addInitScript((s) => { try { if (window === window.top) sessionStorage.setItem("lastro", s); } catch {} }, JSON.stringify(sessoes[p]));
    const pg = await ctx.newPage(); const erros = [], pedidos = [];
    pg.on("pageerror", (e) => erros.push(e.message)); pg.on("console", (m) => m.type() === "error" && erros.push(m.text().slice(0, 160)));
    pg.on("response", (r) => r.status() === 403 && pedidos.push(new globalThis.URL(r.url()).pathname));
    await pg.goto(`${URL}/`); await pg.waitForFunction(() => typeof me !== "undefined" && me && me.menu);
    await pg.evaluate(() => ir("analises")); await pg.waitForLoadState("networkidle"); await pg.waitForTimeout(800);
    const arq = `analises-${p}-${w}.png`; await pg.screenshot({ path: path.join(__dirname, "capturas", arq) });
    anota(`L80-lista-${p}-${w}`, `${p} em ${w} px: lista de análises sem nenhum 403 e console limpo`, !erros.length && !pedidos.length,
      `403: ${pedidos.length ? pedidos.join(", ") : "nenhum"}; console: ${erros.length ? erros.join(" | ") : "limpo"}`, [`capturas/${arq}`]);
    await ctx.close();
  }
  await nav.close();
  const passou = testes.filter((t) => t.situacao === "passou").length;
  fs.writeFileSync(path.join(__dirname, "resultado.json"), JSON.stringify({ url: URL, quando: new Date().toISOString(), passou, total: testes.length, testes }, null, 1));
  console.log(`${passou}/${testes.length} passaram`); process.exit(passou === testes.length ? 0 : 1);
})().catch((e) => { console.error(e); process.exit(1); });
