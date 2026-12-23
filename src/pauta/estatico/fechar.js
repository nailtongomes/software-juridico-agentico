/* Fechar o dia: já fiz, fica para o próximo dia útil ou travou. */
(function () {
  const { $, $$, avisar, enviar, recarregar, retomar } = window.Tela;
  const demo = window.PAUTA.demo;

  async function responder(cartao, resposta, motivo) {
    const botoes = $$("button", cartao);
    botoes.forEach((b) => (b.disabled = true));
    try {
      const r = await enviar("/fechar", { id: cartao.dataset.id, resposta, motivo: motivo || "" });
      if (demo) { cartao.remove(); avisar("Demonstração: nada foi salvo."); return; }
      recarregar(r.mensagem);
    } catch (e) {
      botoes.forEach((b) => (b.disabled = false));
      avisar(e.message, { erro: true });
    }
  }

  document.addEventListener("click", (ev) => {
    const b = ev.target.closest("[data-acao]");
    if (!b) return;
    const cartao = b.closest("article"), acao = b.dataset.acao;
    if (acao === "abrir" || acao === "voltar") {
      const abrir = acao === "abrir";
      $("form", cartao).hidden = !abrir; $(".escolhas", cartao).hidden = abrir;
      if (abrir) $("form textarea", cartao).focus();
      return;
    }
    responder(cartao, acao);
  });

  $$("form").forEach((f) => f.addEventListener("submit", (ev) => {
    ev.preventDefault();
    const motivo = f.motivo.value.trim();
    if (!motivo) return avisar("Diga o que está travando, em uma frase.", { erro: true });
    responder(f.closest("article"), "travou", motivo);
  }));
  retomar();
})();
