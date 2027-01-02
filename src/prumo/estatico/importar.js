/* Importação: enviar a planilha, corrigir o que o Prumo entendeu, gravar e desfazer. */
(function () {
  const { $, $$, avisar, copiar, enviar, subir, recarregar, retomar } = window.Tela;

  const trazer = $("#trazer");
  if (trazer) {
    $("[type=file]", trazer).addEventListener("change", (ev) => {
      $(".soltar span", trazer).textContent = ev.target.files[0] ? ev.target.files[0].name : "Escolher a planilha";
    });
    trazer.addEventListener("submit", (ev) => { ev.preventDefault(); subir(trazer, ""); });
  }

  // o pedido pronto, para trazer ou para levar: um texto para colar na IA
  function pedir(form, pronto, caminho) {
    if (!form) return;
    form.addEventListener("submit", async (ev) => {
      ev.preventDefault();
      const b = $("[type=submit]", form); b.disabled = true;
      try {
        const r = await enviar(caminho, Object.fromEntries(new FormData(form)));
        $(".recado", pronto).textContent = r.demo ? "Demonstração: aqui viria o pedido, com o endereço." : r.recado;
        const so = $(".so-de", pronto);
        if (so) so.textContent = r.cliente ? `Só vai o que é deste cliente: ${r.cliente}` : "Vai tudo do escritório, menos o sigiloso.";
        b.hidden = true; pronto.hidden = false; pronto.scrollIntoView({ block: "center" });
      } catch (e) { avisar(e.message, { erro: true }); }
      b.disabled = false;
    });
    // mudou o nome: aquele pedido não serve mais
    form.addEventListener("input", () => { $("[type=submit]", form).hidden = false; pronto.hidden = true; });
    $("button", pronto).addEventListener("click", () => copiar($(".recado", pronto).textContent));
  }
  pedir($("#pedido"), $("#pronto"), "/pedido");
  pedir($("#levar"), $("#pronto-levar"), "/levar");
  pedir($("#copia"), $("#pronto-copia"), "/copia");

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

  $$("[data-tirar]").forEach((b) => b.addEventListener("click", () => fazer(b, "/ajustar", { ajustes: { tirar: [Number(b.dataset.tirar)] } })));
  $$("[data-acao]").forEach((b) => b.addEventListener("click", async () => {
    if (b.dataset.certeza && !await window.PrumoDialogo.confirmar(b.dataset.certeza)) return;
    fazer(b, "/" + b.dataset.acao, b.dataset.ia ? { ia: b.dataset.ia } : {});
  }));
  retomar();
})();
