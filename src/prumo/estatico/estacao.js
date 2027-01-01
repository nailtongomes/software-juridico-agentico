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
  const esc = (v) =>
    String(v ?? "").replace(
      /[&<>"']/g,
      (c) =>
        ({
          "&": "&amp;",
          "<": "&lt;",
          ">": "&gt;",
          '"': "&quot;",
          "'": "&#39;",
        })[c],
    );
  const br = (s) => (s ? s.split("-").reverse().join("/") : "");
  const dia = (s) => (s === dados.hoje ? "Hoje" : br(s).slice(0, 5));
  const tipo = {
    prazo: "Judicial",
    tarefa: "Interno",
    cliente: "Cliente",
    processo: "Processo",
    publicacao: "Publicação",
    compromisso: "Agenda",
  };
  const vistas = {
    hoje: "Minha mesa",
    publicacao: "Publicações",
    cliente: "Clientes",
    processo: "Processos",
    prazo: "Prazos",
    ia: "Agenda das IAs",
    agenda: "Agenda do escritório",
  };
  const mobile = () => matchMedia("(max-width:900px)").matches;
  const { enviar } = window.Tela;
  const tela = matchMedia("(max-width:900px)");
  const posicionar = () =>
    $(tela.matches ? "header" : "nav").append($("#novo"));
  posicionar();
  tela.addEventListener("change", posicionar);
  let dados,
    todos,
    mapa,
    vista = "hoje",
    foco = "",
    atual = "",
    relogio,
    ordem = 0;
  const chave = "prumo:mesa:" + P.perfil + ":";
  function ler(k, padrao) {
    try {
      return JSON.parse(localStorage.getItem(chave + k)) ?? padrao;
    } catch {
      return padrao;
    }
  }
  function salvar(k, valor) {
    try {
      localStorage.setItem(chave + k, JSON.stringify(valor));
    } catch {
      avisar("O navegador bloqueou o salvamento neste aparelho.");
    }
  }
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
  function pessoa(id) {
    return dados.equipe.find((p) => p.id === id);
  }
  function prazo(n) {
    return n.tipo === "prazo" || n.tipo === "tarefa";
  }
  function cliente(n) {
    return mapa.get(n.cliente)?.titulo || mapa.get(n.caso)?.titulo || "";
  }
  function rotulo(n) {
    return n.tipo === "publicacao" ? cliente(n) || n.titulo : n.titulo;
  }
  function marcas(n) {
    return [
      ...new Set(
        [
          n,
          mapa.get(n.processo),
          mapa.get(n.cliente),
          mapa.get(n.origem),
        ].flatMap((i) => i?.etiquetas || []),
      ),
    ];
  }
  const secoes = {
    prioridade: "Prazos da equipe",
    decidir: "Entregas para revisar",
    entradas: "Publicações novas",
    maquinas: "Trabalho delegado às IAs",
    encontros: "Compromissos",
  };
  let ocultas = ler("ocultas", []),
    modelos = ler("modelos", []);
  function linha(n) {
    const tri = n.tipo === "publicacao",
      data = tri ? n.entrada : n.data;
    const contexto = tri
      ? n.trecho
      : [
          cliente(n),
          n.revisor ? "Revisão · " + n.revisor : "",
          n.minutos ? n.minutos + " min" : "",
          ...marcas(n).map((t) => "#" + t),
        ]
          .filter(Boolean)
          .join(" · ");
    const nome = tri
      ? n.triagem.join(", ") || n.primeira_ia || "Equipe"
      : n.quem;
    let estado = n.estado;
    if (tri && n.estado === "nova") {
      if (n.resposta_min != null)
        estado = "Proposta em " + duracao(n.resposta_min);
      else if (n.triagem.length) estado = "Espera · " + duracao(n.espera_min);
      else estado = n.sugestao ? "Sugestão recebida" : "Sem IA na fila";
    }
    const atraso = data && data < dados.hoje && prazo(n) && n.aberto;
    return (
      '<button class="row' +
      (n.id === atual ? " selecionada" : "") +
      '" data-id="' +
      esc(n.id) +
      '"><span class="data ' +
      (atraso ? "atraso" : "") +
      '">' +
      esc(dia(data) || "—") +
      "<small>" +
      esc(n.hora || tipo[n.tipo]) +
      "</small></span><span><b>" +
      esc(rotulo(n)) +
      "</b><small>" +
      esc(contexto) +
      '</small></span><span><b class="' +
      (n.ia || n.triagem.length || n.primeira_ia ? "ia" : "") +
      '">' +
      (n.ia || n.triagem.length || n.primeira_ia ? "◇ IA · " : "") +
      esc(nome || "—") +
      "</b><small>" +
      esc(n.decisao || estado.replaceAll("_", " ")) +
      "</small></span></button>"
    );
  }
  function bloco(id, nome, lista) {
    return (
      '<details data-bloco="' +
      id +
      '" ' +
      (ler("fechado:" + id, false) ? "" : "open") +
      "><summary>" +
      esc(nome) +
      " <small>" +
      lista.length +
      "</small></summary>" +
      (lista.map(linha).join("") ||
        '<p class="vazio">Nada nesta seção agora.</p>') +
      "</details>"
    );
  }
  function duracao(min) {
    if (min < 1) return "menos de 1 min";
    if (min < 60) return min + " min";
    const horas = Math.floor(min / 60);
    return horas + " h" + (min % 60 ? " " + (min % 60) + " min" : "");
  }
  function resumoTriagem(itens, espera) {
    const tempos = itens
      .filter((n) => n.tipo === "publicacao" && n.resposta_min != null)
      .map((n) => n.resposta_min)
      .sort((a, b) => a - b);
    const total = tempos.length;
    if (!total && !espera.length) return "";
    const meio = Math.floor(total / 2);
    const mediana = total
      ? Math.round((tempos[meio] + tempos[Math.floor((total - 1) / 2)]) / 2)
      : null;
    const antiga = espera[0];
    return (
      '<section class="tempos"><div><strong>Primeira proposta da IA</strong><small>' +
      (total
        ? "Tempo mediano · " +
          duracao(mediana) +
          " · " +
          total +
          (total === 1 ? " publicação" : " publicações")
        : "Ainda sem respostas") +
      "</small></div>" +
      (antiga
        ? '<button data-id="' +
          esc(antiga.id) +
          '"><strong>' +
          espera.length +
          " sem resposta</strong><small>Abrir a mais antiga · " +
          duracao(antiga.espera_min) +
          "</small></button>"
        : "<small>Sem espera na fila de IAs</small>") +
      "</section>"
    );
  }
  function listar() {
    const texto = $("#busca").value.trim().toLocaleLowerCase(),
      filtro = $("#filtro").value;
    const relacionados = new Set();
    if (filtro)
      for (const n of todos)
        if (n.etiquetas.includes(filtro)) {
          for (const id of [n.origem, n.processo, n.cliente])
            if (id) relacionados.add(id);
        }
    const itens = todos.filter(
      (n) =>
        (!filtro || relacionados.has(n.id) || marcas(n).includes(filtro)) &&
        (!texto ||
          [n.titulo, n.quem, n.trecho, cliente(n), mapa.get(n.processo)?.titulo]
            .join(" ")
            .toLocaleLowerCase()
            .includes(texto)),
    );
    const abertos = itens.filter((n) => prazo(n) && n.aberto);
    const novas = itens.filter(
      (n) => n.tipo === "publicacao" && n.estado === "nova",
    );
    const grupos = {
      prioridade: abertos.filter((n) => !n.ia),
      decidir: abertos.filter((n) => n.estado === "aguardando"),
      entradas: novas,
      maquinas: abertos.filter((n) => n.ia && n.estado !== "aguardando"),
      encontros: itens.filter(
        (n) => n.tipo === "compromisso" && n.data >= dados.hoje,
      ),
    };
    $("#fluxo").hidden = vista !== "hoje";
    const fila = novas
      .filter((n) => n.triagem.length)
      .sort(
        (a, b) =>
          Date.parse(a.entrada_utc) - Date.parse(b.entrada_utc) ||
          b.ordem_entrada - a.ordem_entrada,
      );
    const espera = fila.filter((n) => n.resposta_min == null);
    const propostas = novas.filter((n) => n.resposta_min != null && n.sugestao);
    const revisoes = [...propostas, ...grupos.decidir];
    const minhas = itens
      .filter((n) => n.decisao)
      .sort((a, b) => (a.data || "9999").localeCompare(b.data || "9999"));
    const filas = {
      minha: ["Minha decisão", minhas],
      triagem: ["Na triagem", espera],
      ia: ["Com IAs", grupos.maquinas],
      revisao: ["Para revisar", revisoes],
    };
    $("#fluxo").innerHTML = Object.entries(filas)
      .map(
        ([chave, [nome, lista]]) =>
          '<button data-fila="' +
          chave +
          '" aria-pressed="' +
          (foco === chave) +
          '"><b>' +
          lista.length +
          "</b>" +
          nome +
          "</button>",
      )
      .join("");
    if (!atual && !$("#ficha #configuracao")) {
      const visiveis = revisoes.filter(
        (n) =>
          !ocultas.includes(n.tipo === "publicacao" ? "entradas" : "decidir"),
      );
      $("#ficha").innerHTML =
        '<section id="resumo-mesa"><small>' +
        esc(br(dados.hoje)) +
        "</small><h2>Revisões da equipe</h2>" +
        (visiveis
          .slice(0, 4)
          .map(
            (n) =>
              '<button data-id="' +
              esc(n.id) +
              '"><small>' +
              esc(
                n.tipo === "publicacao"
                  ? ["Proposta de triagem", n.primeira_ia]
                      .filter(Boolean)
                      .join(" · ")
                  : [(n.ia ? "IA · " : "") + (n.quem || "Entrega"), cliente(n)]
                      .filter(Boolean)
                      .join(" · "),
              ) +
              "</small><strong>" +
              esc(rotulo(n)) +
              "</strong></button>",
          )
          .join("") || "<p>Nenhuma revisão nas seções e filtros atuais.</p>") +
        (visiveis.length > 4 && foco !== "revisao"
          ? '<button data-fila="revisao">Ver todas as revisões</button>'
          : "") +
        (vista === "ia"
          ? ""
          : '<div class="acoes"><button data-vista="ia">Filas das IAs</button><button id="configurar">Triagem do DJEN</button></div>') +
        "</section>";
    }
    $("#titulo").textContent = vistas[vista];
    $("#np").textContent =
      todos.filter((n) => n.tipo === "publicacao" && n.estado === "nova")
        .length || "";
    $$("[data-vista]").forEach((b) =>
      b.toggleAttribute("aria-current", b.dataset.vista === vista),
    );
    let corpo = "";
    if (vista === "hoje" && foco) {
      const [nome, lista] = filas[foco];
      corpo =
        '<div class="linha fila-ativa"><h2>' +
        nome +
        '</h2><button data-fila="">Ver toda a mesa</button></div>' +
        (lista.map(linha).join("") ||
          '<p class="vazio">Nenhum item nesta fila com os filtros atuais.</p>');
    } else if (vista === "hoje") {
      corpo =
        Object.entries(secoes)
          .filter(([k]) => !ocultas.includes(k))
          .map(([k, t]) => bloco(k, t, grupos[k]))
          .join("") || "Escolha as seções em Personalizar.";
    } else if (vista === "ia") {
      corpo =
        '<div class="acoes"><button data-abrir="/prazos#trocar">Retomar ou transferir fila</button><button id="configurar">Configurar triagem</button></div>' +
        resumoTriagem(itens, espera) +
        bloco("triagem", "Triagem automática", fila) +
        bloco("propostas", "Propostas para conferir", propostas) +
        bloco("delegados", "Em execução", grupos.maquinas) +
        bloco(
          "revisar",
          "Aguardando revisão",
          grupos.decidir.filter((n) => n.ia),
        );
    } else if (vista === "agenda") {
      corpo =
        bloco("compromissos", "Atendimentos e audiências", grupos.encontros) +
        bloco("escritorio", "Prazos das pessoas", grupos.prioridade);
    } else if (vista === "prazo") {
      corpo =
        bloco("abertos", "Em aberto", abertos) +
        bloco(
          "encerrados",
          "Encerrados",
          itens.filter((n) => prazo(n) && !n.aberto),
        );
    } else if (vista === "publicacao") {
      corpo =
        resumoTriagem(itens, espera) +
        bloco("novas", "A tratar", novas) +
        bloco(
          "tratadas",
          "Tratadas",
          itens.filter((n) => n.tipo === "publicacao" && n.estado !== "nova"),
        );
    } else
      corpo = bloco(
        vista,
        vistas[vista],
        itens.filter((n) => n.tipo === vista),
      );
    $("#lista").innerHTML = corpo;
    $$("details[data-bloco]").forEach(
      (el) =>
        (el.ontoggle = () => salvar("fechado:" + el.dataset.bloco, !el.open)),
    );
  }
  async function carregar() {
    const seq = ++ordem,
      d = await obter("/estacao");
    if (seq !== ordem) return;
    dados = d;
    if ($("#modelo")) escolherModelos(contexto, null);
    mapa = new Map(d.itens.map((n) => [n.id, n]));
    if (atual && !mapa.has(atual)) atual = "";
    todos = d.itens
      .filter((n) => tipo[n.tipo])
      .sort((a, b) => (a.data || "9999").localeCompare(b.data || "9999"));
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
  function opcoes(lista, atual, vazio) {
    return (
      (vazio ? '<option value="">' + esc(vazio) + "</option>" : "") +
      lista
        .map(
          (o) =>
            '<option value="' +
            esc(o.id) +
            '" ' +
            (o.id === atual ? "selected" : "") +
            ">" +
            esc(o.nome) +
            "</option>",
        )
        .join("")
    );
  }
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
      a += '<button data-acao="dispensar">Dispensar</button>';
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
      (pub
        ? "<p>Entrada · " +
          br(n.entrada) +
          " às " +
          esc(n.chegada.slice(11)) +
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
    $("#ficha").innerHTML =
      "<section>" +
      retorno +
      '<h2 id="configuracao">Triagem das publicações</h2><p>Ao ativar, a IA vê as publicações novas e os cadastros permitidos para identificar cliente e processo. A proposta fica para conferência humana.</p>' +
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
  const prontos = [
    {
      nome: "Petição inicial",
      min: 90,
      etapas: ["Reunir documentos", "Pesquisar precedentes", "Atender cliente"],
    },
    {
      nome: "Contestação",
      min: 120,
      etapas: ["Analisar a inicial", "Separar provas", "Preparar minuta"],
    },
    {
      nome: "Audiência",
      min: 60,
      etapas: ["Confirmar presença", "Revisar documentos"],
    },
  ];
  const pessoas = () =>
    dados.equipe.map((p) => ({
      ...p,
      nome: (p.papel === "agente" ? "◇ IA · " : "") + p.nome,
    }));
  const horas = (min) => (min ? duracao(min) : "0 min");
  function resumirDistribuicao(itens) {
    const painel = $("#distribuicao");
    painel.hidden = itens.length < 2;
    if (painel.hidden) return painel.replaceChildren();
    const abertos = new Set(
      [...painel.querySelectorAll("details[open]")].map(
        (d) => d.dataset.destino,
      ),
    );
    const grupos = new Map();
    for (const item of itens) {
      const id = item.quem.value;
      if (!grupos.has(id)) grupos.set(id, []);
      grupos.get(id).push(item);
    }
    const tempo = (lista) =>
      lista.some((i) => i.minutos === null)
        ? "Rever minutos"
        : horas(lista.reduce((s, i) => s + i.minutos, 0));
    const linha = (nome, total) =>
      "<span>" + esc(nome) + "</span><b>" + esc(total) + "</b>";
    painel.innerHTML =
      "<h3>Distribuição do rascunho</h3><small>Todas as datas · abra um nome para ajustar</small>";
    for (const [titulo, papel] of [
      ["Pessoas", "pessoa"],
      ["Filas de IA", "agente"],
      ["Sem responsável", "pendente"],
    ]) {
      const destinos = [...grupos].filter(([id]) => {
        const p = pessoa(id);
        return (
          (!p ? "pendente" : p.papel === "agente" ? "agente" : "pessoa") ===
          papel
        );
      });
      if (!destinos.length) continue;
      const lista = destinos.flatMap(([, grupo]) => grupo);
      painel.insertAdjacentHTML(
        "beforeend",
        "<h4>" + linha(titulo, tempo(lista)) + "</h4>",
      );
      for (const [id, grupo] of destinos) {
        const p = pessoa(id);
        const d = document.createElement("details");
        d.dataset.destino = id;
        d.open = abertos.has(id);
        const nome = p
          ? (papel === "agente" ? "◇ " : "") + p.nome
          : "Escolher responsável";
        d.innerHTML =
          "<summary>" +
          linha(
            nome +
              " · " +
              grupo.length +
              (grupo.length === 1 ? " item" : " itens"),
            tempo(grupo),
          ) +
          "</summary>";
        for (const item of grupo) {
          const botao = document.createElement("button");
          botao.type = "button";
          const descricao = item.el
            .querySelector("[name=descricao]")
            .value.trim();
          const rotulo =
            item === itens[0] ? "Principal" : "Etapa " + itens.indexOf(item);
          botao.innerHTML = linha(
            rotulo + (descricao ? " · " + descricao : ""),
            tempo([item]),
          );
          botao.onclick = () => {
            const alvo =
              item.minutos === null
                ? item.el.querySelector("[name=minutos]")
                : item.quem;
            alvo.scrollIntoView({ block: "center" });
            alvo.focus();
          };
          d.append(botao);
        }
        painel.append(d);
      }
    }
  }
  function preverCarga() {
    const itens = $$("#principal, #etapas .etapa").map((el) => {
      const campo = (nome) => el.querySelector('[name="' + nome + '"]');
      const data = campo("data").value,
        min = campo("minutos");
      const semana =
        data && data <= dados.fim_carga && min.validity.valid
          ? Number(min.value)
          : 0;
      return {
        el,
        minutos: min.validity.valid ? Number(min.value) : null,
        quem: campo("quem"),
        revisor: campo("revisor").value,
        data,
        semana,
        hoje: data <= dados.hoje ? semana : 0,
      };
    });
    resumirDistribuicao(itens);
    for (const item of itens) {
      const { el, quem, revisor, data, semana, hoje } = item;
      const painel = el.querySelector(".previsao");
      const pessoas = dados.equipe
        .filter(
          (p) => p.carga && [...quem.options].some((o) => o.value === p.id),
        )
        .map((p) => {
          const c = { ...p.carga, id: p.id, nome: p.nome };
          for (const outro of itens) {
            if (outro !== item && outro.quem.value === p.id) {
              c.hoje += outro.hoje;
              c.semana += outro.semana;
            }
          }
          return c;
        });
      const atual = pessoas.find((p) => p.id === quem.value);
      if (quem.value && !atual) {
        painel.textContent = "Fila da IA · fora da agenda das pessoas";
        continue;
      }
      const total = (p) =>
        horas(p.hoje + hoje) +
        " hoje · " +
        horas(p.semana + semana) +
        " em 7 dias";
      painel.textContent = atual
        ? (semana ? "Com o rascunho · " : "Agenda · ") +
          total(atual) +
          (atual.fora ? " · " + atual.fora : "")
        : "";
      if (data > dados.fim_carga) {
        painel.append(" · Entrega fora desses 7 dias");
        continue;
      }
      if (!semana) continue;
      const melhor = pessoas
        .filter((p) => !p.fora && p.id !== revisor)
        .sort(
          (a, b) =>
            (hoje && a.hoje - b.hoje) ||
            a.semana - b.semana ||
            Number(b.id === quem.value) - Number(a.id === quem.value),
        )[0];
      if (!melhor || melhor === atual) continue;
      const botao = document.createElement("button");
      botao.type = "button";
      botao.textContent = "Escolher " + melhor.nome + " · " + total(melhor);
      botao.onclick = () => {
        quem.value = melhor.id;
        preverCarga();
        quem.focus();
      };
      painel.append(botao);
    }
  }
  function campos(x = {}, judicial = false) {
    const lista = pessoas(),
      adv = lista.filter((p) => ["advogado", "socio"].includes(p.papel));
    const revisores = lista.filter((p) =>
      ["advogado", "socio", "controladoria"].includes(p.papel),
    );
    const executor = x.quem || dados.eu;
    return (
      '<label>Responsável<select name="quem" required>' +
      opcoes(judicial ? adv : lista, executor, "Escolha") +
      '</select></label><small class="previsao" aria-live="polite"></small>' +
      '<div class="dupla"><label>Revisor<select name="revisor">' +
      opcoes(revisores, x.revisor, "Automático") +
      "</select></label>" +
      '<label>Minutos estimados<input name="minutos" type="number" min="5" max="1440" value="' +
      esc(x.min || 30) +
      '" required></label></div>'
    );
  }
  function etapa(x = {}) {
    const e = document.createElement("div");
    e.className = "etapa";
    e.innerHTML =
      '<div class="linha"><b>Etapa</b><button type="button" data-remover>Remover</button></div><label>O que fazer<input name="descricao" maxlength="300" required value="' +
      esc(x.nome) +
      '"></label><label>Entregar até<input name="data" type="date" required value="' +
      esc($("#principal [name=data]").value) +
      '"></label>' +
      campos(x);
    $("#etapas").append(e);
  }
  function escolherModelos(id, selecionado) {
    const perfil = dados.colecao.modelos;
    const lista = [...prontos, ...perfil, ...modelos];
    const campo = $("#modelo");
    campo.innerHTML = opcoes(
      lista.map((m, i) => ({
        id: i,
        nome:
          m.nome +
          (perfil.includes(m)
            ? " · Meu perfil"
            : modelos.includes(m)
              ? " · Neste navegador"
              : ""),
      })),
      lista.indexOf(selecionado),
      "Em branco",
    );
    campo.onchange = () => editor(id, lista[campo.value] || {});
  }
  async function alterarModelo(acao, id, modelo) {
    const colecao = await enviar("/estacao", {
      acao,
      id,
      modelo,
      versao: dados.colecao.versao,
    });
    dados.colecao = colecao;
    if ($("#modelo"))
      escolherModelos(contexto, modelo ? colecao.modelos.at(-1) : null);
  }
  let contexto = "",
    rascunho = false;
  function editor(id = "", modelo = {}) {
    contexto = id;
    detalhe();
    const n = mapa.get(id),
      filho = n && prazo(n),
      pub = n?.tipo === "publicacao";
    const proc = n?.tipo === "processo" ? id : n?.processo;
    const clienteId = n?.tipo === "cliente" ? id : n?.cliente;
    const processos = todos
      .filter(
        (x) => x.tipo === "processo" && (!clienteId || x.cliente === clienteId),
      )
      .map((x) => ({
        id: x.id,
        nome: [cliente(x), x.titulo, x.sigiloso ? "Sigiloso" : ""]
          .filter(Boolean)
          .join(" · "),
      }));
    const assuntos = dados.itens
      .filter(
        (x) => x.tipo === "caso" && (!clienteId || x.cliente === clienteId),
      )
      .map((x) => ({
        id: x.id,
        nome: [cliente(x), x.titulo, x.sigiloso ? "Sigiloso" : ""]
          .filter(Boolean)
          .join(" · "),
      }));
    const vinculados = new Set(
      dados.itens.filter((x) => x.tipo === "caso").map((x) => x.cliente),
    );
    const avulsos = todos
      .filter(
        (x) =>
          x.tipo === "cliente" &&
          !vinculados.has(x.id) &&
          (!clienteId || x.id === clienteId),
      )
      .map((x) => ({ id: x.id, nome: x.titulo }));
    const vinculos = [...processos, ...assuntos, ...avulsos];
    const inicial =
      proc ||
      (clienteId && processos.length === 1 && assuntos.length === 1
        ? processos[0].id
        : clienteId && vinculos.length === 1
          ? vinculos[0].id
          : "");
    const judicial = !filho && !!(pub || proc || modelo.judicial);
    $("#ficha").hidden = true;
    $("#editor").hidden = false;
    $("#editor").innerHTML =
      '<section><div class="linha"><h2>' +
      (filho ? "Nova etapa" : "Novo prazo") +
      '</h2><button id="minimizar">Minimizar</button></div>' +
      (n ? "<p>" + esc(n.titulo) + "</p>" : "") +
      '<form id="formulario"><label>Começar com um modelo<select id="modelo">' +
      "</select></label>" +
      '<div id="principal"><label>O que fazer<input name="descricao" placeholder="Ex. Preparar petição inicial" required maxlength="300" value="' +
      esc(modelo.nome || "") +
      '"></label>' +
      (!filho && !pub
        ? '<label>Tipo<select id="tipo"><option value="tarefa">Interno</option><option value="prazo" ' +
          (judicial ? "selected" : "") +
          ">Judicial</option></select></label>"
        : "") +
      (!filho
        ? '<label id="processo">Processo<select name="processo">' +
          opcoes(
            processos,
            proc ||
              (clienteId && processos.length === 1 ? processos[0].id : ""),
            "Selecione o processo",
          ) +
          '</select></label><label id="vinculo">Cliente, assunto ou processo<select name="vinculo"' +
          (clienteId ? " required" : "") +
          ">" +
          opcoes(
            vinculos,
            inicial,
            clienteId ? "Escolha o vínculo" : "Trabalho geral do escritório",
          ) +
          "</select></label>"
        : "") +
      '<label><span id="qual-data"></span><input name="data" required type="date" value="' +
      esc(filho ? n.data : dados.hoje) +
      '"></label>' +
      '<div id="pessoas">' +
      campos(modelo, judicial) +
      '</div></div><div id="etapas"></div>' +
      '<div class="acoes"><button type="button" id="incluir">＋ Etapa</button><button type="button" id="guardar">Salvar modelo</button></div>' +
      '<div id="distribuicao" hidden></div>' +
      '<small>Quem recebe a tarefa pode ganhar acesso a todo o assunto. A IA só acessa assuntos sem sigilo enquanto trabalha.</small><div class="acoes"><button class="forte">Salvar ' +
      (filho ? "etapa" : "prazo") +
      '</button><button type="button" id="cancelar">Descartar</button></div></form></section>';
    function ajustar() {
      const jud = pub || $("#tipo")?.value === "prazo";
      $("#qual-data").textContent = jud
        ? "Data fatal a conferir"
        : "Entregar até";
      if (!filho) {
        $("#processo").hidden = !jud;
        $("#vinculo").hidden = jud;
        $("#vinculo select").disabled = !!jud;
        $("#processo select").required = !!jud;
        const quem = $("#pessoas [name=quem]");
        const lista = pessoas().filter(
          (p) => !jud || ["advogado", "socio"].includes(p.papel),
        );
        quem.innerHTML = opcoes(lista, quem.value, "Escolha");
      }
      const data = $("#principal [name=data]");
      if (jud) data.value = "";
      else if (!data.value) data.value = dados.hoje;
      data.dispatchEvent(new Event("change"));
    }
    if ($("#tipo"))
      $("#tipo").onchange = () => {
        const vinculo = $("#vinculo select"),
          processo = $("#processo select");
        if ($("#tipo").value === "prazo") {
          if (mapa.get(vinculo.value)?.tipo === "processo")
            processo.value = vinculo.value;
        } else if (processo.value) vinculo.value = processo.value;
        ajustar();
      };
    ajustar();
    for (const x of modelo.etapas || [])
      etapa(typeof x === "string" ? { nome: x } : x);
    escolherModelos(id, modelo);
    $("#principal [name=data]").onchange = (e) =>
      $$(".etapa [name=data]").forEach((c) => {
        if (!c.dataset.manual) c.value = e.target.value;
      });
    $("#etapas").onchange = (e) => {
      if (e.target.name === "data") e.target.dataset.manual = "1";
    };
    preverCarga();
    $("#formulario").onchange = (e) => {
      if (
        ["quem", "revisor", "data"].includes(e.target.name) ||
        e.target.id === "tipo"
      )
        preverCarga();
    };
    $("#formulario").oninput = (e) => {
      if (["minutos", "descricao"].includes(e.target.name)) preverCarga();
    };
    $("#formulario").onsubmit = (e) => {
      e.preventDefault();
      gravar(e.submitter).catch((err) => avisar(err.message));
    };
    rascunho = true;
    $("#novo").textContent = "Retomar prazo";
  }
  function valores(el) {
    const d = (nome) => el.querySelector('[name="' + nome + '"]').value;
    return {
      descricao: d("descricao"),
      quem: d("quem"),
      revisor: d("revisor"),
      duracao_min: Number(d("minutos")),
      data: d("data"),
    };
  }
  async function memorizar() {
    const padrao = (el) => {
      const x = valores(el);
      return {
        nome: x.descricao,
        quem: x.quem,
        revisor: x.revisor,
        min: x.duracao_min,
      };
    };
    const m = padrao($("#principal"));
    if (!m.nome.trim())
      return avisar("Dê um nome ao trabalho antes de salvar o modelo.");
    m.nome = m.nome.trim();
    m.etapas = $$(".etapa").map(padrao);
    m.judicial =
      mapa.get(contexto)?.tipo === "publicacao" ||
      $("#tipo")?.value === "prazo";
    if (
      [m, ...m.etapas].some(
        (x) =>
          !x.nome.trim() ||
          !x.quem ||
          !Number.isInteger(x.min) ||
          x.min < 5 ||
          x.min > 1440,
      )
    )
      return avisar(
        "Confira título, responsável e minutos (5 a 1440) de cada etapa.",
      );
    const existe = dados.colecao.modelos.some(
      (x) => x.nome.toLowerCase() === m.nome.toLowerCase(),
    );
    if (
      !confirm(
        (existe ? "Substituir" : "Salvar") +
          " o modelo “" +
          m.nome +
          "” no seu perfil? Guarde apenas descrições genéricas. Clientes, processos e datas ficam de fora.",
      )
    )
      return;
    await alterarModelo("salvar_modelo", m.nome, m);
    avisar(
      P.base.startsWith("/demonstracao/")
        ? "Modelo salvo nesta visita de demonstração."
        : "Modelo salvo no seu perfil.",
    );
  }
  function descartar() {
    rascunho = false;
    $("#novo").textContent = "＋ Novo prazo";
    $("#editor").replaceChildren();
    voltar();
  }
  async function gravar(botao) {
    const n = mapa.get(contexto),
      jud = n?.tipo === "publicacao" || $("#tipo")?.value === "prazo";
    const p = {
      ...valores($("#principal")),
      tipo: jud ? "prazo" : "tarefa",
      etapas: $$(".etapa").map(valores),
    };
    if (n && (prazo(n) || n.tipo === "publicacao")) p.origem = n.id;
    if (jud) p.processo = $("#processo select").value;
    else if ($("#vinculo select")?.value) {
      const alvo = mapa.get($("#vinculo select").value);
      if (!alvo) return avisar("O vínculo mudou. Reabra o prazo.");
      p[alvo.tipo] = alvo.id;
    }
    botao.disabled = true;
    try {
      const r = await enviar("/prazos", p);
      descartar();
      await carregar();
      navegar("prazo");
      escolher(n && prazo(n) ? n.id : r.id);
      avisar("Salvo na mesa. " + (r.alertas || []).join(" "));
    } finally {
      botao.disabled = false;
    }
  }
  function secundario(rota) {
    $("#janela").textContent =
      "Prumo · " + (rota.startsWith("/trabalho") ? "Entrega" : "Escritório");
    $("iframe").src = P.base + rota;
    $("dialog").showModal();
  }
  async function agir(acao, extra = {}) {
    const n = mapa.get(atual);
    await enviar("/estacao", {
      id: atual,
      versao: n?.versao || 0,
      acao,
      ...extra,
    });
    await carregar();
    if (acao === "triagem") configurar();
    else if (mapa.has(atual)) escolher(atual);
    avisar("Alteração registrada.");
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
  function montarGestao(painel, op, n) {
    const form = document.createElement("div");
    form.id = "gestao";
    form.innerHTML =
      "<h3>Equipe e sigilo</h3><p>Vale para todo o assunto <b>" +
      esc(op.titulo) +
      "</b>, incluindo estes processos:</p><small>" +
      op.processos.map(esc).join(" · ") +
      "</small>" +
      '<label><input type="checkbox" id="sigilo" ' +
      (op.sigiloso ? "checked" : "") +
      "> Restringir por sigilo</label>" +
      "<small>Com sigilo, sócios, responsável e participantes mantêm acesso ao assunto. As IAs ficam sem acesso. Confira as tarefas em andamento.</small>" +
      "<h4>Participantes adicionais</h4><small>Desmarcar uma pessoa preserva o acesso que ela já possui pelo cargo ou outra permissão.</small>" +
      (op.humanos
        .map(
          (x) =>
            '<label><input type="checkbox" name="participante" value="' +
            esc(x.id) +
            '" ' +
            (x.incluido ? "checked" : "") +
            "> " +
            esc(x.nome) +
            "</label>",
        )
        .join("") || "<p>Sem outras pessoas na equipe.</p>") +
      '<div id="delegacoes"><h4>Tarefas das minhas IAs</h4><small>A IA recebe acesso pelo trabalho. A triagem é configurada na Agenda das IAs.</small>' +
      (op.tarefas
        .map(
          (t) =>
            "<label>" +
            esc(t.titulo) +
            "<select>" +
            opcoes(op.agentes, t.quem, "") +
            "</select></label>",
        )
        .join("") || "<p>Nenhuma tarefa disponível para transferência.</p>") +
      "</div>" +
      '<button id="rever">Revisar alterações</button><div id="impacto" role="status"></div>';
    painel.append(form);
    const sigilo = form.querySelector("#sigilo"),
      rever = form.querySelector("#rever"),
      impacto = form.querySelector("#impacto");
    const seletores = [...form.querySelectorAll("select")];
    const partes = {
      quadro: "Situação",
      pendencias: "Pendências",
      riscos: "Riscos",
      proximos_passos: "Próximos passos",
    };

    function carga(t) {
      const dica = t.destinos.find((d) => d.id === t.sugestao);
      return (
        "<small>Estimativa · " +
        horas(t.estimativa) +
        (t.na_semana ? "" : " · Fora da previsão de 7 dias") +
        "</small>" +
        '<p class="sugestao">Sugestão · ' +
        esc(dica.nome) +
        "<br>Antes deste prazo · " +
        horas(dica.hoje) +
        " hoje e " +
        horas(dica.semana) +
        " em 7 dias</p>"
      );
    }
    function projecao(lista) {
      const pessoas = new Map(
        lista.flatMap((t) => t.destinos).map((x) => [x.id, x]),
      );
      return (
        "<h4>Próximos 7 dias com os repasses</h4>" +
        [...pessoas.values()]
          .map(
            (x) =>
              '<p class="total-carga">' +
              esc(x.nome) +
              (x.fora ? " · " + esc(x.fora) : "") +
              "<b>" +
              horas(x.projecao) +
              "</b></p>",
          )
          .join("") +
        "<small>Contamos prazos, atrasos e compromissos. Priorizamos quem não tem ausência registrada e tem menos tempo ocupado. Para itens de hoje ou atrasados, comparamos primeiro a carga de hoje.</small>"
      );
    }
    let escolhas = {},
      notas = {};
    impacto.oninput = (e) => {
      if (!e.target.matches("textarea")) return;
      const caixa = e.target.closest("[data-nota]");
      notas[caixa.dataset.nota] = Object.fromEntries(
        [...caixa.querySelectorAll("textarea")].map((el) => [
          el.name,
          el.value,
        ]),
      );
      const aplicar = impacto.querySelector("#aplicar");
      aplicar.textContent = "Revisar notas antes de confirmar";
      aplicar.onclick = () => rever.click();
    };
    let geracao = 0;
    function atualizar() {
      geracao++;
      escolhas = {};
      notas = {};
      impacto.replaceChildren();
      form.querySelector("#delegacoes").hidden = sigilo.checked || op.sigiloso;
    }
    form.onchange = (e) => {
      if (impacto.contains(e.target)) {
        if (!e.target.matches("[data-repasse]")) return;
        escolhas[e.target.dataset.repasse] = e.target.value;
        rever.click();
      } else atualizar();
    };
    atualizar();
    async function enviarEquipe(equipe) {
      return enviar("/estacao", {
        acao: "equipe",
        id: n.id,
        versao: n.versao,
        equipe,
      });
    }
    rever.onclick = async () => {
      const seq = ++geracao;
      const equipe = {
        versao: op.versao,
        revisao: op.revisao,
        sigiloso: sigilo.checked,
        participantes: [
          ...form.querySelectorAll("[name=participante]:checked"),
        ].map((x) => x.value),
        tarefas: {},
        redistribuir: { ...escolhas },
        notas: { ...notas },
      };
      if (!sigilo.checked && !op.sigiloso)
        op.tarefas.forEach((t, i) => {
          if (seletores[i].value !== t.quem)
            equipe.tarefas[t.id] = seletores[i].value;
        });
      const incompleta = [...impacto.querySelectorAll("textarea")].find(
        (x) => !x.value.trim(),
      );
      if (incompleta) {
        incompleta.closest("details").open = true;
        incompleta.focus();
        avisar("Preencha as quatro partes da nota.");
        return;
      }
      rever.disabled = true;
      const anterior = [...impacto.childNodes];
      impacto.textContent = "Conferindo os acessos…";
      try {
        const r = await enviarEquipe(equipe);
        if (seq !== geracao || !form.isConnected) return;
        impacto.innerHTML =
          "<h4>Antes de confirmar</h4>" +
          (r.espera
            ? "<p>A retirada do sigilo depende do período de espera. Veja o efeito previsto caso seja liberada.</p>"
            : "") +
          (r.repasses.length
            ? "<h4>Redistribuir prazos · " +
              r.repasses.length +
              "</h4><p>Os responsáveis atuais perderão acesso. Confira as sugestões ou escolha outra pessoa. Os vencimentos serão mantidos.</p>" +
              projecao(r.repasses) +
              r.repasses
                .map(
                  (t) =>
                    '<div class="repasse"><small>' +
                    (t.judicial ? "Judicial" : "Interno") +
                    (t.data ? " · " + br(t.data) : "") +
                    " · Com " +
                    esc(t.de) +
                    "</small><label>" +
                    esc(t.titulo) +
                    '<select data-repasse="' +
                    esc(t.id) +
                    '">' +
                    opcoes(
                      t.destinos.map((x) => ({
                        ...x,
                        nome:
                          x.nome +
                          " · " +
                          horas(x.semana) +
                          " em 7 dias" +
                          (x.fora ? " · " + x.fora : ""),
                      })),
                      t.para,
                      "",
                    ) +
                    "</select></label>" +
                    carga(t) +
                    t.alertas
                      .map((a) => '<p class="atraso">' + esc(a) + "</p>")
                      .join("") +
                    '<details data-nota="' +
                    esc(t.id) +
                    '"><summary>' +
                    (notas[t.id]
                      ? "Nota personalizada"
                      : "Editar nota de passagem") +
                    "</summary>" +
                    Object.entries(t.nota)
                      .map(
                        ([k, x]) =>
                          "<label>" +
                          partes[k] +
                          '<textarea rows="3" name="' +
                          esc(k) +
                          '">' +
                          esc(x) +
                          "</textarea></label>",
                      )
                      .join("") +
                    "</details></div>",
                )
                .join("")
            : "") +
          (r.mudancas
            .map(
              (x) =>
                "<p><b>" +
                (x.ia ? "IA · " : "") +
                esc(x.nome) +
                "</b><br>" +
                [
                  x.ganha
                    ? "Ganha acesso a " +
                      x.ganha +
                      (x.ganha === 1 ? " registro" : " registros")
                    : "",
                  x.perde
                    ? "Perde acesso a " +
                      x.perde +
                      (x.perde === 1 ? " registro" : " registros")
                    : "",
                ]
                  .filter(Boolean)
                  .join(" · ") +
                "</p>",
            )
            .join("") || "<p>Nenhum perfil muda de acesso.</p>") +
          "<p>Quem poderá ler este processo<br><b>" +
          r.leitores.map(esc).join(", ") +
          '</b></p><button id="aplicar" class="forte">' +
          (r.espera
            ? "Solicitar retirada"
            : r.repasses.length
              ? "Confirmar e redistribuir"
              : "Confirmar alterações") +
          "</button>";
        const aplicar = form.querySelector("#aplicar");
        (r.repasses.length ? impacto : aplicar).scrollIntoView({
          block: r.repasses.length ? "start" : "nearest",
        });
        aplicar.onclick = async () => {
          if (seq !== geracao) return;
          form
            .querySelectorAll("input,select,textarea,button")
            .forEach((el) => (el.disabled = true));
          try {
            const ok = await enviarEquipe({
              ...equipe,
              confirmar: r.confirmar,
            });
            await carregar();
            if (atual === n.id) escolher(n.id);
            avisar(ok.mensagem);
          } catch (err) {
            avisar(err.message);
            aplicar.textContent = "Revisar novamente";
            aplicar.onclick = () => rever.click();
            form
              .querySelectorAll("input,select,textarea,button")
              .forEach((el) => (el.disabled = false));
          }
        };
      } catch (err) {
        if (seq === geracao) {
          impacto.replaceChildren(...anterior);
          const botao = impacto.querySelector("#aplicar");
          if (botao) {
            botao.textContent = "Revisar novamente";
            botao.onclick = () => rever.click();
            avisar(err.message);
          } else impacto.textContent = err.message;
        }
      } finally {
        rever.disabled = false;
      }
    };
  }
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
        !confirm(
          "Excluir o modelo “" +
            d.apagar +
            "” do seu perfil em todos os aparelhos?",
        )
      )
        return;
      await alterarModelo("excluir_modelo", d.apagar);
      $("#opcoes").hidden = true;
      return preferencias();
    }
    if (d.excluir !== undefined) {
      if (!confirm("Excluir este modelo do navegador?")) return;
      modelos.splice(Number(d.excluir), 1);
      salvar("modelos", modelos);
      if ($("#modelo")) escolherModelos(contexto, null);
      $("#opcoes").hidden = true;
      return preferencias();
    }
    if (d.triagem) {
      const p = pessoa(d.triagem);
      if (
        confirm(
          (p.triagem ? "Desativar" : "Ativar") +
            " a triagem por " +
            p.nome +
            "?",
        )
      )
        await agir("triagem", { id: p.id, ativa: !p.triagem });
      return;
    }
    if (d.acao) {
      if (confirm(b.textContent + " · " + mapa.get(atual).titulo + "?"))
        await agir(d.acao);
      return;
    }
    if (d.criar || b.id === "novo") {
      if (rascunho && !d.criar) {
        $("#editor").hidden = false;
        $("#ficha").hidden = true;
        return detalhe();
      }
      if (rascunho && !confirm("Descartar o rascunho e iniciar outro prazo?"))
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
          if (r.gestao && painel.isConnected)
            montarGestao(painel, r.gestao, mapa.get(atual));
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
