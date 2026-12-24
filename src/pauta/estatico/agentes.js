/* Agentes de IA: o sócio cria, muda e corta; a pessoa faz a ponte quando a IA não consegue enviar. */
(function () {
  const { $, $$, avisar, enviar, recarregar, copiar, retomar } = window.Tela;
  const P = window.PAUTA;

  async function com(botao, fazer) {
    botao.disabled = true;
    try { await fazer(); } catch (e) { avisar(e.message, { erro: true }); }
    botao.disabled = false;
  }
  const lido = (f) => ({
    pode: $$("[name=pode]:checked", f).map((x) => x.value),
    nomes: f.nomes.checked, por_dia: Number(f.por_dia.value),
  });

  document.addEventListener("click", (ev) => {
    const b = ev.target.closest("[data-copiar]");
    if (b) copiar(b.dataset.copiar);
  });

  function mostrar(r) {
    const caixa = $("#pronto"), texto = r.demo ? "Demonstração: aqui viria o recado com o endereço." : r.recado;
    $(".recado", caixa).textContent = texto;
    $("[data-copiar]", caixa).dataset.copiar = texto;
    caixa.hidden = false; caixa.scrollIntoView({ block: "center" });
  }
  const id = (el) => el.closest("[data-id]").dataset.id;
  function salvou(r) {
    if (r.demo) return avisar("Demonstração: nada foi salvo.");
    recarregar(r.mensagem);
  }

  const novo = $("#novo");
  if (novo) novo.addEventListener("submit", (ev) => {
    ev.preventDefault();
    com($("[type=submit]", novo), async () => {
      mostrar(await enviar("", { ...lido(novo), nome: novo.nome.value, responsavel: novo.responsavel.value }));
      novo.reset();
    });
  });
  $$("form[data-ligar]").forEach((f) => f.addEventListener("submit", (ev) => {
    ev.preventDefault();
    com($("[type=submit]", f), async () => mostrar(await enviar(`/${id(f)}/ligar`, lido(f))));
  }));
  $$("form[data-mudar]").forEach((f) => f.addEventListener("submit", (ev) => {
    ev.preventDefault();
    com($("[type=submit]", f), async () => salvou(await enviar(`/${id(f)}/mudar`, lido(f))));
  }));

  const perguntas = {
    ligar: "O endereço de hoje para de funcionar, e você cola o novo na IA. Continuar?",
    cortar: "Esta IA deixa de entrar agora. O que ela já entregou continua. Continuar?",
  };
  $$("[data-acao]").forEach((b) => b.addEventListener("click", () => {
    const acao = b.dataset.acao;
    if (perguntas[acao] && !window.confirm(perguntas[acao])) return;
    com(b, async () => {
      const f = $("form[data-mudar]", b.closest("[data-id]"));
      const r = await enviar(`/${id(b)}/${acao}`, lido(f));
      if (acao === "ligar") mostrar(r); else salvou(r);
    });
  }));

  // a ponte: leva a tarefa e traz a resposta
  $$("[data-levar]").forEach((b) => b.addEventListener("click", () => com(b, async () => {
    if (P.demo) return avisar("Demonstração: aqui a tarefa seria copiada.");
    const r = await fetch(`${P.base}/tarefas/${id(b)}`).catch(() => { throw new Error("Sem internet. Tente de novo."); });
    if (!r.ok) throw new Error((await r.json().catch(() => ({}))).mensagem || "Não consegui abrir a tarefa.");
    await copiar(await r.text());
  })));
  $$("form[data-trazer]").forEach((f) => f.addEventListener("submit", (ev) => {
    ev.preventDefault();
    com($("[type=submit]", f), async () => salvou(await enviar(`/tarefas/${id(f)}`, { texto: f.texto.value })));
  }));
  retomar();
})();
