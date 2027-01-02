/* O painel do computador: o item abre ao lado, e várias publicações se validam de uma vez. */
(function () {
  const { $, $$, avisar, pedidoIA, enviar, recarregar, retomar } = window.Tela;
  const P = window.PRUMO;
  const no = (nome, texto, classe) => { const e = document.createElement(nome); if (texto) e.textContent = texto; if (classe) e.className = classe; return e; };
  const bt = (texto, fazer, forte) => { const b = no("button", texto, forte ? "bt f" : "bt"); b.type = "button"; b.addEventListener("click", () => fazer(b)); return b; };
  const lista = (itens) => { const ul = no("ul", "", "itens"); itens.forEach((h) => { const li = no("li"), d = no("div", "", "texto"); d.append(no("b", h.o_que), no("span", h.quem)); li.append(d); ul.append(li); }); return ul; };

  async function agir(botao, rota, corpo) {
    botao.disabled = true;
    try {
      const r = await enviar(rota, corpo);
      if (!r.demo) return recarregar(r.mensagem || "Pronto.");
      avisar("Demonstração: nada foi salvo.");
    } catch (e) { avisar(e.message, { erro: true }); }
    botao.disabled = false;
  }

  // Só o identificador do bloco e a preferência ficam no aparelho.
  $$("section.c > h2").forEach((h, i) => {
    const sec = h.parentElement;
    const chave = ["prumo-bloco", P.perfil, document.body.className, sec.dataset.bloco || i].join(":");
    function ajustar(fechar) {
      sec.classList.toggle("recolhida", fechar);
      b.textContent = fechar ? "＋" : "−";
      b.setAttribute("aria-expanded", String(!fechar));
      b.setAttribute("aria-label", (fechar ? "Expandir " : "Recolher ") + nome);
    }
    const nome = h.textContent.trim();
    const b = bt("", () => {
      const fechar = !sec.classList.contains("recolhida");
      ajustar(fechar);
      try { localStorage.setItem(chave, fechar ? "1" : "0"); } catch {}
    });
    h.append(b);
    ajustar(false);
    try { ajustar(localStorage.getItem(chave) === "1"); } catch {}
  });

  // ---- o item, ao lado
  const gaveta = $("#gaveta"), detalhe = $("#detalhe");
  let pedido = 0, voltarA = null;
  async function buscar(id) {
    if (P.itens[id]) return P.itens[id];
    if (P.demo) return null;
    const r = await fetch(`${P.base}/item/${id}`, { headers: { Accept: "application/json" } }).catch(() => null);
    const d = r ? await r.json().catch(() => ({})) : {};
    if (!r || !r.ok) throw new Error(typeof d.mensagem === "string" ? d.mensagem : "Não consegui abrir. Tente de novo.");
    return (P.itens[id] = d);
  }
  function pronto(texto) {
    const c = no("div", "", "comando"); c.append(no("p", texto), bt("Copiar para a IA", b => pedidoIA(texto, b))); return c;
  }
  function desenhar(d) {
    const f = document.createDocumentFragment(), dl = no("dl");
    f.append(no("h2", d.titulo));
    d.pares.forEach((p) => dl.append(no("dt", p.nome), no("dd", p.valor)));
    f.append(dl);
    if (d.passo) f.append(no("p", d.passo + ".", "porque"));
    if (P.pode && d.conferir) {
      if (d.conta) f.append(no("p", d.conta, "suave"));
      f.append(bt("Sim, a data está certa", (b) => agir(b, "/conferir", { id: d.id, certo: true }), true), " ");
    }
    if (P.pode && d.feito) f.append(bt("Já fiz", (b) => agir(b, "/tarefa", { id: d.id, feito: true }), true), " ");
    if (d.trabalho) {
      const a = no("a", d.conferir ? "Corrigir, ou ver os arquivos" : "Arquivos e entrega", "bt");
      a.href = P.demo ? "#" : `${P.base}/trabalho/${d.id}`; f.append(a);
    }
    if (!P.demo && P.organizar && ["prazo","tarefa","processo","caso","cliente","publicacao"].includes(d.tipo)) {
      const a = no("a", d.trabalho ? "Etapas e delegação" : "Criar prazo", "bt");
      a.href = P.base + "/prazos?" + (d.trabalho || d.tipo === "publicacao" ? "origem" : d.tipo) + "=" + encodeURIComponent(d.id);
      f.append(" ", a);
    }
    if (!P.demo && (d.processo || d.tipo === "processo")) {
      const a = no("a","Histórico de prazos","bt");
      a.href = P.base + "/lista?tipo=prazo&situacao=todas&processo=" + encodeURIComponent(d.processo || d.id);
      f.append(" ", a);
    }
    if (d.comando) f.append(pronto(d.comando));
    const partes = no("div", "", "partes");
    if (d.teor) {
      const bloco = no("details");
      bloco.append(no("summary","Ler publicação completa"), no("p",d.teor,"teor todo"));
      partes.append(bloco);
    }
    if (d.texto) partes.append(no("h3", "Anotações"), no("p", d.texto, "teor"));
    if (d.historico.length) partes.append(no("h3", "O que já houve"), lista(d.historico));
    f.append(partes);
    return f;
  }
  async function abrir(id, de) {
    const meu = ++pedido, dentro = detalhe && $("#meus") ? detalhe : $("div", gaveta);
    voltarA = de;
    try {
      const d = await buscar(id);
      if (meu !== pedido) return;
      if (!d) return avisar("Demonstração: aqui o item abriria ao lado.");
      dentro.replaceChildren(desenhar(d)); dentro.scrollTop = 0;
      if (dentro !== detalhe) { gaveta.hidden = false; gaveta.scrollTop = 0; $("main").inert = true; $("nav").inert = true; $(".fechar", gaveta).focus(); }
      $$("tr[data-abre]").forEach((t) => t.setAttribute("aria-selected", t.dataset.abre === id));
    } catch (e) { avisar(e.message, { erro: true }); }
  }
  const fechar = () => { pedido++; gaveta.hidden = true; $("main").inert = false; $("nav").inert = false; if (voltarA) voltarA.focus(); };
  $(".fechar", gaveta).addEventListener("click", fechar);
  document.addEventListener("keydown", (ev) => {
    if (ev.key === "Escape" && !gaveta.hidden) fechar();
    if (ev.key === "Enter" && ev.target.matches("tr")) ev.target.click();
  });
  document.addEventListener("click", (ev) => {
    const a = ev.target.closest("[data-abre]"), r = ev.target.closest("[data-rota]");
    if (a) return abrir(a.dataset.abre, a);
    if (r) return agir(r, r.dataset.rota, JSON.parse(r.dataset.corpo));
    if (!gaveta.hidden && !ev.target.closest("#gaveta, #aviso")) fechar();
  });

  // ---- as publicações
  const linhas = $$("tr[data-n]"), quem = {};
  const marcas = (monte) => $$(`[data-marca=${monte}]`), marcadas = (monte) => marcas(monte).filter((m) => m.checked);
  const da = (el) => P.linhas[el.closest("tr").dataset.n];
  function contar() {
    $$("[data-lote]").forEach((b) => {
      const prazo = b.dataset.lote === "prazo", n = marcadas(prazo ? "com_voce" : "ciencia").length;
      b.hidden = !marcas(prazo ? "com_voce" : "ciencia").length;
      b.disabled = !n || n > P.porOk;
      const que = prazo ? "Validar" : "Registrar ciência de";
      b.textContent = n > P.porOk ? `No máximo ${P.porOk} por vez` : n ? `${que} ${n} ${n === 1 ? "marcada" : "marcadas"}` : prazo ? "Nenhuma marcada" : "Registrar ciência";
    });
    const t = $("#todas"), claras = marcas("com_voce");
    if (t) { t.checked = claras.length > 0 && claras.every((m) => m.checked); t.disabled = !claras.length || !P.pode; }
  }
  function comDestaque(p, x) {
    const i = x.trecho ? x.texto.indexOf(x.trecho) : -1;
    if (i < 0) p.textContent = x.texto;
    else p.append(x.texto.slice(0, i), no("mark", x.trecho), x.texto.slice(i + x.trecho.length));
    return p;
  }
  function ler(tr) {
    const x = da(tr), f = document.createDocumentFragment();
    linhas.forEach((t) => t.setAttribute("aria-selected", t === tr));
    f.append(no("h2", `${x.cliente}: ${x.monte === "ciencia" ? "só ciência" : x.o_que}`));
    if (x.regra && x.regra !== x.porque) f.append(no("p", x.regra));
    if (x.editar_regra && !P.demo && P.pode) {
      const regras = no("a", "Regras de distribuição", "bt");
      regras.href = P.base + "/chegou?regras=1#" + x.id;
      f.append(regras, " ");
    }
    if (x.porque) f.append(no("p", `Por que está em dúvida: ${x.porque}.`, "porque"));
    f.append(comDestaque(no("p", "", "teor"), x));
    if (x.longo) {
      const lerTudo = bt("Ler publicação completa", async b => {
        b.disabled = true;
        try {
          const d = await buscar(x.id);
          const p = comDestaque(no("p", "", "teor todo"), {...x, texto:d.teor});
          const resumo = b.previousElementSibling;
          b.textContent = "Recolher texto";
          resumo.replaceWith(p);
          b.replaceWith(bt("Recolher texto", voltar => { p.replaceWith(resumo); voltar.replaceWith(lerTudo); lerTudo.textContent="Ler publicação completa"; lerTudo.focus(); }));
        } catch(err) { avisar(err.message,{erro:true}); }
        finally { b.disabled = false; }
      });
      f.append(lerTudo, " ");
    }
    if (P.organizar && !P.demo) {
      const a=no("a","Criar prazo","bt");
      a.href=P.base+"/prazos?origem="+encodeURIComponent(x.id);
      f.append(a, " ");
    }
    const longe = no("a", !x.aqui ? "Resolver em Chegou" : x.datas.length || x.monte === "ciencia" ? "Outro destino" : P.organizar && !P.demo ? "Outras opções" : "Definir o prazo", x.aqui && (x.datas.length || x.monte === "ciencia") ? "bt" : "bt f");
    longe.href = P.demo ? "chegou.html" : `${P.base}/chegou#${x.id}`;
    if (x.aqui && P.pode) {
      x.datas.forEach((o, i) => {
        const l = no("label", "", "op"), r = no("input"), s = no("span");
        r.type = "radio"; r.name = "data"; r.value = i + 1; r.checked = x.datas.length === 1;
        s.append(no("b", `Fatal: ${o.dita}`), no("span", o.leitura), no("span", o.conta)); o.avisos.forEach((a) => s.append(no("span", a)));
        l.append(r, s); f.append(l);
      });
      if (x.datas.length) f.append(bt("Validar esta", (b) => {
        const r = $("[name=data]:checked", detalhe);
        if (!r) return avisar("Escolha uma das datas.", { erro: true });
        const o = x.datas[r.value - 1], campos = { escolha: Number(r.value), vista: o.data };
        if (quem[x.id]) campos.responsavel = quem[x.id];
        agir(b, "/triar", { id: x.id, versao: x.versao, destino: "prazo", campos });
      }, true), " ");
      f.append(bt("Só ciência", (b) => {
        if ($("textarea", detalhe)) return;
        const l = no("label", "Por que não precisa de nada?", "campo"), t = no("textarea"); t.rows = 2; t.maxLength = 500; l.append(t);
        b.replaceWith(l); l.after(bt("Registrar ciência", (c) => t.value.trim() ? agir(c, "/triar", { id: x.id, versao: x.versao, destino: "ciencia", campos: {}, motivo: t.value.trim() }) : t.focus()), " ");
        t.focus();
      }), " ");
    }
    f.append(longe);
    if (x.comando) f.append(pronto(x.comando));
    const partes = no("div", "", "partes"); f.append(partes);
    detalhe.replaceChildren(f); detalhe.scrollTop = 0;
    if (x.caso_id) buscar(x.caso_id).then((d) => { if (d && d.historico.length) partes.append(no("h3", "O que já houve neste caso"), lista(d.historico)); }).catch(() => partes.append(no("p", "Não consegui trazer o histórico do caso.", "vazio")));
  }
  linhas.forEach((tr) => tr.addEventListener("click", (ev) => { if (!ev.target.closest("input, select")) ler(tr); }));
  $$("[data-marca]").forEach((m) => m.addEventListener("change", contar));
  if ($("#todas")) $("#todas").addEventListener("change", (ev) => { marcas("com_voce").forEach((m, i) => (m.checked = ev.target.checked && i < P.porOk)); contar(); });
  $$("[data-quem]").forEach((s) => s.addEventListener("change", () => {
    const x = da(s);
    if (x.distribuir && s.value) return agir(s, "/pendencias", { id: x.caso_id, resposta: s.value });
    quem[x.id] = s.value; avisar("Vale só para este prazo, quando você validar.");
  }));
  if ($("#para-todas")) $("#para-todas").addEventListener("change", (ev) => {
    marcadas("com_voce").forEach((m) => { const s = $("[data-quem]", m.closest("tr")); if (s && !da(m).distribuir && ev.target.value) { s.value = ev.target.value; quem[da(m).id] = s.value; } });
  });
  $$("[data-lote]").forEach((b) => b.addEventListener("click", () => {
    const prazo = b.dataset.lote === "prazo";
    const itens = marcadas(prazo ? "com_voce" : "ciencia").map((m) => { const x = da(m); return { id: x.id, versao: x.versao, data: prazo ? x.provavel : "", quem: quem[x.id] || "" }; });
    agir(b, "/validar", { itens, destino: b.dataset.lote });
  }));
  contar();
  const meu = $("#meus tr[data-abre]");
  if (meu && (!P.demo || P.itens[meu.dataset.abre])) abrir(meu.dataset.abre, null);
  if (linhas.length) ler(linhas.find((t) => t.classList.contains("duvida")) || linhas[0]);

  // quem volta à página depois de um tempo vê o que há agora, e não o de antes
  const aberta = Date.now();
  document.addEventListener("visibilitychange", () => { if (!document.hidden && !document.body.dataset.fio && !P.demo && gaveta.hidden && !$("textarea") && Date.now() - aberta > 300000) location.reload(); });
  retomar();
})();
