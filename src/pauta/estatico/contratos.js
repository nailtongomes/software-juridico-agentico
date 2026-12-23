/* Contratos de honorários: assinatura, renovação, reajuste e casos sem contrato. */
(function () {
  const { $, $$, avisar, enviar, recarregar, copiar, retomar } = window.Tela;
  const demo = window.PAUTA.demo;

  async function agir(cartao, acao, mais) {
    const botoes = $$("button", cartao);
    botoes.forEach((b) => (b.disabled = true));
    try {
      const r = await enviar("/contrato", {
        id: cartao.dataset.id || "",
        casos: (cartao.dataset.casos || "").split(" ").filter(Boolean),
        acao, ...mais,
      });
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
    if (acao === "copiar") return copiar(b.dataset.texto);
    if (acao === "abrir" || acao === "voltar") {
      const abrir = acao === "abrir";
      $$("form", cartao).forEach((f) => (f.hidden = !abrir || f.dataset.qual !== b.dataset.qual));
      $(".escolhas", cartao).hidden = abrir;
      if (abrir) $("form:not([hidden]) input", cartao).focus();
      return;
    }
    if (acao === "encerrar" && !confirm("Encerrar este contrato? Ele deixa de ser acompanhado.")) return;
    agir(cartao, acao, { data: cartao.dataset.data });
  });

  $$("form").forEach((f) => f.addEventListener("submit", (ev) => {
    ev.preventDefault();
    const dados = Object.fromEntries(new FormData(f));
    if (!Object.values(dados)[0].trim()) return avisar("Preencha antes de enviar.", { erro: true });
    agir(f.closest("article"), f.dataset.acaoForm, dados);
  }));
  retomar();
})();
