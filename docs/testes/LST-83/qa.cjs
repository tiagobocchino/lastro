// LST-83 · QA da landing nova: rolagem lateral de 320 a 1440 px, axe (WCAG 2.1 AA), console, imagens,
// abas dos módulos pelo teclado e a demonstração "teste com a sua planilha" de ponta a ponta (planilha de exemplo).
// Uso: QA_URL=http://127.0.0.1:8002 AXE=<axe.min.js> node docs/testes/LST-83/qa.cjs
// Grava docs/testes/LST-83/resultado.json e as capturas em docs/testes/LST-83/capturas/.
const { chromium } = require("playwright");
const fs = require("fs");
const path = require("path");

const URL = (process.env.QA_URL || "http://127.0.0.1:8002").replace(/\/$/, "") + "/site/";
const SAIDA = __dirname, CAP = path.join(SAIDA, "capturas");
fs.mkdirSync(CAP, { recursive: true });
const AXE = fs.readFileSync(process.env.AXE, "utf8");
const LARGURAS = [320, 375, 768, 1024, 1440];
const testes = [];
const anota = (id, cenario, ok, resultado, evidencia = []) => {
  testes.push({ id, cenario, situacao: ok ? "passou" : "falhou", resultado, evidencia });
  console.log(`${ok ? "ok " : "XX "} ${id} ${cenario}: ${resultado}`);
};

(async () => {
  const nav = await chromium.launch();
  for (const largura of LARGURAS) {
    const ctx = await nav.newContext({ viewport: { width: largura, height: 900 }, deviceScaleFactor: largura <= 375 || largura === 1440 ? 2 : 1 });
    const page = await ctx.newPage();
    const erros = [];
    page.on("console", (m) => m.type() === "error" && erros.push(m.text().slice(0, 200)));
    page.on("pageerror", (e) => erros.push(`pageerror: ${e.message.slice(0, 200)}`));
    await page.goto(URL, { waitUntil: "networkidle" });
    // rola a página inteira para disparar o reveal e o lazy das imagens
    await page.evaluate(async () => { for (let y = 0; y < document.body.scrollHeight; y += 500) { window.scrollTo({ top: y, behavior: "instant" }); await new Promise((r) => setTimeout(r, 80)); } window.scrollTo({ top: 0, behavior: "instant" }); });
    await page.waitForTimeout(700);
    const m = await page.evaluate(() => ({
      rolagem: document.documentElement.scrollWidth - window.innerWidth,
      largos: [...document.querySelectorAll("body *")].filter((e) => e.getBoundingClientRect().right > window.innerWidth + 1 && getComputedStyle(e).position !== "fixed" && !e.closest(".abas")).map((e) => e.tagName + "." + e.className).slice(0, 5),
      quebradas: [...document.images].filter((i) => i.complete && i.naturalWidth === 0).map((i) => i.getAttribute("src")),
      invisiveis: [...document.querySelectorAll(".rev")].filter((e) => getComputedStyle(e).opacity === "0").length,
      h1: document.querySelectorAll("h1").length,
    }));
    await page.evaluate(AXE + "\n;0")  // via CDP: a CSP (LST-79) barra script inline injetado;
    const axe = await page.evaluate(async () => (await window.axe.run(document, { runOnly: { type: "tag", values: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"] } }))
      .violations.map((v) => `${v.id} (${v.nodes.length}): ${v.nodes[0].target.join(" ")}`));
    const cap = `pagina-${largura}.png`;
    if ([375, 1440].includes(largura)) await page.screenshot({ path: path.join(CAP, cap), fullPage: true });
    anota(`L83-${largura}-rol`, `Sem rolagem lateral em ${largura} px`, m.rolagem <= 0, `scrollWidth − largura = ${m.rolagem}${m.largos.length ? "; passam: " + m.largos.join(", ") : ""}`, [375, 1440].includes(largura) ? [`capturas/${cap}`] : []);
    anota(`L83-${largura}-axe`, `axe WCAG 2.1 AA em ${largura} px`, axe.length === 0, axe.length ? axe.join("; ") : "nenhuma violação");
    anota(`L83-${largura}-img`, `Imagens e reveal em ${largura} px`, !m.quebradas.length && !m.invisiveis && m.h1 === 1, `quebradas: ${m.quebradas.length ? m.quebradas.join(", ") : "0"}; blocos invisíveis depois de rolar: ${m.invisiveis}; h1: ${m.h1}`);
    anota(`L83-${largura}-con`, `Console limpo em ${largura} px`, !erros.length, erros.length ? erros.join(" | ") : "sem erros");

    if (largura === 375 || largura === 1440) {
      // abas dos módulos pelo teclado
      await page.locator("#aba-inicio").focus();
      const seq = [];
      for (let i = 0; i < 6; i++) {
        seq.push(await page.evaluate(() => [...document.querySelectorAll("[role=tabpanel]")].filter((p) => !p.hidden).map((p) => p.id).join(",")));
        await page.keyboard.press("ArrowRight");
      }
      const voltou = await page.evaluate(() => document.activeElement.id);
      await page.locator("#aba-crm").click();
      await page.locator("#modulos").screenshot({ path: path.join(CAP, `modulos-crm-${largura}.png`) });
      const ok = seq.join("|") === "mod-inicio|mod-indicadores|mod-analises|mod-crm|mod-tarefas|mod-financeiro" && voltou === "aba-inicio";
      anota(`L83-${largura}-abas`, `Abas dos módulos pelo teclado em ${largura} px`, ok, `painéis na ordem: ${seq.join(" → ")}; depois do último, o foco volta a ${voltou}`, [`capturas/modulos-crm-${largura}.png`]);
      await page.locator("#inicio").screenshot({ path: path.join(CAP, `abertura-${largura}.png`) });
    }
    await ctx.close();
  }

  // Demonstração de ponta a ponta, com a planilha de exemplo (1440 px)
  const ctx = await nav.newContext({ viewport: { width: 1440, height: 900 } });
  const page = await ctx.newPage();
  const erros = [];
  page.on("pageerror", (e) => erros.push(e.message.slice(0, 200)));
  await page.goto(URL + "#teste", { waitUntil: "networkidle" });
  await page.locator("#t-analisar").click();
  const semAceite = await page.locator("#t-erro").textContent();
  await page.locator("#t-aceite").check();
  await page.locator("#t-exemplo").click();
  let fase = "perguntas";
  try {
    await page.waitForSelector("#t-montar", { timeout: 60000 });
    await page.locator("#palco").screenshot({ path: path.join(CAP, "demo-perguntas.png") });
    fase = "painel";
    await page.locator("#t-montar").click();
    await page.waitForSelector("#t-ifr", { timeout: 90000 });
    await page.waitForTimeout(1500);
    await page.locator("#palco").screenshot({ path: path.join(CAP, "demo-painel.png") });
    fase = "fim";
  } catch (e) { erros.push(`demo parou em ${fase}: ${String(e).slice(0, 150)}`); }
  anota("L83-demo", "Demonstração: aceite obrigatório, planilha de exemplo, perguntas e painel", semAceite.includes("aceite") && fase === "fim" && !erros.length,
    `sem aceite: "${semAceite}"; chegou a: ${fase}${erros.length ? "; erros: " + erros.join(" | ") : ""}`, ["capturas/demo-perguntas.png", "capturas/demo-painel.png"].filter((f) => fs.existsSync(path.join(SAIDA, f))));
  if (fase === "fim" && await page.locator("#t-desistir").count()) await page.locator("#t-desistir").click().catch(() => {});
  await nav.close();

  const passou = testes.filter((t) => t.situacao === "passou").length;
  fs.writeFileSync(path.join(SAIDA, "resultado.json"), JSON.stringify({ url: URL, quando: new Date().toISOString(), passou, total: testes.length, testes }, null, 1));
  console.log(`${passou}/${testes.length} passaram → ${SAIDA}/resultado.json`);
  process.exit(passou === testes.length ? 0 : 1);
})();
