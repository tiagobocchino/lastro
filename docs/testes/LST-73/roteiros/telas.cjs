// LST-73 · R1 telas: Playwright em 375 e 1440 px, com axe, console, rolagem lateral, [hidden] visível e XSS.
// Uso: QA_URL=http://127.0.0.1:8000 QA_SENHA=... QA_DEMO_SENHA=... AXE=<caminho do axe.min.js> node docs/testes/LST-73/roteiros/telas.cjs
// Grava docs/testes/LST-73/telas/resultado.json e as capturas em docs/testes/LST-73/telas/capturas/.
const { chromium } = require("playwright");
const fs = require("fs");
const path = require("path");

const URL = (process.env.QA_URL || "http://127.0.0.1:8000").replace(/\/$/, "");
const SAIDA = path.join(__dirname, "..", "telas", process.env.QA_ROTULO || "local");
const CAP = path.join(SAIDA, "capturas");
fs.mkdirSync(CAP, { recursive: true });
const AXE = fs.readFileSync(process.env.AXE, "utf8");
const S = process.env.QA_SENHA, D = process.env.QA_DEMO_SENHA;
const CONTAS = {
  admin: ["admin@demo.lastro", D], demandante: ["ana@demo.lastro", D], revisor: ["rui@demo.lastro", D],
  gestor: ["gestor@qa.lastro", S], operador: ["operador@qa.lastro", S], leitor: ["leitor@qa.lastro", S], analista: ["analista@qa.lastro", S],
};
if (process.env.QA_CONTAS) Object.assign(CONTAS, JSON.parse(process.env.QA_CONTAS));  // produção: só a conta de QA
const sub = (r, a) => `ir(${JSON.stringify(r)}, ${JSON.stringify(a)})`;
const PADRAO = {
  admin: [["inicio", sub("inicio")], ["analises", sub("analises")], ["analise-1", sub("analises", 1)], ["nova-analise", "telaNova()"],
    ["painel-1", "telaPainel(1)"], ["conversa-1", "telaConversa(1)"], ["looker-1", "telaLooker(1)"], ["conectores", sub("conectores")],
    ["bi", sub("bi")], ["indicadores", sub("indicadores")], ["config-modulos", sub("configuracoes", "modulos")],
    ["config-equipe", sub("configuracoes", "equipe")], ["config-ia", sub("configuracoes", "ia")], ["conta", sub("conta")],
    ...["funil", "clientes", "atividades", "importar", "ajustes"].map((k) => [`crm-${k}`, sub("crm", k)]),
    ...["minhas", "equipe", "atrasadas", "concluidas"].map((k) => [`tarefas-${k}`, sub("tarefas", k)]),
    ...["resumo", "contas", "dre", "fechamento", "importar", "ajustes"].map((k) => [`fin-${k}`, sub("financeiro", k)])],
  demandante: [["inicio", sub("inicio")], ["analises", sub("analises")], ["nova-analise", "telaNova()"], ["conta", sub("conta")]],
  revisor: [["analises", sub("analises")], ["analise-1", sub("analises", 1)], ["painel-1", "telaPainel(1)"]],
  gestor: [["inicio", sub("inicio")], ["crm-funil", sub("crm", "funil")], ["tarefas-equipe", sub("tarefas", "equipe")], ["fin-resumo", sub("financeiro", "resumo")]],
  operador: [["crm-clientes", sub("crm", "clientes")], ["tarefas-minhas", sub("tarefas", "minhas")]],
  leitor: [["inicio", sub("inicio")], ["indicadores", sub("indicadores")], ["tarefas-minhas", sub("tarefas", "minhas")]],
  analista: [["indicadores", sub("indicadores")], ["analises", sub("analises")]],
};
const ROTEIRO = process.env.QA_ROTEIRO ? JSON.parse(process.env.QA_ROTEIRO) : PADRAO;
const LARGURAS = [375, 1440];

async function login(email, senha) {
  const r = await fetch(`${URL}/api/login`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ email, senha }) });
  if (!r.ok) throw new Error(`login ${email}: ${r.status}`);
  return r.json();
}

async function medir(page, nome, largura, erros) {
  await page.waitForLoadState("networkidle").catch(() => {});
  await page.waitForTimeout(400);
  const m = await page.evaluate(() => ({
    rolagem: document.documentElement.scrollWidth - window.innerWidth,
    hiddenVisiveis: [...document.querySelectorAll("[hidden]")].filter((e) => e.offsetParent !== null).map((e) => e.id || e.className || e.tagName).slice(0, 5),
    xss: Boolean(window.__xss),
    titulo: (document.querySelector("#painel h1, main h1, h1") || {}).textContent || "",
    erroTela: [...document.querySelectorAll(".erro-msg, [role=alert].erro")].map((e) => e.textContent.trim()).filter(Boolean).slice(0, 3),
  }));
  await page.evaluate(AXE + "\n;0")  // via CDP: a CSP (LST-79) barra script inline injetado;
  const axe = await page.evaluate(async () => {
    const r = await window.axe.run(document, { runOnly: { type: "tag", values: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"] } });
    return r.violations.map((v) => ({ id: v.id, impacto: v.impact, nos: v.nodes.length, alvo: v.nodes[0] && v.nodes[0].target.join(" ") }));
  });
  const arq = `${nome}-${largura}.png`;
  await page.screenshot({ path: path.join(CAP, arq), fullPage: largura === 375 ? false : true });
  return { tela: nome, largura, ...m, axe, console: erros.splice(0), captura: `capturas/${arq}` };
}

(async () => {
  const navegador = await chromium.launch();
  const resultado = [];
  // telas sem sessão: login, site e descadastro
  for (const largura of LARGURAS) {
    const ctx = await navegador.newContext({ viewport: { width: largura, height: 900 } });
    const page = await ctx.newPage();
    const erros = [];
    page.on("console", (m) => m.type() === "error" && erros.push(m.text().slice(0, 200)));
    page.on("pageerror", (e) => erros.push(`pageerror: ${e.message.slice(0, 200)}`));
    for (const [nome, rota] of [["login", "/"], ["site", "/site/"], ["descadastrar", "/descadastrar?t=invalido"]]) {
      await page.goto(URL + rota);
      resultado.push({ papel: "visitante", ...(await medir(page, `visitante-${nome}`, largura, erros)) });
    }
    await ctx.close();
  }
  for (const [papel, telas] of Object.entries(ROTEIRO)) {
    if (!CONTAS[papel]) continue;
    const sessao = await login(...CONTAS[papel]);
    for (const largura of LARGURAS) {
      const ctx = await navegador.newContext({ viewport: { width: largura, height: 900 } });
      await ctx.addInitScript((s) => { try { if (window === window.top) sessionStorage.setItem("lastro", JSON.stringify(s)); } catch {} }, sessao);
      const page = await ctx.newPage();
      const erros = [];
      page.on("console", (m) => m.type() === "error" && erros.push(m.text().slice(0, 200)));
      page.on("pageerror", (e) => erros.push(`pageerror: ${e.message.slice(0, 200)}`));
      await page.goto(URL + "/");
      await page.waitForSelector("#painel", { timeout: 30000 });
      for (const [nome, js] of telas) {
        const t0 = Date.now();
        try { await page.evaluate(`(async () => { await ${js}; })()`); } catch (e) { erros.push(`navegação: ${String(e).slice(0, 200)}`); }
        const r = await medir(page, `${papel}-${nome}`, largura, erros);
        resultado.push({ papel, ms: Date.now() - t0, ...r });
        process.stdout.write(`${papel} ${nome} ${largura}: rol=${r.rolagem} axe=${r.axe.length} cons=${r.console.length}${r.xss ? " XSS!" : ""}\n`);
      }
      await ctx.close();
    }
  }
  await navegador.close();
  fs.writeFileSync(path.join(SAIDA, "resultado.json"), JSON.stringify({ url: URL, quando: new Date().toISOString(), telas: resultado }, null, 1));
  console.log(`${resultado.length} medições → ${SAIDA}/resultado.json`);
})();
