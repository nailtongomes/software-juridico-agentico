/* Para você: responder pedidos, concluir tarefas, confirmar passagens. */
(function () {
  const { $, $$, avisar, enviar, recarregar, copiar, retomar } = window.Tela;
  const demo = window.PAUTA.demo;

  async function agir(cartao, caminho, corpo, texto, desfazer) {
    const botoes = $$("button", cartao);
    botoes.forEach((b) => (b.disabled = true));
    try {
      await enviar(caminho, corpo);
      if (demo) { cartao.remove(); avisar(texto + " (demonstração: nada foi salvo)"); return; }
      recarregar(texto, desfazer);
    } catch (e) {
      botoes.forEach((b) => (b.disabled = false));
      avisar(e.message, { erro: true });
    }
  }

  document.addEventListener("click", (ev) => {
    const b = ev.target.closest("[data-acao]");
    if (!b) return;
    const cartao = b.closest("[data-id]") || document.body;
    const id = cartao.dataset.id, acao = b.dataset.acao;
    if (acao === "copiar") return copiar(b.dataset.texto);
    if (acao === "visto") return agir(b.closest("section"), "/visto", { ate: Number(b.dataset.ate) }, "Novidades marcadas como vistas.");
    if (acao === "aceito") return agir(cartao, "/responder", { id, situacao: "aceito" }, "Avisamos que você vai fazer.");
    if (acao === "feito") return agir(cartao, "/tarefa", { id, feito: true }, "Tarefa concluída.", [["/tarefa", { id, feito: false }]]);
    if (acao === "certo") return agir(cartao, "/conferir", { id, certo: true }, "Conferido.");
    if (acao === "confirmar") return agir(cartao, "/passagem", { id, confirmar: true }, "Pronto, foi passado para " + cartao.dataset.para + ".");
    if (acao === "cancelar") return agir(cartao, "/passagem", { id, confirmar: false }, "Passagem cancelada. Continua com você.");
    if (acao === "abrir") {
      const form = $("form", cartao);
      form.dataset.situacao = b.dataset.situacao;
      $("label", form).firstChild.textContent = b.dataset.pergunta;
      $("textarea", form).placeholder = b.dataset.exemplo;
      form.hidden = false; $(".escolhas", cartao).hidden = true;
      $("textarea", form).focus();
    }
    if (acao === "voltar") { $("form", cartao).hidden = true; $(".escolhas", cartao).hidden = false; }
  });

  $$("form").forEach((f) => f.addEventListener("submit", (ev) => {
    ev.preventDefault();
    const cartao = f.closest("[data-id]"), resposta = $("textarea", f).value.trim();
    if (!resposta) { avisar("Escreva uma frase antes de enviar.", { erro: true }); return; }
    if (f.dataset.situacao === "errado") return agir(cartao, "/conferir", { id: cartao.dataset.id, certo: false, motivo: resposta }, "Devolvido para " + cartao.dataset.de + ".");
    agir(cartao, "/responder", { id: cartao.dataset.id, situacao: f.dataset.situacao, resposta }, "Resposta enviada para " + cartao.dataset.de + ".");
  }));
  retomar();
})();
