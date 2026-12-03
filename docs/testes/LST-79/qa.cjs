// LST-79 · QA dos cabeçalhos de segurança: os cinco cabeçalhos nas rotas, e site, demo, portal e painel funcionando
// com a CSP ligada (nenhuma violação de CSP, console limpo) em 375 e 1440 px.
// Uso: QA_DEMO_SENHA=<senha> node docs/testes/LST-79/qa.cjs   (servidor semeado em 127.0.0.1:8002, LASTRO_DEMO=1)
// Grava docs/testes/LST-79/resultado.json e capturas/.
const { chromium } = require("playwright");
const fs = require("fs"), path = require("path");
const URL = (process.env.QA_URL || "http://127.0.0.1:8002").replace(/\/$/, "");
const LOCAL = /^http:\/\/127\.0\.0\.1(:\d+)?$/.test(URL);
const SAIDA = path.join(__dirname, LOCAL ? "" : "producao");
const CAP = path.join(SAIDA, "capturas"); fs.mkdirSync(CAP, { recursive: true });
const CABECALHOS = ["content-security-policy", "x-frame-options", "strict-transport-security", "x-content-type-options", "referrer-policy"];
const testes = [];
const anota = (id, cenario, ok, resultado, evidencia = []) => {
  testes.push({ id, cenario, situacao: ok ? "passou" : "falhou", resultado, evidencia });
  console.log(`${ok ? "ok " : "XX "} ${id}: ${resultado}`);
};

async function contexto(b, w, sessao) {
  const ctx = await b.newContext({ viewport: { width: w, height: 900 }, locale: "pt-BR" });
  await ctx.addInitScript((s) => {
    window.__csp = [];
    document.addEventListener("securitypolicyviolation", (e) => window.__csp.push(`${e.violatedDirective} ${e.blockedURI || "inline"}`));
    try { if (s && window === window.top) sessionStorage.setItem("lastro", s); } catch {}
  }, sessao || null);
  const p = await ctx.newPage(); const erros = [];
  p.on("pageerror", (e) => erros.push(`pageerror: ${e.message.slice(0, 160)}`));
  p.on("console", (m) => m.type() === "error" && erros.push(m.text().slice(0, 200)));
  return { ctx, p, erros };
}
const violacoes = async (p) => (await Promise.all(p.frames().map((f) => f.evaluate(() => window.__csp || []).catch(() => [])))).flat();
const resumo = (erros, csp) => `CSP: ${csp.length ? csp.join(" | ") : "nenhuma violação"}; console: ${erros.length ? erros.join(" | ") : "limpo"}`;

(async () => {
  // C1: cabeçalhos nas rotas do critério
  for (const rota of ["/", "/site/", "/web/", "/api/me"]) {
    const r = await fetch(URL + rota);
    const falta = CABECALHOS.filter((c) => !r.headers.get(c));
    const csp = r.headers.get("content-security-policy") || "";
    const script = (csp.split(";").find((d) => d.trim().startsWith("script-src")) || "").trim();
    anota(`L79-cab-${rota}`, `${rota} responde com os cinco cabeçalhos e script-src sem unsafe-inline`, !falta.length && !/unsafe-inline|unsafe-eval/.test(script),
      `HTTP ${r.status}; faltando: ${falta.length ? falta.join(", ") : "nenhum"}; ${script.slice(0, 80)}…; X-Frame-Options ${r.headers.get("x-frame-options")}; HSTS ${r.headers.get("strict-transport-security")}`);
  }
  const b = await chromium.launch();
  let sessao = null;
  if (process.env.QA_DEMO_SENHA) {
    const r = await fetch(`${URL}/api/login`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ email: "admin@demo.lastro", senha: process.env.QA_DEMO_SENHA }) });
    if (r.ok) sessao = JSON.stringify(await r.json());
  }
  for (const w of [375, 1440]) {
    // C2: landing (script saiu do HTML para pagina.js): classe js, abas e botão de copiar
    {
      const { ctx, p, erros } = await contexto(b, w);
      await p.goto(`${URL}/site/`); await p.waitForLoadState("networkidle");
      const js = await p.evaluate(() => document.documentElement.classList.contains("js"));
      const abas = p.locator("[role=tab]"); await abas.nth(1).click();
      const painel = await abas.nth(1).getAttribute("aria-controls");
      const aberto = await p.locator(`#${painel}`).isVisible();
      await p.locator("#copiar").click(); await p.waitForTimeout(200);
      const copiar = (await p.locator("#copiar").innerText()).trim();
      const arq = `landing-${w}.png`; await p.locator(`#${painel}`).screenshot({ path: path.join(CAP, arq) });
      const csp = await violacoes(p);
      anota(`L79-landing-${w}`, `landing em ${w} px: script da página roda com a CSP (classe js, abas, copiar), sem violação`,
        js && aberto && /copiado|selecionado/.test(copiar) && !csp.length && !erros.length,
        `classe js ${js}; 2ª aba abre o painel ${aberto}; botão virou "${copiar}"; ${resumo(erros, csp)}`, [`capturas/${arq}`]);
      await ctx.close();
    }
    // C3: demo pública: painel do exemplo no iframe srcdoc com sandbox
    {
      const { ctx, p, erros } = await contexto(b, w);
      await p.goto(`${URL}/site/#teste`); await p.waitForSelector("#t-exemplo");
      await p.check("#t-aceite"); await p.click("#t-exemplo");
      await p.waitForSelector("#t-perguntas [data-q]", { timeout: 90000 });
      await p.click("#t-montar"); await p.waitForSelector("#palco .recibo, #palco .alerta:not(:empty)", { timeout: 120000 });
      await p.waitForTimeout(1500);
      const f = p.frameLocator("#t-ifr"); const antes = await f.locator("body").innerText().catch(() => "");
      await f.locator("select").first().selectOption({ index: 1 }).catch(() => {}); await p.waitForTimeout(800);
      const depois = await f.locator("body").innerText().catch(() => "");
      const arq = `demo-${w}.png`; await p.locator("#t-ifr").scrollIntoViewIfNeeded(); await p.locator("#t-ifr").screenshot({ path: path.join(CAP, arq) });
      const csp = await violacoes(p);
      anota(`L79-demo-${w}`, `demo em ${w} px: painel do exemplo desenha e o filtro responde dentro do iframe, sem violação`,
        antes.trim().length > 20 && antes !== depois && !csp.length && !erros.length,
        `iframe com ${antes.trim().length} caracteres; filtro ${antes !== depois ? "mudou" : "NÃO mudou"} o conteúdo; ${resumo(erros, csp)}`, [`capturas/${arq}`]);
      await ctx.close();
    }
    if (!sessao) continue;
    // C4: dashboard da análise no portal (iframe srcdoc com sandbox herda a CSP; o script do painel entra pelo hash)
    {
      const { ctx, p, erros } = await contexto(b, w, sessao);
      await p.goto(`${URL}/`); await p.waitForFunction(() => typeof me !== "undefined" && me && me.menu);
      await p.evaluate(() => ir("analises", 1)); await p.waitForSelector("iframe.dash"); await p.waitForTimeout(2500);
      const f = p.frameLocator("iframe.dash").first(); const antes = await f.locator("body").innerText().catch(() => "");
      await f.locator("select").first().selectOption({ index: 1 }).catch(() => {}); await p.waitForTimeout(800);
      const depois = await f.locator("body").innerText().catch(() => "");
      const arq = `portal-dashboard-${w}.png`; await p.locator("iframe.dash").first().screenshot({ path: path.join(CAP, arq) });
      const csp = await violacoes(p);
      anota(`L79-portal-${w}`, `portal em ${w} px: dashboard da análise 1 desenha e o filtro responde, sem violação`,
        antes.trim().length > 20 && antes !== depois && !csp.length && !erros.length,
        `iframe com ${antes.trim().length} caracteres; filtro ${antes !== depois ? "mudou" : "NÃO mudou"} o conteúdo; ${resumo(erros, csp)}`, [`capturas/${arq}`]);
      await ctx.close();
    }
    // C5: o mesmo painel aberto direto na rota da API (página de topo, com a CSP da própria resposta)
    {
      const { ctx, p, erros } = await contexto(b, w);
      // o token só na rota do painel: em todas as requisições ele quebraria o CORS das fontes do Google
      await p.route("**/api/demandas/1/dashboard", (rt) => rt.continue({ headers: { ...rt.request().headers(), authorization: `Bearer ${JSON.parse(sessao).token}` } }));
      const r = await p.goto(`${URL}/api/demandas/1/dashboard`); await p.waitForTimeout(1500);
      const txt = await p.locator("body").innerText();
      const arq = `painel-direto-${w}.png`; await p.screenshot({ path: path.join(CAP, arq) });
      const csp = await violacoes(p);
      anota(`L79-painel-${w}`, `painel aberto direto em ${w} px: CSP na resposta e script do painel roda pelo hash`,
        !!r.headers()["content-security-policy"] && txt.trim().length > 20 && !csp.length && !erros.length,
        `HTTP ${r.status()}; ${txt.trim().length} caracteres; ${resumo(erros, csp)}`, [`capturas/${arq}`]);
      await ctx.close();
    }
  }
  await b.close();
  const passou = testes.filter((t) => t.situacao === "passou").length;
  fs.writeFileSync(path.join(SAIDA, "resultado.json"), JSON.stringify({ url: URL, quando: new Date().toISOString(), passou, total: testes.length, testes }, null, 1));
  console.log(`${passou}/${testes.length} passaram`); process.exit(passou === testes.length ? 0 : 1);
})().catch((e) => { console.error(e); process.exit(1); });
