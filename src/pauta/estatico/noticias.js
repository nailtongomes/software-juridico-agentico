/* Notícias para clientes: aprovar, mandar pelo WhatsApp e escrever. */
(function () {
  const { $, $$, avisar, enviar, recarregar, copiar, retomar } = window.Tela;
  const demo = window.PAUTA.demo;

  async function agir(cartao, corpo, feito) {
    const botoes = $$("button", cartao);
    botoes.forEach((b) => (b.disabled = true));
    try {
      const r = await enviar("/noticia", corpo);
      if (demo) { cartao.remove(); avisar("Demonstração: nada foi salvo."); return; }
      feito(r);
    } catch (e) {
      botoes.forEach((b) => (b.disabled = false));
      avisar(e.message, { erro: true });
    }
  }

  function botao(texto, classe, aoTocar) {
    const b = document.createElement("button");
    b.type = "button"; b.className = classe; b.textContent = texto;
    b.addEventListener("click", aoTocar);
    return b;
  }

  // o recado pronto fica no próprio cartão: um toque abre o WhatsApp, outro anota que foi
  function mostrarRecado(cartao, r) {
    $$("label, form, .escolhas, details", cartao).forEach((x) => x.remove());
    const feito = document.createElement("p"), texto = document.createElement("p"), escolhas = document.createElement("div"), zap = document.createElement("a");
    feito.setAttribute("role", "status"); feito.textContent = r.mensagem || "Recado pronto para mandar.";
    texto.className = "recado"; texto.textContent = r.recado;
    escolhas.className = "escolhas";
    zap.className = "botao forte"; zap.target = "_blank"; zap.rel = "noopener noreferrer";
    zap.href = r.whatsapp; zap.textContent = "Mandar pelo WhatsApp";
    escolhas.append(zap, botao("Copiar", "botao", () => copiar(r.recado)),
      botao("Já mandei", "botao", () => mandei(cartao)));
    cartao.append(feito, texto, escolhas);
    cartao.scrollIntoView({ block: "center" });  // o cartão encolheu: volta para a vista
  }

  const mandei = (cartao) => agir(cartao, { acao: "mandei", id: cartao.dataset.id }, () => {
    cartao.remove(); avisar("Anotado: mandada hoje.");
  });

  document.addEventListener("click", (ev) => {
    const b = ev.target.closest("[data-acao]");
    if (!b) return;
    const cartao = b.closest("article"), acao = b.dataset.acao;
    if (acao === "copiar") return copiar(b.dataset.texto);
    const id = cartao.dataset.id;
    if (acao === "aprovar") {
      const texto = $("[name=texto]", cartao).value, falta = $("[name=falta]", cartao).value;
      return agir(cartao, { acao, id, texto, falta }, (r) => mostrarRecado(cartao, r));
    }
    if (acao === "preparar") return agir(cartao, { acao, id }, (r) => mostrarRecado(cartao, r));
    if (acao === "mandei") return mandei(cartao);
    const abrir = acao === "abrir";
    $("form", cartao).hidden = !abrir; $(".escolhas", cartao).hidden = abrir;
    if (abrir) $("form textarea", cartao).focus();
  });

  document.addEventListener("submit", (ev) => {
    ev.preventDefault();
    const f = ev.target, cartao = f.closest("article"), texto = $("textarea", f).value.trim();
    if (!texto) return avisar("Escreva uma frase antes de enviar.", { erro: true });
    if (f.hasAttribute("data-escrever"))
      return agir(cartao, { acao: "escrever", cliente: cartao.dataset.cliente, texto }, () => recarregar("Rascunho guardado. Falta o ok."));
    agir(cartao, { acao: "devolver", id: cartao.dataset.id, motivo: texto }, () => recarregar("Devolvida para corrigir."));
  });
  // quem aprova precisa ver o texto inteiro, sem rolar dentro da caixa
  const crescer = (t) => { t.style.height = "auto"; t.style.height = t.scrollHeight + 2 + "px"; };
  $$(".item > label textarea").forEach((t) => { crescer(t); t.addEventListener("input", () => crescer(t)); });
  retomar();
})();
