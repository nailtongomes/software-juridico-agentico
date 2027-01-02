import { mostrarCobertura } from "./estacao-cobertura.js";
import {
  esc,
  br,
  tipo,
  duracao,
  falar,
  falta,
  nome,
} from "./estacao-formato.js";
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
import { renderizarFilas, recortes, comecar } from "./estacao-filas.js";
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
  let vista = "prazo",
    quem = "",
    atual = "",
    trilha = [],
    parada = null,
    ordem = 0;
  const { ler, salvar } = preferenciasDoPerfil(P.perfil, avisar);
  /* O aviso fica até a pessoa fechar ou fazer outra coisa: quem foi interrompido não o perde. */
  function avisar(t) {
    $("#aviso-mesa span").textContent = t;
    $("#aviso-mesa").hidden = false;
  }
  async function obter(rota) {
    const r = await fetch(P.base + rota, { cache: "no-store" });
    if (!r.ok)
      throw Error(
        "Não consegui carregar. Atualize a mesa ou abra seu link novamente.",
      );
    return r.json();
  }
  let modelos = ler("modelos", []);
  const editorPrazos = criarEditor({
    $,
    $$,
    modelos,
    salvar,
    enviar,
    detalhe,
    avisar,
    P,
    voltar,
    carregar,
    navegar,
    escolher,
  });
  const { editor, preverCarga, etapa, memorizar, descartar } = editorPrazos;
  function listar() {
    renderizarFilas({ $, $$, atual, vista, quem });
    marcar();
  }
  const linhas = () =>
    $$("#lista .row").filter((x) => x.getClientRects().length);
  /* O prumo para no item aberto: é o lugar para onde a pessoa volta. */
  function marcar() {
    let aqui;
    const ponto = trilha[0] || atual;
    for (const x of linhas()) {
      const eu = x.dataset.id === ponto;
      if (eu && !aqui) aqui = x;
      x.classList.toggle("selecionada", eu);
      x.classList.toggle("parou", eu && parada?.id === ponto);
      if (eu) x.setAttribute("aria-current", "true");
      else x.removeAttribute("aria-current");
    }
    const fio = $("#fio");
    fio.style.height = aqui
      ? aqui.offsetTop + Math.min(38, aqui.offsetHeight / 2) + "px"
      : 0;
    fio.hidden = !aqui;
    return aqui;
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
    const lacuna =
      cobertura &&
      (cobertura.pendentes ||
        !cobertura.fontes.length ||
        cobertura.nomes_nos_cadernos?.length === 0);
    const total = diario.length + sem_contato.length + etapas.length;
    painel.hidden = !total;
    $("#atencao").hidden = !total && !lacuna;
    $("#atencao").textContent = [
      lacuna || diario.length
        ? "Confira a leitura do Diário"
        : "",
      sem_contato.length + etapas.length
        ? (sem_contato.length || "") +
          (sem_contato.length
            ? sem_contato.length === 1
              ? " IA parada"
              : " IAs paradas"
            : "") +
          (sem_contato.length && etapas.length ? " e " : "") +
          (etapas.length
            ? etapas.length +
              (etapas.length === 1
                ? " trabalho de IA parado"
                : " trabalhos de IA parados")
            : "")
        : "",
    ]
      .filter(Boolean)
      .join(" · ");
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
    if (atual && !mapa.has(atual)) {
      atual = "";
      $("#ficha").replaceChildren();
    }
    quem ||= ler("quem", "");
    if (!recortes[quem]) quem = recortes.meus[1]().length ? "meus" : "todos";
    listar();
  }
  /* No computador há sempre um item aberto. No celular, só quando a pessoa toca. */
  function abrirPrimeiro() {
    if (mobile() || !$("#editor").hidden) return;
    const primeiro = linhas()[0];
    if (primeiro) escolher(primeiro.dataset.id, { sozinho: true });
  }
  function retomar() {
    const guardado = ler("parou", null),
      n = guardado && mapa.get(guardado.id);
    if (!n || (prazo(n) && !n.aberto)) return false;
    parada = guardado;
    if (!recortes[quem][1]().includes(n)) {
      if (recortes.todos[1]().includes(n)) quem = "todos";
      else {
        vista = n.tipo;
        parada = null;
        if (!["publicacao", "processo", "cliente"].includes(vista))
          vista = "prazo";
      }
    }
    listar();
    escolher(n.id, { sozinho: true });
    marcar()?.scrollIntoView({ block: "center" });
    return true;
  }
  function detalhe() {
    $("#corpo").classList.add("detalhando");
    $("aside").scrollTop = 0;
    if (mobile()) $("#corpo").scrollTop = 0;
  }
  function voltar() {
    $("#corpo").classList.remove("detalhando");
    $("#editor").hidden = true;
    $("#conectar").hidden = true;
    $("#ficha").hidden = false;
  }
  function navegar(k) {
    vista = k;
    atual = "";
    trilha = [];
    parada = null;
    $("#ficha").replaceChildren();
    $("#busca").value = "";
    $("#corpo").classList.remove("detalhando");
    $("main").scrollTop = 0;
    listar();
    if (k !== "escritorio") abrirPrimeiro();
    else if ($("#editor").hidden && !mobile()) ligarIA();
  }
  function ligarIA() {
    voltar();
    detalhe();
    $("#ficha").hidden = true;
    $("#conectar").hidden = false;
    $("#endereco").textContent = location.origin + "/mcp";
  }
  const retorno = (para) =>
    '<button data-voltar class="retorno' +
    (para ? "" : " so-celular") +
    '">‹ Voltar' +
    (para ? " para " + esc(para) : "") +
    "</button>";
  const lista = (rotulo, itens) =>
    itens.length
      ? "<h3>" +
        rotulo +
        "</h3>" +
        itens
          .map(
            (x) =>
              '<button class="vinculo" data-id="' +
              x.id +
              '">' +
              esc(nome(x, dados.hoje)) +
              "<br><small>" +
              [
                br(x.data || x.entrada),
                x.quem,
                prazo(x) && !x.aberto ? x.estado.replaceAll("_", " ") : "",
              ]
                .filter(Boolean)
                .map(esc)
                .join(" · ") +
              "</small></button>",
          )
          .join("")
      : "";
  const situacao = {
    aguardando: "espera revisão",
    cadastrado: "data a conferir",
    validado: "data conferida",
    fazendo: "em andamento",
  };
  /* O trio do advogado: nenhum é obrigatório, e o que falta aparece sem alarme. */
  const ligacoes = (n) =>
    '<div class="ligacoes">' +
    [
      [
        "Publicação",
        mapa.get(n.origem)?.tipo === "publicacao" && mapa.get(n.origem),
        "Sem publicação",
      ],
      ["Processo", mapa.get(n.processo), "Sem processo"],
      ["Cliente", mapa.get(n.cliente), "Sem cliente"],
    ]
      .filter(([qual]) => !(n.tipo === "publicacao" && qual === "Publicação"))
      .filter(([qual]) => !(n.tipo === "processo" && qual !== "Cliente"))
      .map(([qual, x, nada]) =>
        x
          ? '<button data-id="' +
            esc(x.id) +
            '"><small>' +
            qual +
            "</small>" +
            esc(nome(x, dados.hoje)) +
            "</button>"
          : "<div><small>" + qual + "</small>" + nada + "</div>",
      )
      .join("") +
    "</div>";
  function escolher(id, { sozinho = false } = {}) {
    const n = mapa.get(id);
    if (!n) return;
    if (!sozinho) {
      parada = null;
      salvar("parou", { id, quando: Date.now() });
    }
    atual = id;
    marcar()?.scrollIntoView({ block: "nearest" });
    voltar();
    if (!sozinho || !mobile()) detalhe();
    const pub = n.tipo === "publicacao",
      vivo = prazo(n) && n.aberto,
      cadastro = ["cliente", "processo"].includes(n.tipo),
      nova = pub && n.estado === "nova";
    const liga = todos.filter(
      (x) =>
        x.id !== id &&
        (x.origem === id ||
          (x.id === n.origem && x.tipo !== "publicacao") ||
          (cadastro && x[n.tipo] === id)),
    );
    const principal = n.decisao
      ? '<button class="forte" data-abrir="/caixa?ver=lista&amp;conferir=' +
        encodeURIComponent(n.conferir) +
        "#conferir-" +
        encodeURIComponent(n.conferir) +
        '">' +
        esc(n.decisao) +
        "</button>"
      : vivo && n.tipo === "prazo"
        ? '<button class="forte" id="cumprir">Marcar como cumprido</button>'
        : vivo && n.estado !== "aguardando"
          ? '<button class="forte" data-acao="feito">Concluir</button>'
          : nova || cadastro
            ? '<button class="forte" data-criar="' + id + '">Criar prazo</button>'
            : "";
    const outras = [
      vivo && n.decisao && n.tipo === "prazo"
        ? '<button id="cumprir">Marcar como cumprido</button>'
        : "",
      vivo && n.decisao && n.tipo === "tarefa" && n.estado !== "aguardando"
        ? '<button data-acao="feito">Concluir</button>'
        : "",
      prazo(n)
        ? '<button data-abrir="/trabalho/' +
          id +
          '">Arquivos e entrega</button>'
        : "",
      vivo ? '<button id="adiar">Mudar a data interna</button>' : "",
      vivo
        ? '<button data-criar="' + id + '">Dividir em etapas</button>'
        : "",
      vivo && n.tipo === "prazo"
        ? '<button data-acao="dispensar">Não precisa cumprir</button>'
        : "",
      nova
        ? '<button data-abrir="/chegou#' + id + '">Outros destinos</button>'
        : "",
    ].join("");
    const dizer = (x) => (x <= dados.hoje ? "hoje" : falar(x, dados.hoje)),
      comeca = vivo && comecar(n),
      preparo = [
        comeca && comeca !== n.interna ? "Comece " + dizer(comeca) : "",
        vivo && n.interna ? "Deixe pronto até " + falar(n.interna, dados.hoje) : "",
      ]
        .filter(Boolean)
        .join(". ");
    const pessoas = [
      n.quem ? "Com " + (n.executor === dados.eu ? "você" : n.quem) : "",
      n.revisor ? "revisão de " + n.revisor : "",
      n.minutos ? duracao(n.minutos) + " de trabalho" : "",
    ]
      .filter(Boolean)
      .join(", ");
    const antes = trilha.length && mapa.get(trilha.at(-1)),
      veio = antes && nome(antes, dados.hoje);
    $("#ficha").innerHTML =
      (parada?.id === id
        ? '<div class="retomada" role="status"><span><b>Você parou aqui.</b> ' +
          esc(haQuanto(parada.quando)) +
          "</span></div>"
        : "") +
      retorno(veio) +
      "<small>" +
      esc(tipo[n.tipo]) +
      (n.estado && !(vivo && n.estado === "a_fazer") && !nova
        ? " · " + esc(situacao[n.estado] || n.estado.replaceAll("_", " "))
        : "") +
      (n.sigiloso ? " · Sigiloso" : "") +
      "</small><h2>" +
      esc(nome(n, dados.hoje)) +
      "</h2>" +
      (n.data && !cadastro
        ? '<p class="quando' +
          (vivo && n.data < dados.hoje ? " atraso" : "") +
          '">' +
          (vivo
            ? (n.data < dados.hoje ? "Venceu " : "Até ") +
              "<b>" +
              esc(falar(n.data, dados.hoje)) +
              "</b>, " +
              falta(n.data, dados.hoje)
            : "<b>" + esc(falar(n.data, dados.hoje)) + "</b>") +
          (n.hora ? ", às " + esc(n.hora) : "") +
          "</p>"
        : "") +
      (preparo ? "<p>" + esc(preparo) + ".</p>" : "") +
      (pessoas ? "<p>" + esc(pessoas) + ".</p>" : "") +
      (pub
        ? "<p>Chegou " +
          esc(falar(n.entrada, dados.hoje)) +
          ", às " +
          esc(n.chegada.slice(11)) +
          ".</p>" +
          (new Set(n.origens_djen.map((o) => o.codigo)).size > 1
            ? "<p><strong>Há mais de um código no Diário. Confira os atos antes de decidir.</strong></p>"
            : "") +
          (n.sugestao && nova
            ? '<p><b class="ia">A IA sugere:</b> ' + esc(n.sugestao) + "</p>"
            : nova && n.triagem.length
              ? '<p class="ia">' +
                esc(n.triagem.join(", ")) +
                " ainda não respondeu. Espera há " +
                duracao(n.espera_min) +
                ".</p>"
              : "")
        : "") +
      (cadastro && n.tipo === "cliente" ? "" : ligacoes(n)) +
      (vivo ? '<div id="progresso" aria-live="polite"></div>' : "") +
      (pub ? '<p id="integra">' + esc(n.trecho) + "</p>" : "") +
      '<div class="agir">' +
      principal +
      (nova ? '<button data-acao="ciencia">Só ciência</button>' : "") +
      '<button id="pedir">Levar para a minha IA</button></div><div id="acao"></div>' +
      lista(
        "Faz parte de",
        liga.filter((x) => prazo(x) && x.id === n.origem),
      ) +
      lista(
        vivo ? "Etapas" : "Prazos abertos",
        liga.filter((x) => prazo(x) && x.aberto && x.id !== n.origem),
      ) +
      lista(
        "Publicações",
        liga.filter((x) => x.tipo === "publicacao"),
      ) +
      lista(
        "Processos",
        liga.filter((x) => x.tipo === "processo"),
      ) +
      lista(
        "Compromissos",
        liga.filter((x) => x.tipo === "compromisso"),
      ) +
      lista(
        "Já encerrados",
        liga.filter((x) => prazo(x) && !x.aberto && x.id !== n.origem),
      ) +
      (n.tipo !== "compromisso"
        ? "<details><summary>Mais opções</summary>" +
          (outras ? '<div class="acoes">' + outras + "</div>" : "") +
          '<form id="rotular"><label>Etiquetas da equipe<input name="tags" placeholder="Ex.: contratos, urgente" value="' +
          esc(n.etiquetas.join(", ")) +
          '"></label><button>Salvar etiquetas</button></form>' +
          (pub
            ? n.origens_djen
                .map(
                  (o) =>
                    "<p><small>Diário " +
                    esc(o.codigo) +
                    " · " +
                    esc(o.via) +
                    "</small></p>",
                )
                .join("") +
              (n.resposta_min != null
                ? "<p><small>Primeira proposta de " +
                  esc(n.primeira_ia || "IA") +
                  " em " +
                  duracao(n.resposta_min) +
                  ".</small></p>"
                : "")
            : "") +
          (dados.socio
            ? '<p><button id="leitores" aria-expanded="false">Quem pode ver?' +
              (n.tipo === "processo" ? " Gerir equipe e sigilo" : "") +
              '</button></p><div id="perfis" aria-live="polite" hidden></div>'
            : "") +
          "</details>"
        : "");
    if (vivo && n.tem_progresso) {
      const bloco = $("#progresso");
      obter("/item/" + id)
        .then(({ progresso: p }) => {
          if (!p || !bloco.isConnected) return;
          bloco.innerHTML =
            "<h3>Onde o trabalho parou</h3><small>" +
            esc(p.autor) +
            " · " +
            esc(br(p.quando.slice(0, 10)) + " às " + p.quando.slice(11, 16)) +
            " · ainda sem revisão</small><p>" +
            esc(p.feito) +
            "</p><p><b>Próximo passo:</b> " +
            esc(p.proximo) +
            "</p>" +
            (p.pendencia
              ? "<p><b>Falta:</b> " + esc(p.pendencia) + "</p>"
              : "");
        })
        .catch(() => {
          bloco.textContent = "Não consegui consultar o andamento. Use Atualizar.";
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
  function haQuanto(quando) {
    const min = Math.round((Date.now() - quando) / 6e4);
    return min < 1 ? "" : "Há " + (min < 2880 ? duracao(min) : Math.floor(min / 1440) + " dias") + ".";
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
    avisar("Copiado. Agora cole na conversa com a sua IA.");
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
      retorno() +
      '<h2 id="configuracao">Quem faz a triagem</h2>' +
      escala +
      "<h3>IAs da equipe</h3><p>A IA ligada lê as publicações novas e propõe cliente, processo e destino. Uma pessoa confere.</p>" +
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
      (!agentes.length ? "<p>Cadastre uma IA da equipe em Mais.</p>" : "");
    marcar();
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
    if (d.recorte) {
      quem = d.recorte;
      salvar("quem", quem);
      navegar("prazo");
      return $('[data-recorte="' + quem + '"]').focus();
    }
    if (d.vista) return navegar(d.vista);
    if (d.id) {
      if (b.closest("aside") && atual) trilha.push(atual);
      else trilha = [];
      escolher(d.id);
      if (b.closest("aside")) $(".retorno").focus({ preventScroll: true });
      return;
    }
    if (d.abrir) return secundario(d.abrir);
    if (d.voltar !== undefined) {
      if ($("#conectar").hidden && trilha.length)
        return escolher(trilha.pop());
      const anterior = atual;
      voltar();
      if (!mobile()) return atual ? undefined : abrirPrimeiro();
      atual = "";
      marcar();
      linhas()
        .find((x) => x.dataset.id === anterior)
        ?.focus();
      return;
    }
    if (d.copiarEndereco !== undefined)
      return copiar($("#endereco").textContent);
    if (d.remover !== undefined) {
      b.closest(".etapa").remove();
      return preverCarga();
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
        n.titulo + ". O que foi feito? Uma frase basta.",
        "",
        "Marcar como cumprido",
        "Marcar como cumprido",
      );
      if (mensagem)
        await agir("cumprir", { mensagem, id: n.id, versao: n.versao });
      return;
    }
    if (d.acao) {
      if (
        await window.PrumoDialogo.confirmar(
          b.textContent + ": " + mapa.get(atual).titulo + "?",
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
        return navegar("prazo");
      case "mais":
        return secundario("/mais");
      case "fechar":
        return $("dialog").close();
      case "configurar":
        return configurar();
      case "atualizar":
        await carregar();
        if (atual && mapa.has(atual) && $("#editor").hidden) escolher(atual);
        return avisar("Atualizado agora.");
      case "ligar-ia":
        return ligarIA();
      case "fechar-aviso":
        return;
      case "primeira":
        return copiar($("#conectar q").textContent);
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
            "\nAbra no Prumo “" +
            mapa.get(atual).titulo +
            "” (" +
            atual +
            "). Veja o que já foi feito e sugira o próximo passo. Espere o meu ok antes de gravar.",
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
      case "adiar":
        $("#acao").innerHTML =
          '<label>Deixar pronto até<input type="date" id="nova-data" min="' +
          dados.hoje +
          '"></label><button id="mover">Salvar a data</button>';
        return;
      case "mover":
        return agir("adiar", { data: $("#nova-data").value });
    }
  }
  root.addEventListener("click", (e) => {
    const b = e.target.closest("button");
    if (!b) return;
    $("#aviso-mesa").hidden = true;
    $("#fio").classList.add("pronto");
    clique(b).catch((err) => avisar(err.message));
  });
  $("dialog").onclose = () => {
    $("iframe").removeAttribute("src");
    carregar().catch((err) => avisar(err.message));
  };
  $("#busca").oninput = () => {
    listar();
    $("main").scrollTop = 0;
  };
  addEventListener("resize", marcar);
  root.addEventListener("toggle", marcar, true);
  /* Voltou depois de uma interrupção: dados novos e o prumo onde estava. */
  let saiu = 0;
  document.addEventListener("visibilitychange", () => {
    if (document.hidden) return (saiu = Date.now());
    if (!saiu || Date.now() - saiu < 3e5) return;
    const quando = saiu;
    saiu = 0;
    carregar()
      .then(() => {
        if (!atual || !$("#editor").hidden || !$("#conectar").hidden) return;
        parada = { id: atual, quando };
        escolher(atual, { sozinho: true });
      })
      .catch((err) => avisar(err.message));
  });
  try {
    const estilo = new Promise((ok) => {
      const folha = $("link");
      folha.onload = folha.onerror = ok;
    });
    document.body.dataset.fio = "sim"; /* a mesa antiga deixa de recarregar a página */
    document.body.append(host);
    await Promise.all([carregar(), estilo]);
    for (const el of document.body.children)
      if (el !== host && el.matches("nav,main,aside")) el.hidden = true;
    document.fonts?.ready.then(marcar);
    if (url.searchParams.get("rapido") === "novo") editor();
    else if (!editorPrazos.recuperar() && !retomar()) abrirPrimeiro();
    marcar();
  } catch (err) {
    host.remove();
    delete document.body.dataset.fio;
    window.Tela.avisar(err.message);
  }
})();
