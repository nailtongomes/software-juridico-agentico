import {
  esc,
  tipo,
  vistas,
  duracao,
  curta,
  diaSemana,
  falar,
  falta,
  nome,
  fimDaSemana,
  somar,
} from "./estacao-formato.js";
import { cliente, marcas, dados, prazo, todos, mapa } from "./estacao-dados.js";

/* A lista da esquerda. Prazo vem primeiro; publicação, processo e cliente levam a ele. */
function normalizar(valor) {
  return valor.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase();
}

function filtroDeBusca(consulta) {
  const texto = normalizar(consulta.trim());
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

const conta = (n, um, muitos) => n + " " + (n === 1 ? um : muitos);
const novas = () =>
  todos.filter((n) => n.tipo === "publicacao" && n.estado === "nova");
const abertos = () => todos.filter((n) => prazo(n) && n.aberto);
const agendados = () =>
  todos.filter((n) => n.tipo === "compromisso" && n.data >= dados.hoje);
const atrasado = (n) => prazo(n) && n.aberto && n.data && n.data < dados.hoje;
export const comecar = (n) =>
  n.trabalhar_em && n.trabalhar_em < n.data ? n.trabalhar_em : "";
export const naTriagem = () =>
  novas()
    .filter((n) => n.triagem.length)
    .sort(
      (a, b) =>
        Date.parse(a.entrada_utc) - Date.parse(b.entrada_utc) ||
        b.ordem_entrada - a.ordem_entrada,
    );

/* De quem são os prazos à vista. Compromisso tem data: entra na mesma linha do tempo. */
export const recortes = {
  meus: [
    "Meus",
    () => [...abertos(), ...agendados()].filter((n) => n.executor === dados.eu),
  ],
  todos: [
    "De todos",
    () => [...abertos(), ...agendados()],
  ],
  ias: ["Com as IAs", () => abertos().filter((n) => n.ia)],
  decidir: ["Para eu decidir", () => todos.filter((n) => n.decisao)],
};

function linha(n, atual, extra = "") {
  const pub = n.tipo === "publicacao",
    data = pub ? n.entrada : n.data;
  const quem = pub ? "" : n.quem;
  const contexto = [
    n.decisao,
    extra,
    atrasado(n) ? "Venceu " + falta(n.data, dados.hoje) : "",
    pub
      ? n.estado === "nova"
        ? n.sugestao
          ? "Com sugestão"
          : ""
        : n.estado.replaceAll("_", " ")
      : "",
    n.tipo === "compromisso" ? n.hora : "",
    n.estado === "aguardando" ? "Espera revisão" : "",
    pub ? n.trecho.slice(0, 110).trim() : cliente(n),
    quem && n.executor !== dados.eu ? "Com " + quem : "",
  ].filter(Boolean);
  return (
    '<button class="row' +
    (n.id === atual ? " selecionada" : "") +
    '" data-id="' +
    esc(n.id) +
    '"><span class="data' +
    (atrasado(n) ? " atraso" : "") +
    '">' +
    (data
      ? esc(curta(data, dados.hoje)) +
        "<small>" +
        esc(diaSemana(data)) +
        "</small>"
      : "Sem data") +
    '</span><span class="oque"><b>' +
    esc((pub && cliente(n)) || nome(n, dados.hoje)) +
    "</b><small>" +
    (n.ia ? '<i class="ia">IA</i> ' : "") +
    esc(contexto.join(" · ")) +
    "</small></span></button>"
  );
}

/* Processo e cliente: o nome e o prazo mais próximo. */
function cadastro(n, atual) {
  const seus = abertos().filter((x) => x[n.tipo] === n.id);
  const perto = seus.find((x) => x.data);
  return (
    '<button class="row cadastro' +
    (n.id === atual ? " selecionada" : "") +
    '" data-id="' +
    esc(n.id) +
    '"><span class="oque"><b>' +
    esc(n.titulo) +
    "</b><small>" +
    esc(
      [
        n.tipo === "processo" ? cliente(n) : "",
        perto
          ? "Próximo prazo " + curta(perto.data, dados.hoje)
          : seus.length
            ? conta(seus.length, "prazo sem data", "prazos sem data")
            : "Nenhum prazo aberto",
      ]
        .filter(Boolean)
        .join(" · "),
    ) +
    "</small></span></button>"
  );
}

const grupo = (rotulo, corpo, classe = "") =>
  corpo ? '<h2 class="' + classe + '">' + esc(rotulo) + "</h2>" + corpo : "";
const guardados = (nome, lista, desenho) =>
  lista.length
    ? "<details><summary>" +
      esc(nome) +
      " · " +
      lista.length +
      "</summary>" +
      lista.slice(0, 200).map(desenho).join("") +
      (lista.length > 200
        ? '<p class="vazio">Estes são os 200 primeiros. Use a busca para achar os outros.</p>'
        : "") +
      "</details>"
    : "";

/* O fio: vencido, hoje e para a frente. Quem manda é a data fatal; o dia de começar só antecipa. */
function noFio(lista, atual) {
  const h = dados.hoje,
    domingo = fimDaSemana(h);
  const faixas = [
    ["Atrasados", atrasado],
    ["Hoje", (n) => n.data && (comecar(n) || n.data) <= h],
    ["Amanhã", (n) => n.data === somar(h, 1)],
    ["Esta semana", (n) => n.data && n.data <= domingo],
    ["Semana que vem", (n) => n.data && n.data <= somar(domingo, 7)],
    ["Depois", (n) => n.data],
    ["Sem data", () => true],
  ];
  const resto = new Set(
    [...lista].sort((a, b) =>
      ((a.data || "9999") + a.hora).localeCompare((b.data || "9999") + b.hora),
    ),
  );
  return faixas
    .map(([nome, cabe]) => {
      const aqui = [...resto].filter(cabe);
      aqui.forEach((n) => resto.delete(n));
      return grupo(
        nome,
        aqui
          .map((n) =>
            linha(
              n,
              atual,
              nome === "Hoje" && n.data > h ? "Começar hoje" : "",
            ),
          )
          .join(""),
        nome === "Atrasados" ? "atraso" : "",
      );
    })
    .join("");
}

/* A frase do dia: diz como está, sem quadro de números. */
function frase(lista, quem) {
  const h = dados.hoje;
  if (quem === "decidir")
    return lista.length
      ? conta(lista.length, "decisão espera", "decisões esperam") + " por você."
      : "Nada espera a sua decisão.";
  const venceu = lista.filter(atrasado).length,
    agora = lista.filter((n) => n.data === h).length,
    perto = lista.find((n) => n.data > h);
  const atrasos = venceu ? conta(venceu, "atrasado", "atrasados") : "";
  if (agora)
    return (
      (atrasos ? atrasos + " e " : "") + agora + " para hoje."
    );
  if (atrasos) return atrasos + ". Nada mais para hoje.";
  return perto
    ? "Nada vence hoje. O próximo é " + falar(perto.data, h) + "."
    : "Nenhum prazo à vista.";
}

function escritorio(atual) {
  const fila = naTriagem(),
    espera = fila.filter((n) => n.resposta_min == null),
    tempos = novas()
      .filter((n) => n.resposta_min != null)
      .map((n) => n.resposta_min)
      .sort((a, b) => a - b),
    revisar = [
      ...novas().filter((n) => n.resposta_min != null && n.sugestao),
      ...abertos().filter((n) => n.estado === "aguardando"),
    ];
  const meio = Math.floor(tempos.length / 2);
  return (
    grupo(
      "Entregas e propostas para revisar",
      revisar.map((n) => linha(n, atual)).join("") ||
        '<p class="vazio">Nada espera revisão.</p>',
    ) +
    grupo(
      "Triagem das publicações pelas IAs",
      (tempos.length
        ? '<p class="vazio">A primeira proposta costuma sair em ' +
          duracao(
            Math.round(
              (tempos[meio] + tempos[Math.floor((tempos.length - 1) / 2)]) / 2,
            ),
          ) +
          ".</p>"
        : "") +
        (espera
          .map((n) =>
            linha(n, atual, "Espera há " + duracao(n.espera_min)),
          )
          .join("") || '<p class="vazio">Nenhuma publicação na espera.</p>'),
    ) +
    '<div class="acoes"><button id="configurar">Escolher quem faz a triagem</button>' +
    '<button data-abrir="/prazos#trocar">Passar a fila de uma IA</button></div>'
  );
}

export function renderizarFilas({ $, $$, atual, vista, quem }) {
  const busca = $("#busca").value.trim();
  $$("nav [data-vista]").forEach((b) =>
    b.dataset.vista === vista && !busca
      ? b.setAttribute("aria-current", "page")
      : b.removeAttribute("aria-current"),
  );
  $("#np").textContent = novas().length || "";
  $("#recortes").hidden = vista !== "prazo" || !!busca;
  $("#atencao").classList.toggle("fora", vista === "escritorio");
  $("#supervisao-escritorio").hidden = vista !== "escritorio" || !!busca;
  $("#hoje").textContent = falar(dados.hoje, dados.hoje);
  let titulo = vistas[vista],
    corpo = "",
    fio = false;
  const desenho = (n) =>
    ["processo", "cliente"].includes(n.tipo)
      ? cadastro(n, atual)
      : linha(n, atual);
  if (busca) {
    const achados = todos.filter(filtroDeBusca(busca));
    titulo = achados.length
      ? conta(achados.length, "resultado", "resultados") + " para “" + busca + "”"
      : "Nada encontrado para “" + busca + "”";
    const bloco = (nome, teste) => {
      const lista = achados.filter(teste);
      return grupo(
        nome,
        lista.slice(0, 50).map(desenho).join("") +
          (lista.length > 50
            ? '<p class="vazio">Estes são os 50 primeiros. Escreva mais um pouco para achar o seu.</p>'
            : ""),
      );
    };
    corpo =
      (achados.length
        ? ""
        : '<p class="vazio">Tente o nome do cliente, parte do título ou o número do processo.</p>') +
      (achados.length &&
        bloco("Prazos", (n) => prazo(n) && n.aberto) +
          bloco("Compromissos", (n) => n.tipo === "compromisso") +
          bloco("Publicações", (n) => n.tipo === "publicacao") +
          bloco("Processos", (n) => n.tipo === "processo") +
          bloco("Clientes", (n) => n.tipo === "cliente") +
          bloco("Prazos encerrados", (n) => prazo(n) && !n.aberto) || "");
  } else if (vista === "prazo") {
    const lista = recortes[quem][1]();
    titulo = frase(
      [...lista].sort((a, b) =>
        (a.data || "9999").localeCompare(b.data || "9999"),
      ),
      quem,
    );
    $("#recortes").innerHTML = Object.entries(recortes)
      .map(([k, [nome, itens]]) => {
        const n = itens().length;
        return (
          '<button data-recorte="' +
          k +
          '" aria-pressed="' +
          (k === quem) +
          '">' +
          nome +
          (k !== "todos" && n ? " <b>" + n + "</b>" : "") +
          "</button>"
        );
      })
      .join("");
    fio = lista.length > 0;
    corpo =
      noFio(lista, atual) ||
      '<p class="vazio">' +
        (quem === "meus"
          ? "Nenhum prazo com você. Crie um em “Novo prazo” ou peça à sua IA."
          : "Nada aqui agora.") +
        "</p>";
    if (quem === "todos")
      corpo += guardados(
        "Encerrados",
        todos.filter((n) => prazo(n) && !n.aberto).reverse(),
        desenho,
      );
  } else if (vista === "publicacao") {
    const lista = novas();
    titulo = lista.length
      ? conta(lista.length, "publicação espera", "publicações esperam") +
        " destino."
      : "Todas as publicações têm destino.";
    corpo =
      grupo(
        "Do plantão",
        lista
          .filter((n) => n.plantao)
          .map(desenho)
          .join(""),
      ) +
      grupo(
        "Para dar destino",
        lista
          .filter((n) => !n.plantao)
          .map(desenho)
          .join(""),
      ) +
      guardados(
        "Já tratadas",
        todos.filter((n) => n.tipo === "publicacao" && n.estado !== "nova"),
        desenho,
      );
  } else if (vista === "escritorio") corpo = escritorio(atual);
  else {
    const lista = todos
      .filter((n) => n.tipo === vista)
      .sort((a, b) => a.titulo.localeCompare(b.titulo, "pt-BR"));
    titulo = lista.length
      ? conta(
          lista.length,
          vista === "processo" ? "processo" : "cliente",
          vistas[vista].toLowerCase(),
        )
      : "Nenhum " + vista + " ainda.";
    corpo =
      lista.slice(0, 200).map(desenho).join("") +
      (lista.length > 200
        ? '<p class="vazio">Estes são os 200 primeiros. Use a busca para achar os outros.</p>'
        : "");
  }
  $("#titulo").textContent = titulo;
  $("#quadro").classList.toggle("com-fio", fio);
  $("#lista").innerHTML = corpo;
}
