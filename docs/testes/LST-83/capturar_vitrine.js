// LST-83 · Capturas do portal para a landing (servidor local semeado por semear_vitrine.py).
// Uso: QA_DEMO_SENHA=<senha> node docs/testes/LST-83/capturar_vitrine.js [nome ...]
// Grava PNGs em docs/testes/LST-83/capturas-vitrine/. Só aceita http://127.0.0.1.
const { chromium } = require("playwright");
const path = require("path");

const URL = (process.env.QA_URL || "http://127.0.0.1:8002").replace(/\/$/, "");
if (!/^http:\/\/127\.0\.0\.1(:\d+)?$/.test(URL)) { console.error("recuso: só 127.0.0.1"); process.exit(1); }
const SENHA = process.env.QA_DEMO_SENHA;
if (!SENHA) { console.error("defina QA_DEMO_SENHA"); process.exit(1); }
const SAIDA = path.join(__dirname, "capturas-vitrine");
const pausa = (ms) => new Promise((r) => setTimeout(r, ms));

// nome → { viewport, passos(page) }
const DESK = { width: 1440, height: 900 }, FONE = { width: 390, height: 844 };
const CAPTURAS = {
  inicio: { vp: DESK, f: (p) => p.evaluate(() => ir("inicio")) },
  indicadores: { vp: DESK, f: (p) => p.evaluate(() => ir("indicadores")) },
  analise: { vp: DESK, f: (p) => p.evaluate(() => ir("analises", 1)) },
  dashboard: { vp: DESK, f: async (p) => {
    await p.evaluate(() => ir("analises", 1)); await esperar(p);
    await p.evaluate(() => document.querySelector("#sec-painel").scrollIntoView({ block: "start" }));
  } },
  pergunte: { vp: DESK, f: async (p) => {
    await p.evaluate(() => ir("analises", 1)); await esperar(p);
    await p.fill("#perg-txt", "valor vendido por estado por mês");
    await p.click("#perg-ir"); await p.waitForSelector("#perg-res h3");
    await p.evaluate(() => { const y = document.querySelector("#sec-pergunte").getBoundingClientRect().top + scrollY - 24; scrollTo(0, y); });
  } },
  crm: { vp: DESK, f: (p) => p.evaluate(() => ir("crm", "funil")) },
  tarefas: { vp: DESK, f: (p) => p.evaluate(() => ir("tarefas", "equipe")) },
  financeiro: { vp: DESK, f: (p) => p.evaluate(() => ir("financeiro", "resumo")) },
  dre: { vp: DESK, f: (p) => p.evaluate(() => ir("financeiro", "dre")) },
  bi: { vp: DESK, f: (p) => p.evaluate(() => ir("bi")) },
  conectores: { vp: DESK, f: (p) => p.evaluate(() => ir("conectores")) },
  "inicio-celular": { vp: FONE, f: (p) => p.evaluate(() => ir("inicio")) },
  "crm-celular": { vp: FONE, f: (p) => p.evaluate(() => ir("crm", "funil")) },
};

async function esperar(p) { await p.waitForLoadState("networkidle"); await pausa(600); }

(async () => {
  const r = await fetch(`${URL}/api/login`, { method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email: "admin@demo.lastro", senha: SENHA }) });
  if (!r.ok) throw new Error(`login ${r.status}`);
  const sessao = await r.json();
  const nomes = process.argv.slice(2).length ? process.argv.slice(2) : Object.keys(CAPTURAS);
  const browser = await chromium.launch();
  for (const nome of nomes) {
    const c = CAPTURAS[nome];
    const ctx = await browser.newContext({ viewport: c.vp, deviceScaleFactor: 2, colorScheme: "light", locale: "pt-BR", timezoneId: "America/Sao_Paulo" });
    await ctx.addInitScript((s) => { try { if (window === window.top) sessionStorage.setItem("lastro", s); } catch {} }, JSON.stringify(sessao));
    const page = await ctx.newPage();
    const erros = [];
    page.on("pageerror", (e) => erros.push(e.message));
    page.on("console", (m) => { if (m.type() === "error") erros.push(m.text()); });
    await page.goto(`${URL}/`); await page.waitForFunction(() => typeof me !== "undefined" && me && me.menu);
    await esperar(page);
    await c.f(page); await esperar(page);
    const largura = await page.evaluate(() => document.documentElement.scrollWidth);
    await page.screenshot({ path: path.join(SAIDA, `${nome}.png`) });
    console.log(nome, "ok", `scrollWidth=${largura}`, erros.length ? `erros: ${erros.join(" | ")}` : "");
    await ctx.close();
  }
  await browser.close();
})().catch((e) => { console.error(e); process.exit(1); });
