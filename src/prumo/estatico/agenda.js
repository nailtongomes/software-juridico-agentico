/* Agenda no celular: tocar em "Mudar" ou arrastar. Nada é cancelado nem editado: só muda dia,
   horário (pela ordem) ou dono. Toda mudança de horário pode ser desfeita. */
(function () {
  const P = window.PRUMO;
  const { $, $$, avisar, enviar, recarregar, copiar, retomar } = window.Tela;
  const DEMO = "Demonstração: nada foi salvo.";
  let atual = null;

  // ---- modo dia / semana
  let modo = localStorage.getItem("prumo-modo") || (window.innerWidth < 700 ? "dia" : "semana");
  let selecionado = sessionStorage.getItem(window.Tela.chaveAba("prumo-dia"));
  if (!selecionado || !$(`.dia[data-data="${selecionado}"]`)) {
    selecionado = ($(".dia.hoje") || $(".dia")).dataset.data;
  }
  function aplicarModo() {
    $("#dias").classList.toggle("modo-dia", modo === "dia");
    $$(".modo button").forEach((b) => b.classList.toggle("ativo", b.dataset.modo === modo));
    $$(".dia, .chip-dia").forEach((el) => el.classList.toggle("sel", el.dataset.data === selecionado));
  }
  $$(".modo button").forEach((b) => b.addEventListener("click", () => {
    modo = b.dataset.modo; localStorage.setItem("prumo-modo", modo); aplicarModo();
  }));
  $$(".chip-dia").forEach((c) => c.addEventListener("click", () => {
    selecionado = c.dataset.data; sessionStorage.setItem(window.Tela.chaveAba("prumo-dia"), selecionado);
    if (modo === "semana") $(`.dia[data-data="${selecionado}"]`).scrollIntoView({ behavior: "smooth", block: "start" });
    aplicarModo();
  }));
  aplicarModo();

  // o alerta traz o código da nota para a IA; na tela ele só atrapalha
  const com = (texto, r) => [texto, ...(r.alertas || [])].join(" ").replace(/ \(`[^`]+`\)/g, "");
  const comoEra = (antes) => [].concat(antes || []).map((a) => ["/mover", a]);
  function falhou(e) { avisar(e.message, { erro: true }); setTimeout(() => location.reload(), 2500); }

  // ---- arrastar e soltar
  if (P.podeMover) {
    const comum = {
      animation: 150, delay: 220, delayOnTouchOnly: true, touchStartThreshold: 6,
      filter: ".travado", preventOnFilter: false, draggable: ".cartao",
      ghostClass: "fantasma", chosenClass: "arrastando", forceFallback: true, fallbackOnBody: true,
    };
    const marcar = (ev) => {
      $$(".chip-dia").forEach((c) => c.classList.toggle("receber", c.contains(ev.to)));
      if (ev.to.classList.contains("lista-dia")) avisar("Solte para passar para " + dizer(ev.to.dataset.data) + ".");
    };
    $$(".dias .lista").forEach((lista) => Sortable.create(lista, { ...comum,
      group: { name: "agenda", pull: true, put: true },
      onMove: marcar,
      onEnd: async (ev) => {
        $$(".chip-dia").forEach((c) => c.classList.remove("receber"));
        if (ev.to.classList.contains("lista-dia")) return; // tratado no dia de cima
        if (ev.from === ev.to && ev.oldIndex === ev.newIndex) return;
        try {
          const r = await enviar("/reorganizar", { data: ev.to.dataset.data, ordem: $$(".cartao", ev.to).map((c) => c.dataset.id) });
          if (r.demo) avisar(DEMO); else recarregar(com(r.mensagem, r), comoEra(r.antes));
        } catch (e) { falhou(e); }
      },
    }));
    $$(".lista-dia").forEach((alvo) => Sortable.create(alvo, { ...comum,
      group: { name: "agenda", pull: false, put: true },
      onAdd: async (ev) => {
        const cartao = ev.item, data = alvo.dataset.data;
        if (P.demo) { $(`.dia[data-data="${data}"] .lista`).appendChild(cartao); avisar(DEMO); return; }
        if (data === cartao.dataset.data) { location.reload(); return; }
        try {
          const r = await enviar("/mover", { id: cartao.dataset.id, quando: data + "T" + cartao.dataset.hora });
          recarregar(com("Passou para " + dizer(data) + ".", r), comoEra(r.antes));
        } catch (e) { falhou(e); }
      },
    }));
  }

  // ---- folha de opções
  const folha = $("#folha"), fundo = $("#fundo");
  function abrir(c) {
    atual = c;
    $("#f-titulo").textContent = c.dataset.titulo;
    $("#f-meta").textContent = c.dataset.resumo;
    $("#f-quando").value = c.dataset.data + "T" + c.dataset.hora;
    $("#f-equipe").hidden = true;
    const pode = c.dataset.mover === "1";
    $$("#f-acoes > *").forEach((el) => {
      if (el.id !== "f-equipe") el.hidden = !pode && !["copiar", "fechar"].includes(el.dataset.acao);
    });
    $$("#f-equipe [data-pessoa]").forEach((b) => (b.hidden = b.dataset.pessoa === c.dataset.dono));
    folha.classList.add("aberta"); fundo.classList.add("aberto");
  }
  function fechar() { folha.classList.remove("aberta"); fundo.classList.remove("aberto"); atual = null; }
  fundo.addEventListener("click", fechar);
  $$(".cartao").forEach((c) => c.addEventListener("click", () => abrir(c)));

  function somarDias(data, n) {
    const d = new Date(data + "T12:00:00Z"); d.setUTCDate(d.getUTCDate() + n);
    return d.toISOString().slice(0, 10);
  }
  function dizer(data) {
    return new Date(data + "T12:00:00Z").toLocaleDateString("pt-BR", { weekday: "long", day: "2-digit", month: "2-digit", timeZone: "UTC" });
  }

  $("#f-acoes").addEventListener("click", async (ev) => {
    const b = ev.target.closest("[data-acao]");
    if (!b || !atual) return;
    const c = atual, acao = b.dataset.acao, corpo = { id: c.dataset.id };
    if (acao === "fechar") return fechar();
    if (acao === "copiar") { copiar(c.dataset.texto); return fechar(); }
    if (acao === "transferir") { $("#f-equipe").hidden = !$("#f-equipe").hidden; return; }
    if (acao === "amanha") corpo.quando = somarDias(c.dataset.data, 1) + "T" + c.dataset.hora;
    if (acao === "semana") corpo.quando = somarDias(c.dataset.data, 7) + "T" + c.dataset.hora;
    if (acao === "remarcar") corpo.quando = $("#f-quando").value.slice(0, 16);
    if (acao === "para") {
      // quem passa o próprio compromisso não consegue pegar de volta sozinho: confirma antes
      if (!await window.PrumoDialogo.confirmar("Passar “" + c.dataset.titulo + "” para " + b.textContent + "?")) return;
      corpo.dono = b.dataset.pessoa;
    }
    if (acao === "remarcar" && !corpo.quando) return avisar("Escolha o dia e a hora.", { erro: true });
    try {
      const r = await enviar("/mover", corpo);
      fechar();
      if (r.demo) return avisar(DEMO);
      if (acao === "para") recarregar(com("Agora está com " + b.textContent + ".", r));
      else recarregar(com("Passou para " + dizer(corpo.quando.slice(0, 10)) + ", às " + corpo.quando.slice(11) + ".", r), comoEra(r.antes));
    } catch (e) { avisar(e.message, { erro: true }); }
  });
  const assinar = $("#assinar");
  if (assinar) assinar.addEventListener("click", async () => {
    try { const r = await enviar("/calendario", {}); if (r.demo) return avisar(DEMO); location.href = r.ir; }
    catch (e) { avisar(e.message, { erro: true }); }
  });
  retomar();
})();
