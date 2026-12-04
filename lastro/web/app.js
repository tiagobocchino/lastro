// Portal do Lastro: login, demandas, grill, execução, auditoria e revisão.
const $ = (s, el = document) => el.querySelector(s);
const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
const NOMES_ARQUIVO = { notebook: "auditoria_colab.ipynb", pipeline: "pipeline.py", relatorio: "relatorio.html",
  bigquery: "pipeline_bigquery.sql", azure: "pipeline_azure_sql.sql", athena: "pipeline_athena.sql" };
const plural = (n, um, varios) => `${n} ${n === 1 ? um : varios}`;
const num = (v) => typeof v === "number" ? v.toLocaleString("pt-BR", { maximumFractionDigits: 2 }) : esc(v);
const NOMES = { nova: "nova", grill: "grill", pronta: "pronta para rodar", em_revisao: "aguardando revisor", aprovada: "aprovada", reprovada: "reprovada" };

let sessao = null;
try { sessao = JSON.parse(sessionStorage.getItem("lastro") || "null"); } catch { sessao = null; }
let atual = null;

async function api(caminho, opcoes = {}) {
  const cab = { ...(opcoes.headers || {}) };
  if (sessao) cab.Authorization = `Bearer ${sessao.token}`;
  if (opcoes.json !== undefined) { cab["Content-Type"] = "application/json"; opcoes.body = JSON.stringify(opcoes.json); }
  const r = await fetch(caminho, { ...opcoes, headers: cab });
  if (r.status === 401 && cab.Authorization) { sair(); throw new Error("Sua sessão expirou. Entre de novo."); }
  if (!r.ok) { const e = await r.json().catch(() => ({})); throw new Error(e.detail || `Erro ${r.status}`); }
  return r;
}

function guardar() { try { sessionStorage.setItem("lastro", JSON.stringify(sessao)); } catch {} }

function sair() { sessao = null; try { sessionStorage.removeItem("lastro"); } catch {} telaLogin(); }

function logo() { return `<span class="logo"><svg width="22" height="22" viewBox="0 0 64 64" fill="none" aria-hidden="true"><rect x="8" y="8" width="32" height="32" rx="3" stroke="var(--tinta)" stroke-width="6"/><rect x="24" y="24" width="32" height="32" rx="3" stroke="var(--prata)" stroke-width="6"/><rect x="27" y="27" width="10" height="10" fill="var(--ouro)"/></svg>lastro</span>`; }

let contasDemo = null;  // /api/config: contas de demonstração só fora de produção (LST-55, A5)

async function telaLogin(msg = "") {
  if (contasDemo === null) {
    try { contasDemo = Boolean((await (await fetch("/api/config")).json()).contas_demo); } catch { contasDemo = false; }
  }
  $("#app").innerHTML = `<div class="login"><form class="bloco" id="f-login" novalidate>
    ${logo()}
    <div><h1>Entrar</h1><p class="quem">Cada empresa tem o seu espaço. Você só vê os dados da sua.</p></div>
    <label for="email">E-mail<input id="email" type="email" required ${contasDemo ? 'value="ana@demo.lastro"' : ""} autocomplete="username"></label>
    <label for="senha">Senha<input id="senha" type="password" required ${contasDemo ? 'value="demo1234"' : ""} autocomplete="current-password"></label>
    <button class="btn" type="submit" id="b-entrar">entrar</button>
    <p class="erro-msg" id="msg" role="alert">${esc(msg)}</p>
    ${contasDemo ? '<div class="dica">Contas de teste (senha demo1234):<br>ana@demo.lastro · demandante<br>rui@demo.lastro · revisor de negócio<br>admin@demo.lastro · admin</div>' : ""}
  </form></div>`;
  $("#f-login").onsubmit = async (e) => {
    e.preventDefault();
    const b = $("#b-entrar");
    if (!$("#email").value.trim() || !$("#senha").value) { $("#msg").textContent = "Preencha o e-mail e a senha."; return; }
    b.disabled = true; b.textContent = "entrando…"; $("#msg").textContent = "";
    try {
      const r = await api("/api/login", { method: "POST", json: { email: $("#email").value.trim(), senha: $("#senha").value } });
      sessao = await r.json();
      guardar();
      sessao.trocar_senha ? telaTrocaObrigatoria() : telaPrincipal();
    } catch (err) {
      const espera = /muitas tentativas.*?(\d+) s/.exec(err.message);  // LST-76: 429 com a espera em segundos
      $("#msg").textContent = /inválid/.test(err.message) ? "E-mail ou senha não conferem. Confira e tente de novo."
        : espera ? `Muitas tentativas erradas. Por segurança, espere ${+espera[1] >= 120 ? Math.ceil(espera[1] / 60) + " minutos" : espera[1] + " segundos"} e tente de novo.` : err.message;
      b.disabled = false; b.textContent = "entrar"; $("#senha").select();
    }
  };
}

// ---- Casca do portal (LST-62): menu por módulo a partir de /api/me, Configurações separadas do uso diário ----
let me = null;  // /api/me: empresa, papel e o menu dos módulos ligados (LST-61)
let rota = "inicio";
const ICONES = {
  casa: '<path d="M3 11.5 12 4l9 7.5"/><path d="M5.5 10v9.5h13V10"/><path d="M10 19.5v-5h4v5"/>',
  lupa: '<circle cx="11" cy="11" r="6.5"/><path d="m16 16 4.5 4.5"/>',
  tomada: '<path d="M8 3v5M16 3v5"/><path d="M6 8h12v3a6 6 0 0 1-12 0z"/><path d="M12 17v4"/>',
  grafico: '<path d="M4 20V4"/><path d="M4 20h16"/><path d="M8 16v-4M12 16V8M16 16v-6"/>',
  alvo: '<circle cx="12" cy="12" r="8"/><circle cx="12" cy="12" r="4"/><circle cx="12" cy="12" r=".8"/>',
  funil: '<path d="M3 5h18l-7 8v6l-4 2v-8z"/>',
  check: '<rect x="4" y="4" width="16" height="16" rx="3"/><path d="m8.5 12 2.5 2.5 4.5-5"/>',
  cifrao: '<path d="M12 3v18"/><path d="M16.5 7.5c0-1.7-2-3-4.5-3s-4.5 1.3-4.5 3S9.5 10.5 12 11s4.5 1.3 4.5 3.3-2 3.2-4.5 3.2-4.5-1.3-4.5-3"/>',
  engrenagem: '<circle cx="12" cy="12" r="3"/><path d="M12 2.5v3M12 18.5v3M2.5 12h3M18.5 12h3M5.3 5.3l2.1 2.1M16.6 16.6l2.1 2.1M5.3 18.7l2.1-2.1M16.6 7.4l2.1-2.1"/>',
  pessoa: '<circle cx="12" cy="8" r="4"/><path d="M4 21c0-4.4 3.6-7 8-7s8 2.6 8 7"/>',
  sair: '<path d="M15 4h4v16h-4"/><path d="M10 8l-4 4 4 4"/><path d="M6 12h10"/>',
  mais: '<path d="M12 5v14M5 12h14"/>',
};
const icone = (n, cls = "ic") => `<svg class="${cls}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${ICONES[n] || ""}</svg>`;
const CURTOS = { configuracoes: "Ajustes", crm: "CRM", financeiro: "Finanças" };  // rótulo da barra inferior do celular
const itemMenu = (m, atual = "") => `<a href="#${esc(m.id)}" data-rota="${esc(m.id)}"${m.id === atual ? ' aria-current="page"' : ""}>${icone(m.icone)}<span class="longo">${esc(m.nome)}</span><span class="curto">${esc(CURTOS[m.id] || m.nome)}</span></a>`;
const pode = (modulo, acao) => Boolean(me?.modulos?.[modulo]?.includes(acao));
const ROTAS = {
  inicio: { lado: false, f: () => telaInicio() },
  analises: { lado: true, f: (id) => telaAnalises(id) },
  conectores: { lado: true, f: (saas) => telaConectores(saas) },
  bi: { lado: false, f: () => telaBIRota() },
  indicadores: { lado: false, f: (alvo) => telaIndicadores(alvo) },
  crm: { lado: false, f: (sub) => telaCRM(sub) },
  tarefas: { lado: false, f: (arg) => telaTarefas(arg) },
  financeiro: { lado: false, f: (sub) => telaFinanceiro(sub) },
  configuracoes: { lado: true, f: (sub) => telaConfig(sub) },
  conta: { lado: false, f: () => telaMinhaConta() },
};

async function telaPrincipal() {
  $("#app").innerHTML = `<div class="carregando" role="status">${logo()}<p class="quem">abrindo o portal…</p></div>`;
  try { me = await (await api("/api/me")).json(); }
  catch (err) {
    $("#app").innerHTML = `<div class="login"><div class="bloco">${logo()}<p class="erro-msg" role="alert">Não consegui abrir o portal: ${esc(err.message)}</p><div class="linha-btn"><button class="btn" id="b-de-novo">tentar de novo</button><button class="btn sec" id="b-sair">sair</button></div></div></div>`;
    $("#b-de-novo").onclick = telaPrincipal; $("#b-sair").onclick = sair;
    return;
  }
  const itens = me.menu.map((m) => itemMenu(m)).join("");
  $("#app").innerHTML = `<header class="topo">${logo()}<span class="empresa" title="${esc(me.empresa)}">${esc(me.empresa)}</span>
      <div class="usuario"><button class="btn sec" id="b-usuario" aria-haspopup="menu" aria-expanded="false" aria-label="conta de ${esc(sessao.nome)}">${icone("pessoa")}<span class="nome-usuario">${esc(sessao.nome)}</span></button>
        <div class="menu-usuario" id="menu-usuario" role="menu" hidden><p class="quem"><b>${esc(sessao.nome)}</b><br>${esc(me.papel_texto)}</p>
          <button role="menuitem" id="b-conta">${icone("pessoa")}minha conta</button><button role="menuitem" id="sair">${icone("sair")}sair</button></div></div></header>
    <div class="casca"><nav class="menu" aria-label="Módulos">${itens}</nav>
      <div class="grade" id="area"><aside id="lado"></aside><main id="painel"></main></div></div>`;
  const mu = $("#menu-usuario"), bu = $("#b-usuario");
  bu.onclick = () => { mu.hidden = !mu.hidden; bu.setAttribute("aria-expanded", String(!mu.hidden)); };
  document.addEventListener("click", (e) => { if (!mu.hidden && !e.target.closest(".usuario")) { mu.hidden = true; bu.setAttribute("aria-expanded", "false"); } });
  $("#sair").onclick = sair;
  $("#b-conta").onclick = () => { mu.hidden = true; ir("conta"); };
  document.querySelectorAll("[data-rota]").forEach((a) => (a.onclick = (e) => { e.preventDefault(); ir(a.dataset.rota); }));
  const autorizado = new URLSearchParams(location.search).get("autorizado");
  if (autorizado) history.replaceState(null, "", "/");
  if (autorizado === "planilha_bi") {  // volta do Google: a planilha do BI (LST-48) já recebeu o primeiro envio
    await ir("bi");
    if ($("#bi-msg")) { $("#bi-msg").className = "ok"; $("#bi-msg").textContent = "Google autorizado. A planilha recebe as tabelas prontas a cada publicação."; }
    return;
  }
  if (autorizado) {  // volta da autorização OAuth2 no sistema do cliente
    await ir("conectores", autorizado);
    if ($("#laudo")) $("#laudo").innerHTML = `<div class="bloco"><p class="ok"><b>Acesso autorizado.</b> O Lastro guardou a autorização no cofre e renova sozinho. Teste agora na "API real do cliente".</p></div>`;
    return;
  }
  const pedida = location.hash.slice(1);
  await ir(pedida && (me.modulos[pedida] || pedida === "conta") ? pedida : "inicio");
}

async function ir(r, arg) {
  if (!ROTAS[r] || (r !== "conta" && !me.modulos[r])) r = "inicio";
  rota = r;
  if (location.hash.slice(1) !== r) history.replaceState(null, "", `#${r}`);
  document.querySelectorAll("[data-rota]").forEach((a) => (a.dataset.rota === r ? a.setAttribute("aria-current", "page") : a.removeAttribute("aria-current")));
  $("#area").classList.toggle("sem-lado", !ROTAS[r].lado);
  $("#lado").innerHTML = ""; $("#painel").innerHTML = "";
  window.scrollTo({ top: 0 });
  await ROTAS[r].f(arg);
}

function saudacao() {
  const h = new Date().getHours();
  return h < 12 ? "Bom dia" : h < 18 ? "Boa tarde" : "Boa noite";
}

async function telaInicio() {
  // LST-63: o cockpit do dono. /api/inicio já filtra o que cada papel pode resolver.
  const atalhos = me.menu.filter((m) => m.id !== "inicio");
  $("#painel").innerHTML = `<p class="rot">${esc(me.empresa)}</p><h1>${saudacao()}, ${esc(sessao.nome.split(" ")[0])}.</h1>
    <div id="cockpit" aria-busy="true"><div class="bloco esqueleto" style="height:120px"></div><div class="bloco esqueleto" style="height:180px;margin-top:12px"></div></div>`;
  let d;
  try { d = await (await api("/api/inicio")).json(); }
  catch (err) { if (!$("#cockpit")) return; $("#cockpit").innerHTML = `<p class="erro-msg" role="alert">Não consegui carregar o início: ${esc(err.message)}</p><button class="btn sec" id="b-ini">tentar de novo</button>`; $("#b-ini").onclick = telaInicio; return; }
  if (!$("#cockpit")) return;  // a pessoa já foi para outra tela enquanto o início carregava (servidor lento)
  const feitos = d.passos.filter((x) => x.feito).length;
  const passos = d.passos.length && feitos < d.passos.length ? `<section class="bloco passos-ini" aria-labelledby="t-passos">
      <div class="linha-tit"><h2 id="t-passos">Primeiros passos</h2><span class="quem">${feitos} de ${d.passos.length}</span></div>
      <div class="cota-barra" role="img" aria-label="${feitos} de ${d.passos.length} passos feitos"><i style="width:${Math.round((100 * feitos) / d.passos.length)}%"></i></div>
      <ol class="lista-passos">${d.passos.map((x) => `<li class="${x.feito ? "feito" : ""}"><button data-ir="${esc(x.rota)}" data-alvo="${esc(x.alvo || "")}" ${x.feito ? "disabled" : ""}>${icone(x.feito ? "check" : "mais")}<span>${esc(x.texto)}</span>${x.feito ? '<small class="quem">feito</small>' : ""}</button></li>`).join("")}</ol></section>` : "";
  const atencao = `<section aria-labelledby="t-atencao"><h2 id="t-atencao">Precisa da sua atenção</h2>
      ${d.atencao.length ? `<ul class="atencao">${d.atencao.map((a) => `<li${a.acao && podeAcao() ? ' class="com-acao"' : ""}><button class="aviso-${esc(a.nivel)}" data-ir="${esc(a.rota)}" data-alvo="${esc(a.alvo ?? "")}"><span class="ponto" aria-hidden="true"></span><span>${esc(a.texto)}</span><span class="ir" aria-hidden="true">→</span></button>${a.acao ? botaoAcao(a.acao.origem, a.acao.origem_id, " acao-ini") : ""}</li>`).join("")}</ul>`
        : `<p class="tudo-em-dia">${icone("check")}Tudo em dia. Nada pendente para você agora.</p>`}</section>`;
  const numeros = `<section aria-labelledby="t-numeros"><h2 id="t-numeros">Seus números</h2>
      ${d.numeros.length ? `<div class="numeros-ini">${d.numeros.map((n) => `<a class="numero-ini" href="#analises" data-ir="analises" data-alvo="${n.id}">
          <span class="rot">${esc(n.medida)}</span><b>${n.moeda ? "R$ " : ""}${num(n.valor)}</b><span class="pergunta">${esc(n.pergunta)}</span><small class="quem">${n.revisor ? `conferido por ${esc(n.revisor)}` : "aprovado"}</small></a>`).join("")}</div>`
        : `<div class="vazio">${icone("grafico", "ic-g")}<div><b>Os números das suas análises aprovadas aparecem aqui.</b><p class="quem">Faça uma pergunta sobre os seus dados; depois da conferência e da aprovação, o número fica nesta tela.</p>
          ${pode("analises", "criar") ? `<button class="btn" data-ir="analises">${icone("mais")}fazer uma análise</button>` : ""}</div></div>`}</section>`;
  $("#cockpit").removeAttribute("aria-busy");
  $("#cockpit").innerHTML = passos + atencao + numeros + `<h2>Módulos</h2><div class="cartoes-mod compacto">${atalhos.map((m) => `<a class="cartao-mod" href="#${esc(m.id)}" data-ir="${esc(m.id)}">${icone(m.icone, "ic-g")}<b>${esc(m.nome)}</b><span>${esc(m.descricao)}</span></a>`).join("")}</div>
    ${me.em_breve.length ? `<h2>Em breve</h2><div class="cartoes-mod compacto breve">${me.em_breve.map((m) => `<div class="cartao-mod">${icone(m.icone, "ic-g")}<b>${esc(m.nome)}</b><span>${esc(m.descricao)}</span><small class="selo">em breve</small></div>`).join("")}</div>` : ""}`;
  document.querySelectorAll("#cockpit [data-ir]").forEach((el) => (el.onclick = (e) => {
    e.preventDefault();
    const alvo = el.dataset.alvo, r = el.dataset.ir;
    ir(r, r === "analises" && alvo ? Number(alvo) : alvo || undefined);
  }));
}

async function telaAnalises(id) {
  $("#lado").innerHTML = `${pode("analises", "criar") ? `<button class="btn" id="nova">${icone("mais")}nova análise</button>` : ""}
    <p class="rot" style="margin:12px 0 0">análises</p><div id="lista"></div>`;
  if ($("#nova")) $("#nova").onclick = () => { atual = null; telaNova(); marcarLista(); };
  await carregarLista();
  if (id) atual = id;
  if (atual) abrirDemanda(atual); else if (pode("analises", "criar")) telaNova();
  else $("#painel").innerHTML = `<h1>Análises</h1><p class="quem">Escolha uma análise na lista para ver o resultado.</p>`;
}

async function telaBIRota() {
  $("#painel").innerHTML = `<div id="bi"></div>`;
  await telaBI();
}

const SUBCONFIG = { modulos: "Módulos e cota", equipe: "Equipe e papéis", ia: "Chave de IA" };

async function telaConfig(sub = "modulos") {
  if (!SUBCONFIG[sub]) sub = "modulos";
  $("#lado").innerHTML = `<p class="rot" style="margin:0">configurações</p>` + Object.entries(SUBCONFIG).map(([k, v]) =>
    `<button class="item${k === sub ? " ativo" : ""}" data-sub="${k}"><span>${esc(v)}</span></button>`).join("");
  document.querySelectorAll("[data-sub]").forEach((b) => (b.onclick = () => ir("configuracoes", b.dataset.sub)));
  if (sub === "modulos") return telaModulos();
  $("#painel").innerHTML = `<div id="${sub}"></div>`;
  if (sub === "equipe") return telaEquipe();
  return telaIA();
}

async function telaModulos(aviso = "") {
  const r = await (await api("/api/modulos")).json();
  const ativos = r.modulos.filter((m) => !m.essencial);
  $("#painel").innerHTML = `<h1>Módulos e cota</h1>
    <p class="quem">Ligue só o que a sua empresa usa. Cada módulo tem uma cota grátis; o Lastro nunca usa ferramenta que gere cobrança sem a conta da sua empresa.</p>
    <p class="${aviso.startsWith("erro:") ? "erro-msg" : "ok"}" id="m-msg" role="status">${esc(aviso.replace(/^erro:/, ""))}</p>
    <div class="lista-mod">${ativos.map((m) => `<div class="bloco mod${m.ligado ? " ligado" : ""}">
      <div class="mod-topo">${icone(m.icone, "ic-g")}<div><b>${esc(m.nome)}</b><p class="quem">${esc(m.descricao)}</p></div>
        ${m.estado !== "disponivel" ? `<small class="selo">em breve</small>`
          : `<button class="chave" role="switch" aria-checked="${m.ligado}" aria-label="${m.ligado ? "desligar" : "ligar"} ${esc(m.nome)}" data-mod="${esc(m.id)}"><span></span></button>`}</div>
      ${m.cotas.map((c) => { const pct = Math.min(100, Math.round((100 * c.usado) / c.limite)); return `<div class="cota"><span>${esc(c.texto)}: <b>${num(c.usado)}</b> de ${num(c.limite)}${c.periodo === "mes" ? " neste mês" : ""}</span><div class="cota-barra${pct >= 80 ? " alta" : ""}" role="img" aria-label="${pct}% da cota"><i style="width:${pct}%"></i></div></div>`; }).join("")}
    </div>`).join("")}</div>`;
  document.querySelectorAll("[data-mod]").forEach((b) => (b.onclick = async () => {
    const ligar = b.getAttribute("aria-checked") !== "true";
    b.disabled = true;
    try {
      await api(`/api/modulos/${b.dataset.mod}`, { method: "PUT", json: { ligado: ligar } });
      me = await (await api("/api/me")).json();
      await telaPrincipalMenu();
      await telaModulos(`${ligar ? "Ligado" : "Desligado"}: o menu já foi atualizado.`);
    } catch (err) { await telaModulos(`erro:${err.message}`); }
  }));
}

async function telaPrincipalMenu() {  // refaz só o menu depois de ligar ou desligar um módulo
  $(".menu").innerHTML = me.menu.map((m) => itemMenu(m, rota)).join("");
  document.querySelectorAll("[data-rota]").forEach((a) => (a.onclick = (e) => { e.preventDefault(); ir(a.dataset.rota); }));
}

async function telaMinhaConta() {
  const exporta = pode("analises", "criar");
  $("#painel").innerHTML = `<h1>Minha conta</h1><p class="quem">${esc(sessao.nome)} · ${esc(me.papel_texto)} · ${esc(me.empresa)}</p>`
    + `<div id="emails"></div>` + formSenha("Trocar minha senha", "Senha atual") + (exporta ? `<div id="exportar"></div>` : "");
  ligarFormSenha(() => { $("#s-msg").className = "ok"; $("#s-msg").textContent = "Senha trocada."; $("#f-senha").reset(); });
  await telaEmails();
  if (exporta) await telaExportar($("#exportar"));
}

async function telaEmails(aviso = "") {
  // LST-66: cada pessoa escolhe se recebe o resumo e os alertas. Sem a chave da Brevo, o resumo fica só aqui.
  let e;
  try { e = await (await api("/api/conta/emails")).json(); }
  catch (err) { $("#emails").innerHTML = `<p class="erro-msg" role="alert">${esc(err.message)}</p>`; return; }
  const previa = e.previa.length ? `<details class="previa-email"><summary>ver o resumo de agora</summary><ul class="previa-lista">${e.previa.map((x) =>
      `<li class="estado-${esc(x.estado)}"><span>${esc(x.nome)}</span><b>${esc(x.valor)}</b>${x.detalhe ? `<small class="quem">${esc(x.detalhe)}</small>` : ""}</li>`).join("")}</ul></details>`
    : `<p class="quem">${e.ve_indicadores ? "Ainda não há indicadores: o resumo só sai quando houver números para mandar." : "O resumo leva os indicadores da empresa; o seu papel não vê esse módulo."}</p>`;
  $("#emails").innerHTML = `<form class="bloco" id="f-emails"><h2>E-mails com os seus números</h2>
    ${e.ligado ? "" : `<p class="aviso-email">O envio por e-mail ainda não foi ligado. Enquanto isso, o resumo fica aqui no portal.</p>`}
    <label for="e-resumo">Resumo dos indicadores<select id="e-resumo">${Object.entries(e.frequencias).map(([k, v]) => `<option value="${esc(k)}"${k === e.resumo ? " selected" : ""}>${esc(v)}</option>`).join("")}</select></label>
    <label class="linha-check"><input type="checkbox" id="e-alertas"${e.alertas ? " checked" : ""}> Alerta na hora em que um indicador sai da meta ou piora</label>
    <p class="quem">Só vão os números agregados da sua empresa. Todo e-mail tem um link para parar de receber.</p>
    ${previa}
    <button class="btn" type="submit">guardar</button><p class="${aviso.startsWith("erro:") ? "erro-msg" : "ok"}" id="e-msg" role="status">${esc(aviso.replace(/^erro:/, ""))}</p></form>`;
  $("#f-emails").onsubmit = async (ev) => {
    ev.preventDefault();
    const b = ev.submitter; if (b) b.disabled = true;
    try {
      await api("/api/conta/emails", { method: "PUT", json: { resumo: $("#e-resumo").value, alertas: $("#e-alertas").checked } });
      await telaEmails($("#e-resumo").value === "nenhum" && !$("#e-alertas").checked ? "Pronto: você não recebe mais e-mails do Lastro." : "Preferência guardada.");
    } catch (err) { await telaEmails(`erro:${err.message}`); }
  };
}

async function carregarLista() {
  let ds;
  try { ds = await (await api("/api/demandas")).json(); }
  catch (err) {
    $("#lista").innerHTML = `<p class="erro-msg" role="alert">${esc(err.message)}</p><button class="btn sec" id="b-lista-de-novo">tentar de novo</button>`;
    $("#b-lista-de-novo").onclick = carregarLista;
    return;
  }
  $("#lista").innerHTML = ds.length ? ds.map((d) => `<button class="item" data-id="${d.id}"><span>${esc(d.pergunta)}</span><span class="status ${d.status}">${NOMES[d.status] || d.status}</span></button>`).join("")
    : `<div class="vazio pequeno"><p class="quem">Nenhuma análise ainda. Escreva a primeira pergunta ao lado: o Lastro confirma as regras com você antes de calcular.</p></div>`;
  document.querySelectorAll(".item").forEach((b) => (b.onclick = () => abrirDemanda(Number(b.dataset.id))));
  marcarLista();
  let problemas = [];
  if (pode("conectores", "ver")) try { problemas = (await (await api("/api/cargas")).json()).filter((k) => k.ultimo_status === "falhou" || k.ultimo_status === "cota"); } catch { /* o aviso de cargas é extra */ }
  if (problemas.length) $("#lista").insertAdjacentHTML("afterbegin", `<button class="aviso-portal" id="b-aviso-cargas"><b>${plural(problemas.length, "carga não atualizou", "cargas não atualizaram")}</b><span>${esc(problemas[0].fonte)}: ${esc(problemas[0].ultimo_aviso)}</span></button>`);
  if ($("#b-aviso-cargas")) $("#b-aviso-cargas").onclick = () => ir("conectores", problemas[0].saas);
}

function marcarLista() { document.querySelectorAll(".item").forEach((b) => b.classList.toggle("ativo", Number(b.dataset.id) === atual)); }

async function telaNova(enviada = null) {
  const fontes = await (await api("/api/fontes")).json();
  const mods = enviada?.modelos || [];  // LST-65: os modelos prontos que cabem na planilha recém-enviada
  const avisoModelos = enviada ? `<div class="bloco aviso-modelo" role="status"><p><b>${esc(enviada.nome)}</b> conectada.</p>${mods.length
    ? `<p class="quem">Ela serve para ${mods.length === 1 ? "o modelo pronto" : "os modelos prontos"} ${mods.map((m) => `<b>${esc(m.nome)}</b> (${m.indicadores.map((i) => esc(i.nome)).join(", ")})`).join(" e ")}.</p>
       <div class="linha-btn"><button class="btn" type="button" data-ir-modelos="${enviada.id}">ver os modelos prontos</button></div>`
    : `<p class="quem">Nenhum modelo pronto cabe nela; faça uma análise com a sua pergunta.</p>`}</div>` : "";
  const admin = sessao.papel === "admin";
  $("#painel").innerHTML = `${avisoModelos}<p class="rot">nova análise</p><h1>O que você quer saber?</h1>
    <p class="quem">Escreva como perguntaria a um analista. Antes de rodar, o Lastro faz algumas perguntas para não adivinhar regra de negócio.</p>
    <form class="bloco" id="f-nova">
      <label for="pergunta">Pergunta<textarea id="pergunta" required>Quanto cada vendedor vendeu, em valor vendido, nos contratos fechados?</textarea></label>
      <div><p class="rot" style="margin:0 0 8px">fontes (somente leitura)</p><div class="fontes">${fontes.map((f, i) => `<label for="fonte-${f.id}"><input type="checkbox" id="fonte-${f.id}" value="${f.id}" ${i === 0 ? "checked" : ""}>${esc(f.nome)}</label>`).join("") || '<span class="quem">Nenhuma fonte conectada.</span>'}</div></div>
      <div class="linha-btn"><button class="btn" type="submit" id="b-abrir">abrir análise</button></div>
      <p class="erro-msg" id="msg"></p>
    </form>
    ${admin ? `<h2>Conectar uma planilha</h2><form class="bloco" id="f-fonte"><p class="quem" style="margin:0">Planilha ou arquivo: CSV, Parquet, JSON ou Excel. O Lastro só lê; nunca altera a origem.</p><label class="arquivo" for="arquivo"><input id="arquivo" class="so-leitor" type="file" accept=".csv,.parquet,.json,.xlsx" required><span class="btn sec" aria-hidden="true">escolher arquivo</span><span id="arquivo-nome" class="quem">nenhum arquivo escolhido</span></label><div class="linha-btn"><button class="btn" type="submit">enviar fonte</button></div><p class="erro-msg" id="msg-f"></p></form>` : ""}`;
  $("#f-nova").onsubmit = async (e) => {
    e.preventDefault();
    const ids = [...document.querySelectorAll(".fontes input:checked")].map((i) => Number(i.value));
    if (!ids.length) { $("#msg").textContent = "Escolha pelo menos uma fonte."; return; }
    $("#b-abrir").disabled = true; $("#b-abrir").textContent = "explorador lendo as fontes…";
    try {
      const d = await (await api("/api/demandas", { method: "POST", json: { pergunta: $("#pergunta").value, fontes: ids } })).json();
      atual = d.id; await carregarLista(); abrirDemanda(d.id);
    } catch (err) { $("#msg").textContent = err.message; $("#b-abrir").disabled = false; $("#b-abrir").textContent = "abrir análise"; }
  };
  if (admin) $("#arquivo").onchange = () => { $("#arquivo-nome").textContent = $("#arquivo").files[0]?.name || "nenhum arquivo escolhido"; };
  if (admin) $("#f-fonte").onsubmit = async (e) => {
    e.preventDefault();
    const fd = new FormData(); fd.append("arquivo", $("#arquivo").files[0]);
    try { telaNova(await (await api("/api/fontes", { method: "POST", body: fd })).json()); } catch (err) { $("#msg-f").textContent = err.message; }
  };
  document.querySelectorAll("[data-ir-modelos]").forEach((b) => (b.onclick = () => ir("indicadores", `fonte:${b.dataset.irModelos}`)));
}

const suave = () => (matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth");

async function abrirDemanda(id) {
  atual = id; marcarLista();
  const p = $("#painel");
  p.setAttribute("aria-busy", "true");
  p.innerHTML = `<p class="rot">análise ${id}</p><div class="bloco esqueleto" style="height:120px"></div><div class="bloco esqueleto" style="height:220px"></div>`;
  let d;
  try { d = await (await api(`/api/demandas/${id}`)).json(); }
  catch (err) {
    p.innerHTML = `<p class="rot">análise ${id}</p><div class="bloco"><p class="erro-msg" role="alert">Não consegui abrir esta análise: ${esc(err.message)}</p><div class="linha-btn"><button class="btn sec" id="b-de-novo">tentar de novo</button></div></div>`;
    $("#b-de-novo").onclick = () => abrirDemanda(id);
    return;
  } finally { p.removeAttribute("aria-busy"); }
  let html = `<p class="rot">análise ${d.id} · <span class="status ${d.status}">${NOMES[d.status] || d.status}</span></p><h1>${esc(d.pergunta)}</h1>`;
  if (d.status === "grill") html += grillHtml(d);
  if (d.status === "pronta") html += `<div class="bloco"><p>Grill respondido. Os agentes vão modelar, construir o pipeline no sandbox, responder e auditar.</p><div class="linha-btn"><button class="btn ouro" id="b-exec">rodar agentes</button></div><p class="erro-msg" id="msg"></p></div>`;
  const rastro = d.eventos?.length ? rastroHtml(d.eventos, d.nomes) : "";
  if (d.resposta && d.status === "aprovada") {
    const r = partesResultado(d);
    html += `<nav class="ancoras" aria-label="Nesta análise"><a href="#sec-painel">dashboard</a><a href="#sec-pergunte">pergunte</a><a href="#sec-resposta">resposta</a><a href="#aud">auditoria</a><a href="#como">como chegamos aqui</a><a href="#rastro">rastro</a></nav>
      ${podeAcao() ? `<div class="linha-btn acao-analise">${botaoAcao("analise", d.id)}</div>` : ""}${r.total}<div id="sec-painel"><div id="painel-dem"></div></div>${perguntaHtml()}${r.resposta}<div id="conversa-dem"></div>
      ${dobra("aud", r.auditoriaTitulo, r.auditoria)}${r.camada2}${dobra("como", "Como chegamos aqui", r.como)}${rastro ? dobra("rastro", "Rastro dos agentes", rastro) : ""}`;
  } else {
    if (d.resposta) {
      const r = partesResultado(d);  // em revisão: a auditoria fica aberta, é o que o revisor confere
      const previa = d.status === "em_revisao" && ["revisor", "admin"].includes(sessao.papel)
        ? `<h2>Dashboard <span class="status em_revisao">prévia · aguardando revisão</span></h2><div class="bloco"><p class="quem">Só revisor e admin veem esta prévia. Depois da aprovação, o dashboard aparece para todos da empresa.</p>${molduraDashboard("dash-previa")}</div>${perguntaHtml()}` : "";
      html += `${r.total}${previa}${r.resposta}<h2>${r.auditoriaTitulo}</h2>${r.auditoria}${r.camada2}<h2>Como chegamos aqui</h2>${r.como}`;
    }
    if (rastro) html += `<h2>Rastro dos agentes</h2>${rastro}`;
  }
  p.innerHTML = html;
  if (matchMedia("(max-width: 760px)").matches) p.scrollIntoView({ block: "start", behavior: suave() });  // no celular a lista fica acima (A4)
  document.querySelectorAll(".ancoras a").forEach((a) => (a.onclick = () => { const alvo = $(a.getAttribute("href")); if (alvo?.tagName === "DETAILS") alvo.open = true; }));
  if ($("#f-grill")) $("#f-grill").onsubmit = (e) => enviarGrill(e, d);
  if ($("#b-exec")) $("#b-exec").onclick = () => executar(d.id);
  document.querySelectorAll("[data-baixar]").forEach((b) => (b.onclick = () => baixar(d.id, b.dataset.baixar)));
  if ($("#f-rev")) $("#f-rev").onsubmit = (e) => revisar(e, d.id);
  ligarPergunte(d.id);
  if ($("#dash-previa")) await carregarDashboard(d.id, "dash-previa");
  if ($("#painel-dem")) await telaPainel(d.id);
  if ($("#conversa-dem")) await telaConversa(d.id);
}

function grillHtml(d) {
  return `<p class="quem">Antes de rodar, responda o que o Lastro não deve adivinhar. Cada resposta sobre a fonte fica gravada e não volta a ser perguntada.</p>
  <form class="bloco" id="f-grill">${d.grill.map((q, i) => `<div class="grill-q"><label for="q-${i}">${esc(q.pergunta)}
    <input type="text" id="q-${i}" data-qid="${esc(q.id)}" value="${esc(q.sugestao)}" list="op-${i}"></label>
    <datalist id="op-${i}">${(q.opcoes || []).map((o) => `<option value="${esc(o)}">`).join("")}</datalist>
    <small class="quem">${q.persistir ? "fica gravada para as próximas análises" : "vale só para esta análise"}</small></div>`).join("")}
    <div class="linha-btn"><button class="btn" type="submit" id="b-grill">confirmar respostas</button></div><p class="erro-msg" id="msg"></p></form>`;
}

async function enviarGrill(e, d) {
  e.preventDefault();
  const b = $("#b-grill");
  if (b.disabled) return;  // LST-59: com o servidor lento, o clique repetido mandava o grill três vezes
  b.disabled = true; b.textContent = "gravando as respostas…";
  const respostas = {}; document.querySelectorAll("[data-qid]").forEach((i) => (respostas[i.dataset.qid] = i.value));
  try { await api(`/api/demandas/${d.id}/grill`, { method: "POST", json: respostas }); await carregarLista(); abrirDemanda(d.id); }
  catch (err) { $("#msg").textContent = err.message; b.disabled = false; b.textContent = "confirmar respostas"; }
}

async function executar(id) {
  const b = $("#b-exec"); if (b.disabled) return; b.disabled = true; b.textContent = "arquiteto, engenheiro, analista e auditor trabalhando…";
  try { await api(`/api/demandas/${id}/executar`, { method: "POST" }); await carregarLista(); abrirDemanda(id); }
  catch (err) { $("#msg").textContent = err.message; b.disabled = false; b.textContent = "rodar agentes"; }
}

// Partes da demanda com resposta. Aprovada: o que importa primeiro (número, painel, resposta), a prova recolhida embaixo (LST-55, A6).
function partesResultado(d) {
  const r = d.resposta, a = d.auditoria, m = d.modelo;
  const iv = r.colunas.findIndex((c) => c.startsWith("total_"));
  const maior = iv >= 0 ? Math.max(...r.linhas.map((l) => Math.abs(l[iv] || 0)), 0) : 0;
  const tabela = `<div class="tabela" tabindex="0"><table><thead><tr>${r.colunas.map((c) => `<th>${esc(d.rotulos?.colunas?.[c] ?? c)}${d.moeda && c.startsWith("total_") ? " (R$)" : ""}</th>`).join("")}${iv >= 0 ? "<th></th>" : ""}</tr></thead><tbody>${r.linhas.map((l) => `<tr>${l.map((v) => `<td class="${typeof v === "number" ? "n" : ""}">${num(v)}</td>`).join("")}${iv >= 0 && maior ? `<td style="width:28%"><div class="barra" style="width:${(100 * Math.abs(l[iv] || 0) / maior).toFixed(1)}%"></div></td>` : ""}</tr>`).join("")}</tbody></table></div>`;
  const checks = a.checagens.map((c) => `<tr><td class="${c.ok ? "ok" : c.nivel}">${c.ok ? "ok" : c.nivel}</td><td>${esc(c.checagem)}</td><td>${esc(c.detalhe)}</td></tr>`).join("");
  const avisos = a.checagens.filter((c) => !c.ok).length;
  const selo = `${plural(a.checagens.length, "checagem", "checagens")} · ${plural(avisos, "aviso", "avisos")} · ${a.aprovado_camada1 ? "camada 1 aprovada" : "camada 1 com erro"}${d.revisao?.aprovado ? ` · aprovada por ${esc(d.nomes?.[d.revisao.revisor] || d.revisao.revisor.split("@")[0])}` : ""}`;
  const podeRevisar = d.status === "em_revisao" && ["revisor", "admin"].includes(sessao.papel);
  return {
    total: r.total != null ? `<div class="bloco"><p class="rot" style="margin:0">total de ${esc(d.rotulos?.medida ?? r.medida)}</p><div class="total">${d.moeda ? "R$ " : ""}${num(r.total)}</div><p class="quem selo-aud">${selo}</p></div>` : "",
    resposta: `<h2 id="sec-resposta">Resposta</h2><div class="bloco">${d.resposta?.cortada ? `<p class="quem">Mostrando as primeiras ${num(d.resposta.cortada)} linhas; o total considera todas.</p>` : ""}${tabela}</div>`,
    auditoriaTitulo: `Auditoria técnica · camada 1 <span class="${a.aprovado_camada1 ? "ok" : "erro"}" style="font:600 13px var(--f-dado)">${a.aprovado_camada1 ? "aprovada" : "com erro"}</span>`,
    auditoria: `<div class="bloco tabela" tabindex="0" role="region" aria-label="checagens da auditoria"><table class="chk"><tbody>${checks}</tbody></table></div>`,
    camada2: `<h2>Camada 2 · revisor de negócio</h2>
    <div class="bloco"><p>Abra o notebook no Google Colab, refaça as contas e compare com a tabela da resposta.</p>
      <div class="linha-btn"><button class="btn sec" data-baixar="notebook">baixar notebook do Colab</button><button class="btn sec" data-baixar="relatorio">baixar relatório</button></div>
      <details class="tecnico"><summary>arquivos técnicos (para a equipe de dados)</summary>
        <p class="quem" style="margin:12px 0 6px">O pipeline em Python e o mesmo pipeline no SQL de cada nuvem:</p>
        <div class="linha-btn"><button class="btn sec" data-baixar="pipeline">pipeline.py</button><button class="btn sec" data-baixar="bigquery">Google BigQuery</button><button class="btn sec" data-baixar="azure">Azure SQL / Fabric</button><button class="btn sec" data-baixar="athena">AWS Athena</button></div></details>
      ${d.revisao ? `<p><b>${esc(d.revisao.revisor)}</b> ${d.revisao.aprovado ? "aprovou" : "reprovou"}: ${esc(d.revisao.parecer || "(sem parecer)")}</p>` : ""}
      ${podeRevisar ? `<form id="f-rev" style="display:grid;gap:10px"><label for="parecer">Parecer<textarea id="parecer" placeholder="Ex.: números conferem com o notebook; regra de status correta."></textarea></label>
        <div class="linha-btn"><button class="btn ouro" type="submit" value="1">aprovar entrega</button><button class="btn sec" type="submit" value="0">reprovar</button></div><p class="erro-msg" id="msg-r"></p></form>`
        : d.status === "em_revisao" ? `<p class="quem">Aguardando um revisor de negócio.</p>` : ""}</div>`,
    como: `<div class="bloco"><p class="quem">medida <code>${esc(m.medida)}</code> · data <code>${esc(m.data)}</code> · chave <code>${esc(m.chave)}</code> · filtro <code>${esc(m.filtro || "nenhum")}</code><br>dimensões: ${esc(m.dimensoes.join(", "))}<br>playbook consultado: <code>${esc(m.playbook)}</code></p><pre>${esc(r.sql)}</pre></div>`,
  };
}

// Detalhe do rastro legível: {"linhas": 612} vira "linhas: 612" em vez de JSON cru.
function detalheLegivel(txt) {
  let o;
  try { o = JSON.parse(txt); } catch { return txt; }
  if (!o || typeof o !== "object" || Array.isArray(o)) return txt;
  return Object.entries(o).map(([k, v]) => `${k.replace(/_/g, " ")}: ${typeof v === "object" ? JSON.stringify(v) : v}`).join(" · ");
}

function rastroHtml(eventos, nomes = {}) {
  return `<div class="bloco rastro">${eventos.map((e) => `<div><b>${esc(nomes[e.ator] || e.ator.split("@")[0])}</b><span>${esc(e.acao.replace(/_/g, " "))} · ${esc(detalheLegivel(e.detalhe).slice(0, 260))}</span></div>`).join("")}</div>`;
}

function dobra(id, titulo, corpo, aberto = false) {
  return `<details class="dobra" id="${id}"${aberto ? " open" : ""}><summary><h2>${titulo}</h2></summary>${corpo}</details>`;
}

async function revisar(e, id) {
  e.preventDefault();
  const aprovado = e.submitter?.value === "1";
  try { await api(`/api/demandas/${id}/revisao`, { method: "POST", json: { aprovado, parecer: $("#parecer").value } }); await carregarLista(); abrirDemanda(id); }
  catch (err) { $("#msg-r").textContent = err.message; }
}

async function baixar(id, tipo) {
  const r = await api(`/api/demandas/${id}/arquivo/${tipo}`);
  const url = URL.createObjectURL(await r.blob());
  const a = document.createElement("a"); a.href = url; a.download = `demanda${id}_${NOMES_ARQUIVO[tipo]}`;
  document.body.append(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(url), 2000);
}

!sessao ? telaLogin() : sessao.trocar_senha ? telaTrocaObrigatoria() : telaPrincipal();

// ---- Conectores: catálogo, teste no sandbox, Postman, importação -------------------------
let catalogo = [];
const PASSOS = ["escolher o sistema", "informar credenciais só de leitura", "testar no sandbox", "conferir no Postman", "conectar à API real", "importar como fonte", "abrir uma análise"];

async function telaConectores(escolhido) {
  catalogo = catalogo.length ? catalogo : await (await api("/api/saas")).json();
  $("#lado").innerHTML = `<p class="rot" style="margin:0">sistemas mapeados</p>` + catalogo.map((c) => `<button class="item" data-saas="${c.id}"><span>${esc(c.nome)}</span><span class="quem">${esc(c.auth)} · ${esc(c.paginacao)} · ${esc(c.limite)}</span></button>`).join("");
  document.querySelectorAll("[data-saas]").forEach((b) => (b.onclick = () => telaConectores(b.dataset.saas)));
  const c = catalogo.find((x) => x.id === escolhido) || catalogo[0];
  document.querySelectorAll("[data-saas]").forEach((b) => b.classList.toggle("ativo", b.dataset.saas === c.id));
  const admin = sessao.papel === "admin";
  $("#painel").innerHTML = `<p class="rot">conector</p><h1>${esc(c.nome)}</h1>
    <ol class="passos">${PASSOS.map((p, i) => `<li${i < 4 ? ' class="feito"' : ""}>${esc(p)}</li>`).join("")}</ol>
    <div id="cargas"></div>
    <h2>Contrato da API</h2>
    <div class="bloco tabela" tabindex="0" role="region" aria-label="contrato da API"><table class="contrato"><tbody>
      <tr><th>origem do contrato</th><td>${esc(c.confianca)}</td></tr>
      <tr><th>autenticação</th><td><code>${esc(c.auth)}</code></td></tr>
      <tr><th>paginação</th><td><code>${esc(c.paginacao)}</code>, até ${c.maximo_pagina} por página</td></tr>
      <tr><th>limite</th><td>${esc(c.limite)}</td></tr>
      <tr><th>carga incremental</th><td>${c.incremental ? `<code>${esc(c.incremental)}</code>` : "não tem: carga completa"}</td></tr>
      <tr><th>erro com HTTP 200</th><td>${c.erro_200 ? "sim, o corpo é conferido" : "não"}</td></tr>
    </tbody></table></div>
    ${c.armadilhas.length ? `<h2>Armadilhas conhecidas</h2><div class="bloco"><ul style="margin:0;padding-left:18px;display:grid;gap:6px">${c.armadilhas.map((a) => `<li>${esc(a)}</li>`).join("")}</ul></div>` : ""}
    <h2>Testar conexão</h2>
    ${admin ? `<form class="bloco" id="f-con">
      <div class="duas-col">${[...c.variaveis_url, ...c.campos].map((k) => `<label for="cv-${k}">${esc(k)}<input type="text" id="cv-${k}" data-campo="${k}" data-var="${c.variaveis_url.includes(k) ? 1 : ""}" value="demo"></label>`).join("")}</div>
      <div class="duas-col"><label for="ent">Entidade<select id="ent">${c.entidades.map((e) => `<option>${esc(e)}</option>`).join("")}</select></label>
      ${c.incremental ? `<label for="desde">Só o que mudou desde <small>opcional</small><input type="date" id="desde"></label>` : ""}</div>
      ${c.auth === "oauth2_refresh" ? `<div class="aviso-oauth"><p><b>Este sistema usa autorização (OAuth2).</b> Ninguém digita senha ou token aqui: o admin do cliente entra no ${esc(c.nome)}, autoriza o Lastro só para leitura, e o acesso fica guardado no cofre, renovado sozinho antes de vencer.</p>
        <div class="linha-btn"><button class="btn sec" type="button" id="b-autorizar">autorizar no ${esc(c.nome)}</button></div><p class="erro-msg" id="msg-aut"></p>
        <p class="quem">No sandbox, o teste faz a autorização e uma renovação de token simuladas.</p></div>` : ""}
      <fieldset class="modo"><legend class="rot">onde testar</legend>
        <label><input type="radio" name="modo" value="sandbox" checked> sandbox do Lastro <small>simula a API com as armadilhas reais; nenhum dado sai daqui</small></label>
        <label><input type="radio" name="modo" value="real"> API real do cliente <small>use credencial somente leitura; a rede do servidor precisa alcançar o sistema</small></label></fieldset>
      <div class="linha-btn"><button class="btn ouro" type="submit" value="testar">testar conexão</button><button class="btn sec" type="submit" value="importar">testar e importar como fonte</button><button class="btn sec" type="button" id="b-postman">baixar coleção do Postman</button></div>
      <p class="quem">No Postman: importe a coleção e rode na ordem. Ela já aponta para o sandbox deste servidor e testa as armadilhas do contrato.</p>
    </form><div id="laudo"></div>` : `<p class="quem">Só o admin da empresa conecta sistemas.</p>`}`;
  cargasHtml();
  if (!admin) return;
  if ($("#b-autorizar")) $("#b-autorizar").onclick = async () => {
    try { location.href = (await (await api(`/api/saas/${c.id}/oauth/iniciar`)).json()).url; }
    catch (err) { $("#msg-aut").textContent = err.message; }
  };
  $("#b-postman").onclick = async () => {
    const r = await api(`/api/saas/${c.id}/postman`);
    const url = URL.createObjectURL(await r.blob());
    const a = document.createElement("a"); a.href = url; a.download = `lastro-${c.id}.postman_collection.json`; document.body.append(a); a.click(); a.remove();
  };
  $("#f-con").onsubmit = async (e) => {
    e.preventDefault();
    const cred = {}, vars = {};
    document.querySelectorAll("[data-campo]").forEach((i) => ((i.dataset.var ? vars : cred)[i.dataset.campo] = i.value));
    const corpo = { entidade: $("#ent").value, credenciais: cred, variaveis: vars, desde: $("#desde")?.value || null,
      modo: document.querySelector("[name=modo]:checked").value, importar: e.submitter?.value === "importar" };
    $("#laudo").innerHTML = `<div class="bloco"><p class="quem">conectando…</p></div>`;
    try {
      const l = await (await api(`/api/saas/${c.id}/testar`, { method: "POST", json: corpo })).json();
      $("#laudo").innerHTML = laudoHtml(l) + (l.fonte_id ? agendarHtml(c) : "");
      if (l.fonte_id && $("#f-agendar")) $("#f-agendar").onsubmit = (ev) => agendar(ev, c, corpo, l.fonte_id);
    }
    catch (err) { $("#laudo").innerHTML = `<div class="bloco"><p class="erro-msg">${esc(err.message)}</p></div>`; }
  };
}

function agendarHtml(c) {
  const horas = Array.from({ length: 24 }, (_, h) => `<option value="${h}"${h === 6 ? " selected" : ""}>${String(h).padStart(2, "0")}h</option>`).join("");
  return `<form class="bloco" id="f-agendar"><h3 style="margin:0">Manter esta fonte atualizada</h3>
    <p class="quem">Todo dia, o Lastro busca só o que mudou desde a última carga boa. Se der erro ou a cota do contrato acabar, nada é alterado e o aviso aparece aqui. Plano Operação.</p>
    <div class="duas-col"><label for="ag-hora">Horário (Brasília)<select id="ag-hora">${horas}</select></label>
    ${c.pacotes.length ? `<label for="ag-pacote">Pacote do contrato <small>define a cota diária</small><select id="ag-pacote"><option value="">não sei / sem cota</option>${c.pacotes.map((p) => `<option>${esc(p)}</option>`).join("")}</select></label>` : ""}</div>
    <div class="linha-btn"><button class="btn ouro" type="submit">agendar carga diária</button></div><p class="erro-msg" id="msg-ag"></p></form>`;
}

async function agendar(e, c, corpo, fonteId) {
  e.preventDefault();
  try {
    const r = await (await api("/api/cargas", { method: "POST", json: { fonte_id: fonteId, saas: c.id, entidade: corpo.entidade, variaveis: corpo.variaveis,
      credenciais: corpo.credenciais, modo: corpo.modo, hora: Number($("#ag-hora").value), pacote: $("#ag-pacote")?.value || null } })).json();
    $("#f-agendar").outerHTML = `<div class="bloco"><p class="ok"><b>Carga agendada.</b> Todo dia às ${String(r.hora).padStart(2, "0")}h${r.cota_diaria ? `, até ${r.cota_diaria} requisições por dia` : ""}.</p></div>`;
    cargasHtml();
  } catch (err) { $("#msg-ag").textContent = err.message; }
}

const STATUS_CARGA = { nunca: "ainda não rodou", ok: "atualizada", falhou: "falhou", cota: "cota esgotada" };
const quando = (t) => t ? new Date(t * 1000).toLocaleString("pt-BR", { dateStyle: "short", timeStyle: "short" }) : "—";

async function cargasHtml() {
  const alvo = $("#cargas");
  if (!alvo) return;
  const cs = await (await api("/api/cargas")).json();
  alvo.innerHTML = cs.length ? `<h2>Cargas agendadas</h2><div class="bloco tabela" tabindex="0" role="region" aria-label="cargas agendadas"><table><thead><tr><th>fonte</th><th>horário</th><th>situação</th><th>última carga boa</th><th>requisições hoje</th></tr></thead><tbody>
    ${cs.map((k) => `<tr><td>${esc(k.fonte)}</td><td>${String(k.hora).padStart(2, "0")}h</td><td><span class="status ${k.ultimo_status === "ok" ? "aprovada" : k.ultimo_status === "nunca" ? "" : "reprovada"}">${STATUS_CARGA[k.ultimo_status]}</span></td><td>${quando(k.marca_dagua)}</td><td>${k.chamadas_no_dia}${k.cota_diaria ? " de " + k.cota_diaria : ""}</td></tr>
      ${k.ultimo_aviso ? `<tr><td colspan="5" class="aviso-carga">${esc(k.ultimo_aviso)}</td></tr>` : ""}`).join("")}</tbody></table></div>` : "";
}

function laudoHtml(l) {
  if (!l.ok) return `<div class="bloco"><p class="erro"><b>Falhou:</b> ${esc(l.erro)}</p><p>${esc(l.mensagem)}</p><p class="quem">${l.chamadas ?? l.requisicoes_no_sandbox ?? 0} requisições · ${l.duracao_s}s</p></div>`;
  const cols = l.colunas.slice(0, 8);
  return `<div class="bloco"><p><span class="status aprovada">conexão ok · ${esc(l.modo)}</span></p>
    <div class="numeros"><div><span class="rot">registros</span><b>${num(l.registros)}</b></div><div><span class="rot">total da API</span><b>${l.total_informado ?? "—"}</b></div><div><span class="rot">requisições</span><b>${l.chamadas}</b></div><div><span class="rot">429 absorvidos</span><b>${l.tentativas_429}</b></div><div><span class="rot">tempo real estimado</span><b>${l.tempo_real_estimado_s != null ? l.tempo_real_estimado_s + "s" : "—"}</b></div></div>
    <p class="quem">truncamento ${esc(l.truncamento)} · ${plural((l.renovacoes_token || 0) + l.relogins, "renovação", "renovações")} de token · ${l.tentativas_escrita_bloqueadas ?? 0} tentativas de escrita bloqueadas${l.avisos.length ? " · " + esc(l.avisos.join("; ")) : ""}</p>
    ${l.fonte_id ? `<p class="ok"><b>Importado como fonte.</b> Já aparece em "nova análise".</p>` : ""}
    <div class="tabela" tabindex="0"><table><thead><tr>${cols.map((c) => `<th>${esc(c)}</th>`).join("")}</tr></thead><tbody>${l.amostra.map((r) => `<tr>${cols.map((c) => `<td>${esc(typeof r[c] === "object" ? JSON.stringify(r[c]) : r[c])}</td>`).join("")}</tr>`).join("")}</tbody></table></div></div>`;
}

// ---- Conta: trocar a própria senha; admin cadastra a equipe (LST-32) -------------------
const PAPEIS = { admin: "admin", gestor: "gestor", analista: "analista", revisor: "revisor de negócio", demandante: "demandante", operador: "operador", leitor: "leitor" };

function formSenha(titulo, atualRotulo) {
  return `<form class="bloco" id="f-senha"><h2>${titulo}</h2>
    <label for="s-atual">${atualRotulo}<input id="s-atual" type="password" required autocomplete="current-password"></label>
    <label for="s-nova">Nova senha <small>no mínimo 12 caracteres</small><input id="s-nova" type="password" required minlength="12" autocomplete="new-password"></label>
    <label for="s-conf">Repita a nova senha<input id="s-conf" type="password" required minlength="12" autocomplete="new-password"></label>
    <button class="btn" type="submit">trocar senha</button><p class="erro-msg" id="s-msg" role="status"></p></form>`;
}

function ligarFormSenha(depois) {
  $("#f-senha").onsubmit = async (e) => {
    e.preventDefault();
    const msg = $("#s-msg");
    if ($("#s-nova").value !== $("#s-conf").value) { msg.textContent = "As duas senhas novas não batem."; return; }
    try {
      const r = await (await api("/api/conta/senha", { method: "POST", json: { atual: $("#s-atual").value, nova: $("#s-nova").value } })).json();
      sessao = { ...sessao, token: r.token, trocar_senha: false };
      guardar();
      depois();
    } catch (err) { msg.textContent = err.message; }
  };
}

function telaTrocaObrigatoria() {
  $("#app").innerHTML = `<div class="login"><div style="display:grid;gap:12px;width:min(420px,100%)">${logo()}
    <p class="quem">Olá, ${esc(sessao.nome)}. Você entrou com uma senha provisória. Escolha a sua para continuar.</p>
    ${formSenha("Crie sua senha", "Senha provisória")}<button class="btn sec" id="sair">sair</button></div></div>`;
  $("#sair").onclick = sair;
  ligarFormSenha(() => telaPrincipal());
}


// ---- Modelo de IA do "Pergunte" (LST-57): chave do Lastro por padrão ou a da empresa ---------------------------------------
async function telaIA(aviso = "") {
  const e = await (await api("/api/conta/llm")).json();
  $("#ia").innerHTML = `<div class="bloco"><h2>Modelo de IA do "Pergunte"</h2>
    <p class="quem">${e.propria ? `Sua empresa usa a própria chave${e.modelo ? ` (modelo <code>${esc(e.modelo)}</code>)` : ""}.` : "Hoje o \"Pergunte\" usa o Gemini gratuito com a chave do Lastro, sujeito aos limites do plano gratuito."}
      Só a pergunta e os nomes das colunas vão ao modelo; os números saem do SQL do Lastro.</p>
    <p class="aviso">Com a chave da sua empresa, o padrão de construção dos gráficos só é garantido nos modelos do Lastro ou nos pacotes com implementação no seu modelo. Fora disso, o resultado pode variar.</p>
    <form id="f-ia" class="duas-col" style="align-items:end">
      <label for="ia-chave">Chave de API do Google AI Studio<input id="ia-chave" type="password" autocomplete="off" required placeholder="cole a chave da sua empresa"></label>
      <label for="ia-modelo">Modelo <small>opcional, ex.: gemini-flash-latest</small><input id="ia-modelo" type="text" value="${esc(e.modelo || "")}"></label>
      <div class="linha-btn"><button class="btn" type="submit">usar a chave da empresa</button>${e.propria ? '<button class="btn sec" type="button" id="ia-apagar">voltar para a chave do Lastro</button>' : ""}</div>
    </form><p class="${aviso.startsWith("ok:") ? "ok" : "erro-msg"}" id="ia-msg" role="status">${esc(aviso.replace(/^ok:/, ""))}</p></div>`;
  $("#f-ia").onsubmit = async (ev) => {
    ev.preventDefault();
    try { await api("/api/conta/llm", { method: "PUT", json: { chave: $("#ia-chave").value, modelo: $("#ia-modelo").value } }); await telaIA("ok:Chave guardada no cofre. Ela não aparece mais nesta tela."); }
    catch (err) { $("#ia-msg").className = "erro-msg"; $("#ia-msg").textContent = err.message; }
  };
  if ($("#ia-apagar")) $("#ia-apagar").onclick = async () => { try { await api("/api/conta/llm", { method: "DELETE" }); await telaIA("ok:Voltamos para a chave do Lastro."); } catch (err) { $("#ia-msg").textContent = err.message; } };
}

async function telaEquipe(nova = null) {
  const us = await (await api("/api/usuarios")).json();
  $("#equipe").innerHTML = `<div class="bloco"><h2>Equipe</h2>
    <p class="quem">Cadastre quem vai usar o Lastro na sua empresa. A pessoa recebe uma senha provisória e escolhe a dela no primeiro acesso. Esqueceu a senha? Cadastre o mesmo e-mail de novo para gerar outra.</p>
    <div class="tabela" tabindex="0"><table><thead><tr><th>nome</th><th>e-mail</th><th>papel</th><th>senha</th></tr></thead><tbody>
    ${us.map((u) => `<tr><td>${esc(u.nome)}</td><td>${esc(u.email)}</td><td>${esc(PAPEIS[u.papel] || u.papel)}</td><td class="${u.trocar_senha ? "aviso" : "quem"}">${u.trocar_senha ? "provisória" : "definida"}</td></tr>`).join("")}
    </tbody></table></div>
    ${nova ? `<div class="bloco" style="background:var(--sup-2)"><p><b>Senha provisória de ${esc(nova.email)}</b> (aparece só agora; passe por um canal privado):</p>
      <div class="linha-btn" style="align-items:center"><code id="prov">${esc(nova.senha_provisoria)}</code><button class="btn sec" id="copiar" type="button">copiar</button></div></div>` : ""}
    <form id="f-conv" class="duas-col" style="align-items:end">
      <label for="c-nome">Nome<input id="c-nome" type="text" required></label>
      <label for="c-email">E-mail<input id="c-email" type="email" required></label>
      <label for="c-papel">Papel<select id="c-papel">${Object.entries(PAPEIS).map(([k, v]) => `<option value="${k}">${v}</option>`).join("")}</select></label>
      <button class="btn" type="submit">cadastrar</button></form><p class="erro-msg" id="c-msg" role="status"></p></div>`;
  if (nova) $("#copiar").onclick = async () => {
    try { await navigator.clipboard.writeText(nova.senha_provisoria); $("#copiar").textContent = "copiada"; }
    catch { const r = document.createRange(); r.selectNodeContents($("#prov")); const sel = getSelection(); sel.removeAllRanges(); sel.addRange(r); }
  };
  $("#f-conv").onsubmit = async (e) => {
    e.preventDefault();
    try {
      const r = await (await api("/api/usuarios", { method: "POST", json: { nome: $("#c-nome").value, email: $("#c-email").value, papel: $("#c-papel").value } })).json();
      await telaEquipe(r);
    } catch (err) { $("#c-msg").textContent = err.message; }
  };
}

// ---- Levar os dados para o BI (LST-33) ---------------------------------------------------
async function copiar(botao, texto, alvo) {
  try { await navigator.clipboard.writeText(texto); botao.textContent = "copiado"; }
  catch { const r = document.createRange(); r.selectNodeContents(alvo); const sel = getSelection(); sel.removeAllRanges(); sel.addRange(r); }
}

async function baixarArquivo(caminho, botao) {
  const antes = botao.textContent; botao.disabled = true; botao.textContent = "gerando…";
  try {
    const r = await api(caminho);
    const nome = (r.headers.get("content-disposition") || "").match(/filename="([^"]+)"/)?.[1] || "fonte";
    const url = URL.createObjectURL(await r.blob());
    const a = document.createElement("a"); a.href = url; a.download = nome; document.body.append(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 5000);
  } catch (err) { alert(err.message); }
  finally { botao.disabled = false; botao.textContent = antes; }
}

async function telaExportar(alvo) {
  const fs = (await (await api("/api/fontes")).json()).filter((f) => f.tipo === "arquivo");
  alvo.innerHTML = `<div class="bloco"><h2>Exportar fontes</h2>
    <p class="quem">Uma cópia de cada fonte em CSV (Excel, Looker Studio por upload, Google Sheets) ou Parquet (Power BI, Python). A fonte original não é alterada.</p>
    ${fs.length ? `<div class="tabela" tabindex="0"><table><tbody>${fs.map((f) => `<tr><td>${esc(f.nome)}</td><td style="text-align:right"><div class="linha-btn" style="justify-content:flex-end">
      <button class="btn sec" data-exp="${f.id}" data-fmt="csv">csv</button><button class="btn sec" data-exp="${f.id}" data-fmt="parquet">parquet</button></div></td></tr>`).join("")}</tbody></table></div>`
      : `<p class="quem">Nenhuma fonte de arquivo ainda.</p>`}</div>`;
  alvo.querySelectorAll("[data-exp]").forEach((b) => (b.onclick = () => baixarArquivo(`/api/fontes/${b.dataset.exp}/exportar?formato=${b.dataset.fmt}`, b)));
}

const quandoBI = (iso) => iso ? new Date(iso).toLocaleString("pt-BR", { dateStyle: "short", timeStyle: "short" }) : "ainda não";

async function telaBI(nova = null, teste = null, chave = null) {
  const alvo = $("#bi");
  const e = await (await api("/api/bi")).json();
  let html = `<div class="bloco"><h2>Conectar ao BI</h2>`;
  if (!e.disponivel) {
    html += `<p class="quem">${esc(e.motivo)}. Enquanto isso, exporte as fontes em CSV ou Parquet abaixo.</p>`;
  } else if (!e.ligado) {
    html += `<p class="quem">Liga um acesso só de leitura ao banco do Lastro, com as suas fontes e o resultado das análises aprovadas, para usar no Power BI, no Looker Studio, no Metabase ou em qualquer BI que conecte em PostgreSQL. Só a sua empresa aparece nesse acesso, e ele não altera nada.</p>
      <div class="linha-btn"><button class="btn" id="bi-ligar">ligar o BI</button></div>`;
  } else {
    const c = e.conexao;
    const linhas = [["Servidor", c.host], ["Porta", c.porta], ["Banco", c.banco], ["Usuário", c.usuario], ["SSL", c.ssl]];
    const ferramenta = chave ? ferramentaBI("powerbi") : ferramentaBI();  // chave recém-gerada: mostra onde ela é usada
    const aba = (id, rotulo) => `<button class="btn sec" type="button" role="tab" data-ferramenta="${id}" aria-selected="${ferramenta === id}" aria-controls="bi-f-${id}">${rotulo}</button>`;
    html += `<p class="quem">Escolha onde vai montar os relatórios: cada ferramenta tem os seus passos e arquivos. Atualizado ${esc(quandoBI(e.publicado_em))}; o Lastro atualiza sozinho depois de cada carga e de cada análise aprovada.</p>
      ${teste ? `<p class="${teste.ok ? "ok" : "erro"}"><b>${teste.ok ? "Testado:" : "Atenção:"}</b> ${esc(teste.detalhe)}</p>` : ""}
      ${nova ? `<div class="bloco" style="background:var(--sup-2)"><p><b>Senha do BI</b> (aparece só agora; guarde no gerenciador de senhas ou cole direto no BI):</p>
        <div class="linha-btn" style="align-items:center"><code id="bi-senha" style="overflow-wrap:anywhere">${esc(nova.senha)}</code><button class="btn sec" id="bi-copiar-senha" type="button">copiar</button></div></div>` : ""}
      <div class="linha-btn abas-bi" role="tablist" aria-label="Ferramenta de BI">${aba("powerbi", "Power BI")}${aba("datastudio", "Data Studio")}${aba("postgres", "Outro (Postgres)")}</div>

      <section id="bi-f-powerbi" role="tabpanel" ${ferramenta === "powerbi" ? "" : "hidden"}>
        <h2 style="margin:6px 0 0">Power BI sem certificado e sem gateway</h2>
        <ol class="quem passos-bi">
          <li>Gere a <b>chave de leitura</b> abaixo e guarde como senha. Chave ${e.chave_ativa ? `ativa desde ${esc(quandoBI(e.chave_criada_em))}, último uso ${esc(quandoBI(e.chave_usada_em))}` : "ainda não gerada"}.</li>
          <li>No painel de cada análise, baixe o <b>projeto do Power BI</b> ou o <b>relatório de entrega</b> (várias páginas, pronto para o cliente).</li>
          <li>Abra o <code>.pbip</code> no Power BI Desktop e cole a chave no parâmetro <code>ChaveLastro</code>. Se ele pedir credencial, escolha <b>Anônimo</b>: quem autentica é a chave.</li>
          <li>Publique. No Power BI Service a atualização agendada funciona sem gateway (fonte Web, conexão de nuvem).</li></ol>
        ${chave ? `<div class="bloco" style="background:var(--sup-2)"><p><b>Chave de leitura</b> (aparece só agora; cole no parâmetro <code>ChaveLastro</code> do projeto e guarde como senha):</p>
          <div class="linha-btn" style="align-items:center"><code id="bi-chave" style="overflow-wrap:anywhere">${esc(chave.chave)}</code><button class="btn sec" id="bi-copiar-chave" type="button">copiar</button></div>
          <p class="quem">Endereço: <code style="overflow-wrap:anywhere">${esc(chave.base)}</code> · cabeçalho <code>${esc(chave.cabecalho)}</code></p></div>` : ""}
        <div class="linha-btn"><button class="btn sec" id="bi-chave-gerar">${e.chave_ativa ? "trocar a chave" : "gerar a chave de leitura"}</button>${e.chave_ativa ? `<button class="btn sec" id="bi-chave-revogar">revogar a chave</button>` : ""}</div>
      </section>

      <section id="bi-f-datastudio" role="tabpanel" ${ferramenta === "datastudio" ? "" : "hidden"}>
        <h2 style="margin:6px 0 0">Data Studio pela planilha Google</h2>
        ${e.planilha?.autorizada
          ? `<p class="quem">As tabelas prontas (<code>painel_…</code>) vão para uma planilha no <b>seu</b> Google Drive a cada publicação. ${e.planilha.url ? `Última atualização ${esc(quandoBI(e.planilha.enviada_em))}: <a href="${esc(e.planilha.url)}" target="_blank" rel="noopener">abrir a planilha</a>.` : "Ainda não enviada."}</p>
             <div class="linha-btn"><button class="btn sec" id="bi-planilha-enviar">enviar agora</button><button class="btn sec" id="bi-planilha-sair">desconectar</button></div>`
          : `<p class="quem">Autorize o Google uma vez: o Lastro cria uma planilha no seu Drive e só enxerga essa planilha (permissão <i>drive.file</i>). Sem senha de banco e sem certificado.</p>
             <div class="linha-btn"><button class="btn sec" id="bi-planilha-autorizar">conectar minha conta Google</button></div>`}
        <ol class="quem passos-bi">
          <li>No Data Studio: <b>Criar → Fonte de dados → Planilhas Google</b>.</li>
          <li>Escolha a planilha do Lastro e a aba <code>painel_…</code> da análise; deixe "usar a primeira linha como cabeçalho".</li>
          <li><b>Conectar</b>. Some a coluna <code>registros</code> para contar.</li></ol>
        <p class="quem">Atalho: no painel da análise, <b>relatório no Looker Studio</b> copia um relatório pronto já ligado à aba certa.</p>
      </section>

      <section id="bi-f-postgres" role="tabpanel" ${ferramenta === "postgres" ? "" : "hidden"}>
        <h2 style="margin:6px 0 0">Postgres (avançado)</h2>
        <p class="quem">Para Metabase, DBeaver, Power BI em DirectQuery ou qualquer BI com conector <b>PostgreSQL</b>. Só leitura e só a sua empresa. Exige SSL com o certificado do Supabase.</p>
        <div class="tabela" tabindex="0"><table class="contrato"><tbody>${linhas.map(([k, v], i) => `<tr><th>${k}</th><td><code id="bi-v${i}" style="overflow-wrap:anywhere">${esc(v)}</code></td><td style="text-align:right"><button class="btn sec" data-copia="${i}">copiar</button></td></tr>`).join("")}</tbody></table></div>
        <div class="linha-btn"><button class="btn sec" id="bi-trocar">trocar a senha</button></div>
        <details><summary>Como conectar (Power BI, Looker Studio, Metabase)</summary><ul class="quem">
          <li><b>Power BI Desktop</b>: Obter dados → Banco de dados PostgreSQL → servidor <code>${esc(c.host)}:${esc(c.porta)}</code>, banco <code>${esc(c.banco)}</code> → usuário e senha acima. As tabelas <code>d…_fato</code> e <code>d…_dim_…</code> já formam um esquema estrela.</li>
          <li><b>Looker Studio</b>: Adicionar dados → PostgreSQL → preencha os campos acima, marque "Ativar SSL" e envie o certificado do servidor.</li>
          <li><b>Metabase</b>: Admin → Bancos de dados → Adicionar → PostgreSQL, com os mesmos dados e SSL.</li></ul></details>
      </section>

      <h2 style="margin:6px 0 0">Tabelas no BI e conferência</h2>
      <p class="quem">Compare o total de controle com o cartão do seu relatório: se bater, a conexão está certa.</p>
      ${e.tabelas.length ? `<div class="tabela" tabindex="0"><table class="conferencia-bi"><thead><tr><th>tabela · de onde vem</th><th>linhas</th><th>total de controle</th></tr></thead><tbody>${e.tabelas.map((t) => `<tr><td><code>${esc(t.tabela)}</code><br><span class="quem">${esc(t.origem)}</span></td><td class="n">${t.mantida ? "mantida (arquivo fora do servidor)" : num(t.linhas)}</td><td data-total="${esc(t.tabela)}" class="quem">…</td></tr>`).join("")}</tbody></table></div>`
        : `<p class="quem">Nada publicado ainda. Envie uma fonte ou aprove uma análise e clique em publicar.</p>`}
      <p class="erro-msg" id="bi-msg" role="status"></p>
      <div class="linha-btn"><button class="btn" id="bi-publicar">publicar agora</button><button class="btn sec" id="bi-desligar">desligar</button></div>

      <h2 style="margin:6px 0 0">Deu erro?</h2>
      <form id="bi-erro-busca" class="linha-btn" style="align-items:end"><label for="bi-erro-texto" style="flex:1 1 220px">Cole a mensagem que apareceu<input id="bi-erro-texto" type="text" autocomplete="off"></label><button class="btn sec" type="submit">procurar</button></form>
      <div id="bi-erros" aria-live="polite"></div>`;
  }
  alvo.innerHTML = html + `</div><div id="exportar"></div>`;
  await telaExportar($("#exportar"));
  const acao = async (botao, fazer) => { botao.disabled = true; try { await fazer(); } catch (err) { $("#bi-msg") ? ($("#bi-msg").textContent = err.message) : alert(err.message); botao.disabled = false; } };
  if ($("#bi-ligar")) $("#bi-ligar").onclick = (ev) => acao(ev.target, async () => { const r = await (await api("/api/bi/credencial", { method: "POST" })).json(); await telaBI(r.credencial, r.teste); });
  if (!e.ligado) return;
  document.querySelectorAll("[data-ferramenta]").forEach((b) => (b.onclick = () => { ferramentaBI(b.dataset.ferramenta); mostrarFerramentaBI(); }));
  mostrarFerramentaBI();
  conferenciaBI();
  $("#bi-erro-busca").onsubmit = async (ev) => {
    ev.preventDefault();
    const r = await (await api(`/api/bi/erros?texto=${encodeURIComponent($("#bi-erro-texto").value)}`)).json();
    $("#bi-erros").innerHTML = r.erros.length ? listaErrosBI(r.erros) : `<p class="quem">Não reconheci essa mensagem. Veja a lista da ferramenta abaixo ou fale com o suporte do Lastro.</p>`;
  };
  document.querySelectorAll("[data-copia]").forEach((b) => (b.onclick = () => copiar(b, $(`#bi-v${b.dataset.copia}`).textContent, $(`#bi-v${b.dataset.copia}`))));
  if (nova) $("#bi-copiar-senha").onclick = (ev) => copiar(ev.target, nova.senha, $("#bi-senha"));
  $("#bi-publicar").onclick = (ev) => acao(ev.target, async () => { const r = await (await api("/api/bi/publicar", { method: "POST" })).json(); await telaBI(); if (r.avisos.length) $("#bi-msg").textContent = r.avisos.join(" · "); });
  $("#bi-trocar").onclick = (ev) => acao(ev.target, async () => { const r = await (await api("/api/bi/credencial", { method: "POST" })).json(); await telaBI(r.credencial, r.teste); });
  if ($("#bi-planilha-autorizar")) $("#bi-planilha-autorizar").onclick = (ev) => acao(ev.target, async () => { location.href = (await (await api("/api/bi/planilha/autorizar", { method: "POST" })).json()).url; });
  if ($("#bi-planilha-enviar")) $("#bi-planilha-enviar").onclick = (ev) => acao(ev.target, async () => { const r = await (await api("/api/bi/planilha/enviar", { method: "POST" })).json(); await telaBI(); $("#bi-msg").className = "ok"; $("#bi-msg").textContent = `Planilha atualizada: ${r.abas.length} aba(s).` + (r.avisos.length ? " " + r.avisos.join(" · ") : ""); });
  if ($("#bi-planilha-sair")) $("#bi-planilha-sair").onclick = (ev) => {
    const b = ev.target;
    if (b.dataset.confirmar !== "1") { b.dataset.confirmar = "1"; b.textContent = "confirmar: a planilha para de atualizar"; return; }
    acao(b, async () => { await api("/api/bi/planilha", { method: "DELETE" }); await telaBI(); });
  };
  if (chave) $("#bi-copiar-chave").onclick = (ev) => copiar(ev.target, chave.chave, $("#bi-chave"));
  $("#bi-chave-gerar").onclick = (ev) => acao(ev.target, async () => { const r = await (await api("/api/bi/chave", { method: "POST" })).json(); await telaBI(null, null, r); });
  if ($("#bi-chave-revogar")) $("#bi-chave-revogar").onclick = (ev) => {
    const b = ev.target;
    if (b.dataset.confirmar !== "1") { b.dataset.confirmar = "1"; b.textContent = "confirmar: o Power BI para de atualizar"; return; }
    acao(b, async () => { await api("/api/bi/chave", { method: "DELETE" }); await telaBI(); });
  };
  $("#bi-desligar").onclick = (ev) => {
    const b = ev.target;
    if (b.dataset.confirmar !== "1") { b.dataset.confirmar = "1"; b.textContent = "confirmar: o BI perde o acesso"; return; }
    acao(b, async () => { await api("/api/bi/credencial", { method: "DELETE" }); await telaBI(); });
  };
}

// ---- Painel da demanda (LST-34) -----------------------------------------------------------
const TIPOS_VISUAL = { kpi: "número (KPI)", barras: "barras", linha: "linha no tempo", tabela: "tabela" };
const AGREG = { soma: "soma", media: "média", contagem: "contagem", distintos: "distintos", minimo: "mínimo", maximo: "máximo" };

// ---- "Pergunte" na demanda (LST-57): pedido em português → gráfico sobre os dados desta demanda ----------------------------
function perguntaHtml() {
  return `<h2 id="sec-pergunte">Pergunte</h2><div class="bloco"><form id="f-perg" class="linha-btn" style="align-items:end">
      <label for="perg-txt" style="flex:1 1 280px">O que você quer ver nesta análise?<input id="perg-txt" type="text" required maxlength="300" placeholder="ex.: valor vendido por estado por mês"></label>
      <button class="btn ouro" type="submit" id="perg-ir">ver gráfico</button></form><div id="perg-res" aria-live="polite"></div></div>`;
}

function graficoPergunta(r) {
  const iv = r.colunas.length - 1, vals = r.linhas.map((l) => Number(l[iv]) || 0);
  if (!r.linhas.length) return '<p class="quem">Nenhum dado para este pedido.</p>';
  if (r.colunas.length === 1) return `<div class="total">${num(vals[0])}</div>`;
  if (r.por_mes && r.colunas.length === 2) {
    const maior = Math.max(...vals) || 1, n = Math.max(vals.length - 1, 1);
    const pts = vals.map((v, i) => `${(100 * i / n).toFixed(2)},${(100 - 92 * v / maior).toFixed(2)}`).join(" ");
    return `<svg viewBox="0 0 100 100" preserveAspectRatio="none" role="img" aria-label="${esc(r.titulo)}" style="width:100%;height:220px;border-bottom:1px solid var(--linha)"><polyline points="${pts}" fill="none" stroke="var(--ouro)" stroke-width="2" vector-effect="non-scaling-stroke"/></svg>
      <div class="quem" style="display:flex;justify-content:space-between"><span>${esc(r.linhas[0][0])}</span><span>máx. ${num(maior)}</span><span>${esc(r.linhas[r.linhas.length - 1][0])}</span></div>`;
  }
  if (r.por_mes && r.colunas.length === 3) return seriesPorMes(r, vals);
  if (r.colunas.length === 2) {
    const maior = Math.max(...vals.map(Math.abs)) || 1, tot = vals.reduce((a, v) => a + v, 0);
    return `<div class="barras-perg">${r.linhas.slice(0, 15).map((l, i) => `<div class="linha-perg"><span style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap" title="${esc(l[0])}">${esc(l[0] ?? "(vazio)")}</span><div class="barra" style="width:${(100 * Math.abs(vals[i]) / maior).toFixed(1)}%"></div><b class="n" style="font:500 12px var(--f-dado)">${num(vals[i])}${r.agregacao !== "media" && tot ? ` <span class="quem">${(100 * vals[i] / tot).toFixed(1).replace(".", ",")}%</span>` : ""}</b></div>`).join("")}</div>${r.linhas.length > 15 ? `<p class="quem">Mostrando 15 de ${r.linhas.length}; todos na tabela abaixo.</p>` : ""}`;
  }
  return "";
}

// Mês × dimensão (ex.: estado por mês): uma linha por série, as 5 maiores no total; o resto fica na tabela.
const CORES_SERIE = ["var(--ouro)", "var(--bronze)", "var(--prata)", "var(--tinta)", "var(--quieta)"], TRACO_SERIE = ["", "", "", "", "4 3"];
function seriesPorMes(r, vals) {
  const meses = [...new Set(r.linhas.map((l) => l[0]))].sort(), tot = new Map();
  r.linhas.forEach((l, i) => tot.set(l[1], (tot.get(l[1]) || 0) + vals[i]));
  const series = [...tot.entries()].sort((a, b) => b[1] - a[1]).slice(0, 5).map(([k]) => k);
  const maior = Math.max(...vals, 0) || 1, n = Math.max(meses.length - 1, 1);
  const linhas = series.map((s, j) => {
    const pts = meses.map((m, i) => { const l = r.linhas.findIndex((x) => x[0] === m && x[1] === s); return `${(100 * i / n).toFixed(2)},${(100 - 92 * (l < 0 ? 0 : vals[l]) / maior).toFixed(2)}`; }).join(" ");
    return `<polyline points="${pts}" fill="none" stroke="${CORES_SERIE[j]}" stroke-width="2"${TRACO_SERIE[j] ? ` stroke-dasharray="${TRACO_SERIE[j]}"` : ""} vector-effect="non-scaling-stroke"/>`;
  }).join("");
  const legenda = series.map((s, j) => `<span style="display:inline-flex;align-items:center;gap:6px"><i style="width:14px;height:0;border-top:3px ${TRACO_SERIE[j] ? "dashed" : "solid"} ${CORES_SERIE[j]};display:inline-block"></i>${esc(s ?? "(vazio)")}</span>`).join("");
  return `<svg viewBox="0 0 100 100" preserveAspectRatio="none" role="img" aria-label="${esc(r.titulo)}: ${series.length} séries" style="width:100%;height:220px;border-bottom:1px solid var(--linha)">${linhas}</svg>
    <div class="quem" style="display:flex;justify-content:space-between"><span>${esc(meses[0])}</span><span>máx. ${num(maior)}</span><span>${esc(meses[meses.length - 1])}</span></div>
    <div class="quem" style="display:flex;flex-wrap:wrap;gap:6px 14px;margin-top:6px">${legenda}</div>${tot.size > 5 ? `<p class="quem">As 5 maiores de ${tot.size}; todas na tabela abaixo.</p>` : ""}`;
}

function ligarPergunte(did) {
  const f = $("#f-perg");
  if (!f) return;
  f.onsubmit = async (ev) => {
    ev.preventDefault();
    const b = $("#perg-ir"), alvo = $("#perg-res");
    b.disabled = true; b.textContent = "montando…"; alvo.innerHTML = '<div class="bloco esqueleto" style="height:120px;margin-top:12px"></div>';
    try {
      const r = await (await api(`/api/demandas/${did}/pergunte`, { method: "POST", json: { pergunta: $("#perg-txt").value } })).json();
      alvo.innerHTML = `<h3 style="margin:14px 0 8px;font:600 16px var(--f-disp)">${esc(r.titulo)}</h3>${r.avisos.map((a) => `<p class="aviso">${esc(a)}</p>`).join("")}
        ${graficoPergunta(r)}
        <details style="margin-top:10px"><summary class="quem">ver a tabela e como calculei</summary><div class="tabela" tabindex="0"><table><thead><tr>${r.colunas.map((c) => `<th>${esc(c)}</th>`).join("")}</tr></thead><tbody>${r.linhas.map((l) => `<tr>${l.map((v) => `<td class="${typeof v === "number" ? "n" : ""}">${num(v)}</td>`).join("")}</tr>`).join("")}</tbody></table></div><pre>${esc(r.sql)}</pre></details>
        <p class="quem" style="margin-top:8px">${esc(r.aviso_modelo)}</p>`;
    } catch (err) { alvo.innerHTML = `<p class="erro-msg" role="alert">${esc(err.message)}</p>`; }
    finally { b.disabled = false; b.textContent = "ver gráfico"; }
  };
}

// ---- Dashboard da demanda (LST-57): HTML do Lastro numa moldura isolada (sem acesso à sessão do portal) ----------------
function molduraDashboard(id) {
  return `<iframe id="${id}" class="dash" title="Dashboard da análise" sandbox="allow-scripts" style="width:100%;height:640px;border:0;border-radius:8px;background:var(--chao);display:block"></iframe>`;
}

async function carregarDashboard(did, id) {
  const ifr = $("#" + id);
  if (!ifr) return;
  try { ifr.srcdoc = await (await api(`/api/demandas/${did}/dashboard`)).text(); }
  catch (err) { ifr.replaceWith(Object.assign(document.createElement("p"), { className: "erro-msg", textContent: `Não consegui montar o dashboard: ${err.message}` })); }
}

window.addEventListener("message", (ev) => {  // o dashboard avisa a altura: a moldura cresce junto, sem rolagem dupla
  const h = Number(ev.data?.lastroAltura);
  if (!h) return;
  document.querySelectorAll("iframe.dash").forEach((f) => { if (f.contentWindow === ev.source) f.style.height = `${Math.min(h + 8, 6000)}px`; });
});

async function telaPainel(did, aviso = "") {
  const alvo = $("#painel-dem");
  const podeEditar = pode("analises", "painel");  // LST-61: gestor e analista também editam o painel
  const e = await (await api(`/api/demandas/${did}/painel`)).json();
  if (!alvo?.isConnected) return;  // a pessoa saiu da análise enquanto o painel carregava
  if (!e.spec) {  // LST-57: o dashboard já aparece; personalizar cria a versão editável (HTML e Power BI)
    alvo.innerHTML = `<h2>Dashboard</h2><div class="bloco">${molduraDashboard("p-previa")}
      <p class="quem">Proposta do designer do Lastro a partir do resultado aprovado. Para trocar visuais, medidas ou eixos, e baixar o HTML e o projeto do Power BI, personalize o painel.</p>
      ${podeEditar ? `<div class="linha-btn"><button class="btn sec" id="p-criar">personalizar o painel</button></div>` : ""}<p class="erro-msg" id="p-msg"></p></div>`;
    await carregarDashboard(did, "p-previa");
    if ($("#p-criar")) $("#p-criar").onclick = async (ev) => { ev.target.disabled = true; try { await api(`/api/demandas/${did}/painel`, { method: "POST" }); await abrirDemanda(did); } catch (err) { $("#p-msg").textContent = err.message; ev.target.disabled = false; } };
    return;
  }
  const s = e.spec, med = Object.fromEntries(s.medidas.map((m) => [m.id, m]));
  const opts = (lista, rot = (x) => x) => lista.map((x) => `<option value="${esc(x)}">${esc(rot(x))}</option>`).join("");
  alvo.innerHTML = `<h2>Dashboard <span class="quem">· versão ${s.versao} de ${e.versoes.length}</span></h2>
    <div class="bloco">
      ${molduraDashboard("p-previa")}
      <div class="linha-btn"><button class="btn sec" id="p-html">baixar HTML</button><button class="btn sec" id="p-pbi">baixar projeto do Power BI</button><button class="btn sec" id="p-rel">relatório de entrega (Power BI)</button><button class="btn sec" id="p-looker">relatório no Looker Studio</button><button class="btn sec" id="p-linhagem">linhagem (Mermaid)</button><button class="btn sec" id="p-notebook">notebook de conferência</button></div>
      <div id="p-looker-op" class="bloco-looker" aria-live="polite"></div>
      <div class="tabela" tabindex="0"><table><thead><tr><th>visual</th><th>tipo</th><th>medida</th><th>eixo</th>${podeEditar ? "<th></th>" : ""}</tr></thead><tbody>
        ${s.visuais.map((v) => `<tr><td><code>${esc(v.id)}</code> ${esc(v.titulo)}</td><td>${esc(TIPOS_VISUAL[v.tipo] || v.tipo)}</td><td>${esc(med[v.medida]?.nome || v.medida)}</td><td>${esc(v.eixo || "—")}</td>${podeEditar ? `<td style="text-align:right"><button class="btn sec" data-rem="${esc(v.id)}">remover</button></td>` : ""}</tr>`).join("")}
      </tbody></table></div>
      ${podeEditar ? `<form id="p-pedir" style="display:grid;gap:8px"><label for="p-texto">Peça uma mudança ao designer <small>ex.: "adicione um gráfico de barras de valor vendido por estado", "nova medida média de valor orçado", "remova o v3"</small>
        <input id="p-texto" type="text" required></label><div class="linha-btn"><button class="btn" type="submit">pedir</button></div></form>
      <details><summary>ou monte pelo formulário</summary>
        <form id="p-visual" class="duas-col" style="align-items:end;margin-top:10px">
          <label for="p-tipo">Visual<select id="p-tipo">${opts(e.opcoes.tipos, (x) => TIPOS_VISUAL[x] || x)}</select></label>
          <label for="p-med">Medida<select id="p-med">${opts(s.medidas.map((m) => m.id), (x) => med[x].nome)}</select></label>
          <label for="p-eixo">Eixo<select id="p-eixo"><option value="">— (KPI)</option>${opts(e.opcoes.eixos)}</select></label>
          <button class="btn" type="submit">adicionar visual</button></form>
        <form id="p-medida" class="duas-col" style="align-items:end;margin-top:10px">
          <label for="p-agg">Agregação<select id="p-agg">${opts(e.opcoes.agregacoes, (x) => AGREG[x] || x)}</select></label>
          <label for="p-col">Coluna<select id="p-col">${opts(e.opcoes.colunas)}</select></label>
          <button class="btn" type="submit">adicionar medida</button></form></details>` : ""}
      <p class="${aviso.startsWith("ok:") ? "ok" : "erro-msg"}" id="p-msg" role="status">${esc(aviso.replace(/^ok:/, ""))}</p>
    </div>`;
  await carregarDashboard(did, "p-previa");
  $("#p-html").onclick = (ev) => baixarArquivo(`/api/demandas/${did}/painel/html`, ev.target);
  $("#p-pbi").onclick = (ev) => baixarArquivo(`/api/demandas/${did}/painel/powerbi`, ev.target);
  $("#p-rel").onclick = (ev) => baixarArquivo(`/api/demandas/${did}/relatorio/powerbi`, ev.target);
  $("#p-looker").onclick = () => telaLooker(did);
  $("#p-linhagem").onclick = (ev) => baixarArquivo(`/api/demandas/${did}/painel/linhagem`, ev.target);
  $("#p-notebook").onclick = (ev) => baixarArquivo(`/api/demandas/${did}/painel/notebook`, ev.target);
  if (!podeEditar) return;
  const mudar = async (corpo) => {
    const botoes = [...document.querySelectorAll("#painel-dem button")];
    if (botoes.some((b) => b.dataset.ocupado)) return;  // 26/11: cliques repetidos criavam o mesmo visual duas vezes
    botoes.forEach((b) => { b.dataset.ocupado = "1"; b.disabled = true; });
    $("#p-msg").className = "quem"; $("#p-msg").textContent = "o designer está aplicando o pedido…";
    try { const r = await (await api(`/api/demandas/${did}/painel/mudancas`, { method: "POST", json: corpo })).json(); await abrirDemanda(did); await telaPainel(did, `ok:Versão ${r.versao} gravada no rastro.`); }
    catch (err) { $("#p-msg").className = "erro-msg"; $("#p-msg").textContent = err.message; }
    finally { botoes.forEach((b) => { delete b.dataset.ocupado; b.disabled = false; }); }
  };
  $("#p-pedir").onsubmit = (ev) => { ev.preventDefault(); mudar({ pedido: $("#p-texto").value }); };
  $("#p-visual").onsubmit = (ev) => { ev.preventDefault(); const op = { op: "adicionar_visual", tipo: $("#p-tipo").value, medida: $("#p-med").value }; if ($("#p-eixo").value) op.eixo = $("#p-eixo").value; mudar({ op }); };
  $("#p-medida").onsubmit = (ev) => { ev.preventDefault(); mudar({ op: { op: "adicionar_medida", coluna: $("#p-col").value, agregacao: $("#p-agg").value } }); };
  document.querySelectorAll("[data-rem]").forEach((b) => (b.onclick = () => mudar({ op: { op: "remover_visual", id: b.dataset.rem } })));
}

// ---- Conversar com os dados (LST-35) --------------------------------------------------------
const CAMADA2 = { "aguardando revisor": "aguardando revisor", aprovado: "aprovado pelo revisor", reprovado: "reprovado pelo revisor" };

function insightHtml(i) {
  const cols = i.linhas?.[0]?.length || 0;
  return `<div class="insight" style="display:grid;gap:6px;padding:10px 0;border-bottom:1px dashed var(--linha)">
    <p style="margin:0">${esc(i.texto)}</p>
    <details><summary class="quem">ver a consulta e o resultado (conferido pelo auditor)</summary>
      <pre>${esc(i.sql)}</pre>
      <div class="tabela" tabindex="0"><table><tbody>${(i.linhas || []).map((l) => `<tr>${l.map((v) => `<td class="${typeof v === "number" ? "n" : ""}">${num(v)}</td>`).join("")}</tr>`).join("")}</tbody></table></div>
    </details></div>`;
}

async function telaConversa(did, aviso = "") {
  const alvo = $("#conversa-dem");
  const turnos = await (await api(`/api/demandas/${did}/conversa`)).json();
  if (!alvo?.isConnected) return;
  const revisa = ["revisor", "admin"].includes(sessao.papel);
  const ultimo = turnos[turnos.length - 1];
  const sugestoes = ultimo?.sugestoes || ["Quanto foi o total?", "Quem lidera?", "Está concentrado em poucos?", "Como evoluiu no último mês?"];
  alvo.innerHTML = `<h2>Conversar com os dados</h2>
    <div class="bloco">
      <p class="quem">Pergunte sobre o resultado aprovado. Cada resposta traz a consulta que a prova: o auditor refaz a conta (camada 1) e o revisor aprova antes de você levar adiante (camada 2). Nada é alterado na fonte.</p>
      ${turnos.map((t) => `<div style="display:grid;gap:4px">
        <p class="rot" style="margin:0">${esc(t.autor.split("@")[0])} perguntou · <span class="status ${t.camada2 === "aprovado" ? "aprovada" : t.camada2 === "reprovado" ? "reprovada" : "em_revisao"}">${esc(CAMADA2[t.camada2] || t.camada2)}</span></p>
        <p style="margin:0"><b>${esc(t.pergunta)}</b></p>
        ${t.conferencia ? `<div class="bloco"><p style="margin:0 0 6px"><b>Por que o número não bate</b> <span class="quem">${esc(t.conferencia.texto)}</span></p><ul>${t.conferencia.motivos.map((m) => `<li>${esc(m)}</li>`).join("")}</ul></div>` : ""}
        ${t.insights.map(insightHtml).join("") || (t.conferencia ? "" : `<p class="quem">Nenhum insight com prova para essa pergunta.</p>`)}
        ${t.recusados?.length ? `<p class="quem">${t.recusados.length} insight(s) recusado(s) pelo auditor por falta de prova.</p>` : ""}
        ${t.revisao ? `<p class="quem">${esc(t.revisao.revisor)}: ${esc(t.revisao.parecer || "(sem parecer)")}</p>` : ""}
        ${revisa && t.camada2 === "aguardando revisor" ? `<div class="linha-btn"><button class="btn ouro" data-rev="${t.n}" data-ok="1">aprovar insights</button><button class="btn sec" data-rev="${t.n}" data-ok="0">reprovar</button></div>` : ""}
      </div>`).join(`<hr style="border:0;border-top:1px solid var(--linha);width:100%">`)}
      <form id="c-perguntar" style="display:grid;gap:8px">
        <label for="c-texto">Sua pergunta<input id="c-texto" type="text" required maxlength="300" placeholder="Ex.: quem lidera em valor vendido por estado?"></label>
        <div class="linha-btn">${sugestoes.map((x) => `<button type="button" class="btn sec" data-sug="${esc(x)}">${esc(x)}</button>`).join("")}</div>
        <div class="linha-btn"><button class="btn" type="submit" id="c-enviar">perguntar</button></div>
      </form>
      <p class="${aviso.startsWith("ok:") ? "ok" : "erro-msg"}" id="c-msg" role="status">${esc(aviso.replace(/^ok:/, ""))}</p>
    </div>`;
  document.querySelectorAll("[data-sug]").forEach((b) => (b.onclick = () => { $("#c-texto").value = b.dataset.sug; $("#c-texto").focus(); }));
  $("#c-perguntar").onsubmit = async (ev) => {
    ev.preventDefault();
    const b = $("#c-enviar"); b.disabled = true; b.textContent = "interpretando e conferindo…";
    try { await api(`/api/demandas/${did}/conversa`, { method: "POST", json: { pergunta: $("#c-texto").value } }); await telaConversa(did); }
    catch (err) { $("#c-msg").textContent = err.message; b.disabled = false; b.textContent = "perguntar"; }
  };
  document.querySelectorAll("[data-rev]").forEach((b) => (b.onclick = async () => {
    try { await api(`/api/demandas/${did}/conversa/${b.dataset.rev}/revisao`, { method: "POST", json: { aprovado: b.dataset.ok === "1", parecer: "" } }); await telaConversa(did, "ok:Revisão registrada no rastro."); }
    catch (err) { $("#c-msg").textContent = err.message; }
  }));
}

// LST-53: Looker Studio por modelo. O Lastro confere as colunas e gera o link da Linking API para a aba da demanda.
async function telaLooker(did) {
  const alvo = $("#p-looker-op");
  alvo.innerHTML = `<p class="quem">conferindo os modelos…</p>`;
  try {
    const e = await (await api(`/api/demandas/${did}/relatorio/looker`)).json();
    const planilhaOk = e.planilha.autorizada && e.planilha.enviada;
    const linhas = e.modelos.map((m) => {
      if (!m.serve) return `<li><b>${esc(m.titulo)}</b>: não serve para esta tabela (faltam ${esc(m.faltam.join(", "))})</li>`;
      if (!m.cadastrado) return `<li><b>${esc(m.titulo)}</b>: o modelo ainda não foi cadastrado no Lastro</li>`;
      return `<li><b>${esc(m.titulo)}</b> <button class="btn sec" data-looker="${esc(m.chave)}" ${planilhaOk ? "" : "disabled"}>gerar link</button></li>`;
    }).join("");
    alvo.innerHTML = `<p class="quem">O link copia o modelo para o <b>seu</b> Looker Studio, já ligado à aba <code>${esc(e.tabela)}</code> da sua planilha Google.</p>
      ${planilhaOk ? "" : `<p class="erro-msg">Conecte a conta Google e envie as tabelas para a planilha na aba BI antes de gerar o link.</p>`}
      <ul class="lista-looker">${linhas}</ul><p id="p-looker-msg" role="status"></p>`;
    alvo.querySelectorAll("[data-looker]").forEach((b) => (b.onclick = async () => {
      const msg = $("#p-looker-msg");
      b.disabled = true; msg.className = "quem"; msg.textContent = "gerando o link…";
      try {
        const r = await (await api(`/api/demandas/${did}/relatorio/looker?modelo=${encodeURIComponent(b.dataset.looker)}`, { method: "POST" })).json();
        msg.className = "ok";
        msg.innerHTML = `<a href="${esc(r.url)}" target="_blank" rel="noopener">abrir no Looker Studio</a> · confira o total com o da tabela de conferência.`;
      } catch (err) { msg.className = "erro-msg"; msg.textContent = err.message; }
      finally { b.disabled = false; }
    }));
  } catch (err) { alvo.innerHTML = `<p class="erro-msg">${esc(err.message)}</p>`; }
}

// LST-49: a ferramenta escolhida na tela "Conectar ao BI" fica lembrada neste navegador (só conveniência).
function ferramentaBI(nova) {
  try { if (nova) localStorage.setItem("lastro.bi.ferramenta", nova); return localStorage.getItem("lastro.bi.ferramenta") || "powerbi"; }
  catch { return nova || "powerbi"; }
}

let dadosConferenciaBI = null;

function mostrarFerramentaBI() {
  const f = ferramentaBI();
  document.querySelectorAll("[data-ferramenta]").forEach((b) => b.setAttribute("aria-selected", String(b.dataset.ferramenta === f)));
  document.querySelectorAll('[id^="bi-f-"]').forEach((s) => (s.hidden = s.id !== `bi-f-${f}`));
  if (dadosConferenciaBI && !$("#bi-erro-texto")?.value) $("#bi-erros").innerHTML = listaErrosBI(dadosConferenciaBI.erros.filter((x) => x.ferramenta === f));
}

function listaErrosBI(erros) {
  return `<ul class="erros-bi">${erros.map((x) => `<li><p><b>${esc(x.mensagem)}</b></p><p class="quem"><b>Por quê:</b> ${esc(x.causa)}</p><p class="quem"><b>O que fazer:</b> ${esc(x.correcao)}</p></li>`).join("")}</ul>`;
}

async function conferenciaBI() {
  try {
    dadosConferenciaBI = await (await api("/api/bi/conferencia")).json();
    for (const t of dadosConferenciaBI.tabelas) {
      const cel = document.querySelector(`[data-total="${CSS.escape(t.tabela)}"]`);
      if (cel) cel.innerHTML = t.totais.length ? t.totais.map((x) => `${esc(x.coluna)} <b class="n">${x.soma === null ? "vazio" : num(x.soma)}</b>`).join("<br>") : "—";
    }
    mostrarFerramentaBI();
  } catch (err) { document.querySelectorAll("[data-total]").forEach((c) => (c.textContent = "não consegui somar")); }
}

// ---- Indicadores com metas e alertas (LST-64) ----------------------------------------------------------
const pctInd = (v) => v == null ? "—" : (v * 100).toLocaleString("pt-BR", { minimumFractionDigits: 1, maximumFractionDigits: 1 }) + "%";
function sparkline(vals) {
  const v = vals.filter((x) => x != null);
  if (v.length < 2) return `<p class="quem spark-vazio">o histórico aparece a partir do segundo cálculo</p>`;
  const max = Math.max(...v), min = Math.min(...v), amp = max - min, n = vals.length - 1;
  const y = (x) => amp ? 36 - (30 * (x - min)) / amp : 20;  // sem variação: linha no meio
  const pts = vals.map((x, i) => x == null ? null : `${((100 * i) / n).toFixed(1)},${y(x).toFixed(1)}`).filter(Boolean).join(" ");
  return `<svg class="spark" viewBox="0 0 100 40" preserveAspectRatio="none" role="img" aria-label="histórico de ${v.length} cálculos"><polyline points="${pts}" fill="none" stroke="var(--ouro)" stroke-width="2" vector-effect="non-scaling-stroke"/></svg>`;
}

async function telaIndicadores(alvo, aviso = "") {
  const r = await (await api("/api/indicadores")).json();
  const fmtI = (ind, v) => ind.razao ? pctInd(v) : ind.moeda && v != null ? `R$ ${num(v)}` : num(v);
  const cards = r.indicadores.map((ind) => {
    const a = ind.atual || {}, v = a.variacao, maior = ind.sentido === "maior";
    const bom = v == null ? "" : (v >= 0) === maior ? "sobe" : "desce";
    const naMeta = ind.meta == null || a.valor == null ? null : maior ? a.valor >= ind.meta : a.valor <= ind.meta;
    return `<article class="bloco indicador${(a.alertas || []).length ? " com-alerta" : ""}" id="ind-${ind.id}">
      <div class="ind-topo"><h2>${esc(ind.nome)}</h2>${naMeta == null ? "" : `<span class="selo ${naMeta ? "ok-selo" : "alerta-selo"}">${naMeta ? "na meta" : maior ? "abaixo da meta" : "acima da meta"}</span>`}</div>
      ${ind.origem === "livre" ? `<p class="quem origem-livre">configuração livre, sem revisão · fonte ${esc((r.fontes || []).find((f) => f.id === ind.fonte_id)?.nome || ind.fonte_id)}</p>` : ind.origem === "modelo" ? `<p class="quem">modelo pronto · comércio e serviços</p>` : ""}
      <b class="ind-valor">${fmtI(ind, a.valor)}</b>
      <p class="quem">${esc(a.rotulo || (ind.periodo === "mes" ? "mês até hoje" : "total"))}${a.anterior != null ? ` · mês anterior: ${fmtI(ind, a.anterior)}` : ""}${v != null ? ` <span class="delta ${bom}">${v >= 0 ? "▲" : "▼"} ${pctInd(Math.abs(v))}</span>` : ""}</p>
      ${ind.meta != null ? `<p class="quem">meta: <b>${fmtI(ind, ind.meta)}</b> (${maior ? "maior é melhor" : "menor é melhor"})</p>` : ""}
      ${sparkline(ind.historico)}
      ${(a.alertas || []).map((x) => `<p class="ind-alerta">${esc(x.texto)}</p>`).join("")}
      <div class="linha-btn">${ind.demanda_id ? `<button class="btn sec" data-prova="${ind.demanda_id}">ver de onde vem</button>` : ""}
        ${(a.alertas || []).length ? botaoAcao("indicador", ind.id) : ""}${r.pode_gerenciar ? `<button class="btn sec" data-recalc="${ind.id}">recalcular</button><button class="btn sec" data-remover="${ind.id}">remover</button>` : ""}</div>
    </article>`;
  }).join("");
  const form = r.pode_gerenciar ? `<details class="bloco novo-ind"${r.indicadores.length ? "" : " open"}><summary><b>${icone("mais")} novo indicador</b> <span class="quem">${r.cota ? `${r.cota.usado} de ${r.cota.limite} na cota grátis` : ""}</span></summary>
      ${r.analises.length ? `<form id="f-ind" class="duas-col" style="align-items:end;margin-top:12px">
        <label for="i-dem">Análise aprovada<select id="i-dem" required>${r.analises.map((d) => `<option value="${d.id}">${esc(d.pergunta)}</option>`).join("")}</select></label>
        <label for="i-nome">Nome <small>(opcional)</small><input id="i-nome" type="text" maxlength="80" placeholder="ex.: Vendas do mês"></label>
        <label for="i-per">Período<select id="i-per"><option value="mes">mês até hoje, contra o mês anterior</option><option value="total">tudo o que a análise cobre</option></select></label>
        <label for="i-meta">Meta <small>(opcional)</small><input id="i-meta" type="number" step="any" inputmode="decimal"></label>
        <label for="i-sent">Sentido<select id="i-sent"><option value="maior">maior é melhor</option><option value="menor">menor é melhor</option></select></label>
        <button class="btn" type="submit">criar indicador</button></form>`
        : `<p class="quem">O indicador nasce de uma análise aprovada. Aprove a primeira análise para criar indicadores.</p>`}</details>` : "";
  const fontesOpt = (r.fontes || []).map((f) => `<option value="${f.id}">${esc(f.nome)}</option>`).join("");
  const fonteAlvo = typeof alvo === "string" && alvo.startsWith("fonte:") ? Number(alvo.slice(6)) : null;
  const blocoModelos = r.pode_gerenciar && (r.fontes || []).length ? `<details class="bloco novo-ind" id="d-modelos"${fonteAlvo || !r.indicadores.length ? " open" : ""}><summary><b>${icone("grafico")} modelos prontos</b> <span class="quem">comércio e serviços</span></summary>
      <p class="quem">Escolha uma fonte e o Lastro diz quais modelos cabem nela. O modelo abre uma análise com as colunas sugeridas; você confirma as regras no grill e, ao aprovar, os indicadores nascem sozinhos.</p>
      <label for="m-fonte">Fonte<select id="m-fonte">${fontesOpt}</select></label><div id="m-lista" aria-live="polite"></div></details>` : "";
  const blocoLivre = r.pode_livre && (r.fontes || []).length ? `<details class="bloco novo-ind" id="d-livre"><summary><b>${icone("engrenagem")} configurar sozinho</b> <span class="quem">só o admin</span></summary>
      <div class="aviso-risco" role="note"><b>Por sua conta e risco.</b> ${esc(r.aviso_livre)}</div>
      <form id="f-livre" class="duas-col" style="align-items:end">
        <label for="l-fonte">Fonte<select id="l-fonte" required>${fontesOpt}</select></label>
        <label for="l-nome">Nome<input id="l-nome" type="text" maxlength="80" required placeholder="ex.: Pedidos do mês"></label>
        <label for="l-agg">Conta<select id="l-agg">${r.agregacoes_livres.map((a) => `<option value="${a}">${({ soma: "soma", contagem: "contagem", media: "média", maximo: "maior valor", minimo: "menor valor" })[a] || a}</option>`).join("")}</select></label>
        <label for="l-col">Coluna<select id="l-col" required></select></label>
        <label for="l-data">Data <small>(para o período do mês)</small><select id="l-data"></select></label>
        <label for="l-per">Período<select id="l-per"><option value="total">tudo</option><option value="mes">mês até hoje, contra o mês anterior</option></select></label>
        <label for="l-fcol">Só quando a coluna <small>(opcional)</small><select id="l-fcol"></select></label>
        <label for="l-fval">for igual a<select id="l-fval"></select></label>
        <label for="l-meta">Meta <small>(opcional)</small><input id="l-meta" type="number" step="any" inputmode="decimal"></label>
        <label for="l-sent">Sentido<select id="l-sent"><option value="maior">maior é melhor</option><option value="menor">menor é melhor</option></select></label>
        <label class="aceite" for="l-aceite"><input id="l-aceite" type="checkbox" required> Li o aviso e aceito: este indicador fica por minha conta e risco.</label>
        <button class="btn" type="submit">criar indicador livre</button></form></details>` : "";
  $("#painel").innerHTML = `<h1>Indicadores</h1><p class="quem">Os números que você acompanha, recalculados com as regras aprovadas depois de cada carga. Avisamos quando um deles sai da meta ou piora.</p>
    <p class="${aviso.startsWith("erro:") ? "erro-msg" : "ok"}" id="i-msg" role="status">${esc(aviso.replace(/^erro:/, ""))}</p>${blocoModelos}${form}${blocoLivre}
    ${r.indicadores.length ? `<div class="indicadores">${cards}</div>` : `<div class="vazio">${icone("alvo", "ic-g")}<div><b>Nenhum indicador ainda.</b><p class="quem">${r.pode_gerenciar ? "Escolha uma análise aprovada acima, dê uma meta e acompanhe aqui." : "Peça a um gestor ou ao admin para criar os indicadores da empresa."}</p></div></div>`}`;
  if ($("#f-ind")) $("#f-ind").onsubmit = async (e) => {
    e.preventDefault();
    const b = e.target.querySelector("button"); if (b.disabled) return; b.disabled = true; b.textContent = "calculando…";
    const meta = $("#i-meta").value === "" ? null : Number($("#i-meta").value);
    try { await api("/api/indicadores", { method: "POST", json: { demanda_id: Number($("#i-dem").value), nome: $("#i-nome").value, periodo: $("#i-per").value, meta, sentido: $("#i-sent").value } }); await telaIndicadores(null, "Indicador criado e calculado."); }
    catch (err) { await telaIndicadores(null, `erro:${err.message}`); }
  };
  document.querySelectorAll("[data-prova]").forEach((b) => (b.onclick = () => ir("analises", Number(b.dataset.prova))));
  document.querySelectorAll("[data-recalc]").forEach((b) => (b.onclick = async () => {
    b.disabled = true; b.textContent = "recalculando…";
    try { await api(`/api/indicadores/${b.dataset.recalc}/recalcular`, { method: "POST" }); await telaIndicadores(b.dataset.recalc, "Recalculado com os dados de agora."); }
    catch (err) { await telaIndicadores(null, `erro:${err.message}`); }
  }));
  document.querySelectorAll("[data-remover]").forEach((b) => (b.onclick = async () => {
    if (b.dataset.confirmar !== "1") { b.dataset.confirmar = "1"; b.textContent = "confirmar remoção"; return; }
    try { await api(`/api/indicadores/${b.dataset.remover}`, { method: "DELETE" }); await telaIndicadores(null, "Indicador removido. O histórico fica guardado."); }
    catch (err) { await telaIndicadores(null, `erro:${err.message}`); }
  }));
  if ($("#m-fonte")) {
    const carregarModelos = async () => {
      const lista = $("#m-lista"); lista.innerHTML = `<p class="quem">lendo as colunas…</p>`;
      try {
        const m = await (await api(`/api/modelos?fonte_id=${$("#m-fonte").value}`)).json();
        lista.innerHTML = m.modelos.length ? m.modelos.map((x) => `<div class="modelo"><h3>${esc(x.nome)}</h3><p class="quem">${esc(x.descricao)}</p>
            <ul class="lista-ind">${x.indicadores.map((i) => `<li><b>${esc(i.nome)}</b>: ${esc(i.explica)}</li>`).join("")}</ul>
            <p class="quem">colunas sugeridas: ${Object.entries(x.colunas).map(([p, c]) => `${esc(p)} → <code>${esc(c)}</code>`).join(" · ")}</p>
            ${x.sem.length ? `<p class="quem">sem ${x.sem.map(esc).join(" nem ")} nesta fonte: os indicadores que dependem disso ficam de fora.</p>` : ""}
            <button class="btn" type="button" data-usar="${esc(x.id)}">usar este modelo</button></div>`).join("")
          : `<p class="quem">Nenhum modelo pronto cabe nesta fonte. Faça uma análise com a sua pergunta${r.pode_livre ? " ou configure sozinho" : ""}.</p>`;
        lista.querySelectorAll("[data-usar]").forEach((b) => (b.onclick = async () => {
          if (b.disabled) return; b.disabled = true; b.textContent = "abrindo a análise…";
          try { const d = await (await api(`/api/modelos/${b.dataset.usar}/usar`, { method: "POST", json: { fonte_id: Number($("#m-fonte").value) } })).json(); ir("analises", d.id); }
          catch (err) { b.disabled = false; b.textContent = "usar este modelo"; lista.insertAdjacentHTML("beforeend", `<p class="erro-msg">${esc(err.message)}</p>`); }
        }));
      } catch (err) { lista.innerHTML = `<p class="erro-msg">${esc(err.message)}</p>`; }
    };
    if (fonteAlvo) $("#m-fonte").value = String(fonteAlvo);
    $("#m-fonte").onchange = carregarModelos;
    if ($("#d-modelos").open) carregarModelos(); else $("#d-modelos").addEventListener("toggle", carregarModelos, { once: true });
  }
  if ($("#f-livre")) {
    let cols = [];
    const opt = (lista, vazio) => (vazio ? `<option value="">${vazio}</option>` : "") + lista.map((c) => `<option value="${esc(c)}">${esc(c)}</option>`).join("");
    const valores = () => { const c = cols.find((x) => x.nome === $("#l-fcol").value); $("#l-fval").innerHTML = opt(c?.valores || [], c ? "" : "—"); $("#l-fval").disabled = !c; };
    const colunasLivres = () => { $("#l-col").innerHTML = opt(cols.filter((c) => $("#l-agg").value === "contagem" || c.papel === "numero").map((c) => c.nome)); };
    const carregarColunas = async () => {
      cols = (await (await api(`/api/modelos?fonte_id=${$("#l-fonte").value}`)).json()).colunas;
      colunasLivres();
      $("#l-data").innerHTML = opt(cols.filter((c) => c.papel === "data").map((c) => c.nome), "sem data");
      $("#l-fcol").innerHTML = opt(cols.filter((c) => c.valores.length).map((c) => c.nome), "todas as linhas");
      valores();
    };
    $("#l-fonte").onchange = carregarColunas; $("#l-agg").onchange = colunasLivres; $("#l-fcol").onchange = valores;
    $("#d-livre").addEventListener("toggle", carregarColunas, { once: true });
    $("#f-livre").onsubmit = async (e) => {
      e.preventDefault();
      const b = e.target.querySelector("button[type=submit]"); if (b.disabled) return; b.disabled = true; b.textContent = "calculando…";
      const meta = $("#l-meta").value === "" ? null : Number($("#l-meta").value);
      try {
        await api("/api/indicadores/livre", { method: "POST", json: { fonte_id: Number($("#l-fonte").value), nome: $("#l-nome").value, coluna: $("#l-col").value,
          agregacao: $("#l-agg").value, data: $("#l-data").value || null, filtro_coluna: $("#l-fcol").value || null, filtro_valor: $("#l-fval").value || null,
          periodo: $("#l-per").value, meta, sentido: $("#l-sent").value, aceite: $("#l-aceite").checked } });
        await telaIndicadores(null, "Indicador livre criado. O seu aceite ficou no rastro.");
      } catch (err) { await telaIndicadores(null, `erro:${err.message}`); }
    };
  }
  if (alvo && /^\d+$/.test(String(alvo)) && $(`#ind-${alvo}`)) { $(`#ind-${alvo}`).classList.add("destaque"); $(`#ind-${alvo}`).scrollIntoView({ block: "center", behavior: suave() }); }
}

// ---- CRM e vendas (LST-67) ------------------------------------------------------------------------------
let crmCfg = null;
const SUBCRM = { funil: "Funil", clientes: "Clientes", atividades: "Atividades", importar: "Importar", ajustes: "Ajustes" };
const reais = (v) => v == null ? "—" : `R$ ${(+v).toLocaleString("pt-BR", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
const dataBR = (d) => d ? d.split("-").reverse().join("/") : "";
const nomeDe = (email) => (crmCfg?.equipe || []).find((u) => u.email === email)?.nome || (email === crmCfg?.eu ? "você" : email);

function campoCRM(c, valor, pre) {
  const id = `${pre}-c${c.id}`, v = valor ?? "";
  const entrada = c.tipo === "lista" ? `<select id="${id}" data-campo="${c.id}"><option value=""></option>${c.opcoes.map((o) => `<option${o === v ? " selected" : ""}>${esc(o)}</option>`).join("")}</select>`
    : `<input id="${id}" data-campo="${c.id}" type="${c.tipo === "numero" ? "number" : c.tipo === "data" ? "date" : "text"}"${c.tipo === "numero" ? ' step="any" inputmode="decimal"' : ""} value="${esc(v)}">`;
  return `<label for="${id}">${esc(c.nome)}${entrada}</label>`;
}
const lerCampos = (form) => Object.fromEntries([...form.querySelectorAll("[data-campo]")].map((x) => [x.dataset.campo, x.value]));
const respCRM = (id, atual) => crmCfg.pode_configurar && crmCfg.equipe.length
  ? `<label for="${id}">Responsável<select id="${id}">${crmCfg.equipe.map((u) => `<option value="${esc(u.email)}"${u.email === (atual || crmCfg.eu) ? " selected" : ""}>${esc(u.nome)}</option>`).join("")}</select></label>` : "";

async function telaCRM(sub = "funil") {
  let alvo = null;
  if (typeof sub === "string" && sub.startsWith("cliente:")) { alvo = Number(sub.slice(8)); sub = "clientes"; }
  if (!SUBCRM[sub]) sub = "funil";
  try { crmCfg = await (await api("/api/crm")).json(); }
  catch (err) { $("#painel").innerHTML = `<h1>CRM e vendas</h1><p class="erro-msg" role="alert">${esc(err.message)}</p>`; return; }
  const abas = Object.entries(SUBCRM).filter(([k]) => k !== "ajustes" || crmCfg.pode_configurar);
  const u = crmCfg.uso, c = crmCfg.cota;
  $("#painel").innerHTML = `<div class="crm-topo"><h1>CRM e vendas</h1><p class="quem cota-crm">${u.crm_clientes} de ${c.crm_clientes} clientes · ${u.crm_oportunidades} de ${c.crm_oportunidades} oportunidades abertas na cota grátis${crmCfg.pode_configurar ? "" : " · você vê só o que é seu"}</p></div>
    <nav class="abas-crm" aria-label="CRM">${abas.map(([k, v]) => `<button class="aba-crm" data-crm="${k}"${k === sub ? ' aria-current="page"' : ""}>${esc(v)}</button>`).join("")}</nav>
    <p id="crm-msg" role="status" class="ok"></p><div id="crm"></div>`;
  document.querySelectorAll("[data-crm]").forEach((b) => (b.onclick = () => ir("crm", b.dataset.crm)));
  await ({ funil: crmFunil, clientes: () => crmClientes(alvo), atividades: crmAtividades, importar: crmImportar, ajustes: crmAjustes })[sub]();
}

function crmAviso(texto, erro = false) { const m = $("#crm-msg"); if (!m) return; m.className = erro ? "erro-msg" : "ok"; m.textContent = texto; }

async function crmFunil() {
  const [ops, clientes] = await Promise.all([(await api("/api/crm/oportunidades")).json(), (await api("/api/crm/clientes")).json()]);
  const camposOp = crmCfg.campos.filter((x) => x.entidade === "oportunidade");
  const nova = clientes.length ? `<details class="bloco novo-ind"${ops.length ? "" : " open"}><summary><b>${icone("mais")} nova oportunidade</b></summary>
      <form id="f-op" class="duas-col" style="align-items:end;margin-top:12px">
        <label for="o-cli">Cliente<select id="o-cli" required>${clientes.map((x) => `<option value="${x.id}">${esc(x.nome)}</option>`).join("")}</select></label>
        <label for="o-tit">Título<input id="o-tit" required maxlength="200" placeholder="ex.: Contrato anual"></label>
        <label for="o-val">Valor (R$)<input id="o-val" type="number" step="0.01" min="0" inputmode="decimal"></label>
        <label for="o-prev">Previsão de fechamento<input id="o-prev" type="date"></label>
        ${respCRM("o-resp")}${camposOp.map((x) => campoCRM(x, null, "o")).join("")}
        <button class="btn" type="submit">criar oportunidade</button></form></details>`
    : `<div class="vazio">${icone("funil", "ic-g")}<div><b>Comece pelos clientes.</b><p class="quem">A oportunidade é de um cliente. Cadastre um ou importe a sua planilha.</p><div class="linha-btn"><button class="btn" data-crm-ir="clientes">${icone("mais")}novo cliente</button><button class="btn sec" data-crm-ir="importar">importar planilha</button></div></div></div>`;
  const col = (e) => {
    const lista = ops.filter((o) => o.etapa_id === e.id), soma = lista.reduce((s, o) => s + (o.valor || 0), 0);
    return `<section class="coluna-k tipo-${e.tipo}" data-etapa="${e.id}" aria-labelledby="k-${e.id}"><header><h2 id="k-${e.id}">${esc(e.nome)}</h2><span class="quem">${lista.length} · ${reais(soma)}</span></header>
      <ul class="cartoes-k">${lista.map((o) => `<li class="cartao-k" draggable="true" data-op="${o.id}"><b>${esc(o.titulo)}</b><span class="quem">${esc(o.cliente || "")}</span>
        <span class="valor-k">${reais(o.valor)}</span><span class="quem">${esc(nomeDe(o.responsavel))}${o.previsao ? ` · prev. ${dataBR(o.previsao)}` : ""}</span>
        ${o.status === "perdida" && o.motivo_id ? `<span class="quem">motivo: ${esc((crmCfg.motivos.find((m) => m.id === o.motivo_id) || {}).nome || "")}</span>` : ""}
        <label class="mover-k" for="mv-${o.id}"><span class="sr">mover ${esc(o.titulo)} para</span><select id="mv-${o.id}" data-mover="${o.id}">${crmCfg.etapas.map((x) => `<option value="${x.id}"${x.id === e.id ? " selected" : ""}>${esc(x.nome)}</option>`).join("")}</select></label></li>`).join("")}</ul></section>`;
  };
  $("#crm").innerHTML = nova + (clientes.length ? `<p class="quem dica-k">Arraste o cartão para outra etapa ou use a lista do cartão. Perdido pede o motivo.</p><div class="kanban" tabindex="0" aria-label="funil de vendas">${crmCfg.etapas.map(col).join("")}</div>` : "")
    + `<dialog id="d-perda" aria-labelledby="t-perda"><form method="dialog" id="f-perda"><h2 id="t-perda">Por que perdemos?</h2>
      <label for="p-mot">Motivo<select id="p-mot" required>${crmCfg.motivos.filter((m) => m.ativo !== false).map((m) => `<option value="${m.id}">${esc(m.nome)}</option>`).join("")}</select></label>
      <label for="p-obs">Observação <small>(opcional)</small><textarea id="p-obs" rows="3" maxlength="500"></textarea></label>
      <div class="linha-btn"><button class="btn" value="ok">marcar como perdida</button><button class="btn sec" value="cancelar" formnovalidate>cancelar</button></div></form></dialog>`;
  document.querySelectorAll("[data-crm-ir]").forEach((b) => (b.onclick = () => ir("crm", b.dataset.crmIr)));
  const mover = async (op, etapa) => {
    const e = crmCfg.etapas.find((x) => x.id === etapa);
    let extra = {};
    if (e.tipo === "perdido") {
      const d = $("#d-perda"); $("#f-perda").reset(); d.showModal();
      const ok = await new Promise((res) => d.addEventListener("close", () => res(d.returnValue === "ok"), { once: true }));
      if (!ok) return crmFunil();
      extra = { motivo_id: Number($("#p-mot").value), motivo_obs: $("#p-obs").value };
    }
    try { await api(`/api/crm/oportunidades/${op}/mover`, { method: "POST", json: { etapa_id: etapa, ...extra } }); await crmFunil(); crmAviso(e.tipo === "ganho" ? "Ganhou! Os indicadores do CRM já foram recalculados." : `Movida para ${e.nome}.`); }
    catch (err) { await crmFunil(); crmAviso(err.message, true); }
  };
  document.querySelectorAll("[data-mover]").forEach((s) => (s.onchange = () => mover(Number(s.dataset.mover), Number(s.value))));
  document.querySelectorAll(".cartao-k").forEach((c) => (c.ondragstart = (ev) => { ev.dataTransfer.setData("text/plain", c.dataset.op); c.classList.add("arrastando"); }));
  document.querySelectorAll(".coluna-k").forEach((col) => {
    col.ondragover = (ev) => { ev.preventDefault(); col.classList.add("alvo-k"); };
    col.ondragleave = () => col.classList.remove("alvo-k");
    col.ondrop = (ev) => { ev.preventDefault(); col.classList.remove("alvo-k"); const op = Number(ev.dataTransfer.getData("text/plain")); if (op) mover(op, Number(col.dataset.etapa)); };
  });
  if ($("#f-op")) $("#f-op").onsubmit = async (ev) => {
    ev.preventDefault(); const b = ev.submitter; if (b) b.disabled = true;
    try {
      await api("/api/crm/oportunidades", { method: "POST", json: { cliente_id: Number($("#o-cli").value), titulo: $("#o-tit").value, valor: $("#o-val").value,
        previsao: $("#o-prev").value, responsavel: $("#o-resp")?.value, campos: lerCampos(ev.target) } });
      await telaCRM("funil"); crmAviso("Oportunidade criada na primeira etapa.");
    } catch (err) { crmAviso(err.message, true); if (b) b.disabled = false; }
  };
}

function formCliente(c = {}) {
  const camposCli = crmCfg.campos.filter((x) => x.entidade === "cliente");
  return `<form id="f-cli" class="duas-col" style="align-items:end">
    <label for="c-nome">Nome<input id="c-nome" required maxlength="200" value="${esc(c.nome)}"></label>
    <label for="c-doc">CPF ou CNPJ <small>(opcional)</small><input id="c-doc" inputmode="numeric" maxlength="20" value="${esc(c.documento)}"></label>
    <label for="c-email">E-mail<input id="c-email" type="email" value="${esc(c.email)}"></label>
    <label for="c-tel">Telefone<input id="c-tel" type="tel" value="${esc(c.telefone)}"></label>
    ${respCRM("c-resp", c.responsavel)}${camposCli.map((x) => campoCRM(x, (c.campos || {})[x.id], "c")).join("")}
    <button class="btn" type="submit">${c.id ? "guardar" : "cadastrar cliente"}</button></form>`;
}
const dadosCliente = (f) => ({ nome: $("#c-nome").value, documento: $("#c-doc").value, email: $("#c-email").value, telefone: $("#c-tel").value,
  responsavel: $("#c-resp")?.value, campos: lerCampos(f) });

async function crmClientes(alvo = null, busca = "") {
  if (alvo) return crmCliente(alvo);
  const lista = await (await api(`/api/crm/clientes?busca=${encodeURIComponent(busca)}`)).json();
  $("#crm").innerHTML = `<details class="bloco novo-ind"${lista.length || busca ? "" : " open"}><summary><b>${icone("mais")} novo cliente</b></summary><div style="margin-top:12px">${formCliente()}</div></details>
    <form id="f-busca" class="busca-crm" role="search"><label for="c-busca" class="sr">buscar cliente</label><input id="c-busca" type="search" placeholder="buscar por nome, e-mail ou documento" value="${esc(busca)}"><button class="btn sec" type="submit">buscar</button></form>
    ${lista.length ? `<ul class="lista-crm">${lista.map((x) => `<li><button class="item-crm" data-cli="${x.id}"><b>${esc(x.nome)}</b><span class="quem">${[x.email, x.telefone].filter(Boolean).map(esc).join(" · ") || "sem contato"}</span>
        <span class="quem">${esc(nomeDe(x.responsavel))}${x.abertas ? ` · ${plural(x.abertas, "oportunidade aberta", "oportunidades abertas")}` : ""}</span></button></li>`).join("")}</ul>`
      : `<p class="quem">${busca ? "Nenhum cliente encontrado." : "Nenhum cliente ainda. Cadastre acima ou importe a sua planilha."}</p>`}`;
  $("#f-busca").onsubmit = (ev) => { ev.preventDefault(); crmClientes(null, $("#c-busca").value); };
  document.querySelectorAll("[data-cli]").forEach((b) => (b.onclick = () => crmCliente(Number(b.dataset.cli))));
  $("#f-cli").onsubmit = async (ev) => {
    ev.preventDefault(); const b = ev.submitter; if (b) b.disabled = true;
    const salvar = async (mesmo) => api("/api/crm/clientes", { method: "POST", json: { ...dadosCliente(ev.target), mesmo_assim: mesmo } });
    try { const c = await (await salvar(false)).json(); await telaCRM(`cliente:${c.id}`); crmAviso("Cliente cadastrado."); }
    catch (err) {
      if (b) b.disabled = false;
      if (/já existe/.test(err.message)) { crmAviso(`${err.message}. Clique em cadastrar de novo para gravar mesmo assim.`, true); if (b) { b.textContent = "cadastrar mesmo assim"; b.onclick = async (e2) => { e2.preventDefault(); b.disabled = true; try { const c = await (await salvar(true)).json(); await telaCRM(`cliente:${c.id}`); } catch (e3) { crmAviso(e3.message, true); b.disabled = false; } }; } }
      else crmAviso(err.message, true);
    }
  };
}

async function crmCliente(id) {
  let c;
  try { c = await (await api(`/api/crm/clientes/${id}`)).json(); } catch (err) { crmAviso(err.message, true); return crmClientes(); }
  const tipos = crmCfg.tipos_atividade;
  $("#crm").innerHTML = `<button class="btn sec" id="b-voltar-cli">← clientes</button>
    <div class="linha-tit"><h2>${esc(c.nome)}</h2>${botaoAcao("crm_cliente", c.id)}</div><section class="bloco">${formCliente(c)}</section>
    <h2>Contatos</h2><section class="bloco">${c.contatos.length ? `<ul class="lista-simples">${c.contatos.map((k) => `<li><span><b>${esc(k.nome)}</b>${k.cargo ? ` · ${esc(k.cargo)}` : ""}<br><span class="quem">${[k.email, k.telefone].filter(Boolean).map(esc).join(" · ")}</span></span><button class="btn sec" data-tirar="${k.id}" aria-label="remover ${esc(k.nome)}">remover</button></li>`).join("")}</ul>` : `<p class="quem">Nenhum contato.</p>`}
      <form id="f-contato" class="duas-col" style="align-items:end"><label for="k-nome">Nome<input id="k-nome" required maxlength="200"></label><label for="k-cargo">Cargo<input id="k-cargo" maxlength="60"></label>
        <label for="k-email">E-mail<input id="k-email" type="email"></label><label for="k-tel">Telefone<input id="k-tel" type="tel"></label><button class="btn sec" type="submit">adicionar contato</button></form></section>
    <h2>Oportunidades</h2><section class="bloco">${c.oportunidades.length ? `<ul class="lista-simples">${c.oportunidades.map((o) => `<li><span><b>${esc(o.titulo)}</b><br><span class="quem">${esc((crmCfg.etapas.find((e) => e.id === o.etapa_id) || {}).nome || "")} · ${reais(o.valor)}</span></span>${botaoAcao("crm_oportunidade", o.id)}</li>`).join("")}</ul>` : `<p class="quem">Nenhuma oportunidade.</p>`}<button class="btn sec" data-crm-ir="funil">ver o funil</button></section>
    <h2>Atividades</h2><section class="bloco">${listaAtividades(c.atividades)}
      <form id="f-ativ" class="duas-col" style="align-items:end"><label for="a-tipo">Tipo<select id="a-tipo">${Object.entries(tipos).map(([k, v]) => `<option value="${k}">${esc(v)}</option>`).join("")}</select></label>
        <label for="a-desc">O que fazer<input id="a-desc" required maxlength="300"></label><label for="a-prazo">Prazo<input id="a-prazo" type="date" required></label>
        ${c.oportunidades.length ? `<label for="a-op">Oportunidade <small>(opcional)</small><select id="a-op"><option value="">—</option>${c.oportunidades.map((o) => `<option value="${o.id}">${esc(o.titulo)}</option>`).join("")}</select></label>` : ""}
        <button class="btn sec" type="submit">agendar</button></form></section>`;
  $("#b-voltar-cli").onclick = () => ir("crm", "clientes");
  document.querySelectorAll("[data-crm-ir]").forEach((b) => (b.onclick = () => ir("crm", b.dataset.crmIr)));
  ligarAtividades(() => crmCliente(id));
  const enviar = async (fn, ok) => { try { await fn(); await crmCliente(id); crmAviso(ok); } catch (err) { crmAviso(err.message, true); } };
  $("#f-cli").onsubmit = (ev) => { ev.preventDefault(); enviar(() => api(`/api/crm/clientes/${id}`, { method: "PUT", json: dadosCliente(ev.target) }), "Cliente guardado."); };
  $("#f-contato").onsubmit = (ev) => { ev.preventDefault(); enviar(() => api(`/api/crm/clientes/${id}/contatos`, { method: "POST", json: { nome: $("#k-nome").value, cargo: $("#k-cargo").value, email: $("#k-email").value, telefone: $("#k-tel").value } }), "Contato adicionado."); };
  document.querySelectorAll("[data-tirar]").forEach((b) => (b.onclick = () => enviar(() => api(`/api/crm/clientes/${id}/contatos/${b.dataset.tirar}`, { method: "DELETE" }), "Contato removido.")));
  $("#f-ativ").onsubmit = (ev) => { ev.preventDefault(); enviar(() => api("/api/crm/atividades", { method: "POST", json: { tipo: $("#a-tipo").value, descricao: $("#a-desc").value, prazo: $("#a-prazo").value, cliente_id: id, oportunidade_id: $("#a-op")?.value || null } }), "Atividade agendada."); };
}

function listaAtividades(lista) {
  const hoje = new Date().toLocaleDateString("sv-SE");
  if (!lista.length) return `<p class="quem">Nenhuma atividade.</p>`;
  return `<ul class="lista-simples atividades">${lista.map((a) => { const venc = !a.feita && a.prazo < hoje, eHoje = !a.feita && a.prazo === hoje;
    return `<li class="${a.feita ? "feita" : venc ? "vencida" : ""}"><label class="linha-check" for="at-${a.id}"><input type="checkbox" id="at-${a.id}" data-ativ="${a.id}"${a.feita ? " checked" : ""}>
      <span><b>${esc(crmCfg.tipos_atividade[a.tipo] || a.tipo)}</b>: ${esc(a.descricao)}<br><span class="quem">${esc(a.cliente || "")}${a.oportunidade ? ` · ${esc(a.oportunidade)}` : ""} · ${venc ? `<b class="venceu">venceu em ${dataBR(a.prazo)}</b>` : eHoje ? "<b>hoje</b>" : dataBR(a.prazo)}${crmCfg.pode_configurar ? ` · ${esc(nomeDe(a.responsavel))}` : ""}</span></span></label></li>`; }).join("")}</ul>`;
}
function ligarAtividades(depois) {
  document.querySelectorAll("[data-ativ]").forEach((x) => (x.onchange = async () => {
    try { await api(`/api/crm/atividades/${x.dataset.ativ}/concluir`, { method: "POST", json: { feita: x.checked } }); await depois(); crmAviso(x.checked ? "Feita." : "Reaberta."); }
    catch (err) { crmAviso(err.message, true); }
  }));
}

async function crmAtividades(todas = false) {
  const lista = await (await api(`/api/crm/atividades?pendentes=${!todas}`)).json();
  $("#crm").innerHTML = `<div class="linha-tit"><h2>${todas ? "Todas as atividades" : "Atividades pendentes"}</h2><button class="btn sec" id="b-todas">${todas ? "só as pendentes" : "ver as feitas também"}</button></div>
    <section class="bloco">${listaAtividades(lista)}<p class="quem">Para agendar, abra o cliente. As vencidas e as de hoje também aparecem no seu Início.</p></section>`;
  $("#b-todas").onclick = () => crmAtividades(!todas);
  ligarAtividades(() => crmAtividades(todas));
}

async function crmImportar() {
  $("#crm").innerHTML = `<section class="bloco"><h2 style="margin:0">Importar clientes de uma planilha</h2>
    <p class="quem">CSV ou Excel, uma linha por cliente. O Lastro propõe qual coluna vira o quê, mostra o que vai acontecer e só grava quando você confirma. Repetidos (mesmo documento ou e-mail) ficam de fora.</p>
    <form id="f-imp"><label class="arquivo" for="imp-arq"><input id="imp-arq" class="so-leitor" type="file" accept=".csv,.xlsx" required><span class="btn sec" aria-hidden="true">escolher planilha</span><span id="imp-nome" class="quem">nenhuma planilha escolhida</span></label><div class="linha-btn"><button class="btn" type="submit">ler a planilha</button></div></form></section><div id="imp"></div>`;
  $("#imp-arq").onchange = () => { $("#imp-nome").textContent = $("#imp-arq").files[0]?.name || "nenhuma planilha escolhida"; };
  $("#f-imp").onsubmit = async (ev) => {
    ev.preventDefault(); const b = ev.submitter; if (b) b.disabled = true;
    const fd = new FormData(); fd.append("arquivo", $("#imp-arq").files[0]);
    try { mostrarPrevia(await (await api("/api/crm/importar/previa", { method: "POST", body: fd })).json()); }
    catch (err) { crmAviso(err.message, true); } finally { if (b) b.disabled = false; }
  };
}

function mostrarPrevia(r) {
  const alvos = { ...r.alvos, ...Object.fromEntries(crmCfg.campos.filter((x) => x.entidade === "cliente").map((x) => [`campo:${x.id}`, `${x.nome} (campo)`])) };
  const resumo = (p) => !p ? `<p class="erro-msg">Escolha qual coluna é o nome do cliente.</p>` : `<ul class="resumo-imp">
      <li><b>${p.total}</b> ${p.total === 1 ? "linha" : "linhas"}</li><li><b>${p.cabem}</b> ${p.cabem === 1 ? "entra" : "entram"}${p.validos > p.cabem ? ` <span class="erro-msg">(${p.validos - p.cabem} não cabem na cota)</span>` : ""}</li>
      <li><b>${p.n_repetidos}</b> ${p.n_repetidos === 1 ? "repetida fica" : "repetidas ficam"} de fora</li><li><b>${p.n_erros}</b> com erro ${p.n_erros === 1 ? "fica" : "ficam"} de fora</li></ul>
      ${p.erros.length ? `<details><summary>ver os erros</summary><ul>${p.erros.map((e) => `<li>linha ${e.linha}: ${esc(e.motivo)}</li>`).join("")}</ul></details>` : ""}
      ${p.amostra.length ? `<p class="quem">Primeiros que entram: ${p.amostra.map((x) => esc(x.nome)).join(", ")}</p>` : ""}`;
  $("#imp").innerHTML = `<section class="bloco"><h2 style="margin:0">Cada coluna vira o quê?</h2><div class="duas-col">${r.colunas.map((col, i) => `<label for="map-${i}">${esc(col)}<select id="map-${i}" data-col="${esc(col)}"><option value="">não importar</option>
      ${Object.entries(alvos).map(([k, v]) => `<option value="${esc(k)}"${r.mapa[col] === k ? " selected" : ""}>${esc(v)}</option>`).join("")}</select></label>`).join("")}</div>
    <div id="imp-resumo" aria-live="polite">${resumo(r.previa)}</div><button class="btn" id="b-importar"${r.previa?.cabem ? "" : " disabled"}>importar ${r.previa?.cabem || 0} clientes</button></section>`;
  const mapa = () => Object.fromEntries([...document.querySelectorAll("[data-col]")].filter((s) => s.value).map((s) => [s.dataset.col, s.value]));
  document.querySelectorAll("[data-col]").forEach((s) => (s.onchange = async () => {
    try { const p = await (await api(`/api/crm/importar/${r.token}/previa`, { method: "POST", json: { mapa: mapa() } })).json(); $("#imp-resumo").innerHTML = resumo(p); $("#b-importar").disabled = !p.cabem; $("#b-importar").textContent = `importar ${p.cabem} clientes`; }
    catch (err) { $("#imp-resumo").innerHTML = `<p class="erro-msg">${esc(err.message)}</p>`; $("#b-importar").disabled = true; }
  }));
  $("#b-importar").onclick = async () => {
    $("#b-importar").disabled = true;
    try { const o = await (await api(`/api/crm/importar/${r.token}`, { method: "POST", json: { mapa: mapa() } })).json(); await telaCRM("clientes");
      crmAviso(`${plural(o.criados, "cliente importado", "clientes importados")}. ${plural(o.n_repetidos, "repetido", "repetidos")} e ${plural(o.n_erros, "linha com erro", "linhas com erro")} ficaram de fora${o.fora_da_cota ? `; ${o.fora_da_cota} não couberam na cota` : ""}.`); }
    catch (err) { crmAviso(err.message, true); $("#b-importar").disabled = false; }
  };
}

async function crmAjustes() {
  const pr = await (await api("/api/crm/indicadores")).json().catch(() => ({ prontos: [] }));
  const abertas = crmCfg.etapas.filter((e) => e.tipo === "aberta"), finais = crmCfg.etapas.filter((e) => e.tipo !== "aberta");
  $("#crm").innerHTML = `${pr.pode_ativar ? `<h2>Indicadores prontos</h2><section class="bloco"><p class="quem">Um clique e o número aparece em Indicadores, recalculado a cada mudança no CRM. Cada um conta na cota de indicadores.</p>
      <ul class="lista-simples">${pr.prontos.map((p) => `<li><span><b>${esc(p.nome)}</b><br><span class="quem">${esc(p.descricao)}</span></span>${p.ativo ? `<small class="selo">ativo</small>` : `<button class="btn sec" data-pronto="${p.chave}">ativar</button>`}</li>`).join("")}</ul></section>` : ""}
    <h2>Etapas do funil</h2><section class="bloco"><form id="f-etapas"><ol class="etapas-ed">${abertas.map((e, i) => linhaEtapa(e, i)).join("")}</ol>
      <div class="linha-btn"><button class="btn sec" type="button" id="b-etapa">${icone("mais")}etapa</button></div>
      <div class="finais-ed"><span class="quem">Colunas finais:</span>${finais.map((e) => `<label class="final-ed" for="et-f${e.id}"><span class="sr">nome da coluna ${esc(e.nome)}</span><input id="et-f${e.id}" data-final="${e.id}" value="${esc(e.nome)}" maxlength="40"></label>`).join("")}</div>
      <button class="btn" type="submit">guardar o funil</button></form></section>
    <h2>Motivos de perda</h2><section class="bloco"><ul class="lista-simples">${crmCfg.motivos.map((m) => `<li><span${m.ativo ? "" : ' class="quem"'}>${esc(m.nome)}${m.ativo ? "" : " (desligado)"}</span><button class="btn sec" data-motivo="${m.id}" data-nome="${esc(m.nome)}" data-ativo="${m.ativo ? 0 : 1}">${m.ativo ? "desligar" : "religar"}</button></li>`).join("")}</ul>
      <form id="f-motivo" class="busca-crm"><label for="mo-nome" class="sr">novo motivo</label><input id="mo-nome" required maxlength="60" placeholder="novo motivo"><button class="btn sec" type="submit">adicionar</button></form></section>
    <h2>Campos personalizados</h2><section class="bloco"><p class="quem">${crmCfg.campos.length} de ${crmCfg.max_campos}. Texto, número, data ou lista; aparecem no cadastro e viram coluna na fonte do CRM.</p>
      ${crmCfg.campos.length ? `<ul class="lista-simples">${crmCfg.campos.map((c) => `<li><span><b>${esc(c.nome)}</b><br><span class="quem">${c.entidade === "cliente" ? "cliente" : "oportunidade"} · ${esc(crmCfg.tipos_campo[c.tipo])}${c.opcoes.length ? `: ${c.opcoes.map(esc).join(", ")}` : ""}</span></span><button class="btn sec" data-campo-x="${c.id}">remover</button></li>`).join("")}</ul>` : ""}
      ${crmCfg.campos.length < crmCfg.max_campos ? `<form id="f-campo" class="duas-col" style="align-items:end"><label for="cp-ent">De<select id="cp-ent"><option value="cliente">cliente</option><option value="oportunidade">oportunidade</option></select></label>
        <label for="cp-nome">Nome<input id="cp-nome" required maxlength="40" placeholder="ex.: Segmento"></label><label for="cp-tipo">Tipo<select id="cp-tipo">${Object.entries(crmCfg.tipos_campo).map(([k, v]) => `<option value="${k}">${esc(v)}</option>`).join("")}</select></label>
        <label for="cp-op">Opções da lista <small>(separe por vírgula)</small><input id="cp-op" placeholder="Varejo, Serviços"></label><button class="btn sec" type="submit">criar campo</button></form>` : ""}</section>`;
  const enviar = async (fn, ok) => { try { await fn(); await telaCRM("ajustes"); crmAviso(ok); } catch (err) { crmAviso(err.message, true); } };
  document.querySelectorAll("[data-pronto]").forEach((b) => (b.onclick = () => { b.disabled = true; enviar(() => api(`/api/crm/indicadores/${b.dataset.pronto}`, { method: "POST" }), "Indicador ativado: veja em Indicadores."); }));
  const ligarEtapas = () => document.querySelectorAll("[data-sobe],[data-tira]").forEach((b) => (b.onclick = () => {
    const li = b.closest("li");
    if (b.dataset.tira !== undefined) li.remove(); else if (li.previousElementSibling) li.parentNode.insertBefore(li, li.previousElementSibling);
  }));
  ligarEtapas();
  $("#b-etapa").onclick = () => { const ol = $(".etapas-ed"); ol.insertAdjacentHTML("beforeend", linhaEtapa({ id: "", nome: "" }, ol.children.length)); ligarEtapas(); ol.lastElementChild.querySelector("input").focus(); };
  $("#f-etapas").onsubmit = (ev) => { ev.preventDefault();
    const lista = [...document.querySelectorAll(".etapas-ed input")].map((x) => ({ id: x.dataset.id ? Number(x.dataset.id) : null, nome: x.value }))
      .concat([...document.querySelectorAll("[data-final]")].map((x) => ({ id: Number(x.dataset.final), nome: x.value })));
    enviar(() => api("/api/crm/etapas", { method: "PUT", json: lista }), "Funil guardado."); };
  document.querySelectorAll("[data-motivo]").forEach((b) => (b.onclick = () => enviar(() => api("/api/crm/motivos", { method: "POST", json: { id: Number(b.dataset.motivo), nome: b.dataset.nome, ativo: b.dataset.ativo === "1" } }), "Motivo guardado.")));
  $("#f-motivo").onsubmit = (ev) => { ev.preventDefault(); enviar(() => api("/api/crm/motivos", { method: "POST", json: { nome: $("#mo-nome").value } }), "Motivo adicionado."); };
  document.querySelectorAll("[data-campo-x]").forEach((b) => (b.onclick = () => {
    if (b.dataset.confirmar !== "1") { b.dataset.confirmar = "1"; b.textContent = "confirmar"; return; }
    enviar(() => api(`/api/crm/campos/${b.dataset.campoX}`, { method: "DELETE" }), "Campo removido. Os valores antigos ficam guardados.");
  }));
  if ($("#f-campo")) $("#f-campo").onsubmit = (ev) => { ev.preventDefault();
    enviar(() => api("/api/crm/campos", { method: "POST", json: { entidade: $("#cp-ent").value, nome: $("#cp-nome").value, tipo: $("#cp-tipo").value, opcoes: $("#cp-op").value.split(",").map((x) => x.trim()).filter(Boolean) } }), "Campo criado."); };
}
const linhaEtapa = (e, i) => `<li><label for="et-${i}-${e.id}"><span class="sr">nome da etapa ${i + 1}</span><input id="et-${i}-${e.id}" data-id="${e.id}" value="${esc(e.nome)}" required maxlength="40"></label>
  <button type="button" class="btn sec" data-sobe aria-label="subir ${esc(e.nome) || "etapa"}">↑</button><button type="button" class="btn sec" data-tira aria-label="tirar ${esc(e.nome) || "etapa"}">✕</button></li>`;

// ---- Tarefas e ações (LST-68) ---------------------------------------------------------------------------
const podeAcao = () => (me?.modulos?.tarefas || []).includes("gerenciar");
const botaoAcao = (origem, id, extra = "") => podeAcao() ? `<button class="btn sec${extra}" data-acao-origem="${origem}" data-acao-id="${id}">${icone("check")}criar ação</button>` : "";
document.addEventListener("click", (ev) => {  // "criar ação" de qualquer tela abre a tarefa já preenchida
  const b = ev.target.closest("[data-acao-origem]");
  if (!b) return;
  ev.preventDefault(); ev.stopPropagation();
  ir("tarefas", { acao: { origem: b.dataset.acaoOrigem, origem_id: Number(b.dataset.acaoId) } });
});

const SUBTAR = { minhas: "Minhas", equipe: "Da equipe", atrasadas: "Atrasadas", concluidas: "Concluídas" };
let tarCfg = null;

function linkOrigem(t) {
  if (t.origem === "manual" || !t.origem_id) return "";
  const rot = `${esc(tarCfg.origens[t.origem])}: ${esc(t.origem_rotulo || "")}`;
  return `<button class="link-origem" data-origem="${t.origem}" data-oid="${t.origem_id}">${rot} →</button>`;
}
function irOrigem(origem, id) {
  if (origem === "indicador") ir("indicadores", id);
  else if (origem === "analise") ir("analises", id);
  else if (origem === "crm_cliente") ir("crm", `cliente:${id}`);
  else if (origem === "crm_oportunidade") ir("crm", "funil");
}

function formTarefa(t = {}, pre = "t") {
  const resp = tarCfg.pode_equipe && tarCfg.equipe.length
    ? `<label for="${pre}-resp">Responsável<select id="${pre}-resp">${tarCfg.equipe.map((u) => `<option value="${esc(u.email)}"${u.email === (t.responsavel || tarCfg.eu) ? " selected" : ""}>${esc(u.nome)}</option>`).join("")}</select></label>` : "";
  return `<label for="${pre}-tit">Título<input id="${pre}-tit" required maxlength="200" value="${esc(t.titulo)}" placeholder="ex.: Renegociar o prazo com o fornecedor"></label>
    <label for="${pre}-prazo">Prazo<input id="${pre}-prazo" type="date" required value="${esc(t.prazo)}"></label>
    ${resp}<label for="${pre}-rec">Repete<select id="${pre}-rec">${Object.entries(tarCfg.recorrencias).map(([k, v]) => `<option value="${k}"${k === (t.recorrencia || "") ? " selected" : ""}>${esc(v)}</option>`).join("")}</select></label>
    <label for="${pre}-desc" class="larga">Detalhes <small>(opcional)</small><textarea id="${pre}-desc" rows="2" maxlength="2000">${esc(t.descricao)}</textarea></label>`;
}
const dadosTarefa = (pre) => ({ titulo: $(`#${pre}-tit`).value, prazo: $(`#${pre}-prazo`).value, responsavel: $(`#${pre}-resp`)?.value,
  recorrencia: $(`#${pre}-rec`).value, descricao: $(`#${pre}-desc`).value });

async function telaTarefas(arg) {
  let filtro = typeof arg === "string" && SUBTAR[arg] ? arg : "minhas", acao = null;
  if (arg && typeof arg === "object" && arg.acao) acao = arg.acao;
  let d;
  try { d = await (await api(`/api/tarefas?filtro=${filtro}`)).json(); }
  catch (err) { $("#painel").innerHTML = `<h1>Tarefas</h1><p class="erro-msg" role="alert">${esc(err.message)}</p>`; return; }
  tarCfg = d;
  let pre = {};
  if (acao) {
    try { pre = await (await api(`/api/tarefas/acao?origem=${encodeURIComponent(acao.origem)}&origem_id=${acao.origem_id}`)).json(); }
    catch (err) { acao = null; pre = { erro: err.message }; }
  }
  const abas = Object.entries(SUBTAR).filter(([k]) => k !== "equipe" || d.pode_equipe);
  const form = d.pode_criar ? `<details class="bloco novo-ind" id="nova-tarefa"${acao || !d.tarefas.length && filtro === "minhas" ? " open" : ""}><summary><b>${icone("mais")} nova tarefa</b> <span class="quem">${d.uso} de ${d.cota} abertas na cota grátis</span></summary>
      ${acao ? `<p class="ligada">${icone("check")}<span>Ligada a ${esc(d.origens[pre.origem])}: <b>${esc(pre.origem_rotulo)}</b></span></p>` : ""}
      <form id="f-tar" class="duas-col" style="align-items:end;margin-top:12px">${formTarefa(pre, "t")}<button class="btn" type="submit">criar tarefa</button></form></details>` : "";
  const hoje = d.hoje;
  const item = (t) => {
    const aberta = t.situacao === "a_fazer" || t.situacao === "fazendo", venc = aberta && t.prazo < hoje, eHoje = aberta && t.prazo === hoje;
    const podeEditar = d.pode_equipe || t.criado_por === d.eu;
    return `<li class="tarefa${venc ? " vencida" : ""}${aberta ? "" : " fechada"}"><div class="tarefa-txt"><b>${esc(t.titulo)}</b>
        <span class="quem">${venc ? `<b class="venceu">atrasada desde ${dataBR(t.prazo)}</b>` : eHoje ? "<b>prazo hoje</b>" : `prazo ${dataBR(t.prazo)}`}${t.recorrencia ? ` · ${esc(d.recorrencias[t.recorrencia])}` : ""}${d.pode_equipe ? ` · ${esc((d.equipe.find((u) => u.email === t.responsavel) || {}).nome || t.responsavel)}` : ""}</span>
        ${t.descricao ? `<span class="quem">${esc(t.descricao)}</span>` : ""}${linkOrigem(t)}</div>
      <div class="tarefa-acoes"><label for="sit-${t.id}"><span class="sr">situação de ${esc(t.titulo)}</span><select id="sit-${t.id}" data-sit="${t.id}">${Object.entries(d.situacoes).map(([k, v]) => `<option value="${k}"${k === t.situacao ? " selected" : ""}>${esc(v)}</option>`).join("")}</select></label>
        ${podeEditar && aberta ? `<button class="btn sec" data-editar="${t.id}" aria-label="editar ${esc(t.titulo)}">editar</button>` : ""}</div></li>`;
  };
  const vazio = { minhas: "Nenhuma tarefa aberta no seu nome.", equipe: "A equipe não tem tarefa aberta.", atrasadas: "Nada atrasado.", concluidas: "Nenhuma tarefa concluída ou cancelada ainda." }[filtro];
  $("#painel").innerHTML = `<h1>Tarefas</h1><p class="quem">O que precisa ser feito, por quem e até quando. As atrasadas aparecem no Início e no resumo por e-mail; na véspera do prazo sai um lembrete.</p>
    <nav class="abas-crm" aria-label="Tarefas">${abas.map(([k, v]) => `<button class="aba-crm" data-tar="${k}"${k === filtro ? ' aria-current="page"' : ""}>${esc(v)}</button>`).join("")}</nav>
    <p id="tar-msg" role="status" class="${pre.erro ? "erro-msg" : "ok"}">${pre.erro ? esc(pre.erro) : ""}</p>${form}
    ${d.tarefas.length ? `<ul class="lista-tarefas">${d.tarefas.map(item).join("")}</ul>` : `<p class="quem">${vazio}</p>`}
    <dialog id="d-tar" aria-labelledby="t-dtar"><form id="f-edit" class="duas-col"><h2 id="t-dtar" class="larga">Editar tarefa</h2><div id="edit-campos" class="duas-col larga"></div>
      <div class="linha-btn larga"><button class="btn" type="submit">guardar</button><button class="btn sec" type="button" id="b-fechar-tar">cancelar</button></div></form></dialog>`;
  const aviso = (t, erro = false) => { const m = $("#tar-msg"); m.className = erro ? "erro-msg" : "ok"; m.textContent = t; };
  document.querySelectorAll("[data-tar]").forEach((b) => (b.onclick = () => ir("tarefas", b.dataset.tar)));
  document.querySelectorAll("[data-origem]").forEach((b) => (b.onclick = () => irOrigem(b.dataset.origem, Number(b.dataset.oid))));
  if ($("#f-tar")) $("#f-tar").onsubmit = async (ev) => {
    ev.preventDefault(); const b = ev.submitter; if (b) b.disabled = true;
    try {
      await api("/api/tarefas", { method: "POST", json: { ...dadosTarefa("t"), ...(acao ? { origem: pre.origem, origem_id: pre.origem_id } : {}) } });
      await telaTarefas(filtro); $("#tar-msg").textContent = "Tarefa criada.";
    } catch (err) { aviso(err.message, true); if (b) b.disabled = false; }
  };
  document.querySelectorAll("[data-sit]").forEach((s) => (s.onchange = async () => {
    try {
      const r = await (await api(`/api/tarefas/${s.dataset.sit}/situacao`, { method: "POST", json: { situacao: s.value } })).json();
      await telaTarefas(filtro);
      aviso(r.proxima ? "Feita. A próxima ocorrência já está na lista, com o prazo seguinte." : `Situação: ${d.situacoes[s.value]}.`);
    } catch (err) { aviso(err.message, true); await telaTarefas(filtro); }
  }));
  document.querySelectorAll("[data-editar]").forEach((b) => (b.onclick = () => {
    const t = d.tarefas.find((x) => x.id === Number(b.dataset.editar));
    $("#edit-campos").innerHTML = formTarefa(t, "e"); $("#d-tar").showModal(); $("#e-tit").focus();
    $("#f-edit").onsubmit = async (ev) => {
      ev.preventDefault();
      try { await api(`/api/tarefas/${t.id}`, { method: "PUT", json: dadosTarefa("e") }); $("#d-tar").close(); await telaTarefas(filtro); aviso("Tarefa guardada."); }
      catch (err) { $("#d-tar").close(); aviso(err.message, true); }
    };
  }));
  $("#b-fechar-tar").onclick = () => $("#d-tar").close();
  if (acao) $("#t-tit")?.focus();
}

// ---- Financeiro (LST-69) ---------------------------------------------------------------------------------
const SUBFIN = { resumo: "Resumo", contas: "Contas", dre: "DRE", fechamento: "Fechamento", importar: "Importar", ajustes: "Ajustes" };
let finCfg = null;
const mesAnterior = (m) => { const a = +m.slice(0, 4), n = +m.slice(5, 7); return n === 1 ? `${a - 1}-12` : `${a}-${String(n - 1).padStart(2, "0")}`; };
const mesBR = (m) => m ? `${m.slice(5, 7)}/${m.slice(0, 4)}` : "";
const sinalReais = (v) => v == null ? "—" : `${v < 0 ? "− " : ""}${reais(Math.abs(v))}`;
const tipoConta = (c) => c.tipo === "receber" ? "a receber" : "a pagar";
const situacaoConta = (c, hoje) => c.situacao === "quitada" ? (c.tipo === "receber" ? "recebida" : "paga") : c.situacao === "cancelada" ? "cancelada" : c.vencimento < hoje ? "vencida" : "em aberto";

async function telaFinanceiro(sub = "resumo") {
  let arg = null;
  if (typeof sub === "string" && sub.includes(":")) { [sub, arg] = sub.split(":"); }
  if (!SUBFIN[sub]) sub = "resumo";
  try { finCfg = await (await api("/api/financeiro")).json(); }
  catch (err) { $("#painel").innerHTML = `<h1>Financeiro</h1><p class="erro-msg" role="alert">${esc(err.message)}</p>`; return; }
  const erp = finCfg.origem === "erp";
  const abas = Object.entries(SUBFIN).filter(([k]) => (k !== "ajustes" || finCfg.pode_configurar) && (k !== "importar" || !erp));
  $("#painel").innerHTML = `<div class="crm-topo"><h1>Financeiro</h1><p class="quem cota-crm">${erp ? "Modo ERP: contas lidas do conector, só leitura" : `${finCfg.uso} de ${finCfg.cota} lançamentos neste mês na cota grátis`}</p></div>
    <nav class="abas-crm" aria-label="Financeiro">${abas.map(([k, v]) => `<button class="aba-crm" data-fin="${k}"${k === sub ? ' aria-current="page"' : ""}>${esc(v)}</button>`).join("")}</nav>
    ${finCfg.avisos.map((a) => `<p class="aviso" role="alert">${esc(a)}</p>`).join("")}<p id="fin-msg" role="status" class="ok"></p><div id="fin"></div>`;
  document.querySelectorAll("[data-fin]").forEach((b) => (b.onclick = () => ir("financeiro", b.dataset.fin)));
  await ({ resumo: finResumo, contas: () => finContas(arg || undefined), dre: () => finDRE(arg), fechamento: () => finFechamento(arg), importar: finImportar, ajustes: finAjustes })[sub]();
}
function finAviso(texto, erro = false) { const m = $("#fin-msg"); if (!m) return; m.className = erro ? "erro-msg" : "ok"; m.textContent = texto; }

function finEscolhaPlano() {  // grill de 02/12: explicamos o modelo e perguntamos se a empresa quer usá-lo
  if (finCfg.config.plano) return "";
  if (!finCfg.pode_configurar) return `<div class="vazio pequeno">${icone("cifrao", "ic-g")}<p class="quem">O admin ainda não escolheu como organizar as categorias. Dá para lançar contas sem categoria e classificar depois.</p></div>`;
  const grupos = finCfg.grupos;
  const modelo = (id, m) => `<details class="bloco"><summary><b>Modelo ${esc(m.nome)}</b> <span class="quem">${m.categorias.length} categorias</span></summary>
      <ul class="lista-looker">${Object.keys(grupos).map((g) => { const cs = m.categorias.filter(([, gg]) => gg === g); return cs.length ? `<li><b>${esc(grupos[g].nome)}:</b> ${cs.map(([n]) => esc(n)).join(", ")}</li>` : ""; }).join("")}</ul>
      <button class="btn" data-plano="${id}">usar o modelo ${esc(m.nome.toLowerCase())}</button></details>`;
  return `<section class="bloco" id="plano"><h2 style="margin:0">Como você quer organizar as categorias?</h2>
    <p class="quem">Cada conta pode ter uma categoria, e cada categoria cai num grupo da DRE (receita bruta, impostos, custos, despesas ou resultado financeiro). É isso que monta a DRE do mês. Um modelo já traz as categorias mais comuns e você ajusta depois; em branco, você cria as suas.</p>
    ${Object.entries(finCfg.modelos).map(([id, m]) => modelo(id, m)).join("")}
    <div class="linha-btn"><button class="btn sec" data-plano="branco">começar em branco</button></div></section>`;
}
function ligarPlano() {
  document.querySelectorAll("[data-plano]").forEach((b) => (b.onclick = async () => {
    b.disabled = true;
    try { await api("/api/financeiro/plano", { method: "POST", json: { escolha: b.dataset.plano } }); await telaFinanceiro("ajustes"); finAviso(b.dataset.plano === "branco" ? "Lista em branco: crie as categorias abaixo." : "Modelo aplicado: ajuste as categorias abaixo."); }
    catch (err) { finAviso(err.message, true); b.disabled = false; }
  }));
}

async function finResumo() {
  const f = await (await api("/api/financeiro/fluxo?periodo=mes")).json();
  if (!$("#fin")) return;  // a pessoa saiu do Financeiro enquanto carregava
  const r = finCfg.resumo;
  const num = (rot, v, sub, link) => `<a class="numero-ini" href="#financeiro" data-ir-fin="${link}"><span class="quem">${rot}</span><b>${sinalReais(v)}</b><span class="quem">${sub}</span></a>`;
  $("#fin").innerHTML = `${finEscolhaPlano()}<div class="numeros-ini">
      ${num("Saldo de hoje", r.saldo_hoje, finCfg.config.saldo_data ? `desde o saldo inicial de ${dataBR(finCfg.config.saldo_data)}` : "saldo inicial + o que já entrou e saiu", "resumo")}
      ${num("Saldo projetado em 30 dias", r.saldo_30_dias, "com o que vence até lá", "resumo")}
      ${num("A receber vencido", r.receber_vencido, "em aberto, já passou do vencimento", "contas:vencidas")}
      ${num("A pagar nos próximos 7 dias", r.pagar_semana, `e ${reais(r.receber_semana)} a receber`, "contas:abertas")}</div>
    <h2>Fluxo de caixa</h2><section class="bloco" id="fluxo">${tabelaFluxo(f)}</section>`;
  ligarPlano();
  ligarFluxo();
  document.querySelectorAll("[data-ir-fin]").forEach((a) => (a.onclick = (ev) => { ev.preventDefault(); ir("financeiro", a.dataset.irFin); }));
}
function tabelaFluxo(f) {
  const max = Math.max(1, ...f.linhas.map((l) => Math.abs(l.saldo)));
  return `<div class="linha-btn" role="group" aria-label="período do fluxo"><button class="btn sec" data-fluxo="mes" aria-pressed="${f.periodo === "mes"}">por mês</button><button class="btn sec" data-fluxo="semana" aria-pressed="${f.periodo === "semana"}">por semana</button></div>
    <p class="quem">Realizado pelo dia do pagamento; previsto pelo vencimento. O que venceu e segue em aberto entra no período de hoje.</p>
    <div class="tabela" tabindex="0" role="region" aria-label="fluxo de caixa"><table class="fluxo"><caption class="sr">Fluxo de caixa ${f.periodo === "mes" ? "por mês" : "por semana"}</caption>
      <thead><tr><th scope="col">${f.periodo === "mes" ? "Mês" : "Semana de"}</th><th scope="col" class="n">Entradas</th><th scope="col" class="n">Saídas</th><th scope="col" class="n">Saldo</th><th scope="col"><span class="sr">barra do saldo</span></th></tr></thead>
      <tbody>${f.linhas.map((l) => { const ent = l.entradas_realizadas + l.entradas_previstas, sai = l.saidas_realizadas + l.saidas_previstas, prev = l.entradas_previstas + l.saidas_previstas > 0;
        return `<tr class="${l.atual ? "atual" : ""}${l.passado ? " passado" : ""}"><th scope="row">${esc(l.rotulo)}${l.atual ? " <small class=\"selo\">agora</small>" : ""}</th>
          <td class="n">${reais(ent)}${prev ? `<br><small class="quem">${reais(l.entradas_previstas)} previsto</small>` : ""}</td><td class="n">${reais(sai)}${prev ? `<br><small class="quem">${reais(l.saidas_previstas)} previsto</small>` : ""}</td>
          <td class="n${l.saldo < 0 ? " erro" : ""}">${sinalReais(l.saldo)}</td><td class="barra-cel"><div class="barra${l.saldo < 0 ? " neg" : ""}${l.passado ? "" : " prev"}" style="width:${Math.round(Math.abs(l.saldo) / max * 100)}%"></div></td></tr>`; }).join("")}</tbody></table></div>`;
}
function ligarFluxo() {
  document.querySelectorAll("[data-fluxo]").forEach((b) => (b.onclick = async () => {
    try { $("#fluxo").innerHTML = tabelaFluxo(await (await api(`/api/financeiro/fluxo?periodo=${b.dataset.fluxo}`)).json()); ligarFluxo(); }
    catch (err) { finAviso(err.message, true); }
  }));
}

const FILTROS_FIN = { abertas: "Em aberto", vencidas: "Vencidas", quitadas: "Pagas e recebidas", canceladas: "Canceladas", todas: "Todas" };
function opcoesCategoria(tipo, atual) {
  const ok = finCfg.categorias.filter((c) => (c.ativa || c.id === atual) && finCfg.grupos[c.grupo_dre].tipos.includes(tipo));
  return `<option value="">sem categoria</option>${Object.keys(finCfg.grupos).map((g) => { const cs = ok.filter((c) => c.grupo_dre === g); return cs.length ? `<optgroup label="${esc(finCfg.grupos[g].nome)}">${cs.map((c) => `<option value="${c.id}"${c.id === atual ? " selected" : ""}>${esc(c.nome)}</option>`).join("")}</optgroup>` : ""; }).join("")}`;
}
function formConta(c = {}, pre = "c", nova = true) {
  const tipo = c.tipo || "pagar";
  return `<fieldset class="larga tipo-conta"><legend>Tipo</legend><label><input type="radio" name="${pre}-tipo" value="pagar"${tipo === "pagar" ? " checked" : ""}> a pagar</label><label><input type="radio" name="${pre}-tipo" value="receber"${tipo === "receber" ? " checked" : ""}> a receber</label></fieldset>
    <label for="${pre}-desc">Descrição<input id="${pre}-desc" required maxlength="200" value="${esc(c.descricao)}" placeholder="ex.: Aluguel da loja"></label>
    <label for="${pre}-parc">Cliente ou fornecedor <small>(opcional)</small><input id="${pre}-parc" maxlength="120" value="${esc(c.parceiro)}"></label>
    <label for="${pre}-venc">Vencimento<input id="${pre}-venc" type="date" required value="${esc(c.vencimento)}"></label>
    <label for="${pre}-val">Valor (R$)<input id="${pre}-val" type="number" step="0.01" min="0.01" inputmode="decimal" required value="${c.valor ?? ""}"></label>
    <label for="${pre}-cat">Categoria<select id="${pre}-cat">${opcoesCategoria(tipo, c.categoria_id)}</select></label>
    ${nova ? `<label for="${pre}-rep">Repete<select id="${pre}-rep"><option value="">não repete</option><option value="mensal">todo mês (gera 12 meses)</option><option value="parcelas">parcelado</option></select></label>
      <label for="${pre}-np" class="so-parcelas" hidden>Parcelas<input id="${pre}-np" type="number" min="2" max="${finCfg.max_parcelas}" value="2"></label>` : ""}`;
}
function ligarFormConta(pre) {
  document.querySelectorAll(`[name="${pre}-tipo"]`).forEach((r) => (r.onchange = () => { $(`#${pre}-cat`).innerHTML = opcoesCategoria(r.value); }));
  const rep = $(`#${pre}-rep`);
  if (rep) rep.onchange = () => { $(`#${pre}-np`).closest("label").hidden = rep.value !== "parcelas"; };
}
const dadosConta = (pre) => ({ tipo: document.querySelector(`[name="${pre}-tipo"]:checked`).value, descricao: $(`#${pre}-desc`).value, parceiro: $(`#${pre}-parc`).value,
  vencimento: $(`#${pre}-venc`).value, valor: $(`#${pre}-val`).value, categoria_id: Number($(`#${pre}-cat`).value) || null,
  repeticao: $(`#${pre}-rep`)?.value || "", parcelas: Number($(`#${pre}-np`)?.value) || 0 });

async function finContas(filtro = "abertas", tipo = "", busca = "") {
  if (!FILTROS_FIN[filtro]) filtro = "abertas";
  const erp = finCfg.origem === "erp";
  const q = new URLSearchParams({ filtro, tipo, busca });
  const d = await (await api(`/api/financeiro/contas?${q}`)).json();
  if (!$("#fin")) return;
  const hoje = d.hoje, fechados = new Set(finCfg.meses_fechados);
  const item = (c) => {
    const st = situacaoConta(c, hoje), trava = fechados.has(c.vencimento.slice(0, 7)) || (c.pago_em && fechados.has(c.pago_em.slice(0, 7)));
    const acoes = erp || trava ? (trava ? `<small class="selo">mês fechado</small>` : "") : c.situacao === "aberta"
      ? `<button class="btn" data-baixa="${c.id}">${c.tipo === "receber" ? "recebi" : "paguei"}</button><button class="btn sec" data-editar-c="${c.id}" aria-label="editar ${esc(c.descricao)}">editar</button>`
      : `<button class="btn sec" data-estorno="${c.id}">${c.situacao === "quitada" ? "desfazer baixa" : "reabrir"}</button>`;
    return `<li class="tarefa conta-fin ${c.tipo}${st === "vencida" ? " vencida" : ""}${c.situacao !== "aberta" ? " fechada" : ""}"><div class="tarefa-txt">
        <b>${esc(c.descricao)}${c.parcela ? ` <span class="quem">(${esc(c.parcela)})</span>` : ""}</b>
        <span class="quem">${tipoConta(c)} · ${st === "vencida" ? `<b class="venceu">vencida em ${dataBR(c.vencimento)}</b>` : `vence ${dataBR(c.vencimento)}`}${c.parceiro ? ` · ${esc(c.parceiro)}` : ""} · ${esc(c.categoria || "sem categoria")}</span>
        ${c.situacao === "quitada" ? `<span class="quem">${c.tipo === "receber" ? "recebida" : "paga"} em ${dataBR(c.pago_em)}${c.valor_pago != null && c.valor_pago !== c.valor ? ` por ${reais(c.valor_pago)}` : ""}</span>` : ""}</div>
      <div class="tarefa-acoes"><b class="valor-conta ${c.tipo}">${c.tipo === "receber" ? "+" : "−"} ${reais(c.valor)}</b>${acoes}</div></li>`;
  };
  const nova = erp ? "" : `<details class="bloco novo-ind" id="nova-conta"${d.total || filtro !== "abertas" ? "" : " open"}><summary><b>${icone("mais")} nova conta</b> <span class="quem">${finCfg.uso} de ${finCfg.cota} lançamentos neste mês</span></summary>
      <form id="f-conta" class="duas-col" style="align-items:end;margin-top:12px">${formConta({}, "c")}<button class="btn" type="submit">lançar</button></form></details>`;
  $("#fin").innerHTML = `${nova}<form id="f-filtro-fin" class="filtros-fin" role="search"><label for="ff-sit">Situação<select id="ff-sit">${Object.entries(FILTROS_FIN).map(([k, v]) => `<option value="${k}"${k === filtro ? " selected" : ""}>${esc(v)}</option>`).join("")}</select></label>
      <label for="ff-tipo">Tipo<select id="ff-tipo"><option value="">pagar e receber</option><option value="pagar"${tipo === "pagar" ? " selected" : ""}>a pagar</option><option value="receber"${tipo === "receber" ? " selected" : ""}>a receber</option></select></label>
      <label for="ff-busca">Buscar<input id="ff-busca" type="search" value="${esc(busca)}" placeholder="descrição, parceiro ou categoria"></label><button class="btn sec" type="submit">filtrar</button></form>
    <p class="quem" aria-live="polite">${plural(d.total, "conta", "contas")} · ${reais(d.soma)}${d.total > d.contas.length ? ` · mostrando as ${d.contas.length} primeiras` : ""}</p>
    ${d.contas.length ? `<ul class="lista-tarefas">${d.contas.map(item).join("")}</ul>` : `<p class="quem">Nenhuma conta neste filtro.</p>`}
    <dialog id="d-baixa" aria-labelledby="t-baixa"><form id="f-baixa" class="duas-col"><h2 id="t-baixa" class="larga">Dar baixa</h2><p class="quem larga" id="baixa-txt"></p>
      <label for="b-data">Data do pagamento<input id="b-data" type="date" required></label><label for="b-valor">Valor pago (R$)<input id="b-valor" type="number" step="0.01" min="0.01" inputmode="decimal" required></label>
      <p class="quem larga">Se pagou com juros ou desconto, mude o valor: a diferença aparece na conta.</p>
      <div class="linha-btn larga"><button class="btn" type="submit">confirmar a baixa</button><button class="btn sec" type="button" data-fechar-d>cancelar</button></div></form></dialog>
    <dialog id="d-conta" aria-labelledby="t-dconta"><form id="f-edit-c" class="duas-col"><h2 id="t-dconta" class="larga">Editar conta</h2><div id="edit-conta" class="duas-col larga"></div>
      <div class="linha-btn larga"><button class="btn" type="submit">guardar</button><button class="btn sec" type="button" id="b-cancelar-c">cancelar a conta</button><button class="btn sec" type="button" data-fechar-d>fechar</button></div></form></dialog>`;
  const recarregar = (msg) => finContas(filtro, tipo, busca).then(() => msg && finAviso(msg));
  if ($("#f-conta")) { ligarFormConta("c");
    $("#f-conta").onsubmit = async (ev) => { ev.preventDefault(); const b = ev.submitter; if (b) b.disabled = true;
      try { const r = await (await api("/api/financeiro/contas", { method: "POST", json: dadosConta("c") })).json(); finCfg.uso += r.ids.length; await recarregar(r.ids.length > 1 ? `${r.ids.length} contas lançadas.` : "Conta lançada."); }
      catch (err) { finAviso(err.message, true); if (b) b.disabled = false; } }; }
  $("#f-filtro-fin").onsubmit = (ev) => { ev.preventDefault(); finContas($("#ff-sit").value, $("#ff-tipo").value, $("#ff-busca").value); };
  document.querySelectorAll("[data-fechar-d]").forEach((b) => (b.onclick = () => b.closest("dialog").close()));
  document.querySelectorAll("[data-baixa]").forEach((b) => (b.onclick = () => {
    const c = d.contas.find((x) => x.id === Number(b.dataset.baixa));
    $("#baixa-txt").textContent = `${c.descricao} · ${tipoConta(c)} · ${reais(c.valor)} · vence ${dataBR(c.vencimento)}`;
    $("#b-data").value = hoje; $("#b-valor").value = c.valor; $("#d-baixa").showModal(); $("#b-data").focus();
    $("#f-baixa").onsubmit = async (ev) => { ev.preventDefault();
      try { await api(`/api/financeiro/contas/${c.id}/baixa`, { method: "POST", json: { pago_em: $("#b-data").value, valor_pago: $("#b-valor").value } }); $("#d-baixa").close(); await recarregar(`Baixa feita: ${c.descricao}.`); }
      catch (err) { $("#d-baixa").close(); finAviso(err.message, true); } };
  }));
  document.querySelectorAll("[data-estorno]").forEach((b) => (b.onclick = async () => {
    if (b.dataset.confirmar !== "1") { b.dataset.confirmar = "1"; b.textContent = "confirmar"; return; }
    try { await api(`/api/financeiro/contas/${b.dataset.estorno}/estorno`, { method: "POST" }); await recarregar("A conta voltou a ficar em aberto."); } catch (err) { finAviso(err.message, true); }
  }));
  document.querySelectorAll("[data-editar-c]").forEach((b) => (b.onclick = () => {
    const c = d.contas.find((x) => x.id === Number(b.dataset.editarC));
    $("#edit-conta").innerHTML = formConta(c, "e", false); ligarFormConta("e"); $("#d-conta").showModal(); $("#e-desc").focus();
    $("#b-cancelar-c").textContent = "cancelar a conta"; delete $("#b-cancelar-c").dataset.confirmar;
    $("#f-edit-c").onsubmit = async (ev) => { ev.preventDefault();
      try { await api(`/api/financeiro/contas/${c.id}`, { method: "PUT", json: dadosConta("e") }); $("#d-conta").close(); await recarregar("Conta guardada."); }
      catch (err) { $("#d-conta").close(); finAviso(err.message, true); } };
    $("#b-cancelar-c").onclick = async () => {
      const bc = $("#b-cancelar-c");
      if (bc.dataset.confirmar !== "1") { bc.dataset.confirmar = "1"; bc.textContent = c.parcela ? "confirmar (esta e as seguintes)" : "confirmar o cancelamento"; return; }
      try { const r = await (await api(`/api/financeiro/contas/${c.id}/cancelar`, { method: "POST", json: { serie: !!c.parcela } })).json(); $("#d-conta").close(); await recarregar(`${plural(r.canceladas, "conta cancelada", "contas canceladas")}.`); }
      catch (err) { $("#d-conta").close(); finAviso(err.message, true); }
    };
  }));
}

function seletorMes(id, mes) {
  return `<label for="${id}" class="mes-fin">Mês<input id="${id}" type="month" value="${esc(mes)}" required></label>`;
}

async function finDRE(mes) {
  const d = await (await api(`/api/financeiro/dre${mes ? `?mes=${mes}` : ""}`)).json();
  if (!$("#fin")) return;
  const sub = (nome, v, forte) => `<tr class="subtotal${forte ? " forte" : ""}"><th scope="row">${esc(nome)}</th><td class="n${v < 0 ? " erro" : ""}">${sinalReais(v)}</td></tr>`;
  const grupo = (g, menos) => `<tr class="grupo-dre"><th scope="row">${menos ? "(−) " : ""}${esc(g.nome)}</th><td class="n">${sinalReais(g.total)}</td></tr>
    ${g.categorias.map((c) => `<tr class="cat-dre"><th scope="row">${esc(c.nome)}</th><td class="n">${sinalReais(c.total)}</td></tr>`).join("")}`;
  const G = Object.fromEntries(d.grupos.map((g) => [g.grupo, g]));
  $("#fin").innerHTML = `<section class="bloco"><form id="f-mes-dre" class="filtros-fin">${seletorMes("dre-mes", d.mes)}<button class="btn sec" type="submit">ver</button></form>
    <p class="quem">DRE gerencial por competência (o mês do vencimento): contas pagas pelo valor pago, em aberto pelo valor previsto. Canceladas ficam de fora.</p>
    <div class="tabela" tabindex="0" role="region" aria-label="DRE do mês"><table class="dre"><caption class="sr">DRE de ${mesBR(d.mes)}</caption><thead><tr><th scope="col">${mesBR(d.mes)}</th><th scope="col" class="n">Valor</th></tr></thead><tbody>
      ${grupo(G.receita_bruta)}${grupo(G.impostos, true)}${sub("Receita líquida", d.receita_liquida)}${grupo(G.custos, true)}${sub("Lucro bruto", d.lucro_bruto)}
      ${grupo(G.despesas, true)}${sub("Resultado operacional", d.resultado_operacional)}${grupo(G.financeiras)}${sub("Resultado do mês", d.resultado, true)}</tbody></table></div>
    <p class="quem">Margem: ${d.margem == null ? "—" : `${(d.margem * 100).toLocaleString("pt-BR", { maximumFractionDigits: 1 })}%`} · Mês anterior: ${sinalReais(d.anterior)}</p></section>`;
  $("#f-mes-dre").onsubmit = (ev) => { ev.preventDefault(); finDRE($("#dre-mes").value); };
}

async function finFechamento(mes) {
  const f = await (await api(`/api/financeiro/fechamento${mes ? `?mes=${mes}` : ""}`)).json();
  if (!$("#fin")) return;
  const r = f.retrato, cx = r.caixa;
  const pct = (v) => v == null ? "—" : `${v > 0 ? "+" : ""}${(v * 100).toLocaleString("pt-BR", { maximumFractionDigits: 1 })}%`;
  $("#fin").innerHTML = `<section class="bloco"><form id="f-mes-fech" class="filtros-fin">${seletorMes("fech-mes", f.mes)}<button class="btn sec" type="submit">ver</button></form>
    ${f.fechado ? `<p class="ligada">${icone("check")}<span><b>Mês fechado</b> por ${esc(f.fechado_por)} em ${new Date(f.fechado_em * 1000).toLocaleDateString("pt-BR")}. Lançamentos e baixas deste mês estão travados; o que aparece é o retrato guardado no fechamento.</span></p>`
      : `<p class="quem">Fechar o mês guarda o retrato (DRE e caixa) e trava lançamentos e baixas dele. O admin pode reabrir, e isso fica no rastro.</p>`}
    <h2>Caixa de ${mesBR(f.mes)}</h2><div class="numeros"><div><span class="quem">Saldo no início</span><b>${sinalReais(cx.saldo_inicio)}</b></div><div><span class="quem">Entrou</span><b>${reais(cx.entradas)}</b></div>
      <div><span class="quem">Saiu</span><b>${reais(cx.saidas)}</b></div><div><span class="quem">Saldo no fim</span><b>${sinalReais(cx.saldo_fim)}</b></div></div>
    <h2>Contra ${mesBR(mesAnterior(f.mes))}</h2>
    <div class="tabela" tabindex="0" role="region" aria-label="comparação com o mês anterior"><table><caption class="sr">Comparação com o mês anterior</caption><thead><tr><th scope="col">Linha</th><th scope="col" class="n">Este mês</th><th scope="col" class="n">Anterior</th><th scope="col" class="n">Variação</th></tr></thead>
      <tbody>${f.comparacao.map((x) => `<tr><th scope="row">${esc(x.nome)}</th><td class="n">${sinalReais(x.atual)}</td><td class="n">${sinalReais(x.anterior)}</td><td class="n">${pct(x.variacao)}</td></tr>`).join("")}</tbody></table></div>
    ${f.fechado ? "" : `<h2>Pendências</h2>${f.pendencias.length ? `<p class="quem">Dá para fechar com pendências; elas ficam registradas no retrato.</p><ul class="lista-simples">${f.pendencias.map((p) => `<li><span><b>${esc(p.descricao || "")}</b><br><span class="quem">${p.tipo === "receber" ? "a receber" : "a pagar"} · ${reais(p.valor)} · vence ${dataBR(p.vencimento)}</span></span><small class="selo">${esc(p.motivos.join(" · "))}</small></li>`).join("")}</ul>` : `<p class="tudo-em-dia">${icone("check")}Nada pendente neste mês.</p>`}`}
    ${f.pode_fechar ? (f.fechado ? `<form id="f-reabrir" class="duas-col" style="align-items:end"><label for="reab-mot">Motivo da reabertura<input id="reab-mot" required maxlength="300" placeholder="ex.: faltou lançar a nota da energia"></label><button class="btn sec" type="submit">reabrir o mês</button></form>`
      : `<div class="linha-btn"><button class="btn" id="b-fechar-mes">fechar ${mesBR(f.mes)}</button></div>`) : (f.fechado ? "" : `<p class="quem">Só o admin fecha o mês.</p>`)}</section>`;
  $("#f-mes-fech").onsubmit = (ev) => { ev.preventDefault(); finFechamento($("#fech-mes").value); };
  if ($("#b-fechar-mes")) $("#b-fechar-mes").onclick = async () => {
    const b = $("#b-fechar-mes");
    if (b.dataset.confirmar !== "1") { b.dataset.confirmar = "1"; b.textContent = `confirmar: fechar ${mesBR(f.mes)}${f.pendencias.length ? ` com ${plural(f.pendencias.length, "pendência", "pendências")}` : ""}`; return; }
    b.disabled = true;
    try { await api(`/api/financeiro/fechamento/${f.mes}`, { method: "POST" }); await telaFinanceiro(`fechamento:${f.mes}`); finAviso(`${mesBR(f.mes)} fechado.`); } catch (err) { finAviso(err.message, true); b.disabled = false; }
  };
  if ($("#f-reabrir")) $("#f-reabrir").onsubmit = async (ev) => { ev.preventDefault();
    try { await api(`/api/financeiro/fechamento/${f.mes}/reabrir`, { method: "POST", json: { motivo: $("#reab-mot").value } }); await telaFinanceiro(`fechamento:${f.mes}`); finAviso(`${mesBR(f.mes)} reaberto; o motivo ficou no rastro.`); }
    catch (err) { finAviso(err.message, true); } };
}

async function finImportar() {
  $("#fin").innerHTML = `<section class="bloco"><h2 style="margin:0">Importar contas de uma planilha</h2>
    <p class="quem">CSV ou Excel, uma linha por conta, com tipo (pagar ou receber), descrição, vencimento e valor. Se a planilha tiver a data do pagamento, a conta entra já paga. A categoria precisa ter o mesmo nome de uma das suas. Nada é gravado antes de você confirmar.</p>
    <form id="f-imp-fin"><label class="arquivo" for="impf-arq"><input id="impf-arq" class="so-leitor" type="file" accept=".csv,.xlsx" required><span class="btn sec" aria-hidden="true">escolher planilha</span><span id="impf-nome" class="quem">nenhuma planilha escolhida</span></label><div class="linha-btn"><button class="btn" type="submit">ler a planilha</button></div></form></section><div id="impf"></div>`;
  $("#impf-arq").onchange = () => { $("#impf-nome").textContent = $("#impf-arq").files[0]?.name || "nenhuma planilha escolhida"; };
  $("#f-imp-fin").onsubmit = async (ev) => {
    ev.preventDefault(); const b = ev.submitter; if (b) b.disabled = true;
    const fd = new FormData(); fd.append("arquivo", $("#impf-arq").files[0]);
    try { previaFin(await (await api("/api/financeiro/importar/previa", { method: "POST", body: fd })).json()); }
    catch (err) { finAviso(err.message, true); } finally { if (b) b.disabled = false; }
  };
}
function previaFin(r) {
  const resumo = (p) => !p || p.falta ? `<p class="erro-msg">${esc(p?.falta || "Escolha as colunas.")}</p>` : `<ul class="resumo-imp">
      <li><b>${p.linhas}</b> ${p.linhas === 1 ? "linha" : "linhas"}</li><li><b>${p.cabem}</b> ${p.cabem === 1 ? "entra" : "entram"}${p.validos > p.cabem ? ` <span class="erro-msg">(${p.validos - p.cabem} não cabem na cota do mês)</span>` : ""}</li>
      <li><b>${p.n_erros}</b> com erro ${p.n_erros === 1 ? "fica" : "ficam"} de fora</li></ul>
      ${p.erros.length ? `<details><summary>ver os erros</summary><ul>${p.erros.map((e) => `<li>linha ${e.linha}: ${esc(e.erro)}</li>`).join("")}</ul></details>` : ""}
      ${p.amostra.length ? `<p class="quem">Primeiras que entram: ${p.amostra.map((x) => `${esc(x.descricao)} (${reais(x.valor)})`).join(", ")}</p>` : ""}`;
  const pode = (p) => !!(p && !p.falta && p.cabem);
  $("#impf").innerHTML = `<section class="bloco"><h2 style="margin:0">Cada coluna vira o quê?</h2><div class="duas-col">${r.colunas.map((col, i) => `<label for="mapf-${i}">${esc(col)}<select id="mapf-${i}" data-colf="${esc(col)}"><option value="">não importar</option>
      ${Object.entries(r.alvos).map(([k, v]) => `<option value="${esc(k)}"${r.mapa[col] === k ? " selected" : ""}>${esc(v)}</option>`).join("")}</select></label>`).join("")}</div>
    <div id="impf-resumo" aria-live="polite">${resumo(r.previa)}</div><button class="btn" id="b-importar-fin"${pode(r.previa) ? "" : " disabled"}>importar ${pode(r.previa) ? r.previa.cabem : 0} contas</button></section>`;
  const mapa = () => Object.fromEntries([...document.querySelectorAll("[data-colf]")].filter((s) => s.value).map((s) => [s.dataset.colf, s.value]));
  document.querySelectorAll("[data-colf]").forEach((s) => (s.onchange = async () => {
    try { const p = await (await api(`/api/financeiro/importar/${r.token}/previa`, { method: "POST", json: { mapa: mapa() } })).json(); $("#impf-resumo").innerHTML = resumo(p); $("#b-importar-fin").disabled = !pode(p); $("#b-importar-fin").textContent = `importar ${pode(p) ? p.cabem : 0} contas`; }
    catch (err) { $("#impf-resumo").innerHTML = `<p class="erro-msg">${esc(err.message)}</p>`; $("#b-importar-fin").disabled = true; }
  }));
  $("#b-importar-fin").onclick = async () => {
    $("#b-importar-fin").disabled = true;
    try { const o = await (await api(`/api/financeiro/importar/${r.token}`, { method: "POST", json: { mapa: mapa() } })).json(); await telaFinanceiro("contas:todas");
      finAviso(`${plural(o.criadas, "conta importada", "contas importadas")}${o.n_erros ? `; ${plural(o.n_erros, "linha com erro ficou", "linhas com erro ficaram")} de fora` : ""}${o.fora_da_cota ? `; ${o.fora_da_cota} não couberam na cota do mês` : ""}.`); }
    catch (err) { finAviso(err.message, true); $("#b-importar-fin").disabled = false; }
  };
}

async function finAjustes() {
  const [pr, fontes] = await Promise.all([api("/api/financeiro/indicadores").then((r) => r.json()).catch(() => ({ prontos: [] })), api("/api/financeiro/erp").then((r) => r.json()).catch(() => ({ fontes: [] }))]);
  if (!$("#fin")) return;
  const cfgF = finCfg.config, erpAtual = (cfgF.erp.fontes || [])[0];
  const grupos = finCfg.grupos;
  $("#fin").innerHTML = `${finEscolhaPlano()}
    ${pr.pode_ativar ? `<h2>Indicadores prontos</h2><section class="bloco"><p class="quem">Um clique e o número aparece em Indicadores, recalculado a cada mudança no Financeiro. Cada um conta na cota de indicadores. O Financeiro também aparece como fonte (fin_contas) em Análises.</p>
      <ul class="lista-simples">${pr.prontos.map((p) => `<li><span><b>${esc(p.nome)}</b><br><span class="quem">${esc(p.descricao)}</span></span>${p.ativo ? `<small class="selo">ativo</small>` : `<button class="btn sec" data-pronto-fin="${p.chave}">ativar</button>`}</li>`).join("")}</ul></section>` : ""}
    <h2>Saldo inicial</h2><section class="bloco"><form id="f-saldo" class="duas-col" style="align-items:end"><label for="s-val">Saldo do caixa (R$)<input id="s-val" type="number" step="0.01" inputmode="decimal" value="${cfgF.saldo_inicial}"></label>
      <label for="s-data">Na data de<input id="s-data" type="date" value="${esc(cfgF.saldo_data)}"></label><p class="quem larga">Um caixa só, sem conciliação bancária: o saldo de hoje é este valor mais o que entrou e menos o que saiu desde a data.</p><button class="btn" type="submit">guardar o saldo</button></form></section>
    <h2>De onde vêm as contas</h2><section class="bloco"><fieldset class="tipo-conta"><legend class="sr">Origem das contas</legend><label><input type="radio" name="origem" value="lastro"${finCfg.origem === "lastro" ? " checked" : ""}> lançadas aqui no Lastro</label><label><input type="radio" name="origem" value="erp"${finCfg.origem === "erp" ? " checked" : ""}> lidas do ERP (Bling, Conta Azul, Omie), só leitura</label></fieldset>
      <div id="erp-cfg"${finCfg.origem === "erp" ? "" : " hidden"}><p class="quem">Escolha a fonte do conector com as contas (a carga de contas a receber ou a pagar). Para ter as duas, ligue a segunda depois. Fluxo, DRE e fechamento usam a última carga.</p>
        <label for="erp-fonte">Fonte<select id="erp-fonte"><option value="">escolha</option>${fontes.fontes.map((f) => `<option value="${f.id}"${erpAtual && erpAtual.id === f.id ? " selected" : ""}>${esc(f.nome)}${f.saas ? ` (${esc(f.saas)})` : ""}</option>`).join("")}</select></label>
        ${fontes.fontes.length ? "" : `<p class="quem">Nenhuma fonte ainda: conecte o ERP em Conectores e rode a carga de contas.</p>`}<div id="erp-mapa"></div></div>
      <div class="linha-btn" id="b-lastro-wrap"${finCfg.origem === "lastro" ? "" : " hidden"}>${finCfg.origem === "erp" ? `<button class="btn" id="b-voltar-lastro">voltar a lançar no Lastro</button>` : ""}</div></section>
    <h2>Categorias</h2><section class="bloco">${finCfg.categorias.length ? `<ul class="lista-simples">${finCfg.categorias.map((c) => `<li><span${c.ativa ? "" : ' class="quem"'}><b>${esc(c.nome)}</b>${c.ativa ? "" : " (desligada)"}<br><span class="quem">${esc(grupos[c.grupo_dre].nome)}</span></span><button class="btn sec" data-cat="${c.id}">${c.ativa ? "desligar" : "religar"}</button></li>`).join("")}</ul>` : `<p class="quem">Nenhuma categoria ainda.</p>`}
      <form id="f-cat" class="duas-col" style="align-items:end"><label for="cat-nome">Nova categoria<input id="cat-nome" required maxlength="80" placeholder="ex.: Consultoria"></label>
        <label for="cat-grupo">Grupo da DRE<select id="cat-grupo">${Object.entries(grupos).map(([k, g]) => `<option value="${k}">${esc(g.nome)}</option>`).join("")}</select></label><button class="btn sec" type="submit">criar categoria</button></form></section>`;
  ligarPlano();
  const enviar = async (fn, ok, rota = "ajustes") => { try { await fn(); await telaFinanceiro(rota); finAviso(ok); } catch (err) { finAviso(err.message, true); } };
  document.querySelectorAll("[data-pronto-fin]").forEach((b) => (b.onclick = () => { b.disabled = true; enviar(() => api(`/api/financeiro/indicadores/${b.dataset.prontoFin}`, { method: "POST" }), "Indicador ativado: veja em Indicadores."); }));
  $("#f-saldo").onsubmit = (ev) => { ev.preventDefault(); enviar(() => api("/api/financeiro/config", { method: "PUT", json: { saldo_inicial: $("#s-val").value || 0, saldo_data: $("#s-data").value || null } }), "Saldo guardado."); };
  document.querySelectorAll("[name=origem]").forEach((r) => (r.onchange = () => { $("#erp-cfg").hidden = r.value !== "erp"; $("#b-lastro-wrap").hidden = r.value !== "lastro"; }));
  if ($("#b-voltar-lastro")) $("#b-voltar-lastro").onclick = () => enviar(() => api("/api/financeiro/config", { method: "PUT", json: { origem: "lastro" } }), "As contas voltaram a ser lançadas no Lastro.");
  const PAPEIS = { id: "identificador", tipo: "tipo (pagar/receber)", vencimento: "vencimento", valor: "valor", situacao: "situação", pago_em: "data do pagamento", valor_pago: "valor pago", parceiro: "cliente ou fornecedor", categoria: "categoria", descricao: "descrição" };
  const mostrarMapa = async (fid, atual) => {
    if (!fid) { $("#erp-mapa").innerHTML = ""; return; }
    let m; try { m = await (await api(`/api/financeiro/erp/${fid}`)).json(); } catch (err) { $("#erp-mapa").innerHTML = `<p class="erro-msg">${esc(err.message)}</p>`; return; }
    const mapa = atual?.mapa || m.mapa, tipo = atual?.tipo || m.tipo, sits = atual?.situacoes || m.situacoes;
    $("#erp-mapa").innerHTML = `<p class="quem">${plural(m.linhas, "linha", "linhas")} na última carga. Confira qual coluna é o quê; vencimento e valor são obrigatórios.</p>
      <label for="erp-tipo">Esta fonte traz<select id="erp-tipo"><option value="receber"${tipo === "receber" ? " selected" : ""}>contas a receber</option><option value="pagar"${tipo === "pagar" ? " selected" : ""}>contas a pagar</option><option value="coluna"${tipo === "coluna" ? " selected" : ""}>as duas (uma coluna diz o tipo)</option></select></label>
      <div class="duas-col">${m.papeis.map((p) => `<label for="erp-p-${p}">${esc(PAPEIS[p] || p)}<select id="erp-p-${p}" data-papel="${p}"><option value="">${m.obrigatorios.includes(p) ? "escolha" : "não usar"}</option>${m.colunas.map((c) => `<option value="${esc(c)}"${mapa[p] === c ? " selected" : ""}>${esc(c)}</option>`).join("")}</select></label>`).join("")}</div>
      ${m.valores_situacao.length ? `<fieldset class="sits-erp"><legend>Quais situações do ERP contam como paga (ou recebida) e como cancelada? O resto fica em aberto.</legend>
        ${m.valores_situacao.map((v, i) => `<div class="sit-erp"><span>${esc(v)}</span><label for="sit-${i}"><span class="sr">${esc(v)} é</span><select id="sit-${i}" data-sitv="${esc(v)}"><option value="">em aberto</option><option value="quitada"${(sits.quitada || []).includes(v) ? " selected" : ""}>paga ou recebida</option><option value="cancelada"${(sits.cancelada || []).includes(v) ? " selected" : ""}>cancelada</option></select></label></div>`).join("")}</fieldset>` : ""}
      <p class="quem">Sem coluna de data do pagamento (o Omie não lista essa data), a conta paga entra no caixa pelo dia do vencimento.</p>
      <button class="btn" id="b-erp">ler as contas do ERP</button>`;
    $("#b-erp").onclick = () => {
      const mp = Object.fromEntries([...document.querySelectorAll("[data-papel]")].filter((s) => s.value).map((s) => [s.dataset.papel, s.value]));
      const st = { quitada: [], cancelada: [] }; document.querySelectorAll("[data-sitv]").forEach((s) => { if (s.value) st[s.value].push(s.dataset.sitv); });
      enviar(() => api("/api/financeiro/config", { method: "PUT", json: { origem: "erp", erp: { fontes: [{ id: Number(fid), tipo: $("#erp-tipo").value, mapa: mp, situacoes: st }] } } }), "Modo ERP ligado: as contas agora vêm do conector.", "resumo");
    };
  };
  $("#erp-fonte").onchange = () => mostrarMapa($("#erp-fonte").value);
  if (erpAtual) mostrarMapa(erpAtual.id, erpAtual);
  document.querySelectorAll("[data-cat]").forEach((b) => (b.onclick = () => { const c = finCfg.categorias.find((x) => x.id === Number(b.dataset.cat));
    enviar(() => api("/api/financeiro/categorias", { method: "POST", json: { id: c.id, nome: c.nome, grupo_dre: c.grupo_dre, ativa: !c.ativa } }), "Categoria guardada."); }));
  $("#f-cat").onsubmit = (ev) => { ev.preventDefault(); enviar(() => api("/api/financeiro/categorias", { method: "POST", json: { nome: $("#cat-nome").value, grupo_dre: $("#cat-grupo").value } }), "Categoria criada."); };
}
