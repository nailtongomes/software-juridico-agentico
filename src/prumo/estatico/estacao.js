import { mostrarCobertura } from "./estacao-cobertura.js";
import { esc, br, tipo, duracao } from "./estacao-formato.js";
import {
  dados,
  mapa,
  todos,
  atualizarDados,
  pessoa,
  prazo,
  cliente,
} from "./estacao-dados.js";
import { preferenciasDoPerfil } from "./estacao-preferencias.js";
import { renderizarFilas } from "./estacao-filas.js";
import { criarEditor } from "./estacao-editor.js";
import { montarGestao } from "./estacao-equipe.js";
/* A mesa continua montada durante a consulta de um registro e a preparação de um prazo. */
(async function () {
  const url = new URL(location.href),
    P = window.PRUMO;
  if (url.searchParams.has("ver")) return;
  const host = document.createElement("div"),
    root = host.attachShadow({ mode: "open" });
  root.append(document.querySelector("#vista-estacao").content.cloneNode(true));
  const $ = (s) => root.querySelector(s),
    $$ = (s) => [...root.querySelectorAll(s)];
  const mobile = () => matchMedia("(max-width:900px)").matches;
  const { enviar } = window.Tela;
  const tela = matchMedia("(max-width:900px)");
  const posicionar = () =>
    $(tela.matches ? "header" : "nav").append($("#novo"));
  posicionar();
  tela.addEventListener("change", posicionar);
  let vista = "hoje",
    foco = "",
    atual = "",
    relogio,
    ordem = 0;
  const { ler, salvar } = preferenciasDoPerfil(P.perfil, avisar);
  function avisar(t) {
    const a = $("#aviso-mesa");
    a.textContent = t;
    a.hidden = false;
    clearTimeout(relogio);
    relogio = setTimeout(() => (a.hidden = true), 5500);
  }
  async function obter(rota) {
    const r = await fetch(P.base + rota, { cache: "no-store" });
    if (!r.ok)
      throw Error(
        "Não consegui carregar. Atualize a mesa ou abra seu link novamente.",
      );
    return r.json();
  }
  const secoes = {
    pessoais: "Meus prazos de hoje e atrasados",
    proximos: "Meus próximos prazos",
    prioridade: "Prazos dos colegas",
    decidir: "Entregas para revisar",
    entradas: "Publicações novas",
    maquinas: "Trabalho delegado às IAs",
    encontros: "Compromissos",
  };
  let ocultas = ler("ocultas", []),
    modelos = ler("modelos", []);
  const editorPrazos = criarEditor({
    $,
    $$,
    modelos,
    enviar,
    detalhe,
    avisar,
    P,
    voltar,
    carregar,
    navegar,
    escolher,
  });
  const { editor, preverCarga, alterarModelo, etapa, memorizar, descartar } =
    editorPrazos;
  function listar() {
    renderizarFilas({
      $,
      $$,
      atual,
      vista,
      foco,
      ocultas,
      secoes,
      ler,
      salvar,
    });
  }
  function mostrarAlertas({ diario, sem_contato, etapas, cobertura, balanco }) {
    const resumo = $("#balanco");
    resumo.hidden = !balanco;
    if (balanco) {
      resumo.innerHTML =
        "<summary><b>Fechamento do escritório</b> · " +
        esc(br(balanco.dia)) +
        "</summary>" +
        Object.values(balanco.grupos)
          .map((g) => {
            const titulo = esc(g.titulo) + " · " + g.total;
            if (!g.total) return "<p>" + titulo + "</p>";
            return (
              "<details><summary>" +
              titulo +
              "</summary>" +
              g.itens
                .map(
                  (x) =>
                    '<button class="vinculo" data-id="' +
                    esc(x.id) +
                    '">' +
                    esc(x.titulo) +
                    "</button>",
                )
                .join("") +
              (g.total > 10 ? "<p>Primeiros dez itens</p>" : "") +
              "</details>"
            );
          })
          .join("") +
        "<p>" +
        esc(balanco.aviso) +
        "</p>";
    }
    mostrarCobertura($("#cobertura"), cobertura);
    const painel = $("#supervisao");
    const total = diario.length + sem_contato.length + etapas.length;
    painel.hidden = !total;
    painel.innerHTML =
      "<summary><b>Precisa de atenção · " +
      total +
      "</b> · Escritório</summary>" +
      diario.map((t) => "<p><b>DJEN</b> · " + esc(t) + "</p>").join("") +
      sem_contato
        .map(
          (nome) =>
            "<p><b>" +
            esc(nome) +
            "</b> · Sem contato há 24 h ou mais. Confira a conexão ou transfira a fila.</p>",
        )
        .join("") +
      etapas
        .map((x) => {
          const n = mapa.get(x.id);
          return (
            '<button class="vinculo" data-id="' +
            esc(x.id) +
            '"><b>' +
            esc(x.motivo) +
            "</b> · " +
            esc(n.quem) +
            (x.ate ? " · " + esc(br(x.ate)) : "") +
            "<br>" +
            esc(n.titulo) +
            "</button>"
          );
        })
        .join("");
  }
  async function carregar() {
    const seq = ++ordem,
      d = await obter("/estacao");

    if (seq !== ordem) return;
    atualizarDados(d);
    mostrarAlertas(d.supervisao);
    editorPrazos.atualizarModelos();
    if (atual && !mapa.has(atual)) atual = "";
    const f = $("#filtro"),
      t = f.value;
    f.innerHTML =
      '<option value="">Todas as etiquetas</option>' +
      [...new Set(todos.flatMap((n) => n.etiquetas))]
        .sort()
        .map((x) => "<option>" + esc(x) + "</option>")
        .join("");
    if ([...f.options].some((o) => o.value === t)) f.value = t;
    listar();
  }
  function detalhe() {
    $("#corpo").classList.add("detalhando");
    $("aside").scrollTop = 0;
    if (mobile()) $("#corpo").scrollTop = 0;
  }
  function voltar() {
    $("#corpo").classList.remove("detalhando");
    $("#editor").hidden = true;
    $("#ficha").hidden = false;
  }
  function navegar(k) {
    vista = k;
    foco = "";
    atual = "";
    $("#ficha").replaceChildren();
    if ($("#editor").hidden) $("aside").scrollTop = 0;
    $("#busca").value = "";
    $("#opcoes").hidden = true;
    $("#corpo").classList.remove("detalhando");
    $("main").scrollTop = 0;
    listar();
  }
  const retorno = '<button data-voltar class="retorno">‹ Voltar</button>';
  function escolher(id) {
    atual = id;
    listar();
    voltar();
    detalhe();
    const n = mapa.get(id);
    if (!n) return;
    const pub = n.tipo === "publicacao",
      vivo = prazo(n) && n.aberto;
    const proc = n.tipo === "processo" ? n.id : n.processo;
    const cli = n.tipo === "cliente" ? n.id : n.cliente;
    const liga = todos.filter(
      (x) =>
        x.id !== id &&
        (x.origem === id ||
          x.id === n.origem ||
          x.id === cli ||
          x.id === proc ||
          (n.tipo === "cliente" && x.cliente === id) ||
          (n.tipo === "processo" && x.processo === id)),
    );
    const resumo = ["cliente", "processo"].includes(n.tipo)
      ? '<div class="atalhos-vinculos">' +
        [
          ["Prazos abertos", (x) => prazo(x) && x.aberto],
          [
            "Publicações novas",
            (x) => x.tipo === "publicacao" && x.estado === "nova",
          ],
          ["Processos", (x) => x.tipo === "processo"],
        ]
          .map(([nome, teste]) => {
            const lista = liga.filter(teste);
            return lista.length
              ? '<button data-id="' +
                  esc(lista[0].id) +
                  '">' +
                  nome +
                  " · " +
                  lista.length +
                  "</button>"
              : "";
          })
          .join("") +
        "</div>"
      : "";
    let a = "";
    if (
      vivo ||
      ["cliente", "processo"].includes(n.tipo) ||
      (pub && n.estado === "nova")
    )
      a +=
        '<button class="forte" data-criar="' +
        id +
        '">' +
        (vivo ? "＋ Adicionar etapa" : "＋ Criar prazo") +
        "</button>";
    if (vivo) a += '<button id="adiar">Adiar</button>';
    if (vivo && n.tipo === "tarefa" && n.estado !== "aguardando")
      a += '<button data-acao="feito">Concluir</button>';
    if (vivo && n.tipo === "prazo")
      a +=
        '<button class="forte" id="cumprir">Registrar cumprimento</button><button data-acao="dispensar">Dispensar</button>';
    if (prazo(n))
      a +=
        '<button data-abrir="/trabalho/' + id + '">Arquivos e entrega</button>';
    if (n.decisao)
      a =
        '<button class="forte" data-abrir="/caixa?ver=lista&amp;conferir=' +
        encodeURIComponent(n.conferir) +
        "#conferir-" +
        encodeURIComponent(n.conferir) +
        '">' +
        esc(n.decisao) +
        "</button>" +
        a;
    if (pub && n.estado === "nova")
      a +=
        '<button data-acao="ciencia">Só ciência</button><button data-abrir="/chegou#' +
        id +
        '">Outros destinos</button>';
    const contexto = [
      n.sigiloso ? "Sigiloso" : "",
      cliente(n),
      mapa.get(n.processo)?.titulo,
      n.quem,
      br(n.data),
      n.interna ? "Interna " + br(n.interna) : "",
      n.revisor ? "Revisão · " + n.revisor : "",
      n.minutos ? n.minutos + " min" : "",
    ].filter(Boolean);
    $("#ficha").innerHTML =
      "<section>" +
      retorno +
      "<small>" +
      esc(tipo[n.tipo]) +
      (n.estado ? " · " + esc(n.estado.replaceAll("_", " ")) : "") +
      "</small><h2>" +
      esc(n.titulo) +
      "</h2><p>" +
      esc(contexto.join(" · ")) +
      "</p>" +
      (vivo ? '<div id="progresso" aria-live="polite"></div>' : "") +
      (pub
        ? "<p>Entrada · " +
          br(n.entrada) +
          " às " +
          esc(n.chegada.slice(11)) +
          (new Set(n.origens_djen.map((o) => o.codigo)).size > 1
            ? "<br><strong>Confira os atos antes de decidir. Há mais de um código DJEN.</strong>"
            : "") +
          n.origens_djen
            .map((o) => "<br>DJEN " + esc(o.codigo) + " · " + esc(o.via))
            .join("") +
          '</p><p class="ia">' +
          (n.resposta_min != null
            ? "Primeira proposta · " +
              esc(n.primeira_ia || "IA") +
              " em " +
              duracao(n.resposta_min) +
              "<br>"
            : n.triagem.length
              ? "Aguardando há " + duracao(n.espera_min) + "<br>"
              : "") +
          esc(
            (n.estado !== "nova" ? "Tratamento registrado" : n.sugestao) ||
              (n.triagem.length
                ? "Triagem até " + br(n.entrada) + " · " + n.triagem.join(", ")
                : "Aguardando a equipe"),
          ) +
          '</p><p class="ler" id="integra">' +
          esc(n.trecho) +
          "</p>"
        : "") +
      resumo +
      '<div class="acoes">' +
      a +
      '</div><div id="acao"></div>' +
      (n.tipo !== "compromisso"
        ? '<form id="rotular"><label>Etiquetas compartilhadas<input name="tags" placeholder="Ex. contratos, urgente" value="' +
          esc(n.etiquetas.join(", ")) +
          '"></label><button>Salvar etiquetas</button></form>'
        : "") +
      (dados.socio && n.tipo !== "compromisso"
        ? '<button id="leitores" aria-expanded="false">Quem pode ver?' +
          (n.tipo === "processo" ? " · Gerir equipe e sigilo" : "") +
          '</button><div id="perfis" aria-live="polite" hidden></div>'
        : "") +
      '<button id="pedir">Copiar pedido para IA</button></section>' +
      (liga.length
        ? "<section><h3>Histórico e vínculos</h3>" +
          liga
            .map(
              (x) =>
                '<button class="vinculo" data-id="' +
                x.id +
                '"><small>' +
                esc(tipo[x.tipo]) +
                " · " +
                [br(x.data), x.quem, x.estado?.replaceAll("_", " ")]
                  .filter(Boolean)
                  .map(esc)
                  .join(" · ") +
                "</small><br>" +
                esc(x.titulo) +
                "</button>",
            )
            .join("") +
          "</section>"
        : "");
    if (vivo && n.tem_progresso) {
      const bloco = $("#progresso");
      obter("/item/" + id)
        .then(({ progresso: p }) => {
          if (!p || !bloco.isConnected) return;
          bloco.innerHTML =
            "<h3>Onde parou</h3><small>" +
            esc(p.autor) +
            " · " +
            esc(br(p.quando.slice(0, 10)) + " às " + p.quando.slice(11, 16)) +
            " · Sem revisão</small><p>" +
            esc(p.feito) +
            "</p><p><b>Próximo passo</b> " +
            esc(p.proximo) +
            "</p>" +
            (p.pendencia
              ? "<p><b>Pendência</b> " + esc(p.pendencia) + "</p>"
              : "");
        })
        .catch(() => {
          bloco.textContent = "Não foi possível consultar o progresso.";
        });
    }
    if (pub)
      obter("/item/" + id)
        .then((r) => {
          if (atual === id && $("#integra")) $("#integra").textContent = r.teor;
        })
        .catch(() =>
          avisar("Falha ao buscar a íntegra. Abra novamente antes de decidir."),
        );
  }
  function guia() {
    return P.base.startsWith("/demonstracao/")
      ? "Simulação do Prumo. Não execute ações reais. Guia MCP de referência https://prumo.n3wizards.com/llms.txt"
      : "Conecte-se ao Prumo com minha autorização. Guia " +
          location.origin +
          "/llms.txt · MCP " +
          location.origin +
          "/mcp";
  }
  async function copiar(texto) {
    await navigator.clipboard.writeText(texto);
    avisar("Copiado. Cole na IA de sua escolha.");
  }
  function configurar() {
    voltar();
    detalhe();
    atual = "";
    const agentes = dados.equipe.filter((p) => p.papel === "agente");
    const escala = dados.socio
      ? `<h3>Plantão de advogados</h3>
      <p>Quem entra na escala confere as OABs e divide as publicações novas sem vínculo. Os casos mantêm suas permissões.</p>
      ${
        dados.equipe
          .filter((p) => p.papel === "advogado")
          .map(
            (p) =>
              `<p>${esc(p.nome)} · ${p.plantao ? "No plantão" : "Fora do plantão"}
        <button data-plantao="${esc(p.id)}">${p.plantao ? "Retirar" : "Incluir"}</button></p>`,
          )
          .join("") || "Cadastre um advogado em Mais."
      }`
      : "";
    $("#ficha").innerHTML =
      "<section>" +
      retorno +
      '<h2 id="configuracao">Triagem das publicações</h2>' +
      escala +
      "<h3>Agentes de IA</h3><p>Ao ativar, a IA vê as publicações novas e os cadastros permitidos para identificar cliente e processo. A proposta fica para conferência humana.</p>" +
      agentes
        .map(
          (p) =>
            "<p>" +
            esc(p.nome) +
            " · " +
            (p.triagem ? "Ativa" : "Desligada") +
            " " +
            (dados.socio
              ? '<button data-triagem="' +
                p.id +
                '">' +
                (p.triagem ? "Desativar" : "Ativar") +
                "</button>"
              : "") +
            "</p>",
        )
        .join("") +
      (!agentes.length ? "Cadastre uma IA da equipe em Mais." : "") +
      "</section>";
  }
  function secundario(rota) {
    $("#janela").textContent =
      "Prumo · " + (rota.startsWith("/trabalho") ? "Entrega" : "Escritório");
    $("iframe").src = P.base + rota;
    $("dialog").showModal();
  }
  async function agir(acao, extra = {}) {
    const n = mapa.get(atual);
    const resultado = await enviar("/estacao", {
      id: atual,
      versao: n?.versao || 0,
      acao,
      ...extra,
    });
    await carregar();
    if (acao === "triagem" || acao === "plantao") configurar();
    else if (mapa.has(atual)) escolher(atual);
    avisar(
      [
        resultado.mensagem || "Alteração registrada.",
        ...(resultado.alertas || []),
      ].join(" "),
    );
  }
  function preferencias() {
    const caixa = $("#opcoes");
    caixa.hidden = !caixa.hidden;
    caixa.innerHTML =
      "<h3>Seções da minha mesa</h3>" +
      Object.entries(secoes)
        .map(
          ([k, t]) =>
            '<label><input type="checkbox" data-secao="' +
            k +
            '" ' +
            (!ocultas.includes(k) ? "checked" : "") +
            ">" +
            t +
            "</label>",
        )
        .join("") +
      '<div class="acoes"><button id="restaurar">Mostrar e expandir todas</button>' +
      dados.colecao.modelos
        .map(
          (m) =>
            '<button data-apagar="' +
            esc(m.nome) +
            '">Excluir do perfil · ' +
            esc(m.nome) +
            "</button>",
        )
        .join("") +
      modelos
        .map(
          (m, i) =>
            '<button data-excluir="' +
            i +
            '">Excluir deste navegador · ' +
            esc(m.nome) +
            "</button>",
        )
        .join("") +
      "</div>";
  }
  root.addEventListener("change", (e) => {
    const k = e.target.dataset.secao;
    if (k) {
      ocultas = $$("[data-secao]:not(:checked)").map((c) => c.dataset.secao);
      salvar("ocultas", ocultas);
      listar();
    }
  });
  root.addEventListener("submit", (e) => {
    if (e.target.id === "rotular") {
      e.preventDefault();
      agir("etiquetas", {
        etiquetas: e.target.elements.tags.value.split(","),
      }).catch((err) => avisar(err.message));
    }
  });
  async function clique(b) {
    const d = b.dataset;
    if (d.fila !== undefined) {
      const anterior = foco;
      foco = foco === d.fila && b.closest("#fluxo") ? "" : d.fila;
      vista = "hoje";
      $("#opcoes").hidden = true;
      if ($("#editor").hidden) {
        atual = "";
        $("#ficha").replaceChildren();
        voltar();
        $("aside").scrollTop = 0;
      }
      $("main").scrollTop = 0;
      listar();
      $("#fluxo [data-fila=" + (foco || anterior || "revisao") + "]").focus();
      return;
    }
    if (d.vista) return navegar(d.vista);
    if (d.id) return escolher(d.id);
    if (d.abrir) return secundario(d.abrir);
    if (d.voltar !== undefined) {
      const anterior = atual;
      atual = "";
      $("#ficha").replaceChildren();
      voltar();
      listar();
      $("aside").scrollTop = 0;
      const origem = $$("#lista [data-id],#resumo-mesa [data-id]").find(
        (x) => x.dataset.id === anterior && x.getClientRects().length,
      );
      (origem || $("#inicio")).focus({ preventScroll: true });
      return;
    }
    if (d.remover !== undefined) {
      b.closest(".etapa").remove();
      return preverCarga();
    }
    if (d.apagar) {
      if (
        !(await window.PrumoDialogo.confirmar(
          "Excluir o modelo “" +
            d.apagar +
            "” do seu perfil em todos os aparelhos?",
        ))
      )
        return;
      await alterarModelo("excluir_modelo", d.apagar);
      $("#opcoes").hidden = true;
      return preferencias();
    }
    if (d.excluir !== undefined) {
      if (
        !(await window.PrumoDialogo.confirmar(
          "Excluir este modelo do navegador?",
        ))
      )
        return;
      modelos.splice(Number(d.excluir), 1);
      salvar("modelos", modelos);
      editorPrazos.atualizarModelos();
      $("#opcoes").hidden = true;
      return preferencias();
    }
    if (d.plantao) {
      const p = pessoa(d.plantao);
      if (
        await window.PrumoDialogo.confirmar(
          p.plantao
            ? `Retirar ${p.nome} do plantão de publicações?`
            : `Permitir a ${p.nome} conferir as OABs e tratar publicações novas sem vínculo?`,
        )
      )
        await agir("plantao", {
          id: p.id,
          versao: p.versao_triagem,
          ativa: !p.plantao,
        });
      return;
    }
    if (d.triagem) {
      const p = pessoa(d.triagem);
      if (
        await window.PrumoDialogo.confirmar(
          (p.triagem ? "Desativar" : "Ativar") +
            " a triagem por " +
            p.nome +
            "?",
        )
      )
        await agir("triagem", { id: p.id, ativa: !p.triagem });
      return;
    }
    if (b.id === "cumprir") {
      const n = mapa.get(atual);
      const mensagem = await window.PrumoDialogo.pedir(
        n.titulo + " · O que foi feito? Uma frase basta.",
        "",
        "Registrar cumprimento",
        "Marcar como cumprido",
      );
      if (mensagem)
        await agir("cumprir", { mensagem, id: n.id, versao: n.versao });
      return;
    }
    if (d.acao) {
      if (
        await window.PrumoDialogo.confirmar(
          b.textContent + " · " + mapa.get(atual).titulo + "?",
        )
      )
        await agir(d.acao);
      return;
    }
    if (d.criar || b.id === "novo") {
      if (editorPrazos.rascunho && !d.criar) {
        $("#editor").hidden = false;
        $("#ficha").hidden = true;
        return detalhe();
      }
      if (
        editorPrazos.rascunho &&
        !(await window.PrumoDialogo.confirmar(
          "Descartar o rascunho e iniciar outro prazo?",
        ))
      )
        return;
      return editor(d.criar || "");
    }
    switch (b.id) {
      case "inicio":
        return navegar("hoje");
      case "mais":
        return secundario("/mais");
      case "fechar":
        return $("dialog").close();
      case "configurar":
        return configurar();
      case "atualizar":
        await carregar();
        if (atual && mapa.has(atual) && $("#editor").hidden) escolher(atual);
        return avisar("Mesa atualizada.");
      case "copiar":
        return copiar(guia());
      case "leitores": {
        const painel = $("#perfis");
        if (!painel.hidden) {
          painel.hidden = true;
          b.setAttribute("aria-expanded", "false");
          return;
        }
        b.disabled = true;
        try {
          const r = await obter(
            "/estacao/" + encodeURIComponent(atual) + "/leitores",
          );
          const assunto = r.assunto;
          const contexto = assunto
            ? [
                assunto.sigiloso
                  ? "Assunto sigiloso"
                  : "Assunto sem sigilo adicional",
                assunto.responsavel
                  ? "Responsável · " + assunto.responsavel
                  : "",
                assunto.controlador
                  ? "Controladoria · " + assunto.controlador
                  : "",
              ]
                .filter(Boolean)
                .map(esc)
                .join("<br>")
            : "";
          painel.innerHTML =
            (contexto ? "<p>" + contexto + "</p>" : "") +
            "<p><b>Pessoas com acesso</b><br>" +
            esc(r.pessoas.join(", ") || "Nenhuma") +
            "</p><p><b>IAs da equipe</b><br>" +
            esc(r.ias.join(", ") || "Nenhuma") +
            "</p><small>Perfis com acesso agora. Uma IA conectada em nome de uma pessoa usa as permissões dela.</small>";
          if (r.gestao && painel.isConnected) {
            const id = atual;
            montarGestao(painel, r.gestao, mapa.get(id), {
              enviar,
              avisar,
              carregar,
              aposSalvar() {
                if (atual === id) escolher(id);
              },
            });
          }
          painel.hidden = false;
          b.setAttribute("aria-expanded", "true");
        } finally {
          b.disabled = false;
        }
        return;
      }
      case "pedir":
        return copiar(
          guia() +
            "\nConsulte o item " +
            atual +
            " e proponha os próximos passos. Aguarde minha confirmação.",
        );
      case "incluir":
        if ($$(".etapa").length < 10) {
          etapa();
          preverCarga();
          $(".etapa:last-child input").focus();
        }
        return;
      case "guardar":
        return memorizar();
      case "minimizar":
        return voltar();
      case "cancelar":
        return descartar();
      case "personalizar":
        if (vista !== "hoje" || foco) navegar("hoje");
        voltar();
        return preferencias();
      case "restaurar":
        ocultas = [];
        salvar("ocultas", []);
        Object.keys(secoes).forEach((k) => salvar("fechado:" + k, false));
        listar();
        return preferencias();
      case "adiar":
        $("#acao").innerHTML =
          '<label>Nova data interna<input type="date" id="nova-data" min="' +
          dados.hoje +
          '"></label><button id="mover">Salvar data interna</button>';
        return;
      case "mover":
        return agir("adiar", { data: $("#nova-data").value });
    }
  }
  root.addEventListener("click", (e) => {
    const b = e.target.closest("button");
    if (!b) return;
    clique(b).catch((err) => avisar(err.message));
  });
  $("dialog").onclose = () => {
    $("iframe").removeAttribute("src");
    carregar().catch((err) => avisar(err.message));
  };
  $("#busca").oninput = listar;
  $("#filtro").onchange = listar;
  try {
    await carregar();
    document.body.append(host);
    for (const el of document.body.children)
      if (el !== host && el.matches("nav,main,aside")) el.hidden = true;
    if (url.searchParams.get("rapido") === "novo") editor();
  } catch (err) {
    window.Tela.avisar(err.message);
  }
})();
