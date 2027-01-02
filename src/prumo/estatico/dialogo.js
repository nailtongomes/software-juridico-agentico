/* O conteúdo vem de nomes e textos do escritório. Sempre como texto simples. */
(() => {
  function abrir(
    mensagem,
    {
      titulo = "Confirmar ação",
      acao = "Confirmar",
      valor,
      aviso = false,
    } = {},
  ) {
    const anterior = document.activeElement;
    const caixa = document.createElement("dialog");
    caixa.className = "prumo-dialogo";
    caixa.setAttribute("aria-labelledby", "pd-titulo");
    caixa.setAttribute("aria-describedby", "pd-texto");
    caixa.innerHTML = `<form method="dialog">
      <h2 id="pd-titulo"></h2><p id="pd-texto"></p>
      <div><button value="cancelar" formnovalidate>Cancelar</button>
      <button value="ok" data-aceitar></button></div></form>`;
    caixa.querySelector("h2").textContent = titulo;
    caixa.querySelector("p").textContent = mensagem;
    const [cancelar, aceitar] = caixa.querySelectorAll("button");
    cancelar.hidden = aviso;
    aceitar.textContent = acao;
    let campo;
    if (valor !== undefined) {
      campo = document.createElement("textarea");
      campo.setAttribute("aria-labelledby", "pd-texto");
      campo.rows = 3;
      campo.required = true;
      campo.value = valor;
      caixa.querySelector("div").before(campo);
      campo.oninput = () => campo.setCustomValidity("");
      caixa.querySelector("form").onsubmit = (ev) => {
        if (ev.submitter === aceitar && !campo.value.trim()) {
          ev.preventDefault();
          campo.setCustomValidity("Escreva uma mensagem.");
          campo.reportValidity();
        }
      };
    }
    document.body.append(caixa);
    return new Promise((resolve) => {
      caixa.addEventListener(
        "close",
        () => {
          const ok = caixa.returnValue === "ok";
          caixa.remove();
          anterior?.focus({ preventScroll: true });
          resolve(campo ? (ok ? campo.value.trim() : null) : ok);
        },
        { once: true },
      );
      caixa.addEventListener("keydown", (ev) => ev.stopPropagation());
      caixa.addEventListener("click", (ev) => ev.stopPropagation());
      caixa.showModal();
      (campo || (aviso ? aceitar : cancelar)).focus();
    });
  }
  window.PrumoDialogo = {
    confirmar: abrir,
    avisar: (mensagem) =>
      abrir(mensagem, { titulo: "Demonstração", aviso: true, acao: "Entendi" }),
    pedir: (
      mensagem,
      valor = "",
      titulo = "Editar mensagem",
      acao = "Salvar",
    ) => abrir(mensagem, { valor, titulo, acao }),
  };
  document.addEventListener("submit", async (ev) => {
    const form = ev.target;
    if (!form.dataset.reiniciar) return;
    ev.preventDefault();
    if (
      await abrir(form.dataset.reiniciar, {
        titulo: "Reiniciar demonstração",
        acao: "Reiniciar",
      })
    )
      form.submit();
  });
})();
