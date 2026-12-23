/* Importação: enviar a planilha, corrigir o que o Pauta entendeu, gravar e desfazer. */
(function () {
  const { $, $$, avisar, enviar, subir, recarregar, retomar } = window.Tela;

  const trazer = $("#trazer");
  if (trazer) {
    $("[type=file]", trazer).addEventListener("change", (ev) => {
      $(".soltar span", trazer).textContent = ev.target.files[0] ? ev.target.files[0].name : "Escolher a planilha";
    });
    trazer.addEventListener("submit", (ev) => { ev.preventDefault(); subir(trazer, ""); });
  }

  const lista = $("#lista");
  if (lista) lista.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    const b = $("[type=submit]", lista); b.disabled = true;
    try {
      const r = await enviar("/lista", { texto: lista.texto.value });
      if (!r.demo) { location.href = r.ir; return; }
      avisar("Demonstração: nada foi lido.");
    } catch (e) { avisar(e.message, { erro: true }); }
    b.disabled = false;
  });

  async function fazer(botao, caminho, corpo) {
    const botoes = $$("button"), texto = botao.textContent;
    botoes.forEach((b) => (b.disabled = true)); botao.textContent = "Um momento…";
    try {
      const r = await enviar(caminho, corpo);
      if (!r.demo) { window.scrollTo(0, 0); return recarregar(r.mensagem); }
      avisar("Demonstração: nada foi salvo.");
    } catch (e) { avisar(e.message, { erro: true }); }
    botoes.forEach((b) => (b.disabled = false)); botao.textContent = texto;
  }

  $$("form[data-ajuste]").forEach((f) => f.addEventListener("submit", (ev) => {
    ev.preventDefault();
    // só vai o que a pessoa mudou
    const mudou = {};
    $$("select", f).forEach((s) => {
      const antes = $$("option", s).find((o) => o.defaultSelected) || s.options[0];
      if (s.value !== antes.value) mudou[s.name] = s.value;
    });
    $$("input[name]", f).forEach((i) => { if (i.value.trim() !== i.defaultValue) mudou[i.name] = i.value.trim(); });
    const botao = $("[type=submit]", f);
    if (!Object.keys(mudou).length) return avisar("Você não mudou nada ainda.");
    const qual = f.dataset.ajuste;
    fazer(botao, "/ajustar", qual === "mapa" ? { mapa: mudou } : { ajustes: qual === "pessoas" || qual === "clientes" ? { [qual]: mudou } : mudou });
  }));

  $$("[data-acao]").forEach((b) => b.addEventListener("click", () => {
    if (b.dataset.certeza && !window.confirm(b.dataset.certeza)) return;
    fazer(b, "/" + b.dataset.acao, {});
  }));
  retomar();
})();
