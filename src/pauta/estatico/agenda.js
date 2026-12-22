/* Agenda no celular: arrastar para reorganizar, soltar num dia para empurrar, tocar para opções.
   Nada é cancelado nem editado: só muda dia, horário (pela ordem) ou dono. */
(function () {
  const P = window.PAUTA;
  const $ = (s, el) => (el || document).querySelector(s);
  const $$ = (s, el) => Array.from((el || document).querySelectorAll(s));
  const aviso = $("#aviso");
  let atual = null;

  function avisar(texto, erro) {
    aviso.textContent = texto;
    aviso.className = "aviso" + (erro ? " erro" : "");
    aviso.style.display = "block";
    clearTimeout(avisar.t);
    avisar.t = setTimeout(() => (aviso.style.display = "none"), 3200);
  }

  async function enviar(caminho, corpo) {
    if (P.demo) {
      avisar("Demonstração: nada foi salvo.");
      return { demo: true };
    }
    const r = await fetch(P.base + caminho, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(corpo),
    });
    const dados = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(dados.mensagem || "Não foi possível salvar.");
    return dados;
  }

  function recarregar(msg) {
    sessionStorage.setItem("pauta-aviso", msg || "Salvo.");
    sessionStorage.setItem("pauta-rolagem", String(window.scrollY));
    location.reload();
  }

  // ---- modo dia / semana
  const params = new URLSearchParams(location.search);
  let modo = localStorage.getItem("pauta-modo") || (window.innerWidth < 700 ? "dia" : "semana");
  let selecionado = sessionStorage.getItem("pauta-dia");
  if (!selecionado || !$(`.dia[data-data="${selecionado}"]`)) {
    selecionado = $(".dia.hoje") ? $(".dia.hoje").dataset.data : $(".dia").dataset.data;
  }
  function aplicarModo() {
    $("#dias").classList.toggle("modo-dia", modo === "dia");
    $$(".modo button").forEach((b) => b.classList.toggle("ativo", b.dataset.modo === modo));
    $$(".dia, .chip-dia").forEach((el) => el.classList.toggle("sel", el.dataset.data === selecionado));
  }
  $$(".modo button").forEach((b) =>
    b.addEventListener("click", () => { modo = b.dataset.modo; localStorage.setItem("pauta-modo", modo); aplicarModo(); }));
  $$(".chip-dia").forEach((c) =>
    c.addEventListener("click", () => {
      selecionado = c.dataset.data; sessionStorage.setItem("pauta-dia", selecionado);
      if (modo === "semana") $(`.dia[data-data="${selecionado}"]`).scrollIntoView({ behavior: "smooth", block: "start" });
      aplicarModo();
    }));
  if (params.get("modo")) modo = params.get("modo");
  aplicarModo();

  // ---- arrastar e soltar
  const comum = {
    group: { name: "agenda", pull: true, put: true },
    animation: 150, delay: 220, delayOnTouchOnly: true, touchStartThreshold: 6,
    filter: ".travado", preventOnFilter: false, draggable: ".cartao",
    ghostClass: "fantasma", chosenClass: "arrastando",
  };
  if (P.podeMover) {
    $$(".dias .lista").forEach((lista) => {
      Sortable.create(lista, Object.assign({}, comum, {
        onEnd: async (ev) => {
          const destino = ev.to.dataset.data;
          if (ev.to.classList.contains("lista-dia")) return; // tratado no chip
          if (ev.from === ev.to && ev.oldIndex === ev.newIndex) return;
          const ordem = $$(".cartao", ev.to).map((c) => c.dataset.id);
          try {
            const r = await enviar("/reorganizar", { data: destino, ordem });
            if (!r.demo) recarregar(r.mensagem);
          } catch (e) { avisar(e.message, true); setTimeout(() => location.reload(), 1500); }
        },
      }));
    });
    $$(".lista-dia").forEach((alvo) => {
      Sortable.create(alvo, Object.assign({}, comum, {
        group: { name: "agenda", pull: false, put: true },
        onAdd: async (ev) => {
          const chip = alvo.parentElement;
          chip.classList.remove("receber");
          const cartao = ev.item;
          const quando = alvo.dataset.data + "T" + cartao.dataset.hora;
          if (P.demo) { $(`.dia[data-data="${alvo.dataset.data}"] .lista`).appendChild(cartao); avisar("Demonstração: nada foi salvo."); return; }
          try {
            const r = await enviar("/mover", { id: cartao.dataset.id, quando });
            recarregar("Empurrado para " + chip.innerText.split("\n")[0] + " " + alvo.dataset.data.slice(8, 10) + ".");
          } catch (e) { avisar(e.message, true); setTimeout(() => location.reload(), 1500); }
        },
        onMove: () => true,
      }));
      alvo.parentElement.addEventListener("dragenter", () => alvo.parentElement.classList.add("receber"));
      alvo.parentElement.addEventListener("dragleave", () => alvo.parentElement.classList.remove("receber"));
    });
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
    $$("#f-acoes [data-acao]").forEach((b) => {
      if (!["copiar", "fechar"].includes(b.dataset.acao)) b.disabled = !pode;
    });
    $$("#f-equipe [data-pessoa]").forEach((b) => (b.hidden = b.dataset.pessoa === c.dataset.dono));
    folha.classList.add("aberta"); fundo.classList.add("aberto");
  }
  function fechar() { folha.classList.remove("aberta"); fundo.classList.remove("aberto"); atual = null; }
  fundo.addEventListener("click", fechar);
  $$(".cartao").forEach((c) => c.addEventListener("click", () => abrir(c)));

  function somarDias(data, n) {
    const d = new Date(data + "T12:00:00"); d.setDate(d.getDate() + n);
    return d.toISOString().slice(0, 10);
  }

  $("#f-acoes").addEventListener("click", async (ev) => {
    const b = ev.target.closest("[data-acao]");
    if (!b || !atual) return;
    const c = atual, acao = b.dataset.acao;
    try {
      if (acao === "fechar") return fechar();
      if (acao === "copiar") {
        await navigator.clipboard.writeText(c.dataset.texto).catch(() => {
          const t = document.createElement("textarea"); t.value = c.dataset.texto;
          document.body.appendChild(t); t.select(); document.execCommand("copy"); t.remove();
        });
        avisar("Texto copiado. É só colar na conversa."); return fechar();
      }
      if (acao === "transferir") { $("#f-equipe").hidden = !$("#f-equipe").hidden; return; }
      let corpo = { id: c.dataset.id };
      if (acao === "amanha") corpo.quando = somarDias(c.dataset.data, 1) + "T" + c.dataset.hora;
      if (acao === "semana") corpo.quando = somarDias(c.dataset.data, 7) + "T" + c.dataset.hora;
      if (acao === "remarcar") corpo.quando = $("#f-quando").value.slice(0, 16);
      if (acao === "para") corpo.dono = b.dataset.pessoa;
      const r = await enviar("/mover", corpo);
      fechar();
      const msgs = { amanha: "Empurrado para amanhã.", semana: "Empurrado uma semana.", remarcar: "Remarcado.", para: "Transferido para " + b.textContent + "." };
      if (!r.demo) recarregar(msgs[acao]);
    } catch (e) { avisar(e.message, true); }
  });

  // ---- depois de recarregar
  const msg = sessionStorage.getItem("pauta-aviso");
  if (msg) { avisar(msg); sessionStorage.removeItem("pauta-aviso"); }
  const rol = sessionStorage.getItem("pauta-rolagem");
  if (rol) { window.scrollTo(0, Number(rol)); sessionStorage.removeItem("pauta-rolagem"); }
})();
