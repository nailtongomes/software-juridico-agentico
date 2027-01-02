/* Listas fixas, manter aberto no aparelho e cancelar os links. */
(function () {
  const { avisar, enviar, recarregar } = window.Tela;
  const P = window.PRUMO;
  document.addEventListener("click", async (ev) => {
    const b = ev.target.closest("[data-painel]");
    if (!b) return;
    const oque = b.dataset.painel;
    if (oque === "cancelar" && !await window.PrumoDialogo.confirmar("Cancelar os seus links? Esta página também deixa de abrir.")) return;
    if (P.demo) return avisar("Demonstração: nada foi salvo.");
    b.disabled = true;
    try {
      if (oque === "cancelar") {
        const r = await enviar("/cancelar", {});
        document.querySelector("main").textContent = r.mensagem + " Para abrir de novo, peça um link à sua IA.";
        return window.scrollTo(0, 0);
      }
      if (oque === "manter" || oque === "sair") {
        const r = await enviar("/" + oque, {});
        if (oque === "manter") {
          sessionStorage.setItem(window.Tela.chaveAba("prumo-aviso"), JSON.stringify({ texto: r.mensagem }));
          return location.replace(r.ir);
        }
        document.querySelector("main").textContent = r.mensagem + " Para abrir de novo, peça um link à sua IA.";
        return window.scrollTo(0, 0);
      }
      const r = await enviar("/painel", { mudar: oque === "tirar" ? { tirar: b.dataset.nome } : { fixar: P.filtro } });
      if (oque === "tirar") return recarregar(r.mensagem);
      sessionStorage.setItem(window.Tela.chaveAba("prumo-aviso"), JSON.stringify({ texto: r.mensagem }));
      location.href = P.painel;
    } catch (e) { b.disabled = false; avisar(e.message, { erro: true }); }
  });
})();
