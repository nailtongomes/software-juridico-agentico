/* Para decidir: responder uma pergunta e pedir algo a quem faz o Prumo. */
(function () {
  const { $, $$, avisar, enviar, recarregar, retomar } = window.Tela;
  const demo = window.PRUMO.demo;

  async function responder(cartao, resposta) {
    const botoes = $$("button", cartao);
    botoes.forEach((b) => (b.disabled = true));
    try {
      const r = await enviar("/pendencias", { id: cartao.dataset.id, resposta });
      if (demo) { cartao.remove(); avisar("Demonstração: nada foi salvo."); return; }
      recarregar(r.mensagem);
    } catch (e) { botoes.forEach((b) => (b.disabled = false)); avisar(e.message, { erro: true }); }
  }

  $$("article").forEach((cartao) => {
    const f = $("form", cartao);
    const abrir = (sim) => { f.hidden = !sim; $(".escolhas", cartao).hidden = sim; if (sim) f.resposta.focus(); };
    $$("[data-resposta]", cartao).forEach((b) => b.addEventListener("click", () => responder(cartao, b.dataset.resposta)));
    const outro = $("[data-outro]", cartao);
    if (outro) outro.addEventListener("change", () => outro.value && responder(cartao, outro.value));
    if (!f) return;
    $("[data-abrir]", cartao).addEventListener("click", () => abrir(true));
    $("[data-voltar]", cartao).addEventListener("click", () => abrir(false));
    f.addEventListener("submit", (ev) => { ev.preventDefault(); responder(cartao, f.resposta.value.trim()); });
  });

  // o pedido a quem faz o Prumo: primeiro o texto exato, depois o ok
  $$("[data-pedido]").forEach((b) => b.addEventListener("click", async () => {
    if (demo) return avisar("Demonstração: nada foi enviado.");
    const cartao = b.closest("article");
    b.disabled = true;
    try {
      const r = await enviar("/pendencias", { id: cartao.dataset.id, resposta: b.dataset.pedido });
      if (!r.link) return recarregar(r.mensagem);
      const a = document.createElement("a");
      a.className = "botao forte"; a.href = r.link; a.target = "_blank"; a.rel = "noopener noreferrer";
      a.textContent = "Abrir no GitHub e tocar em “Create”";
      b.replaceWith(a);
    } catch (e) { b.disabled = false; avisar(e.message, { erro: true }); }
  }));
  const pedido = $("#pedido");
  if (pedido) pedido.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    if (demo) return avisar("Demonstração: nada foi enviado.");
    try {
      await enviar("/pedir", { tipo: pedido.tipo.value, texto: pedido.texto.value });
      recarregar("Confira o texto e toque em Enviar.");
    } catch (e) { avisar(e.message, { erro: true }); }
  });
  retomar();
})();
