/* O que chegou: dar destino com um toque, vendo a conta do prazo antes de criar. */
(function () {
  const { $, $$, avisar, enviar, recarregar, retomar } = window.Tela;
  const P = window.PRUMO;

  const dados = (form) => {
    const c = {};
    new FormData(form).forEach((v, k) => { if (v !== "") c[k] = v; });
    $$("[type=checkbox]", form).forEach((x) => { if (x.checked) c[x.name] = true; else delete c[x.name]; });
    if (c.dias) c.dias = Number(c.dias);
    return c;
  };

  // a lista junta casos e possíveis clientes
  const onde = (id) => ({ caso: id });

  async function triar(cartao, destino, campos, motivo, simular = false) {
    const botoes = $$("button", cartao); botoes.forEach((b) => (b.disabled = true));
    try {
      const r = await enviar("/triar", { id: cartao.dataset.id, versao: Number(cartao.dataset.versao), destino, campos, motivo, simular });
      if (simular) {
        botoes.forEach((b) => (b.disabled = false));
        const previa = $("[data-previa-fluxo]", cartao);
        if (previa && r.etapas_fluxo?.length) {
          const lista = $("ol", previa);
          lista.replaceChildren();
          for (const etapa of r.etapas_fluxo) {
            const item = document.createElement("li");
            const dia = etapa.ate.split("-").reverse().join("/");
            const revisao = etapa.revisor ? " · revisão por " + etapa.revisor : "";
            item.textContent = (etapa.ajustar ? "Ajuste a data · " : "") +
              etapa.descricao + " · " + etapa.responsavel + " · " + dia + revisao;
            lista.append(item);
          }
          previa.hidden = false;
        }
        return avisar([r.mensagem, ...(r.alertas || [])].join(" "));
      }
      if (r.demo) { cartao.remove(); return avisar("Demonstração: nada foi salvo."); }
      // guardar o que veio por e-mail pode lembrar de completar o cadastro
      recarregar(destino === "guardar" ? [r.mensagem, ...(r.alertas || [])].join(" ") : r.mensagem);
    } catch (e) { botoes.forEach((b) => (b.disabled = false)); avisar(e.message, { erro: true }); }
  }

  $$("article[data-id]").forEach((cartao) => {
    $$("[data-regra]", cartao).forEach((botao) => botao.addEventListener("click", async () => {
      const painel = botao.closest("[data-regras]");
      const alvo = botao.dataset.regra;
      const escolha = $(`[data-alvo="${alvo}"]`, painel).value;
      const simular = !botao.hasAttribute("data-salvar");
      botao.disabled = true;
      try {
        const r = await enviar("/regra-plantao/" + cartao.dataset.id, {
          alvo, escolha, simular, versoes: JSON.parse(painel.dataset.regras),
        });
        if (simular) avisar("Simulação. " + r.mensagem);
        else recarregar("Regra salva. " + r.mensagem);
      } catch (e) { avisar(e.message); }
      finally { botao.disabled = false; }
    }));
    const escolhas = $$(".escolhas, .datas", cartao).filter((e) => !e.closest("form"));
    $$("[data-abrir]", cartao).forEach((b) => b.addEventListener("click", () => {
      escolhas.forEach((e) => (e.hidden = true));
      const f = $(`form[data-destino=${b.dataset.abrir}]`, cartao);
      f.hidden = false; $("input:not([type=hidden]), select, textarea", f).focus();
    }));
    $$("[data-voltar]", cartao).forEach((b) => b.addEventListener("click", () => {
      b.closest("form").hidden = true; escolhas.forEach((e) => (e.hidden = false));
    }));
    $$("[data-guardar]", cartao).forEach((b) => b.addEventListener("click", () => triar(cartao, "guardar", onde(b.dataset.guardar), "")));
    $$("[data-escolha]", cartao).forEach((b) => b.addEventListener("click", async () => {
      if (await window.PrumoDialogo.confirmar(`Pôr na agenda, com possível fatal em ${b.dataset.dita}?`)) triar(cartao, "prazo", { escolha: Number(b.dataset.escolha), vista: b.dataset.vista }, "");
    }));
    $$("[data-direto]", cartao).forEach((b) => b.addEventListener("click", () => triar(cartao, b.dataset.direto, b.dataset.com ? { com: b.dataset.com } : {}, "")));
    $$("form", cartao).forEach((f) => f.addEventListener("submit", (ev) => {
      ev.preventDefault();
      const { motivo, ...campos } = dados(f);
      triar(cartao, f.dataset.destino, f.dataset.destino === "guardar" ? onde(campos.caso) : campos, motivo || "", !!ev.submitter?.hasAttribute("data-simular"));
    }));

    // a conta aparece enquanto a pessoa preenche: ela vê a data antes de criar
    const prazo = $("form[data-destino=prazo]", cartao);
    if (!prazo) return;
    const previa = $("[data-previa-fluxo]", prazo);
    prazo.addEventListener("input", () => { previa.hidden = true; });
    prazo.addEventListener("click", ev => {
      if (ev.target.closest("[data-dias], [data-voltar], [type=submit]")) previa.hidden = true;
    });
    const conta = $(".conta", prazo);
    let pedido = 0;
    const nomes = [["inicial", "Começar", "providências iniciais"], ["interna", "Deixar pronto", "prazo interno para cumprir"], ["fatal", "Possível fatal", "se não houver feriado local"]];
    // o texto pode ter mais de uma leitura: a pessoa toca na certa, e pode corrigir
    $$("[data-dias]", prazo).forEach((b) => b.addEventListener("click", () => {
      $("[name=dias]", prazo).value = b.dataset.dias;
      $("[name=em_dobro]", prazo).checked = b.dataset.dobro === "1";
      $("[name=corridos]", prazo).checked = b.dataset.corridos === "1";
      prazo.dispatchEvent(new Event("change"));
    }));
    prazo.addEventListener("change", async (ev) => {
      if (ev.target.name === "trabalhar_com") return;
      const c = dados(prazo), meu = ++pedido;
      if (!c.dias || (cartao.dataset.tipo === "chegada" && !c.a_partir_de)) { conta.hidden = true; return; }
      if (P.demo) { conta.hidden = false; conta.textContent = "Demonstração: aqui aparece a data e a conta dos dias."; return; }
      try {
        const r = await enviar("/contar", { id: cartao.dataset.id, campos: c });
        if (meu !== pedido) return;
        conta.replaceChildren();
        const b = document.createElement("b"); b.textContent = "Com qual data quer trabalhar?";
        const p = document.createElement("p"); p.textContent = r.conta;
        conta.append(b);
        nomes.forEach(([qual, nome, explica]) => {
          const l = document.createElement("label"), i = document.createElement("input"), s = document.createElement("small");
          l.className = "marca"; i.type = "radio"; i.name = "trabalhar_com"; i.value = qual;
          i.checked = qual === (c.trabalhar_com || "interna");
          const t = document.createElement("span"); s.textContent = explica;
          t.append(`${nome}: ${r.dias_ditos[qual]}`, s); l.append(i, t); conta.append(l);
        });
        conta.append(p);
        (r.alertas || []).forEach((a) => { const q = document.createElement("p"); q.className = "atencao"; q.textContent = a; conta.append(q); });
      } catch (e) { if (meu === pedido) conta.textContent = e.message; }
      conta.hidden = false;
    });
  });

  // vários de uma vez, com um ok só
  $$("[data-bloco]").forEach((bloco) => {
    const botao = $("[data-validar]", bloco), marcas = $$("[type=checkbox][name=id]", bloco);
    if (!botao) return;
    const rotulo = botao.textContent;
    const contar = () => {
      const n = marcas.filter((m) => m.checked).length;
      botao.disabled = !n; botao.textContent = n ? `${rotulo}: ${n}` : "Nada marcado";
    };
    marcas.forEach((m) => m.addEventListener("change", contar)); contar();
    botao.addEventListener("click", async () => {
      const itens = marcas.filter((m) => m.checked).map((m) => ({ id: m.value, versao: Number(m.dataset.versao), data: m.dataset.vista || "" }));
      botao.disabled = true;
      try {
        const r = await enviar("/validar", { itens, destino: bloco.dataset.bloco });
        if (!r.demo) return recarregar(r.mensagem);
        avisar("Demonstração: nada foi salvo.");
      } catch (e) { avisar(e.message, { erro: true }); }
      contar();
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
  if (new URLSearchParams(location.search).has("regras")) {
    const cartao = document.getElementById(location.hash.slice(1));
    const painel = cartao?.querySelector("[data-regras]");
    if (painel) {
      const bloco = cartao.closest("details");
      if (bloco) bloco.open = true;
      painel.open = true;
      painel.scrollIntoView({ block: "center" });
    } else avisar("Atualize a fila e confira se a publicação ainda está disponível.");
  }
})();
