/* Comum às telas: enviar, avisar e desfazer. */
window.Tela = (function () {
  const P = window.PRUMO;
  // O escritório-modelo pode abrir na mesma aba que um escritório real.
  const modelo = location.pathname.match(/^\/demonstracao\/([^/]+)/);
  const chaveAba = (nome) => modelo ? "modelo-" + modelo[1] + "-" + nome : nome;
  const $ = (s, el) => (el || document).querySelector(s);
  const $$ = (s, el) => Array.from((el || document).querySelectorAll(s));
  const aviso = $("#aviso");
  let relogio;

  // `desfazer`: lista de [caminho, corpo] que devolve tudo a como estava
  function avisar(texto, { erro = false, desfazer = null } = {}) {
    aviso.textContent = texto;
    aviso.className = "aviso" + (erro ? " erro" : "");
    if (desfazer) {
      const b = document.createElement("button");
      b.type = "button"; b.id = "desfazer"; b.textContent = "Desfazer";
      b.addEventListener("click", async () => {
        b.disabled = true;
        try {
          for (const [caminho, corpo] of desfazer) await enviar(caminho, corpo);
          recarregar("Pronto, voltou como estava.");
        } catch (e) { avisar(e.message, { erro: true }); }
      });
      aviso.appendChild(b);
    }
    aviso.style.display = "flex";
    clearTimeout(relogio);
    relogio = setTimeout(() => (aviso.style.display = "none"), Math.max(desfazer || erro ? 9000 : 4000, texto.length * 80)); // dá tempo de ler
  }

  // A resposta pode se perder depois de o servidor gravar. O mesmo número vai em cada tentativa, e o
  // servidor não faz duas vezes. Só diz "nada foi enviado" quando nem saiu daqui.
  const NAO_SEI = "A conexão caiu, e não consegui confirmar se deu certo. Recarregue a página e confira antes de repetir.";
  async function mandar(url, opcoes) {
    if (navigator.onLine === false) throw new Error("Sem internet. Nada foi enviado; tente de novo.");
    const numero = Array.from(crypto.getRandomValues(new Uint8Array(16)), (b) => b.toString(16).padStart(2, "0")).join("");
    const headers = { Accept: "application/json", ...opcoes.headers, "X-Pedido": numero };
    for (const pausa of [1000, 3000, 6000, 0]) {
      const r = await fetch(url, { method: "POST", ...opcoes, headers }).catch(() => null);
      const caiu = !r || (r.status >= 502 && r.status <= 530);  // 520 a 530: Cloudflare
      if (!caiu) return r;
      if (!pausa) {
        if (r && (r.headers.get("content-type") || "").includes("json")) return r;  // o Prumo explica
        throw new Error(NAO_SEI);
      }
      avisar("Conexão fraca. Tentando de novo…");
      await new Promise((ok) => setTimeout(ok, pausa));
    }
  }

  async function enviar(caminho, corpo) {
    if (P.demo) return { demo: true };
    const r = await mandar(P.base + caminho, { headers: { "Content-Type": "application/json" }, body: JSON.stringify(corpo) });
    const dados = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(typeof dados.mensagem === "string" ? dados.mensagem : "Não foi possível salvar. Tente de novo.");
    esquecer(Object.values(corpo || {}));
    return dados;
  }

  // Levar trabalho a outra IA: o recado também fica à vista, para quem não conseguir copiar.
  $$("[data-fora]").forEach((b) => b.addEventListener("click", async () => {
    b.disabled = true;
    try {
      const r = await enviar("/fora", {}), p = $("#recado-fora");
      if (r.demo) avisar("Demonstração: aqui viria o recado para colar na outra IA.");
      else { p.textContent = [r.recado, ...(r.ficam || [])].join("\n\n"); p.hidden = false; await copiar(r.recado); }
    } catch (e) { avisar(e.message, { erro: true }); }
    b.disabled = false;
  }));

  // O que se digitou sobrevive a recarregar a página. Fica só nesta aba, some ao enviar ou em um
  // dia, e só onde a tela marcou `data-rascunho`: caso sigiloso não é marcado.
  const RASCUNHO = chaveAba("prumo-rascunho:"), DIA = 86400000;
  const nomeDe = (t) => RASCUNHO + ((t.closest("[data-id]") || { dataset: {} }).dataset.id || "tela") + ":" + (t.name || "texto");
  const rascunhos = () => Object.keys(sessionStorage).filter((k) => k.startsWith(RASCUNHO));
  const lerRascunho = (k) => { try { return JSON.parse(sessionStorage.getItem(k)) || {}; } catch { return {}; } };
  function esquecer(enviados) {
    const foram = enviados.filter((x) => typeof x === "string").map((x) => x.trim());
    rascunhos().forEach((k) => { if (foram.includes((lerRascunho(k).texto || "").trim())) sessionStorage.removeItem(k); });
  }
  document.addEventListener("input", (ev) => {
    const t = ev.target;
    if (modelo || P.demo || t.tagName !== "TEXTAREA" || !t.closest("[data-rascunho]")) return;
    try {
      if (t.value.trim()) sessionStorage.setItem(nomeDe(t), JSON.stringify({ texto: t.value, quando: Date.now() }));
      else sessionStorage.removeItem(nomeDe(t));
    } catch { /* aba sem lugar para guardar: segue sem rascunho */ }
  });
  function devolver() {
    rascunhos().forEach((k) => { if (!(Date.now() - lerRascunho(k).quando < DIA)) sessionStorage.removeItem(k); });
    const voltou = $$("[data-rascunho] textarea, textarea[data-rascunho]").filter((t) => {
      const { texto } = lerRascunho(nomeDe(t));
      if (!texto || t.value !== t.defaultValue || t.value === texto) return false;
      t.value = texto;
      return true;
    });
    if (voltou.length && aviso.style.display !== "flex") avisar("O que você estava escrevendo continua aqui: toque no mesmo botão.");
  }

  // formulário com arquivo: usado no trabalho e no que chegou
  async function subir(form, caminho) {
    if (P.demo) return avisar("Demonstração: nada foi enviado.");
    const botao = $("[type=submit]", form), texto = botao.textContent;
    botao.disabled = true; botao.textContent = "Enviando…";
    try {
      const corpo = new FormData(form), r = await mandar(P.base + caminho, { body: corpo });
      const d = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error(typeof d.mensagem === "string" ? d.mensagem : "Não foi possível enviar. Tente de novo.");
      esquecer([...corpo.values()]);
      if (d.ir) { location.href = d.ir; return; }
      levarAlertas(d.alertas);
      recarregar(d.mensagem);
    } catch (e) {
      botao.disabled = false; botao.textContent = texto;
      avisar(e.message, { erro: true });
    }
  }

  // O alerta atravessa a troca de página e fica à vista até a pessoa sair: aviso que some não avisa.
  const levarAlertas = (lista) => sessionStorage.setItem(chaveAba("prumo-alertas"), JSON.stringify(lista || []));
  function mostrarAlertas() {
    JSON.parse(sessionStorage.getItem(chaveAba("prumo-alertas")) || "[]").forEach((a) => {
      const p = document.createElement("p"); p.className = "atencao"; p.textContent = "Atenção: " + a; $("main").prepend(p);
    });
    sessionStorage.removeItem(chaveAba("prumo-alertas"));
  }

  function recarregar(texto, desfazer) {
    sessionStorage.setItem(chaveAba("prumo-aviso"), JSON.stringify({ texto, desfazer: desfazer || null }));
    sessionStorage.setItem(chaveAba("prumo-rolagem"), String(window.scrollY));
    location.reload();
  }

  function pedidoIA(texto, botao) {
    const exemplo = modelo || P.demo;
    const contexto = exemplo ? "Demonstração do MCP do Prumo. Use apenas como exemplo, sem acessar dados reais." :
      "Use o MCP do Prumo em " + location.origin + "/mcp com minha conexão autorizada. Se faltar acesso, peça que eu conecte o Prumo antes de agir.";
    copiar(contexto + "\n\n" + texto, "Copiado. Abra sua IA e cole o pedido.");
    if (!botao.parentElement.querySelector(".destinos-ia")) {
      const links = document.createElement("div");
      links.className = "destinos-ia";
      links.append("Abrir sem enviar dados ");
      for (const [nome, url] of [["ChatGPT","https://chatgpt.com/"],["Claude","https://claude.ai/"],["Gemini","https://gemini.google.com/"],["DeepSeek","https://chat.deepseek.com/"],["Grok","https://grok.com/"]]) {
        const a = document.createElement("a");
        a.href = url; a.rel = "noopener noreferrer"; a.target = "_blank"; a.textContent = "↗ " + nome;
        links.append(a);
      }
      botao.after(links);
    }
  }
  async function copiar(texto, dizer = "Copiado. Agora é só colar na conversa.") {
    try { await navigator.clipboard.writeText(texto); } catch {
      const t = document.createElement("textarea"); t.value = texto;
      document.body.appendChild(t); t.select(); document.execCommand("copy"); t.remove();
    }
    avisar(dizer);
  }

  // chamada no fim de cada tela, para mostrar o resultado da última ação
  function retomar() {
    const guardado = sessionStorage.getItem(chaveAba("prumo-aviso"));
    if (guardado) { const g = JSON.parse(guardado); avisar(g.texto, { desfazer: g.desfazer }); sessionStorage.removeItem(chaveAba("prumo-aviso")); }
    const rol = sessionStorage.getItem(chaveAba("prumo-rolagem"));
    if (rol) { window.scrollTo(0, Number(rol)); sessionStorage.removeItem(chaveAba("prumo-rolagem")); }
    devolver();
  }
  // mudança grande e "entraram no seu nome": aparecem na lista e em "Para decidir"
  document.addEventListener("click", async (ev) => {
    const b = ev.target.closest("[data-cuidado]");
    if (!b || (b.dataset.certeza && !await window.PrumoDialogo.confirmar(b.dataset.certeza))) return;
    const cartao = b.closest("article"), botoes = $$("button", cartao);
    botoes.forEach((x) => (x.disabled = true));
    try {
      const r = await enviar("/pendencias", { id: cartao.dataset.id, resposta: b.dataset.cuidado });
      if (r.demo) { cartao.remove(); return avisar("Demonstração: nada foi salvo."); }
      recarregar(r.mensagem);
    } catch (e) { botoes.forEach((x) => (x.disabled = false)); avisar(e.message, { erro: true }); }
  });
  document.addEventListener("click", (ev) => {
    const b = ev.target.closest("[data-comando]");
    if (b) pedidoIA(b.dataset.comando, b);
  });
  if (P.demo) document.addEventListener("click", (ev) => {
    if (ev.target.closest("a[download]")) { ev.preventDefault(); avisar("Demonstração: aqui o arquivo seria baixado."); }
  });
  return { pedidoIA, chaveAba, levarAlertas, mostrarAlertas, $, $$, avisar, enviar, mandar, subir, recarregar, copiar, retomar };
})();
