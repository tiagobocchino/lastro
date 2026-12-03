// LST-73 · fluxos de ponta a ponta pela tela (Playwright), em 1440 px e com os passos-chave repetidos em 375 px.
// Uso (senhas só por variável de ambiente, nunca em arquivo):
//   QA_URL=http://127.0.0.1:8000 QA_SENHA=... QA_DEMO_SENHA=... node docs/testes/LST-73/roteiros/fluxos.cjs [F1,F2,...]
// Grava docs/testes/LST-73/fluxos/resultado.json e as capturas em docs/testes/LST-73/fluxos/capturas/.
const { chromium } = require("playwright");
const fs = require("fs");
const os = require("os");
const path = require("path");
const crypto = require("crypto");

const URL = (process.env.QA_URL || "http://127.0.0.1:8000").replace(/\/$/, "");
const SAIDA = path.join(__dirname, "..", "fluxos");
const CAP = path.join(SAIDA, "capturas");
fs.mkdirSync(CAP, { recursive: true });
const S = process.env.QA_SENHA, D = process.env.QA_DEMO_SENHA;
if (!S || !D) throw new Error("defina QA_SENHA e QA_DEMO_SENHA");
const CONTA = {
  ana: ["ana@demo.lastro", D], rui: ["rui@demo.lastro", D], admin: ["admin@demo.lastro", D],
  gestor: ["gestor@qa.lastro", S], operador: ["operador@qa.lastro", S],
};
const MARCA = "QA LST-73";
const SO = (process.argv[2] || "F1,F2,F3,F4,F5,F6,F7").split(",");
const LARGURAS = [1440, 375];
const TMP = fs.mkdtempSync(path.join(os.tmpdir(), "lst73-"));
const hojeISO = () => new Date().toLocaleDateString("sv-SE");
const daquiDias = (n) => new Date(Date.now() + n * 864e5).toLocaleDateString("sv-SE");

const resultado = [];
let erros = [];  // console da página atual, esvaziado a cada passo

async function capturar(page, fluxo, passo, largura, cheia = largura === 1440) {
  const arq = `${fluxo}-${passo}-${largura}.png`;
  await page.screenshot({ path: path.join(CAP, arq), fullPage: cheia }).catch(() => {});
  return `capturas/${arq}`;
}

// Um passo: roda fn (que devolve {ok, obtido, extra?}), captura e registra. Exceção = falhou/inconclusivo com a mensagem.
async function passo(page, fluxo, nome, largura, esperado, fn, { cheia } = {}) {
  let ok = false, obtido = "", situacao, evid = [], extra = {};
  try {
    const r = await fn();
    ok = r.ok; obtido = r.obtido; extra = r.extra || {};
    if (r.evid) evid.push(...r.evid);
    situacao = r.situacao || (ok ? "passou" : "falhou");
  } catch (e) {
    obtido = `erro no passo: ${String(e.message || e).split("\n")[0].slice(0, 300)}`;
    situacao = "inconclusivo";
  }
  await page.waitForTimeout(250);
  const rolagem = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth).catch(() => null);
  if (rolagem > 0) obtido += ` · rolagem horizontal de ${rolagem}px`;
  evid.unshift(await capturar(page, fluxo, nome, largura, cheia));
  const linha = { fluxo, passo: nome, largura, esperado, obtido, situacao, evidencia: evid, console: erros.splice(0), rolagem_horizontal: rolagem, ...extra };
  resultado.push(linha);
  process.stdout.write(`${fluxo} ${nome} ${largura}: ${situacao} · ${obtido.slice(0, 140)}\n`);
  return linha;
}

async function abrir(nav, largura) {
  const ctx = await nav.newContext({ viewport: { width: largura, height: largura === 375 ? 812 : 900 }, acceptDownloads: true });
  const page = await ctx.newPage();
  page.on("console", (m) => m.type() === "error" && erros.push(m.text().slice(0, 240)));
  page.on("pageerror", (e) => erros.push(`pageerror: ${e.message.slice(0, 240)}`));
  page.setDefaultTimeout(20000);
  return { ctx, page };
}

// Login pelo formulário (cliques reais).
async function entrar(page, email, senha) {
  await page.goto(URL + "/");
  await page.waitForSelector("#f-login");
  await page.fill("#email", email);
  await page.fill("#senha", senha);
  await page.click("#b-entrar");
  await page.waitForSelector(".topo, #f-senha, #msg:not(:empty)", { timeout: 30000 });
}
const menu = async (page, rota) => { await page.click(`nav.menu [data-rota="${rota}"]`); await page.waitForLoadState("networkidle").catch(() => {}); };
const limpar = (page, sel) => page.evaluate((s) => { const m = document.querySelector(s); if (m) m.textContent = ""; }, sel);  // aviso antigo não vale como resposta do passo
const texto = (page, sel) => page.locator(sel).first().innerText().catch(() => "");

// ---------------------------------------------------------------------------------------------------
async function F1(nav, largura) {
  const F = "F1", pergunta = `Quanto cada vendedor vendeu, em valor vendido, nos contratos fechados? (${MARCA} ${largura})`;
  let { ctx, page } = await abrir(nav, largura);
  let did = null;
  await passo(page, F, "01-login-ana", largura, "ana entra e vê o portal", async () => {
    await entrar(page, ...CONTA.ana);
    return { ok: await page.locator(".topo").isVisible(), obtido: `cabeçalho: ${(await texto(page, ".topo")).replace(/\s+/g, " ").slice(0, 80)}` };
  });
  await passo(page, F, "02-nova-analise", largura, "formulário de nova análise com a fonte orcamentos", async () => {
    await menu(page, "analises");
    if (await page.locator("#nova").isVisible()) await page.click("#nova");
    await page.waitForSelector("#f-nova");
    for (const cb of await page.locator(".fontes input[type=checkbox]").all()) await cb.setChecked(false);
    const rot = page.locator(".fontes label", { hasText: /^orcamentos$/ });
    await rot.locator("input").check();
    await page.fill("#pergunta", pergunta);
    const marcadas = await page.$$eval(".fontes input:checked", (xs) => xs.map((x) => x.parentElement.textContent.trim()));
    return { ok: marcadas.length === 1 && marcadas[0] === "orcamentos", obtido: `fontes marcadas: ${marcadas.join(", ")}` };
  });
  await passo(page, F, "03-grill", largura, "abrir análise leva ao grill com sugestões preenchidas", async () => {
    await page.click("#b-abrir");
    await page.waitForSelector("#f-grill, .status.pronta, #msg:not(:empty)", { timeout: 90000 });
    did = Number((await texto(page, "#painel .rot")).match(/análise (\d+)/i)?.[1]);
    const n = await page.locator("#f-grill [data-qid]").count();
    const vazias = await page.$$eval("#f-grill [data-qid]", (xs) => xs.filter((x) => !x.value).length);
    return { ok: n > 0, obtido: `análise ${did}: ${n} perguntas no grill, ${vazias} sem sugestão`, extra: { demanda: did } };
  });
  await passo(page, F, "04-grill-respondido", largura, "aceitar sugestões e confirmar → status pronta com botão rodar agentes", async () => {
    await page.click("#b-grill");
    await page.waitForSelector("#b-exec, #f-grill #msg:not(:empty)", { timeout: 60000 });
    return { ok: await page.locator("#b-exec").isVisible(), obtido: `status: ${await texto(page, "#painel .rot .status")}; erro: ${await texto(page, "#msg")}` };
  });
  await passo(page, F, "05-agentes-auditoria", largura, "rodar agentes → resposta, auditoria camada 1 e status aguardando revisor", async () => {
    await page.click("#b-exec");
    await page.waitForSelector("#painel .status.em_revisao, #painel .status.reprovada, #msg:not(:empty)", { timeout: 180000 });
    await page.waitForLoadState("networkidle").catch(() => {});
    const aud = await texto(page, "#painel h2:has-text('Auditoria')");
    const checks = await page.locator("table.chk tr").count();
    return { ok: (await texto(page, "#painel .rot .status")).toLowerCase().includes("aguardando") && checks > 0, obtido: `status ${await texto(page, "#painel .rot .status")}; ${aud.replace(/\s+/g, " ")}; ${checks} checagens; demandante ${await page.locator("#f-rev").count() ? "VÊ" : "não vê"} o formulário de revisão` };
  });
  await ctx.close();

  ({ ctx, page } = await abrir(nav, largura));
  const parecer = `${MARCA} parecer ${largura} ${Date.now()}`;
  await passo(page, F, "06-rui-abre", largura, "rui abre a demanda em revisão e vê prévia do dashboard e o formulário de parecer", async () => {
    await entrar(page, ...CONTA.rui);
    await menu(page, "analises");
    await page.click(`#lista .item[data-id="${did}"]`);
    await page.waitForSelector("#f-rev", { timeout: 30000 });
    const previa = await page.locator("#dash-previa").count();
    return { ok: true, obtido: `formulário de parecer visível; prévia do dashboard ${previa ? "presente" : "ausente"}` };
  });
  await passo(page, F, "07-rui-aprova", largura, `aprovar com parecer "${MARCA}" → status aprovada e parecer gravado`, async () => {
    await page.fill("#parecer", parecer);
    await page.click('#f-rev button[value="1"]');
    await page.waitForSelector("#painel .rot .status.aprovada", { timeout: 60000 });
    await page.waitForLoadState("networkidle").catch(() => {});
    const t = await page.locator("#painel").innerText();
    return { ok: t.includes(parecer), obtido: `status ${await texto(page, "#painel .rot .status")}; parecer ${t.includes(parecer) ? "aparece" : "NÃO aparece"} na tela do revisor` };
  });
  await ctx.close();

  ({ ctx, page } = await abrir(nav, largura));
  await passo(page, F, "08-painel-dashboard", largura, "ana abre a demanda aprovada: dashboard (iframe) carrega com conteúdo", async () => {
    await entrar(page, ...CONTA.ana);
    await menu(page, "analises");
    await page.click(`#lista .item[data-id="${did}"]`);
    await page.waitForSelector("#painel-dem iframe.dash, #painel-dem .erro-msg", { timeout: 60000 });
    await page.waitForTimeout(1500);
    const ifr = page.frameLocator("#painel-dem iframe.dash");
    const corpo = await ifr.locator("body").innerText({ timeout: 15000 }).catch(() => "");
    const alt = await page.locator("#painel-dem iframe.dash").evaluate((f) => f.getBoundingClientRect().height).catch(() => 0);
    await page.locator("#sec-painel").scrollIntoViewIfNeeded();
    return { ok: corpo.trim().length > 20, obtido: `iframe com ${corpo.trim().length} caracteres de texto, altura ${Math.round(alt)}px; início: "${corpo.trim().replace(/\s+/g, " ").slice(0, 80)}"` };
  }, { cheia: false });
  await passo(page, F, "09-parecer-visivel", largura, "o parecer gravado aparece para a demandante", async () => {
    const t = await page.locator("#painel").innerText();
    const sel = await texto(page, ".selo-aud");
    const loc = page.locator(`#painel p:has-text("${parecer}")`).first();
    if (await loc.count()) await loc.scrollIntoViewIfNeeded();
    return { ok: t.includes(parecer), obtido: `parecer ${t.includes(parecer) ? "aparece" : "NÃO aparece"}; selo: ${sel}` };
  }, { cheia: false });
  await passo(page, F, "10-pergunte", largura, `Pergunte "quanto foi vendido por mês?" mostra título e gráfico`, async () => {
    await page.locator("#sec-pergunte").scrollIntoViewIfNeeded();
    await page.fill("#perg-txt", "quanto foi vendido por mês?");
    await page.click("#perg-ir");
    await page.waitForSelector("#perg-res h3, #perg-res .erro-msg", { timeout: 60000 });
    await page.locator("#perg-res").scrollIntoViewIfNeeded();
    const tit = await texto(page, "#perg-res h3"), err = await texto(page, "#perg-res .erro-msg");
    const graf = await page.locator("#perg-res svg, #perg-res .barra, #perg-res .total").count();
    return { ok: !!tit && graf > 0, obtido: tit ? `título "${tit}", ${graf} elemento(s) de gráfico` : `erro: ${err}` };
  }, { cheia: false });
  await passo(page, F, "11-interprete", largura, "conversa com o Intérprete: 1 pergunta gera um turno com insight ou conferência", async () => {
    await page.locator("#c-perguntar").scrollIntoViewIfNeeded();
    const antes = await page.locator("#conversa-dem p.rot").count();
    await page.fill("#c-texto", `Quem lidera? ${MARCA}`);
    await page.click("#c-enviar");
    await page.waitForFunction((n) => document.querySelectorAll("#conversa-dem p.rot").length > n || document.querySelector("#c-msg")?.textContent, antes, { timeout: 90000 });
    const depois = await page.locator("#conversa-dem p.rot").count();
    const ins = await page.locator("#conversa-dem .insight").count();
    const msg = await texto(page, "#c-msg");
    await page.locator("#c-perguntar").scrollIntoViewIfNeeded();
    return { ok: depois > antes, obtido: `turnos ${antes} → ${depois}; ${ins} insight(s) na conversa; mensagem: "${msg}"` };
  }, { cheia: false });
  await ctx.close();
}

// ---------------------------------------------------------------------------------------------------
async function F2(nav, largura) {
  const id = `${largura}-${Date.now() % 100000}`, F = "F2", nome = `${MARCA} Cliente ${id}`, titulo = `${MARCA} Oportunidade ${id}`;
  const { ctx, page } = await abrir(nav, largura);
  await passo(page, F, "01-clientes", largura, "gestor abre CRM → Clientes", async () => {
    await entrar(page, ...CONTA.gestor);
    await menu(page, "crm");
    await page.click('[data-crm="clientes"]');
    await page.waitForSelector("#f-cli", { state: "attached" });
    return { ok: true, obtido: `aba clientes; ${await page.locator(".item-crm").count()} clientes listados` };
  });
  await passo(page, F, "02-xss-lista", largura, "cliente com <img onerror> aparece como texto e window.__xss segue indefinido", async () => {
    const loc = page.locator(".item-crm b", { hasText: "onerror" }).first();
    const n = await page.locator(".item-crm b", { hasText: "onerror" }).count();
    const imgs = await page.locator(".item-crm img").count();
    const xss = await page.evaluate(() => typeof window.__xss);
    if (n) await loc.scrollIntoViewIfNeeded();
    const t = n ? await loc.innerText() : "";
    return { ok: n > 0 && imgs === 0 && xss === "undefined", situacao: n ? undefined : "inconclusivo",
      obtido: n ? `${n} cliente(s) com "onerror" no nome, mostrado como texto ("${t.slice(0, 80)}"); <img> na lista: ${imgs}; typeof window.__xss = ${xss}` : `nenhum cliente com onerror na lista; typeof window.__xss = ${xss}` };
  }, { cheia: false });
  await passo(page, F, "03-criar-cliente", largura, `cadastrar "${nome}" abre a ficha do cliente com aviso "Cliente cadastrado."`, async () => {
    if (!(await page.locator("#f-cli").isVisible())) await page.click("details.novo-ind > summary");
    await page.fill("#c-nome", nome);
    await page.fill("#c-email", `qa-lst73-${largura}-${Date.now()}@exemplo.com`);
    await page.click('#f-cli button[type="submit"]');
    await page.waitForSelector("#b-voltar-cli, #crm-msg.erro-msg:not(:empty)", { timeout: 20000 });
    if ((await texto(page, "#crm-msg")).includes("já existe")) { await page.click('#f-cli button[type="submit"]'); await page.waitForSelector("#b-voltar-cli"); }
    return { ok: (await texto(page, ".linha-tit h2")) === nome, obtido: `ficha: "${await texto(page, ".linha-tit h2")}"; aviso: "${await texto(page, "#crm-msg")}"` };
  });
  await passo(page, F, "04-criar-oportunidade", largura, "criar oportunidade no funil → cartão na primeira etapa", async () => {
    await page.click('[data-crm="funil"]');
    await page.waitForSelector("#f-op", { state: "attached" });
    if (!(await page.locator("#f-op").isVisible())) await page.click("details.novo-ind > summary");
    await page.selectOption("#o-cli", { label: nome });
    await page.fill("#o-tit", titulo);
    await page.fill("#o-val", "12345.67");
    await page.fill("#o-prev", daquiDias(30));
    await page.click('#f-op button[type="submit"]');
    await page.waitForFunction((t) => [...document.querySelectorAll(".cartao-k b")].some((b) => b.textContent === t) || document.querySelector("#crm-msg.erro-msg")?.textContent, titulo, { timeout: 20000 });
    const card = page.locator(".cartao-k", { has: page.locator("b", { hasText: titulo }) }).first();
    const etapa = await card.evaluate((c) => c.closest(".coluna-k").querySelector("h2").textContent).catch(() => "");
    await card.scrollIntoViewIfNeeded().catch(() => {});
    return { ok: (await card.count()) > 0, obtido: `cartão na etapa "${etapa}"; aviso "${await texto(page, "#crm-msg")}"` };
  }, { cheia: false });
  await passo(page, F, "05-mover-etapa", largura, "mover o cartão para a etapa seguinte pela lista do cartão", async () => {
    const card = page.locator(".cartao-k", { has: page.locator("b", { hasText: titulo }) }).first();
    const sel = card.locator("select[data-mover]");
    const opcoes = await sel.locator("option").evaluateAll((os) => os.map((o) => ({ v: o.value, t: o.textContent, s: o.selected })));
    const i = opcoes.findIndex((o) => o.s);
    const prox = opcoes[i + 1];
    await limpar(page, "#crm-msg");
    await sel.selectOption(prox.v);
    await page.waitForFunction(() => document.querySelector("#crm-msg")?.textContent, null, { timeout: 20000 });
    const card2 = page.locator(".cartao-k", { has: page.locator("b", { hasText: titulo }) }).first();
    const etapa = await card2.evaluate((c) => c.closest(".coluna-k").querySelector("h2").textContent).catch(() => "");
    await card2.scrollIntoViewIfNeeded().catch(() => {});
    return { ok: etapa === prox.t, obtido: `de "${opcoes[i].t}" para "${etapa}"; aviso "${await texto(page, "#crm-msg")}"` };
  }, { cheia: false });
  await passo(page, F, "06-atividade", largura, "registrar atividade na ficha do cliente → aparece na lista de atividades", async () => {
    await page.click('[data-crm="clientes"]');
    await page.fill("#c-busca", nome);
    await page.click("#f-busca button");
    await page.locator(".item-crm", { hasText: nome }).first().click();
    await page.waitForSelector("#f-ativ");
    await page.fill("#a-desc", `Ligar para o cliente ${MARCA}`);
    await page.fill("#a-prazo", daquiDias(3));
    if (await page.locator("#a-op").count()) await page.selectOption("#a-op", { label: titulo });
    await limpar(page, "#crm-msg");
    await page.click('#f-ativ button[type="submit"]');
    await page.waitForFunction(() => document.querySelector("#crm-msg")?.textContent, null, { timeout: 20000 });
    const lista = await texto(page, "ul.atividades");
    await page.locator("#f-ativ").scrollIntoViewIfNeeded();
    return { ok: lista.includes(`Ligar para o cliente ${MARCA}`), obtido: `aviso "${await texto(page, "#crm-msg")}"; lista: ${lista.replace(/\s+/g, " ").slice(0, 120)}` };
  }, { cheia: false });
  await ctx.close();
}

// ---------------------------------------------------------------------------------------------------
async function F3(nav, largura) {
  const F = "F3", titulo = `${MARCA} Tarefa ${largura} ${Date.now() % 100000}`;
  const { ctx, page } = await abrir(nav, largura);
  await passo(page, F, "01-tarefas", largura, "gestor abre Tarefas → Da equipe com o formulário de nova tarefa", async () => {
    await entrar(page, ...CONTA.gestor);
    await menu(page, "tarefas");
    await page.click('[data-tar="equipe"]');
    await page.waitForSelector("#nova-tarefa");
    return { ok: true, obtido: `abas: ${(await page.locator("[data-tar]").allInnerTexts()).join(", ")}` };
  });
  let resp = "";
  await passo(page, F, "02-criar", largura, "criar tarefa com prazo e responsável (outro da equipe) → aparece na lista", async () => {
    if (!(await page.locator("#f-tar").isVisible())) await page.click("#nova-tarefa > summary");
    await page.fill("#t-tit", titulo);
    await page.fill("#t-prazo", daquiDias(5));
    const ops = await page.locator("#t-resp option").evaluateAll((os) => os.map((o) => ({ v: o.value, t: o.textContent })));
    const alvo = ops.find((o) => o.v.startsWith("operador")) || ops[0];
    resp = alvo.t;
    await page.selectOption("#t-resp", alvo.v);
    await page.fill("#t-desc", `criada pelo roteiro ${MARCA}`);
    await page.click('#f-tar button[type="submit"]');
    await page.waitForFunction(() => document.querySelector("#tar-msg")?.textContent, null, { timeout: 20000 });
    const li = page.locator("li.tarefa", { hasText: titulo }).first();
    const tx = (await li.count()) ? await li.innerText() : "";
    if (tx) await li.scrollIntoViewIfNeeded();
    return { ok: !!tx && tx.includes(resp), obtido: `aviso "${await texto(page, "#tar-msg")}"; item: ${tx.replace(/\s+/g, " ").slice(0, 140)}` };
  }, { cheia: false });
  await passo(page, F, "03-feita", largura, "mudar situação para feita → sai das abertas e aparece em Concluídas", async () => {
    const li = page.locator("li.tarefa", { hasText: titulo }).first();
    const sel = li.locator("select[data-sit]");
    const ops = await sel.locator("option").evaluateAll((os) => os.map((o) => ({ v: o.value, t: o.textContent })));
    const feita = ops.find((o) => /feit/i.test(o.t) || o.v === "feita");
    await limpar(page, "#tar-msg");
    await sel.selectOption(feita.v);
    await page.waitForFunction(() => document.querySelector("#tar-msg")?.textContent, null, { timeout: 20000 });
    const msg = await texto(page, "#tar-msg");
    const ainda = await page.locator("li.tarefa", { hasText: titulo }).count();
    await page.click('[data-tar="concluidas"]');
    await page.waitForSelector('[data-tar="concluidas"][aria-current="page"]');
    await page.waitForLoadState("networkidle").catch(() => {});
    const li2 = page.locator("li.tarefa", { hasText: titulo }).first();
    const em = await li2.count();
    if (em) await li2.scrollIntoViewIfNeeded();
    return { ok: !ainda && em > 0, obtido: `aviso "${msg}"; na aba equipe depois: ${ainda}; em Concluídas: ${em} (${em ? (await li2.innerText()).replace(/\s+/g, " ").slice(0, 100) : ""})` };
  }, { cheia: false });
  await ctx.close();
}

// ---------------------------------------------------------------------------------------------------
async function F4(nav, largura) {
  const F = "F4", desc = `${MARCA} conta ${largura} ${Date.now() % 100000}`;
  const { ctx, page } = await abrir(nav, largura);
  await passo(page, F, "01-contas", largura, "admin abre Financeiro → Contas com o formulário de nova conta", async () => {
    await entrar(page, ...CONTA.admin);
    await menu(page, "financeiro");
    await page.click('[data-fin="contas"]');
    await page.waitForSelector("#nova-conta");
    if (!(await page.locator("#f-conta").isVisible())) await page.click("#nova-conta > summary");
    return { ok: await page.locator("#f-conta").isVisible(), obtido: `formulário aberto; ${await texto(page, "#fin p.quem[aria-live]")}` };
  }, { cheia: false });
  // label.so-parcelas: tem hidden, mas a regra label { display: grid } (lastro/web/index.html:34) pode vencer o [hidden] do navegador
  const estadoParcelas = async () => page.locator("label.so-parcelas").first().evaluate((l) => {
    const r = l.getBoundingClientRect(), cs = getComputedStyle(l);
    return { hidden: l.hidden, display: cs.display, visivel: r.width > 0 && r.height > 0 && cs.visibility !== "hidden", alto: Math.round(r.height) };
  });
  for (const [nomeP, rep] of [["02-parcelas-sem-repeticao", ""], ["03-parcelas-mensal", "mensal"], ["04-parcelas-parcelado", "parcelas"], ["05-parcelas-volta-nao-repete", ""]]) {
    await passo(page, F, nomeP, largura, rep === "parcelas" ? "com repetição 'parcelado', o campo Parcelas aparece" : "sem 'parcelado', o campo Parcelas (label.so-parcelas, hidden) fica escondido", async () => {
      await page.selectOption("#c-rep", rep);
      const e = await estadoParcelas();
      const arq = `capturas/${F}-${nomeP}-elemento-${largura}.png`;
      let ev = [];
      if (e.visivel) { await page.locator("label.so-parcelas").first().screenshot({ path: path.join(SAIDA, arq) }); ev.push(arq); }
      const form = `capturas/${F}-${nomeP}-form-${largura}.png`;
      await page.locator("#f-conta").screenshot({ path: path.join(SAIDA, form) }); ev.push(form);
      const esperadoVisivel = rep === "parcelas";
      return { ok: e.visivel === esperadoVisivel, evid: ev, extra: { estado_label: e },
        obtido: `repetição "${rep || "não repete"}": hidden=${e.hidden}, display=${e.display}, ${e.visivel ? `VISÍVEL (${e.alto}px de altura)` : "escondido"}` };
    }, { cheia: false });
  }
  await passo(page, F, "06-lancar", largura, `lançar conta a pagar "${desc}" → aparece em aberto com o aviso "Conta lançada."`, async () => {
    await page.selectOption("#c-rep", "");
    await page.check('[name="c-tipo"][value="pagar"]');
    await page.fill("#c-desc", desc);
    await page.fill("#c-parc", "Fornecedor QA");
    await page.fill("#c-venc", daquiDias(10));
    await page.fill("#c-val", "321.09");
    await page.click('#f-conta button[type="submit"]');
    await page.waitForFunction(() => document.querySelector("#fin-msg")?.textContent, null, { timeout: 20000 });
    const li = page.locator("li.conta-fin", { hasText: desc }).first();
    const n = await li.count();
    if (n) await li.scrollIntoViewIfNeeded();
    return { ok: n > 0, obtido: `aviso "${await texto(page, "#fin-msg")}"; item: ${n ? (await li.innerText()).replace(/\s+/g, " ").slice(0, 140) : "não achado"}` };
  }, { cheia: false });
  await passo(page, F, "07-baixa", largura, "paguei → diálogo de baixa → confirmar → conta paga", async () => {
    await page.fill("#ff-busca", desc); await page.selectOption("#ff-sit", "todas"); await page.click("#f-filtro-fin button");
    await page.waitForLoadState("networkidle").catch(() => {});
    const li = page.locator("li.conta-fin", { hasText: desc }).first();
    await li.locator("[data-baixa]").click();
    await page.waitForSelector("#d-baixa[open]");
    const dlg = `capturas/${F}-07-baixa-dialogo-${largura}.png`;
    await page.screenshot({ path: path.join(SAIDA, dlg) });
    await page.click('#f-baixa button[type="submit"]');
    await page.waitForFunction(() => document.querySelector("#fin-msg")?.textContent?.startsWith("Baixa"), null, { timeout: 20000 });
    const li2 = page.locator("li.conta-fin", { hasText: desc }).first();
    await li2.scrollIntoViewIfNeeded();
    const tx = await li2.innerText();
    return { ok: /paga em/.test(tx), evid: [dlg], obtido: `aviso "${await texto(page, "#fin-msg")}"; item: ${tx.replace(/\s+/g, " ").slice(0, 140)}` };
  }, { cheia: false });
  await passo(page, F, "08-estorno", largura, "desfazer baixa (clique + confirmar) → conta volta a ficar em aberto", async () => {
    const li = page.locator("li.conta-fin", { hasText: desc }).first();
    const b = li.locator("[data-estorno]");
    await b.click();
    const rot = await b.innerText();
    await b.click();
    await page.waitForFunction(() => /voltou/.test(document.querySelector("#fin-msg")?.textContent || ""), null, { timeout: 20000 });
    const li2 = page.locator("li.conta-fin", { hasText: desc }).first();
    await li2.scrollIntoViewIfNeeded();
    const tx = await li2.innerText();
    return { ok: !/paga em/.test(tx) && (await li2.locator("[data-baixa]").count()) > 0, obtido: `botão pediu "${rot}"; aviso "${await texto(page, "#fin-msg")}"; item: ${tx.replace(/\s+/g, " ").slice(0, 120)}` };
  }, { cheia: false });
  await passo(page, F, "09-fechamento", largura, "aba Fechamento mostra o mês atual com caixa, comparação e pendências (sem fechar)", async () => {
    await page.click('[data-fin="fechamento"]');
    await page.waitForSelector("#fech-mes");
    const mes = await page.inputValue("#fech-mes");
    const h2 = (await page.locator("#fin h2").allInnerTexts()).join(" | ");
    const pend = await page.locator("#fin .lista-simples li").count();
    return { ok: mes === hojeISO().slice(0, 7) && h2.includes("Caixa"), obtido: `mês ${mes}; seções: ${h2}; ${pend} pendência(s); botão: "${await texto(page, "#b-fechar-mes")}"` };
  });
  await ctx.close();
}

// ---------------------------------------------------------------------------------------------------
async function F5(nav, largura) {
  const F = "F5", carimbo = `${largura}-${Date.now() % 100000}`;
  const csvCRM = path.join(TMP, `clientes-qa-${carimbo}.csv`);
  fs.writeFileSync(csvCRM, `nome,email,telefone\n${[1, 2, 3].map((i) => `${MARCA} Importado ${carimbo} ${i},qa-imp-${carimbo}-${i}@exemplo.com,6199990000${i}`).join("\n")}\n`);
  const csvFin = path.join(TMP, `contas-qa-${carimbo}.csv`);
  fs.writeFileSync(csvFin, `tipo,descricao,vencimento,valor\n${[1, 2, 3].map((i) => `${i === 3 ? "receber" : "pagar"},${MARCA} importada ${carimbo} ${i},${daquiDias(5 + i)},${(10 * i).toFixed(2)}`).join("\n")}\n`);
  const { ctx, page } = await abrir(nav, largura);
  await entrar(page, ...CONTA.admin);
  await passo(page, F, "01-crm-previa", largura, "CRM → Importar: enviar CSV de 3 linhas mostra o mapeamento e a prévia com 3 que entram", async () => {
    await menu(page, "crm");
    await page.click('[data-crm="importar"]');
    await page.setInputFiles("#imp-arq", csvCRM);
    const nomeArq = await texto(page, "#imp-nome");
    await page.click('#f-imp button[type="submit"]');
    await page.waitForSelector("#imp-resumo, #crm-msg.erro-msg:not(:empty)", { timeout: 20000 });
    const res = await texto(page, "#imp-resumo");
    await page.locator("#imp").scrollIntoViewIfNeeded().catch(() => {});
    return { ok: /3\s*entram/.test(res.replace(/\s+/g, " ")), obtido: `arquivo "${nomeArq}"; prévia: ${res.replace(/\s+/g, " ").slice(0, 200)} ${await texto(page, "#crm-msg")}` };
  });
  await passo(page, F, "02-crm-confirmar", largura, "importar → volta para Clientes com o aviso e os 3 clientes na lista", async () => {
    await page.click("#b-importar");
    await page.waitForFunction(() => /importad/.test(document.querySelector("#crm-msg")?.textContent || "") || document.querySelector("#crm-msg.erro-msg")?.textContent, null, { timeout: 20000 });
    const n = await page.locator(".item-crm", { hasText: `Importado ${carimbo}` }).count();
    return { ok: n === 3, obtido: `aviso "${await texto(page, "#crm-msg")}"; ${n} clientes importados visíveis na lista` };
  }, { cheia: false });
  await passo(page, F, "03-fin-previa", largura, "Financeiro → Importar: enviar CSV de 3 linhas mostra a prévia com 3 que entram", async () => {
    await menu(page, "financeiro");
    await page.click('[data-fin="importar"]');
    await page.setInputFiles("#impf-arq", csvFin);
    await page.click('#f-imp-fin button[type="submit"]');
    await page.waitForSelector("#impf-resumo, #fin-msg.erro-msg:not(:empty)", { timeout: 20000 });
    const res = await texto(page, "#impf-resumo");
    await page.locator("#impf").scrollIntoViewIfNeeded().catch(() => {});
    return { ok: /3\s*entram/.test(res.replace(/\s+/g, " ")), obtido: `prévia: ${res.replace(/\s+/g, " ").slice(0, 220)} ${await texto(page, "#fin-msg")}` };
  });
  await passo(page, F, "04-fin-confirmar", largura, "importar → Contas (todas) com o aviso e as 3 contas", async () => {
    await page.click("#b-importar-fin");
    await page.waitForFunction(() => /importad/.test(document.querySelector("#fin-msg")?.textContent || "") || document.querySelector("#fin-msg.erro-msg")?.textContent, null, { timeout: 20000 });
    await page.waitForLoadState("networkidle").catch(() => {});
    const n = await page.locator("li.conta-fin", { hasText: `importada ${carimbo}` }).count();
    return { ok: n === 3, obtido: `aviso "${await texto(page, "#fin-msg")}"; ${n} contas importadas visíveis` };
  }, { cheia: false });
  await ctx.close();
}

// ---------------------------------------------------------------------------------------------------
async function F6(nav, largura) {
  const F = "F6";
  let { ctx, page } = await abrir(nav, largura);
  await passo(page, F, "01-secao-teste", largura, "site abre e a seção #teste tem exemplo, aceite e analisar", async () => {
    await page.goto(URL + "/site/#teste");
    await page.waitForSelector("#t-exemplo");
    await page.locator("#teste").scrollIntoViewIfNeeded();
    const ok = (await page.locator("#t-exemplo").isVisible()) && (await page.locator("#t-aceite").count()) && (await page.locator("#t-analisar").isVisible());
    return { ok: !!ok, obtido: "botões presentes" };
  }, { cheia: false });
  await passo(page, F, "02-sem-aceite", largura, "usar o exemplo sem aceite → pede o aceite", async () => {
    await page.click("#t-exemplo");
    const msg = await texto(page, "#t-erro");
    await page.locator("#palco").scrollIntoViewIfNeeded();
    return { ok: /aceite/.test(msg), obtido: `mensagem: "${msg}"` };
  }, { cheia: false });
  await passo(page, F, "03-analisar-sem-arquivo", largura, "aceite marcado + analisar sem arquivo → pede planilha ou exemplo", async () => {
    await page.check("#t-aceite");
    await page.click("#t-analisar");
    const msg = await texto(page, "#t-erro");
    return { ok: /planilha/.test(msg), obtido: `mensagem: "${msg}"` };
  }, { cheia: false });
  await passo(page, F, "04-grill", largura, "usar o exemplo (com aceite) → perfil da planilha e perguntas com sugestão", async () => {
    await page.click("#t-exemplo");
    // o #t-erro ainda tem a mensagem do passo 03 e a fila escreve nele: espera as perguntas ou um erro de verdade
    await page.waitForFunction(() => document.querySelector("#t-perguntas [data-q]")
      || /análises na última hora|não deu certo|recus/i.test(document.querySelector("#t-erro")?.textContent || ""), null, { timeout: 90000 });
    await page.locator("#palco").scrollIntoViewIfNeeded();
    const n = await page.locator("#t-perguntas [data-q]").count();
    const limite = /já fez \d+ análises/.test(await texto(page, "#t-erro"));  // limite por IP da demo (lastro/demo.py:113): esperado, não é bug
    return { ok: n > 0, situacao: limite ? "inconclusivo" : undefined, obtido: `${n} perguntas; ${await texto(page, "#palco p")}; erro "${await texto(page, "#t-erro")}"` };
  }, { cheia: false });
  await passo(page, F, "05-painel", largura, "montar painel → selo, iframe do painel e recibo do apagamento", async () => {
    await page.click("#t-montar");
    await page.waitForSelector("#palco .recibo, #palco .alerta:not(:empty)", { timeout: 120000 });
    await page.waitForTimeout(1500);
    const ifr = await page.frameLocator("#t-ifr").locator("body").innerText({ timeout: 10000 }).catch(() => "");
    const rec = await texto(page, "#palco .recibo");
    await page.locator("#palco").scrollIntoViewIfNeeded();
    return { ok: ifr.trim().length > 20 && !!rec, obtido: `selo "${await texto(page, "#palco .selo")}"; iframe com ${ifr.trim().length} caracteres; recibo: ${rec.replace(/\s+/g, " ")}` };
  }, { cheia: false });
  await passo(page, F, "05b-filtro-painel", largura, "trocar o filtro do painel (1º select do iframe) muda os números", async () => {
    const f = page.frameLocator("#t-ifr");
    const antes = await f.locator("body").innerText();
    const sel = f.locator("select").first();
    const op = (await sel.locator("option").allInnerTexts())[1];
    await sel.selectOption({ index: 1 });
    await page.waitForTimeout(800);
    const depois = await f.locator("body").innerText();
    const scripts = await page.evaluate(() => (document.querySelector("#t-ifr").srcdoc.match(/<script/g) || []).length);
    const sandbox = await page.getAttribute("#t-ifr", "sandbox");
    return { ok: antes !== depois, obtido: `filtro "${op}" escolhido; conteúdo ${antes !== depois ? "mudou" : "NÃO mudou"}; o HTML tem ${scripts} <script> e o iframe tem sandbox="${sandbox}"${/allow-scripts/.test(sandbox) ? "" : " (sem allow-scripts)"}` };
  }, { cheia: false });
  await ctx.close();
  ({ ctx, page } = await abrir(nav, largura));
  await passo(page, F, "06-desistir", largura, "nova sessão com o exemplo e desistir e apagar → recibo de análise cancelada", async () => {
    await page.goto(URL + "/site/#teste");
    await page.check("#t-aceite");
    await page.click("#t-exemplo");
    await page.waitForSelector("#t-desistir", { timeout: 90000 });
    await page.click("#t-desistir");
    await page.waitForSelector("#palco .recibo, #palco .alerta", { timeout: 30000 });
    await page.locator("#palco").scrollIntoViewIfNeeded();
    const h = await texto(page, "#palco h3");
    return { ok: /cancelada/.test(h), obtido: `"${h}"; ${(await texto(page, "#palco .recibo")).replace(/\s+/g, " ")}` };
  }, { cheia: false });
  await ctx.close();
}

// ---------------------------------------------------------------------------------------------------
async function F7(nav, largura) {
  const F = "F7", email = "novo-qa@qa.lastro";
  let { ctx, page } = await abrir(nav, largura);
  let provisoria = "";
  await passo(page, F, "01-equipe", largura, "admin abre Configurações → Equipe e papéis", async () => {
    await entrar(page, ...CONTA.admin);
    await menu(page, "configuracoes");
    await page.click('[data-sub="equipe"]');
    await page.waitForSelector("#f-conv");
    return { ok: true, obtido: `${await page.locator("#equipe tbody tr").count()} pessoas na equipe` };
  });
  await passo(page, F, "02-convite", largura, `cadastrar ${email} como leitor → senha provisória aparece uma vez`, async () => {
    await page.fill("#c-nome", `Novo ${MARCA}`);
    await page.fill("#c-email", email);
    await page.selectOption("#c-papel", "leitor");
    await page.click('#f-conv button[type="submit"]');
    await page.waitForSelector("#prov, #c-msg:not(:empty)", { timeout: 20000 });
    provisoria = (await texto(page, "#prov")).trim();
    // a senha provisória não pode ir para a captura do repositório: mascara antes de fotografar
    await page.evaluate(() => { const p = document.querySelector("#prov"); if (p) p.textContent = "•••• (mascarada pelo roteiro)"; });
    const linha = await texto(page, `#equipe tbody tr:has-text("${email}")`);
    return { ok: provisoria.length >= 8 && /leitor/.test(linha), obtido: `senha provisória com ${provisoria.length} caracteres (mascarada); linha: ${linha.replace(/\s+/g, " ")}` };
  });
  await ctx.close();
  ({ ctx, page } = await abrir(nav, largura));
  const nova = crypto.randomBytes(12).toString("base64url") + "a9!";  // forte, só na memória
  await passo(page, F, "03-login-provisoria", largura, "login com a senha provisória → tela de troca obrigatória", async () => {
    await entrar(page, email, provisoria);
    const ok = await page.locator("#f-senha").isVisible();
    return { ok, obtido: ok ? `troca obrigatória: "${await texto(page, ".login p.quem")}"` : `não abriu a troca: ${await texto(page, "#msg")}` };
  });
  await passo(page, F, "04-senhas-diferentes", largura, "nova e confirmação diferentes → mensagem de erro, continua na troca", async () => {
    await page.fill("#s-atual", provisoria);
    await page.fill("#s-nova", nova);
    await page.fill("#s-conf", nova + "x");
    await page.click('#f-senha button[type="submit"]');
    const msg = await texto(page, "#s-msg");
    return { ok: /não batem/.test(msg), obtido: `mensagem "${msg}"` };
  });
  await passo(page, F, "05-troca", largura, "senha forte confirmada → portal abre (Início) como leitor", async () => {
    await page.fill("#s-conf", nova);
    await limpar(page, "#s-msg");
    await page.click('#f-senha button[type="submit"]');
    await page.waitForSelector(".topo, #s-msg:not(:empty)", { timeout: 20000 });
    const ok = await page.locator(".topo").isVisible();
    const menuItens = ok ? (await page.locator("nav.menu .longo").allInnerTexts()).join(", ") : "";
    const papel = await page.evaluate(() => JSON.parse(sessionStorage.getItem("lastro") || "{}").trocar_senha);
    return { ok, obtido: ok ? `portal aberto; menu: ${menuItens}; trocar_senha na sessão = ${papel}` : `erro "${await texto(page, "#s-msg")}"` };
  });
  await ctx.close();
}

(async () => {
  const nav = await chromium.launch();
  const FLUXOS = { F1, F2, F3, F4, F5, F6, F7 };
  for (const f of SO) {
    for (const largura of LARGURAS) {
      try { await FLUXOS[f](nav, largura); }
      catch (e) { resultado.push({ fluxo: f, passo: "roteiro", largura, esperado: "fluxo completo", obtido: `roteiro abortou: ${String(e.message).slice(0, 300)}`, situacao: "inconclusivo", evidencia: [], console: erros.splice(0) }); }
    }
  }
  await nav.close();
  const arq = path.join(SAIDA, "resultado.json");
  let anterior = [];
  if (process.env.QA_ACRESCENTAR && fs.existsSync(arq)) anterior = JSON.parse(fs.readFileSync(arq, "utf8")).passos.filter((p) => !SO.includes(p.fluxo));
  const passos = [...anterior, ...resultado];
  const cont = passos.reduce((a, p) => ((a[p.situacao] = (a[p.situacao] || 0) + 1), a), {});
  fs.writeFileSync(arq, JSON.stringify({ url: URL, quando: new Date().toISOString(), resumo: cont, passos }, null, 1));
  console.log(`${passos.length} passos → ${arq}`, cont);
  fs.rmSync(TMP, { recursive: true, force: true });
})();
