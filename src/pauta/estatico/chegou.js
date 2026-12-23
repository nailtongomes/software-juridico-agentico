/* O que chegou: dar destino com um toque, vendo a conta do prazo antes de criar. */
(function () {
  const { $, $$, avisar, enviar, recarregar, retomar } = window.Tela;
  const P = window.PAUTA;

  const dados = (form) => {
    const c = {};
    new FormData(form).forEach((v, k) => { if (v !== "") c[k] = v; });
    $$("[type=checkbox]", form).forEach((x) => { if (x.checked) c[x.name] = true; else delete c[x.name]; });
    if (c.dias) c.dias = Number(c.dias);
    return c;
  };

  async function triar(cartao, destino, campos, motivo) {
    const botoes = $$("button", cartao); botoes.forEach((b) => (b.disabled = true));
    try {
      const r = await enviar("/triar", { id: cartao.dataset.id, destino, campos, motivo });
      if (r.demo) { cartao.remove(); return avisar("Demonstração: nada foi salvo."); }
      recarregar(r.mensagem);
    } catch (e) { botoes.forEach((b) => (b.disabled = false)); avisar(e.message, { erro: true }); }
  }

  $$("article[data-id]").forEach((cartao) => {
    const escolhas = $$(".escolhas", cartao).filter((e) => !e.closest("form"));
    $$("[data-abrir]", cartao).forEach((b) => b.addEventListener("click", () => {
      escolhas.forEach((e) => (e.hidden = true));
      const f = $(`form[data-destino=${b.dataset.abrir}]`, cartao);
      f.hidden = false; $("input:not([type=hidden]), select, textarea", f).focus();
    }));
    $$("[data-voltar]", cartao).forEach((b) => b.addEventListener("click", () => {
      b.closest("form").hidden = true; escolhas.forEach((e) => (e.hidden = false));
    }));
    $$("[data-guardar]", cartao).forEach((b) => b.addEventListener("click", () => triar(cartao, "guardar", { caso: b.dataset.guardar }, "")));
    $$("form", cartao).forEach((f) => f.addEventListener("submit", (ev) => {
      ev.preventDefault();
      const { motivo, ...campos } = dados(f);
      triar(cartao, f.dataset.destino, campos, motivo || "");
    }));

    // a conta aparece enquanto a pessoa preenche: ela vê a data antes de criar
    const prazo = $("form[data-destino=prazo]", cartao);
    if (!prazo) return;
    const conta = $(".conta", prazo);
    let pedido = 0;
    prazo.addEventListener("change", async () => {
      const c = dados(prazo), meu = ++pedido;
      if (!c.dias || (cartao.dataset.tipo === "chegada" && !c.a_partir_de)) { conta.hidden = true; return; }
      if (P.demo) { conta.hidden = false; conta.textContent = "Demonstração: aqui aparece a data e a conta dos dias."; return; }
      try {
        const r = await enviar("/contar", { id: cartao.dataset.id, campos: c });
        if (meu !== pedido) return;
        conta.replaceChildren();
        const b = document.createElement("b"); b.textContent = "Vence " + r.dia;
        const p = document.createElement("p"); p.textContent = r.conta;
        conta.append(b, p);
        (r.alertas || []).forEach((a) => { const q = document.createElement("p"); q.className = "atencao"; q.textContent = a; conta.append(q); });
      } catch (e) { if (meu === pedido) conta.textContent = e.message; }
      conta.hidden = false;
    });
  });

  const novo = $("#novo");
  if (novo) {
    novo.addEventListener("submit", async (ev) => {
      ev.preventDefault();
      const botao = $("[type=submit]", novo); botao.disabled = true;
      try {
        const r = await enviar("/chegou", Object.fromEntries(new FormData(novo)));
        if (!r.demo) return recarregar(r.mensagem);
        avisar("Demonstração: nada foi salvo.");
      } catch (e) { avisar(e.message, { erro: true }); }
      botao.disabled = false;
    });
  }
  retomar();
})();
