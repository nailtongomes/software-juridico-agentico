import { esc, br, tipo, vistas, duracao } from "./estacao-formato.js";
import {
  cliente,
  marcas,
  dados,
  prazo,
  rotulo,
  todos,
  mapa,
} from "./estacao-dados.js";
function normalizar(valor) {
  return valor.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase();
}

function filtroDeBusca(consulta) {
  const texto = normalizar(consulta.trim());
  if (!texto) return () => true;
  const digitos = texto.replace(/[.\s-]/g, "");
  const cnj = /^\d{20}$/.test(digitos);
  return (n) => {
    const campos = [
      n.titulo,
      n.quem,
      n.trecho,
      cliente(n),
      mapa.get(n.processo)?.titulo,
      ...marcas(n),
    ];
    if (cnj)
      return campos.some(
        (campo) => campo && campo.replace(/[.\s-]/g, "").includes(digitos),
      );
    return normalizar(campos.join(" ")).includes(texto);
  };
}

export function renderizarFilas({
  $,
  $$,
  atual,
  vista,
  foco,
  ocultas,
  secoes,
  ler,
  salvar,
}) {
  const dia = (s) => (s === dados.hoje ? "Hoje" : br(s).slice(0, 5));
  function linha(n) {
    const tri = n.tipo === "publicacao",
      pessoal = vista === "hoje" && prazo(n) && n.executor === dados.eu,
      data = tri ? n.entrada : pessoal ? n.trabalhar_em : n.data;
    const contexto = tri
      ? n.trecho
      : [
          pessoal && n.tipo === "prazo" ? "Fatal · " + br(n.data) : "",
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
      esc(pessoal && n.data !== data ? "Trabalhar" : n.hora || tipo[n.tipo]) +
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
  const corresponde = filtroDeBusca($("#busca").value),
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
      corresponde(n),
  );
  const abertos = itens.filter((n) => prazo(n) && n.aberto);
  const novas = itens.filter(
    (n) => n.tipo === "publicacao" && n.estado === "nova",
  );
  const meus = abertos
    .filter((n) => n.executor === dados.eu)
    .sort((a, b) =>
      (a.trabalhar_em || "9999").localeCompare(b.trabalhar_em || "9999"),
    );
  const grupos = {
    pessoais: meus.filter(
      (n) => n.trabalhar_em && n.trabalhar_em <= dados.hoje,
    ),
    proximos: meus.filter(
      (n) => !n.trabalhar_em || n.trabalhar_em > dados.hoje,
    ),
    prioridade: abertos.filter((n) => !n.ia && n.executor !== dados.eu),
    decidir: abertos.filter((n) => n.estado === "aguardando"),
    entradas: novas.filter((n) => !n.plantao),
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
      (dados.plantao && !ocultas.includes("entradas")
        ? bloco(
            "plantao",
            "Triagem compartilhada",
            novas.filter((n) => n.plantao),
          )
        : "") +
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
      bloco(
        "escritorio",
        "Prazos das pessoas",
        abertos.filter((n) => !n.ia),
      );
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
