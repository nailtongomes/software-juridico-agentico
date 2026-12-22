/* Convite (a pessoa liga a IA dela) e equipe (o sócio convida). */
(function () {
  const { $, $$, avisar, enviar, recarregar, copiar, retomar } = window.Tela;
  const demo = window.PAUTA.demo;

  document.addEventListener("click", (ev) => {
    const b = ev.target.closest("[data-copiar]");
    if (b) copiar(b.dataset.copiar);
  });

  async function com(botao, fazer) {
    botao.disabled = true;
    try { await fazer(); } catch (e) { avisar(e.message, { erro: true }); }
    botao.disabled = false;
  }

  const gerar = $("#gerar");
  if (gerar) gerar.addEventListener("click", () => com(gerar, async () => {
    const r = await enviar("/codigo", {});
    $("#codigo").textContent = r.demo ? "K7MPX-3RHTB" : r.codigo;
    gerar.textContent = "Mostrar outro código";
  }));

  const token = $("#token");
  if (token) token.addEventListener("click", () => {
    if (!window.confirm("O token aparece uma vez só, e este convite se encerra. Continuar?")) return;
    com(token, async () => {
      const r = await enviar("/token", {});
      const v = $("#token-valor");
      v.textContent = r.demo ? "pauta_exemplo" : r.token; v.hidden = false; token.hidden = true;
      if (!r.demo) gerar.hidden = true;
    });
  });

  $$("[data-convidar]").forEach((b) => b.addEventListener("click", () => com(b, async () => {
    const item = b.closest(".item"), id = item.dataset.id;
    const r = await enviar("/convidar", { id });
    if (r.demo) avisar("Demonstração: nenhum convite foi criado.");
    const caixa = $(".convite", item);
    $("[data-whatsapp]", caixa).href = r.demo ? "#" : r.whatsapp;
    $("[data-copiar]", caixa).dataset.copiar = r.demo ? "Convite de demonstração" : r.mensagem;
    caixa.hidden = false; b.hidden = true;
  })));

  $$("[data-tirar]").forEach((b) => b.addEventListener("click", () => {
    if (!window.confirm(`${b.dataset.tirar} deixa de entrar agora, em todos os aparelhos. Continuar?`)) return;
    com(b, async () => {
      const r = await enviar("/tirar", { id: b.closest(".item").dataset.id });
      if (r.demo) return avisar("Demonstração: nada foi salvo.");
      recarregar(r.mensagem);
    });
  }));
  retomar();
})();
