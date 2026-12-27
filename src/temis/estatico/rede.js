/* Rede de advogados: publicar o perfil, escrever e responder. Serve também ao link, sem conta. */
(function () {
  const { $, $$, avisar, enviar, recarregar, copiar, retomar } = window.Tela;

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

  $$("[data-rede]").forEach((b) => b.addEventListener("click", () => {
    if (b.dataset.certeza && !window.confirm(b.dataset.certeza)) return;
    const tipo = b.closest("[data-tipo]").dataset.tipo;
    com(b, async () => recarregar((await enviar("/perfil", { campos: { tipo, [b.dataset.rede]: true } })).mensagem));
  }));

  $$("form[data-mensagem]").forEach((f) => aoEnviar(f, async () => {
    const texto = f.texto.value;
    const r = await enviar("/mensagem", { campos: { [f.dataset.mensagem]: f.dataset.valor, texto, confirmar: true } });
    limpar(f); recarregar(r.mensagem);
  }));
  $$("[data-bloquear]").forEach((b) => b.addEventListener("click", () => {
    if (!window.confirm("Esta pessoa não vai mais conseguir escrever ao escritório pela rede. Continuar?")) return;
    com(b, async () => recarregar((await enviar("/mensagem", { campos: { bloquear: b.dataset.bloquear } })).mensagem));
  }));
  // o texto foi: não pode voltar como rascunho
  function limpar(f) { f.texto.value = ""; f.texto.dispatchEvent(new Event("input", { bubbles: true })); }

  const fora = $("#de-fora");
  if (fora) aoEnviar(fora, async () => {
    const r = await enviar("", { nome: fora.nome.value, contato: fora.contato.value, texto: fora.texto.value, site: fora.site.value });
    limpar(fora); fora.hidden = true;
    const p = $("#foi"); p.textContent = r.mensagem; p.hidden = false; p.scrollIntoView({ block: "center" });
  });

  document.addEventListener("click", (ev) => {
    const b = ev.target.closest("[data-copiar]");
    if (b) copiar(b.dataset.copiar);
  });
  retomar();
})();
