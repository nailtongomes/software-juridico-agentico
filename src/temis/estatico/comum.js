/* Comum às telas: enviar, avisar e desfazer. */
window.Tela = (function () {
  const P = window.TEMIS;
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

  async function enviar(caminho, corpo) {
    if (P.demo) return { demo: true };
    let r;
    try {
      r = await fetch(P.base + caminho, {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(corpo),
      });
    } catch { throw new Error("Sem internet. Nada foi salvo; tente de novo."); }
    const dados = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(typeof dados.mensagem === "string" ? dados.mensagem : "Não foi possível salvar. Tente de novo.");
    return dados;
  }

  // formulário com arquivo: usado no trabalho e no que chegou
  async function subir(form, caminho) {
    if (P.demo) return avisar("Demonstração: nada foi enviado.");
    const botao = $("[type=submit]", form), texto = botao.textContent;
    botao.disabled = true; botao.textContent = "Enviando…";
    try {
      const r = await fetch(P.base + caminho, { method: "POST", body: new FormData(form), headers: { Accept: "application/json" } })
        .catch(() => { throw new Error("Sem internet. Nada foi enviado; tente de novo."); });
      const d = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error(typeof d.mensagem === "string" ? d.mensagem : "Não foi possível enviar. Tente de novo.");
      if (d.ir) { location.href = d.ir; return; }
      sessionStorage.setItem("temis-alertas", JSON.stringify(d.alertas || []));
      recarregar(d.mensagem);
    } catch (e) {
      botao.disabled = false; botao.textContent = texto;
      avisar(e.message, { erro: true });
    }
  }

  function recarregar(texto, desfazer) {
    sessionStorage.setItem("temis-aviso", JSON.stringify({ texto, desfazer: desfazer || null }));
    sessionStorage.setItem("temis-rolagem", String(window.scrollY));
    location.reload();
  }

  async function copiar(texto) {
    try { await navigator.clipboard.writeText(texto); } catch {
      const t = document.createElement("textarea"); t.value = texto;
      document.body.appendChild(t); t.select(); document.execCommand("copy"); t.remove();
    }
    avisar("Copiado. Agora é só colar na conversa.");
  }

  // chamada no fim de cada tela, para mostrar o resultado da última ação
  function retomar() {
    const guardado = sessionStorage.getItem("temis-aviso");
    if (guardado) { const g = JSON.parse(guardado); avisar(g.texto, { desfazer: g.desfazer }); sessionStorage.removeItem("temis-aviso"); }
    const rol = sessionStorage.getItem("temis-rolagem");
    if (rol) { window.scrollTo(0, Number(rol)); sessionStorage.removeItem("temis-rolagem"); }
  }
  // mudança grande e "entraram no seu nome": aparecem na lista e em "Para decidir"
  document.addEventListener("click", async (ev) => {
    const b = ev.target.closest("[data-cuidado]");
    if (!b || (b.dataset.certeza && !window.confirm(b.dataset.certeza))) return;
    const cartao = b.closest("article"), botoes = $$("button", cartao);
    botoes.forEach((x) => (x.disabled = true));
    try {
      const r = await enviar("/pendencias", { id: cartao.dataset.id, resposta: b.dataset.cuidado });
      if (r.demo) { cartao.remove(); return avisar("Demonstração: nada foi salvo."); }
      recarregar(r.mensagem);
    } catch (e) { botoes.forEach((x) => (x.disabled = false)); avisar(e.message, { erro: true }); }
  });
  if (P.demo) document.addEventListener("click", (ev) => {
    if (ev.target.closest("a[download]")) { ev.preventDefault(); avisar("Demonstração: aqui o arquivo seria baixado."); }
  });
  return { $, $$, avisar, enviar, subir, recarregar, copiar, retomar };
})();
