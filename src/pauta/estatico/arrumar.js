/* Arrumar: a pessoa decide sobre cadastros repetidos, propostas da IA e scripts. */
(function () {
  const { $, avisar, enviar, recarregar, retomar } = window.Tela;
  const demo = () => window.PAUTA.demo && (avisar("Demonstração: nada foi salvo."), true);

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
    if (!window.confirm([...linhas, ...fora, "Dá para desfazer. Continuar?"].join("\n\n"))) {
      return enviar("/descartar", { id: p.id });
    }
    const r = await enviar("/fazer", { id: p.id });
    recarregar(r.mensagem, volta(p.id));
  }

  document.addEventListener("click", (ev) => {
    const b = ev.target.closest("button");
    if (!b) return;
    const item = b.closest("[data-arrumacao], [data-pares], [data-script]");
    if (!item) return;
    const { arrumacao: id, script: nome } = item.dataset;
    if (b.dataset.acao) return com(b, async () => {
      const r = await enviar("/" + b.dataset.acao, { id });
      recarregar(r.mensagem, b.dataset.acao === "fazer" ? volta(id) : null);
    });
    if ("juntar" in b.dataset) return com(b, () => juntar(JSON.parse(item.dataset.pares)));
    if ("diferentes" in b.dataset) return com(b, async () => {
      recarregar((await enviar("/diferentes", { pares: JSON.parse(item.dataset.entre) })).mensagem);
    });
    if ("aprovar" in b.dataset) {
      if (!window.confirm("Este script passa a rodar no computador de quem usar, na equipe toda. Continuar?")) return;
      return com(b, async () => recarregar((await enviar("/aprovar", { nome, versao: Number(b.dataset.aprovar) })).mensagem));
    }
    if ("aposentar" in b.dataset) {
      if (!window.confirm("Ninguém mais vai ver este script. Continuar?")) return;
      return com(b, async () => recarregar((await enviar("/aposentar", { nome })).mensagem));
    }
  });

  retomar();
  const form = $("#guardar");
  if (!form) return;  // quem não usa scripts
  form.arquivo.addEventListener("change", () => {
    $(".soltar span", form).textContent = form.arquivo.files[0] ? form.arquivo.files[0].name : "Escolher o arquivo .py";
  });
  form.addEventListener("submit", (ev) => {
    ev.preventDefault();
    com($("[type=submit]", form), async () => {
      const arquivo = form.arquivo.files[0];
      const nome = arquivo.name.replace(/\.py$/i, "").normalize("NFD").replace(/[\u0300-\u036f]/g, "")
        .toLowerCase().replace(/[^a-z0-9]+/g, "_").replace(/^[_0-9]+|_+$/g, "").slice(0, 40);
      const r = await enviar("/guardar", { nome, codigo: await arquivo.text(), para_que: form.para_que.value });
      recarregar(`${r.mensagem} Peça à sua IA para rodar uma vez.`);
    });
  });
})();
