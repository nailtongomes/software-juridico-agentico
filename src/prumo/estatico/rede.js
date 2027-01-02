/* Rede de advogados: publicar o perfil, renovar e tirar do ar. */
(function () {
  const { $, $$, avisar, enviar, recarregar, copiar } = window.Tela;

  async function com(botao, fazer) {
    botao.disabled = true;
    try { await fazer(); } catch (e) { avisar(e.message, { erro: true }); }
    botao.disabled = false;
  }
  const aoEnviar = (form, fazer) => form.addEventListener("submit", (ev) => {
    ev.preventDefault(); com($("[type=submit]", form), fazer);
  });

  $$("form[data-perfil]").forEach((f) => aoEnviar(f, async () => {
    const outros = f.outros.value.split(";").map((x) => x.trim()).filter(Boolean);
    const servicos = [...$$("[name=servicos]:checked", f).map((x) => x.value), ...outros];
    if (!servicos.length) throw new Error("Marque pelo menos um serviço.");
    if (!f.cidades.value.trim() && !f.virtual.checked) throw new Error("Diga em quais cidades, ou marque que faz por vídeo.");
    const campos = {
      tipo: f.tipo ? f.tipo.value : f.dataset.perfil, servicos, virtual: f.virtual.checked, confirmar: true,
      nome: f.nome.value, oab: f.oab.value, cidades: f.cidades.value, contato: f.contato.value, apresentacao: f.apresentacao.value,
    };
    recarregar((await enviar("/perfil", { campos })).mensagem);
  }));

  $$("[data-rede]").forEach((b) => b.addEventListener("click", async () => {
    if (b.dataset.certeza && !await window.PrumoDialogo.confirmar(b.dataset.certeza)) return;
    const tipo = b.closest("[data-tipo]").dataset.tipo;
    com(b, async () => recarregar((await enviar("/perfil", { campos: { tipo, [b.dataset.rede]: true } })).mensagem));
  }));

  document.addEventListener("click", (ev) => {
    const b = ev.target.closest("[data-copiar]");
    if (b) copiar(b.dataset.copiar);
  });
})();
