/* Escritórios de quem hospeda: criar, refazer o convite e mudar o plano. */
(function () {
  const { $, avisar, enviar, recarregar, copiar, retomar } = window.Tela;
  const DEMO = "Demonstração: nada foi salvo.";

  function mostrar(r) {
    $("#pronto").hidden = false;
    $("#pronto-titulo").textContent = r.mensagem;
    $("#convite").value = r.recado;
    $("#pronto").scrollIntoView({ block: "center" });
  }

  async function fazer(botao, caminho, corpo, depois) {
    botao.disabled = true;
    try {
      const r = await enviar(caminho, corpo);
      if (r.demo) avisar(DEMO); else depois(r);
    } catch (e) { avisar(e.message, { erro: true }); }
    botao.disabled = false;
  }

  $("#novo").addEventListener("submit", (ev) => {
    ev.preventDefault();
    const f = ev.target;
    // a página não recarrega: o convite só aparece agora
    fazer($("button", f), "/escritorios", Object.fromEntries(new FormData(f)), (r) => { f.reset(); $("#quantos").hidden = true; mostrar(r); });
  });

  $("#copiar").addEventListener("click", () => copiar($("#convite").value));

  document.addEventListener("click", async (ev) => {
    const b = ev.target.closest("button"), espera = b && b.closest("[data-espera]");
    if (espera) {
      const id = espera.dataset.espera;
      if ("liberar" in b.dataset) fazer(b, "/liberar", { id }, (r) => { espera.remove(); mostrar(r); });
      if ("tirar" in b.dataset && await window.PrumoDialogo.confirmar("Os dados desta pessoa são apagados da lista. Continuar?")) fazer(b, "/tirar-da-espera", { id }, (r) => recarregar(r.mensagem));
      return;
    }
    const cartao = b && b.closest("[data-codigo]");
    if (!cartao) return;
    const codigo = cartao.dataset.codigo;
    if ("convite" in b.dataset) fazer(b, "/convite", { codigo }, mostrar);
    if ("plano" in b.dataset) fazer(b, "/plano", { codigo, plano: $("select", cartao).value }, (r) => recarregar(r.mensagem));
    if ("suspender" in b.dataset) fazer(b, "/suspender", { codigo, motivo: $("[name=motivo]", cartao).value }, (r) => recarregar(r.mensagem));
    if ("reativar" in b.dataset) fazer(b, "/reativar", { codigo }, (r) => recarregar(r.mensagem));
  });
  retomar();
})();
