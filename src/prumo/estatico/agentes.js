/* Agentes de IA: o sócio cria, muda e corta; a pessoa faz a ponte quando a IA não consegue enviar. */
(function () {
  const { $, $$, avisar, enviar, mandar, recarregar, copiar, retomar } = window.Tela;
  const P = window.PRUMO;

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
  $$("[data-acao]").forEach((b) => b.addEventListener("click", async () => {
    const acao = b.dataset.acao;
    if (perguntas[acao] && !await window.PrumoDialogo.confirmar(perguntas[acao])) return;
    com(b, async () => {
      const f = $("form[data-mudar]", b.closest("[data-id]"));
      const r = await enviar(`/${id(b)}/${acao}`, f ? lido(f) : { pode: [] });
      if (acao === "ligar") mostrar(r); else salvou(r);
    });
  }));

  // a ponte: leva o trabalho e traz a resposta
  const onde = P.caminho ?? "/tarefas";
  $$("[data-levar]").forEach((b) => b.addEventListener("click", () => com(b, async () => {
    if (P.demo) return avisar("Demonstração: aqui o trabalho seria copiado.");
    const r = await fetch(`${P.base}${onde}/${id(b)}`).catch(() => { throw new Error("Sem internet. Tente de novo."); });
    if (!r.ok) throw new Error((await r.json().catch(() => ({}))).mensagem || "Não consegui abrir o trabalho.");
    await copiar(await r.text());
  })));
  $$("form[data-trazer]").forEach((f) => f.addEventListener("submit", (ev) => {
    ev.preventDefault();
    const c = Object.fromEntries([...new FormData(f)].filter(([, v]) => v.trim()));
    if (!Object.keys(c).length) return avisar("Cole o que ela escreveu.", { erro: true });
    com($("[type=submit]", f), async () => salvou(await enviar(`${onde}/${id(f)}`, c)));
  }));

  // a IA que só mexe no navegador cola aqui, e lê aqui a resposta
  const dados = $("#dados");
  if (dados) {
    let ultimo = "";
    dados.planilha.addEventListener("change", () => {
      const f = dados.planilha.files[0];
      $(".soltar span", dados).textContent = f ? f.name : "Ou escolha a planilha";
    });
    dados.addEventListener("submit", (ev) => {
      ev.preventDefault();
      com($("[type=submit]", dados), async () => {
        if (P.demo) return avisar("Demonstração: nada foi enviado.");
        const texto = dados.tabela.value.trim(), arquivo = dados.planilha.files[0];
        if (!texto && !arquivo) throw new Error("Cole a tabela ou escolha a planilha.");
        if (texto && arquivo) throw new Error("Mande um de cada vez: a tabela colada ou a planilha.");
        const corpo = new FormData();
        corpo.append("assunto", dados.assunto.value);
        corpo.append("sistema", dados.sistema.value);
        corpo.append("arquivo", arquivo || new File([texto], "colado.csv", { type: "text/csv" }));
        if (ultimo && dados.trocar.checked) corpo.append("no_lugar_de", ultimo);
        const r = await mandar(`${P.base}/dados`, { body: corpo });
        const d = await r.json().catch(() => ({}));
        const linhas = r.ok
          ? [d.entram === undefined
               ? `Chegou. Linhas: ${d.itens}. Novas: ${d.novos}. Já estavam aqui: ${d.repetidos}.`
               : `Chegou. Linhas: ${d.itens ?? 0}. Entram: ${d.entram ?? 0}.`,
             ...d.fora.map((x) => `Fora, ${x.quantos}: ${x.motivo.replace(/\.$/, "")}. ${x.como || ""} Linhas: ${x.linhas.join(", ")}.`),
             ...(d.falta || []), ...(d.avisos || []),
             d.colunas && `Colunas: ${Object.entries(d.colunas).map(([c, v]) => `${c} → ${v}`).join("; ")}.`,
             d.proximo_passo]
          : ["Não entrou.", typeof d.mensagem === "string" ? d.mensagem : "Não consegui ler.", d.proximo_passo || ""];
        const caixa = $("#resposta");
        caixa.className = r.ok ? "atencao certo" : "atencao";
        caixa.replaceChildren(...linhas.filter(Boolean).map((x) => { const p = document.createElement("p"); p.textContent = x; return p; }));
        caixa.hidden = false; caixa.scrollIntoView({ block: "center" });
        if (r.ok) { ultimo = d.id || ""; $("#no-lugar").hidden = !ultimo; dados.trocar.checked = false; dados.tabela.value = ""; dados.planilha.value = ""; $(".soltar span", dados).textContent = "Ou escolha a planilha"; }
      });
    });
  }
  const consulta = $("#consulta"), MOSTRA = 200;
  if (consulta) consulta.addEventListener("submit", (ev) => {
    ev.preventDefault();
    const formato = ev.submitter ? ev.submitter.value : "json", conta = $("#conta"), caixa = $("#linhas");
    com(ev.submitter || $("button", consulta), async () => {
      if (P.demo) return avisar("Demonstração: nada foi consultado.");
      const r = await fetch(`${P.base}/sql`, {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ sql: consulta.sql.value, formato }),
      }).catch(() => { throw new Error("Sem internet. Tente de novo."); });
      conta.hidden = false; caixa.hidden = true;
      if (!r.ok) {
        const d = await r.json().catch(() => ({}));
        conta.textContent = `${typeof d.mensagem === "string" ? d.mensagem : "Não consegui consultar."} ${d.proximo_passo || ""}`;
        return;
      }
      if (formato === "csv") {
        const a = document.createElement("a");
        a.href = URL.createObjectURL(await r.blob()); a.download = "prumo.csv"; a.click();
        setTimeout(() => URL.revokeObjectURL(a.href), 1000);
        conta.textContent = "Planilha baixada: prumo.csv.";
        return;
      }
      const d = await r.json(), fila = (celulas, qual) => {
        const tr = document.createElement("tr");
        celulas.forEach((c) => { const x = document.createElement(qual); x.textContent = c ?? ""; tr.append(x); });
        return tr;
      };
      $("table", caixa).replaceChildren(fila(d.colunas, "th"), ...d.linhas.slice(0, MOSTRA).map((l) => fila(l, "td")));
      conta.textContent = `Linhas: ${d.linhas.length}.` + (d.linhas.length > MOSTRA ? ` Aqui, as ${MOSTRA} primeiras. A planilha traz todas.` : "");
      caixa.hidden = false;
    });
  });
  // o lote de um assento, quando a IA só sabe escrever
  const lote = $("#lote");
  if (lote) lote.addEventListener("submit", (ev) => {
    ev.preventDefault();
    com($("[type=submit]", lote), async () => {
      const t = lote.texto.value;
      let corpo;
      try { corpo = JSON.parse(t.slice(t.indexOf("{"), t.lastIndexOf("}") + 1)); } catch { throw new Error("Não entendi. Peça à IA só o texto da entrega, que começa com { e termina com }."); }
      const r = await enviar(lote.dataset.onde, corpo);
      if (r.demo) return avisar("Demonstração: nada foi enviado.");
      const feito = $("#feito");
      feito.textContent = r.sugestoes === undefined
        ? `${r.mensagem} Olhados: ${r.olhados}. Faltam: ${r.faltam}.`
        : `Sugestões: ${r.sugestoes}. ${r.fora.map((x) => `Linha ${x.linha}, fora: ${x.motivo} ${x.como || ""}`).join(" ")} ${r.proximo_passo}`;
      feito.hidden = false; lote.texto.value = "";
    });
  });
  $$("form[data-ocupar]").forEach((f) => f.addEventListener("submit", (ev) => {
    ev.preventDefault();
    com($("[type=submit]", f), async () => mostrar(await enviar(`/assento/${f.dataset.ocupar}`, { qual: f.qual.value })));
  }));
  // o caderninho: responder ao que a IA propôs, mudar, tirar ou escrever um
  const anotar = async (ident, resposta) => salvou(await enviar("/caderninho", { id: ident, resposta }));
  $$("form[data-caderninho]").forEach((f) => f.addEventListener("submit", (ev) => {
    ev.preventDefault();
    com($("[type=submit]", f), () => anotar(f.dataset.caderninho, f.texto.value.trim()));
  }));
  $$("[data-diz]").forEach((b) => b.addEventListener("click", async () => {
    const x = b.closest("[data-ajuste]");
    if (b.dataset.diz !== "mudar") return com(b, () => anotar(x.dataset.ajuste, b.dataset.diz));
    const novo = await window.PrumoDialogo.pedir("Como deve ficar?", $("p", x).textContent.trim());
    if (novo && novo.trim()) com(b, () => anotar(x.dataset.ajuste, `mudar: ${novo.trim()}`));
  }));
  const visita = $("#visita");
  if (visita) visita.addEventListener("submit", (ev) => {
    ev.preventDefault();
    com(ev.submitter, async () => {
      const r = await enviar("/visita", { situacao: ev.submitter.value, recado: visita.recado.value });
      if (r.demo) return avisar("Demonstração: nada foi enviado.");
      visita.recado.value = ""; avisar(r.mensagem);
    });
  });
  retomar();
})();
