/* Pedidos dos escritórios: responder, juntar e separar. */
(function () {
  const { $, avisar, copiar, enviar, recarregar, retomar } = window.Tela;

  async function fazer(botao, caminho, corpo) {
    botao.disabled = true;
    try {
      const r = await enviar(caminho, corpo);
      if (r.demo) return avisar("Demonstração: nada foi salvo.");
      recarregar(r.mensagem);
    } catch (e) { botao.disabled = false; avisar(e.message, { erro: true }); }
  }

  document.addEventListener("click", (ev) => {
    const b = ev.target.closest("button");
    if (b && b.dataset.copiar) {
      return copiar($("#" + b.dataset.copiar).textContent).then(() => avisar("Copiado."));
    }
    if (!b || !b.closest("article")) return;
    const padrao = b.closest("[data-padrao]");
    if (padrao) {
      const campo = $("input", padrao), escolhida = $("select", padrao)?.selectedOptions[0];
      const daLista = "sai" in b.dataset, tirar = daLista && !("volta" in escolhida.dataset);
      const item = daLista ? escolhida.value : campo.value.trim();
      if (!item) { campo.focus(); return avisar("Escreva a opção.", { erro: true }); }
      return fazer(b, "/padrao", { lista: padrao.dataset.padrao, item, tirar });
    }
    const cartao = b.closest("article"), id = cartao.dataset.id;
    if (b.dataset.andamento) {
      const f = $("form", cartao);
      const resposta = f.resposta.value.trim();
      if (b.dataset.andamento === "nao_vou" && !resposta) { f.resposta.focus(); return avisar("Diga por quê: quem pediu vai ler.", { erro: true }); }
      return fazer(b, "/responder", { id, andamento: b.dataset.andamento, resposta, na_versao: f.na_versao.value });
    }
    if ("juntar" in b.dataset) {
      const fica = $("select", cartao).value;
      return fica ? fazer(b, "/juntar", { fica, saem: [id] }) : avisar("Escolha o pedido.", { erro: true });
    }
    if (b.dataset.separar) fazer(b, "/separar", { id: b.dataset.separar });
  });
  retomar();
})();
