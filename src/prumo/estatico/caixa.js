/* Para você: responder pedidos, concluir prazos internos, confirmar passagens. */
(function () {
  const { $, $$, avisar, enviar, recarregar, copiar, retomar } = window.Tela;
  const demo = window.PRUMO.demo;

  /* O prumo marca onde a pessoa parou: o último prazo que ela abriu neste aparelho. */
  const PAROU = "prumo-parou", fios = $$("#vence [data-fio]");
  let antes = null;
  try { antes = localStorage.getItem(PAROU); } catch { /* sem armazenamento, fica no primeiro */ }
  const aqui = (x) => fios.forEach((y) => y.classList.toggle("aqui", y === x));
  const volta = fios.find((x) => x.dataset.fio === antes && !x.closest(".dobra"));
  if (volta) { aqui(volta); volta.classList.add("parou"); }
  fios.forEach((x) => x.addEventListener("toggle", () => {
    if (!x.open) return;
    aqui(x);
    try { localStorage.setItem(PAROU, x.dataset.fio); } catch { /* idem */ }
  }));

  const revisao = $("#minha-revisao");
  if (revisao) {
    $$('a[href="#minha-revisao"]').forEach(a => a.addEventListener("click", () => {
      revisao.open = true;
    }));
    const campo = $("input", revisao);
    const botoes = $$("[data-revisao]", revisao);
    botoes.forEach(b => b.addEventListener("click", async () => {
      const padrao = b.dataset.revisao === "padrao";
      if (!padrao && !campo.reportValidity()) return;
      botoes.forEach(x => x.disabled = true);
      try {
        const r = await enviar("/painel", { mudar: { dias_revisao: padrao ? "padrao" : campo.valueAsNumber } });
        campo.value = r.dias_revisao;
        $$("[data-margem]").forEach(x => x.textContent = r.descricao);
        $$("[data-planejar]").forEach(f => f.dispatchEvent(new Event("input")));
        avisar(r.mensagem);
      } catch (e) {
        avisar(e.message, { erro: true });
      } finally {
        botoes.forEach(x => x.disabled = false);
      }
    }));
  }

  $$("[data-planejar]").forEach((form) => {
    const aviso = $("[role=status]", form);
    const botao = $("button", form);
    let confirmar = null;
    function limpar() {
      confirmar = null;
      aviso.replaceChildren();
      botao.textContent = "Ver datas sugeridas";
    }
    form.addEventListener("input", limpar);
    form.addEventListener("submit", async (ev) => {
      ev.preventDefault();
      if (botao.disabled) return;
      const etapas = new FormData(form).getAll("etapa").map(x => x.trim()).filter(Boolean);
      if (!etapas.length) { aviso.textContent = "Escreva pelo menos uma etapa."; return; }
      botao.disabled = true;
      const campos = $$("input", form);
      campos.forEach(x => x.readOnly = true);
      try {
        const r = await enviar("/trabalho/" + form.dataset.planejar + "/planejar", { etapas, confirmar });
        if (r.situacao === "distribuido") return recarregar("Etapas salvas na sua lista.");
        limpar();
        for (const linha of r.para_revisar) {
          const p = document.createElement("p");
          p.textContent = linha;
          aviso.append(p);
        }
        confirmar = r.confirmar;
        botao.textContent = "Salvar na minha lista";
      } catch (e) {
        limpar();
        aviso.textContent = e.message;
      } finally {
        campos.forEach(x => x.readOnly = false);
        botao.disabled = false;
      }
    });
  });

  async function agir(cartao, caminho, corpo, texto, desfazer) {
    const botoes = $$("button", cartao);
    botoes.forEach((b) => (b.disabled = true));
    try {
      await enviar(caminho, corpo);
      if (demo) { (cartao.closest("#espera .fio") || $(".bloco", cartao) || cartao).remove(); avisar(texto + " (demonstração: nada foi salvo)"); return; }
      recarregar(texto, desfazer);
    } catch (e) {
      botoes.forEach((b) => (b.disabled = false));
      avisar(e.message, { erro: true });
    }
  }

  document.addEventListener("click", (ev) => {
    const b = ev.target.closest("[data-acao]");
    if (!b) return;
    const cartao = b.closest("[data-id]") || document.body;
    const id = cartao.dataset.id, acao = b.dataset.acao;
    if (acao === "copiar") return copiar(b.dataset.texto);
    if (acao === "visto") return agir(b.closest("section"), "/visto", { ate: Number(b.dataset.ate) }, "Novidades marcadas como vistas.");
    if (acao === "aceito") return agir(cartao, "/responder", { id, situacao: "aceito" }, "Avisamos que você vai fazer.");
    if (acao === "feito") return agir(cartao, "/tarefa", { id, feito: true }, "Feito.", [["/tarefa", { id, feito: false }]]);
    if (acao === "certo") return agir(cartao, "/conferir", { id, certo: true }, "Conferido.");
    if (acao === "confirmar") return agir(cartao, "/passagem", { id, confirmar: true }, "Pronto, foi passado para " + cartao.dataset.para + ".");
    if (acao === "cancelar") return agir(cartao, "/passagem", { id, confirmar: false }, "Passagem cancelada. Continua com você.");
    if (acao === "abrir") {
      const form = $("form", cartao);
      form.dataset.situacao = b.dataset.situacao;
      $("label", form).firstChild.textContent = b.dataset.pergunta;
      $("textarea", form).placeholder = b.dataset.exemplo;
      $$("[data-so]", form).forEach((x) => (x.hidden = x.dataset.so !== b.dataset.situacao));
      form.hidden = false; $(".escolhas", cartao).hidden = true;
      $("textarea", form).focus();
    }
    if (acao === "voltar") { $("form", cartao).hidden = true; $(".escolhas", cartao).hidden = false; }
  });

  $$("form").forEach((f) => f.addEventListener("submit", (ev) => {
    if (f.matches("[data-planejar]") || f.closest("#avisos-email")) return;
    ev.preventDefault();
    const cartao = f.closest("[data-id]"), resposta = $("textarea", f).value.trim();
    const campo = $("[name=link]", f), link = campo && !campo.closest("[hidden]") ? campo.value.trim() : "";
    if (!resposta && !link) { avisar("Escreva uma frase antes de enviar.", { erro: true }); return; }
    if (f.dataset.situacao === "errado") return agir(cartao, "/conferir", { id: cartao.dataset.id, certo: false, motivo: resposta }, "Devolvido para " + cartao.dataset.de + ".");
    agir(cartao, "/responder", { id: cartao.dataset.id, situacao: f.dataset.situacao, resposta, link }, "Resposta enviada para " + cartao.dataset.de + ".");
  }));
  const email = $("#avisos-email form");
  if (email) {
    const ligar = async (corpo) => {
      const botoes = $$("button", email); botoes.forEach((b) => (b.disabled = true));
      try {
        const r = await enviar("/avisos", corpo);
        if (!r.demo) return recarregar(r.mensagem);
        avisar("Demonstração: nada foi salvo.");
      } catch (e) { avisar(e.message, { erro: true }); }
      botoes.forEach((b) => (b.disabled = false));
    };
    email.addEventListener("submit", (ev) => { ev.preventDefault(); ligar(Object.fromEntries(new FormData(email))); });
    const parar = $("[data-parar]", email);
    if (parar) parar.addEventListener("click", () => ligar({ quando: "nunca" }));
  }
  retomar();
})();
