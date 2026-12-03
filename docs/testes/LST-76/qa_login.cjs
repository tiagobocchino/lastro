// LST-76 · QA do limite de login no portal: 5 senhas erradas barram até a certa (429 na tela, com a espera),
// outra conta do mesmo IP segue entrando, o 429 traz Retry-After e a tentativa barrada fica no rastro.
// Uso: QA_DEMO_SENHA=<senha> AXE=<axe.min.js> LASTRO_DB=<lastro.db> node docs/testes/LST-76/qa_login.cjs   (servidor semeado em 127.0.0.1:8002, recém-subido)
const { chromium } = require("playwright");
const fs = require("fs"), path = require("path"), { execFileSync } = require("child_process");
const URL = (process.env.QA_URL || "http://127.0.0.1:8002").replace(/\/$/, "");
if (!/^http:\/\/127\.0\.0\.1(:\d+)?$/.test(URL)) { console.error("recuso: só 127.0.0.1"); process.exit(1); }
const AXE = fs.readFileSync(process.env.AXE, "utf8"), SENHA = process.env.QA_DEMO_SENHA, CAP = path.join(__dirname, "capturas");
const testes = [];
const anota = (id, cenario, ok, resultado, evidencia = []) => { testes.push({ id, cenario, situacao: ok ? "passou" : "falhou", resultado, evidencia }); console.log(`${ok ? "ok " : "XX "} ${id}: ${resultado}`); };
(async () => {
  const b = await chromium.launch();
  for (const w of [375, 1440]) {
    const conta = w === 375 ? "rui@demo.lastro" : "ana@demo.lastro";
    const ctx = await b.newContext({ viewport: { width: w, height: 900 }, locale: "pt-BR" });
    const p = await ctx.newPage(); const erros = [];
    p.on("pageerror", (e) => erros.push(e.message));
    p.on("console", (m) => m.type() === "error" && !/status of 40[13]|status of 429/.test(m.text()) && erros.push(m.text().slice(0, 160)));
    await p.goto(`${URL}/`); await p.waitForSelector("#f-login");
    const msgs = [];
    for (let i = 0; i < 5; i++) {
      await p.fill("#email", conta); await p.fill("#senha", "senha-errada-" + i); await p.click("#b-entrar");
      await p.waitForFunction(() => document.querySelector("#msg").textContent && !document.querySelector("#b-entrar").disabled);
      msgs.push(await p.textContent("#msg"));
    }
    await p.fill("#senha", SENHA); await p.click("#b-entrar");
    await p.waitForFunction(() => /Muitas tentativas/.test(document.querySelector("#msg").textContent), null, { timeout: 5000 }).catch(() => {});
    const barrada = await p.textContent("#msg"), entrou = await p.evaluate(() => !document.querySelector("#f-login"));
    await p.screenshot({ path: path.join(CAP, `login-barrado-${w}.png`) });
    const rol = await p.evaluate(() => document.documentElement.scrollWidth - innerWidth);
    await p.evaluate(AXE + "\n;0")  // via CDP: a CSP (LST-79) barra script inline injetado;
    const axe = await p.evaluate(async () => (await axe.run(document, { runOnly: { type: "tag", values: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"] } })).violations.map((v) => `${v.id} (${v.nodes.length})`));
    anota(`L76-tela-${w}`, `${w} px: 5 senhas erradas de ${conta}, depois a certa: a tela avisa a espera e não entra`,
      msgs.every((m) => /não conferem/.test(m)) && /Muitas tentativas erradas.*60 segundos/.test(barrada) && !entrou && rol <= 0 && !axe.length && !erros.length,
      `5 erros: "${msgs[0]}"; com a senha certa: "${barrada}"; entrou: ${entrou}; rolagem ${rol}; axe: ${axe.length ? axe.join("; ") : "0"}; console: ${erros.length ? erros.join(" | ") : "limpo"}`,
      [`capturas/login-barrado-${w}.png`]);
    await ctx.close();
  }
  // mesma origem (IP), outra conta: segue entrando (7 falhas no IP, abaixo de 20)
  const ok = await fetch(`${URL}/api/login`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ email: "admin@demo.lastro", senha: SENHA }) });
  anota("L76-outra-conta", "Outra conta no mesmo IP entra normalmente", ok.status === 200, `admin@demo.lastro: ${ok.status}`);
  const r = await fetch(`${URL}/api/login`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ email: "rui@demo.lastro", senha: SENHA }) });
  anota("L76-retry-after", "A API responde 429 com Retry-After", r.status === 429 && +r.headers.get("retry-after") > 0, `status ${r.status}; Retry-After ${r.headers.get("retry-after")}; detail "${(await r.json()).detail}"`);
  const n = execFileSync("python3", ["-c", "import sqlite3,sys;print(sqlite3.connect(sys.argv[1]).execute(\"SELECT count(*) FROM eventos WHERE acao='login_barrado' AND ator IN ('rui@demo.lastro','ana@demo.lastro')\").fetchone()[0])", process.env.LASTRO_DB]).toString().trim();
  anota("L76-rastro", "A tentativa barrada fica no rastro da empresa (login_barrado)", +n >= 3, `${n} eventos login_barrado (rui e ana)`);
  await b.close();
  const passou = testes.filter((t) => t.situacao === "passou").length;
  fs.writeFileSync(path.join(__dirname, "resultado.json"), JSON.stringify({ url: URL, quando: new Date().toISOString(), passou, total: testes.length, testes }, null, 1));
  console.log(`${passou}/${testes.length} passaram`); process.exit(passou === testes.length ? 0 : 1);
})().catch((e) => { console.error(e); process.exit(1); });
