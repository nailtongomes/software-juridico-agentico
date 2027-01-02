/* Arrumar: a pessoa decide sobre cadastros repetidos e propostas da IA. */
(function () {
  const { avisar, enviar, recarregar, retomar } = window.Tela;
  const demo = () => window.PRUMO.demo && (avisar("Demonstração: nada foi salvo."), true);

  async function com(botao, fazer) {
    if (demo()) return;
    botao.disabled = true;
    try { await fazer(); } catch (e) { avisar(e.message, { erro: true }); }
    botao.disabled = false;
  }

  const volta = (id) => [["/desfazer", { id }]];

  async function juntar(pares) {
    const p = await enviar("/propor", { pares });
    const linhas = p.juntar.map((x) => `Fica “${x.fica}”. O outro sai, e tudo que era dele passa para este.`
      + x.diferentes.map((y) => `\n${y.campo} diferente (“${y.nota}”): vai para as observações.`).join(""));
    if (!p.juntar.length) {
      await enviar("/descartar", { id: p.id });
      throw new Error(p.fora.map((x) => `${x.motivo} ${x.como}`).join(" "));
    }
    const fora = p.fora.map((x) => `Não dá para juntar “${x.titulo}”: ${x.motivo}`);
    if (!await window.PrumoDialogo.confirmar([...linhas, ...fora, "Dá para desfazer. Continuar?"].join("\n\n"))) {
      return enviar("/descartar", { id: p.id });
    }
    const r = await enviar("/fazer", { id: p.id });
    recarregar(r.mensagem, volta(p.id));
  }

  document.addEventListener("click", (ev) => {
    const b = ev.target.closest("button");
    if (!b) return;
    const lista = b.closest("[data-lista]");
    if (lista) return com(b, async () => {
      if (b.dataset.retirar) return recarregar((await enviar("/retirar", { id: b.dataset.retirar })).mensagem);
      const campo = lista.querySelector("input"), termo = campo.value.trim();
      if (!termo) { campo.focus(); throw new Error("Escreva a opção."); }
      recarregar((await enviar("/acrescentar", { lista: lista.dataset.lista, termo })).mensagem);
    });
    const item = b.closest("[data-arrumacao], [data-pares]");
    if (!item) return;
    const id = item.dataset.arrumacao;
    if (b.dataset.acao) return com(b, async () => {
      const r = await enviar("/" + b.dataset.acao, { id });
      recarregar(r.mensagem, b.dataset.acao === "fazer" ? volta(id) : null);
    });
    if ("juntar" in b.dataset) return com(b, () => juntar(JSON.parse(item.dataset.pares)));
    if ("diferentes" in b.dataset) return com(b, async () => {
      recarregar((await enviar("/diferentes", { pares: JSON.parse(item.dataset.entre) })).mensagem);
    });
  });

  retomar();
})();
