import { duracao, horas, esc, opcoes, porExtenso } from "./estacao-formato.js";
import { dados, pessoa, mapa, prazo, todos, cliente } from "./estacao-dados.js";
export function criarEditor({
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
}) {
  /* O rascunho vive nesta aba: aguenta recarregar a página e some ao fechar. */
  const gaveta = "prumo:rascunho:" + P.perfil;
  const guardar = (valor) => {
    try {
      if (valor) sessionStorage.setItem(gaveta, JSON.stringify(valor));
      else sessionStorage.removeItem(gaveta);
    } catch {
      /* sem armazenamento, o rascunho segue na tela */
    }
  };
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
            const bloco = alvo.closest("details");
            if (bloco) bloco.open = true;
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
      '<label>Quem faz<select name="quem" required>' +
      opcoes(judicial ? adv : lista, executor, "Escolha") +
      '</select></label><small class="previsao" aria-live="polite"></small>' +
      '<details class="mais"><summary>Revisor e tempo de trabalho</summary><div class="dupla"><label>Quem revisa<select name="revisor">' +
      opcoes(revisores, x.revisor, "Escolha automática") +
      "</select></label>" +
      '<label>Minutos de trabalho<input name="minutos" type="number" min="5" max="1440" value="' +
      esc(x.min || 30) +
      '" required></label></div></details>'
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
            ? " (meu)"
            : modelos.includes(m)
              ? " (neste navegador)"
              : ""),
      })),
      lista.indexOf(selecionado),
      "Sem modelo",
    );
    campo.onchange = () => editor(id, lista[campo.value] || {});
    const apagar = $("#apagar-modelo"),
      meu = perfil.includes(selecionado) || modelos.includes(selecionado);
    apagar.hidden = !meu;
    apagar.onclick = async () => {
      if (
        !(await window.PrumoDialogo.confirmar(
          "Apagar o modelo “" + selecionado.nome + "”?",
        ))
      )
        return;
      try {
        if (perfil.includes(selecionado))
          await alterarModelo("excluir_modelo", selecionado.nome);
        else {
          modelos.splice(modelos.indexOf(selecionado), 1);
          salvar("modelos", modelos);
          escolherModelos(id, null);
        }
      } catch (err) {
        avisar(err.message);
      }
    };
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
  let versaoOrigem,
    contexto = "",
    rascunho = false;
  function editor(id = "", modelo = {}) {
    contexto = id;
    versaoOrigem = mapa.get(id)?.versao;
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
      '<div class="linha"><h2>' +
      (filho ? "Nova etapa" : "Novo prazo") +
      '</h2><button id="minimizar">Continuar depois</button></div>' +
      (n ? "<p>" + esc(n.titulo) + "</p>" : "") +
      '<form id="formulario">' +
      '<div id="principal"><label>O que fazer<input name="descricao" placeholder="Ex.: preparar a petição inicial" required maxlength="300" value="' +
      esc(modelo.nome || "") +
      '"></label>' +
      (!filho && !pub
        ? '<label>Que prazo é<select id="tipo"><option value="tarefa">Interno, do escritório</option><option value="prazo" ' +
          (judicial ? "selected" : "") +
          ">Do processo, com data fatal</option></select></label>"
        : "") +
      '<label><span id="qual-data"></span><input name="data" required type="date" min="' +
      esc(dados.hoje) +
      '" value="' +
      esc(filho ? n.data : dados.hoje) +
      '"><span id="por-extenso" aria-live="polite"></span></label>' +
      (!filho
        ? '<label id="processo">Processo<select name="processo">' +
          opcoes(
            processos,
            proc ||
              (clienteId && processos.length === 1 ? processos[0].id : ""),
            "Escolha o processo",
          ) +
          '</select></label><label id="vinculo">Cliente ou processo (se houver)<select name="vinculo"' +
          (clienteId ? " required" : "") +
          ">" +
          opcoes(
            vinculos,
            inicial,
            clienteId ? "Escolha" : "Nenhum: é do escritório",
          ) +
          "</select></label>"
        : "") +
      '<div id="pessoas">' +
      campos(modelo, judicial) +
      '</div></div><div id="etapas"></div><div id="distribuicao" hidden></div>' +
      '<details class="mais"><summary>Etapas e modelos</summary><label>Começar de um modelo<select id="modelo"></select></label>' +
      '<div class="acoes"><button type="button" id="incluir">Acrescentar etapa</button><button type="button" id="guardar">Salvar como modelo</button><button type="button" id="apagar-modelo" hidden>Apagar este modelo</button></div></details>' +
      '<p><small>Quem recebe o prazo pode ver o assunto inteiro. Uma IA só entra em assunto sem sigilo, e só enquanto trabalha nele.</small></p><div class="acoes"><button class="forte">Salvar ' +
      (filho ? "etapa" : "prazo") +
      '</button><button type="button" id="cancelar">Descartar</button></div></form>';
    function ajustar() {
      const jud = pub || $("#tipo")?.value === "prazo";
      $("#qual-data").textContent = jud
        ? "Data fatal"
        : "Até quando";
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
    /* Campo inválido dentro de um bloco fechado travaria o botão sem dizer por quê. */
    $("#formulario").addEventListener(
      "invalid",
      (e) => {
        const d = e.target.closest("details");
        if (d) d.open = true;
      },
      true,
    );
    const dizerData = () => {
      const v = $("#principal [name=data]").value;
      $("#por-extenso").textContent = v ? porExtenso(v) : "";
    };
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
    $("#principal [name=data]").oninput = dizerData;
    $("#principal [name=data]").onchange = (e) => {
      dizerData();
      $$(".etapa [name=data]").forEach((c) => {
        if (!c.dataset.manual) c.value = e.target.value;
      });
    };
    dizerData();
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
    $("#novo").textContent = "Continuar o novo prazo";
    $("#formulario").addEventListener("input", anotar);
    $("#formulario").addEventListener("change", anotar);
  }
  const preenchiveis = () =>
    [...$("#formulario").elements].filter(
      (c) => c.matches("input,select") && c.id !== "modelo",
    );
  function anotar() {
    guardar({
      contexto,
      versaoOrigem,
      etapas: $$(".etapa").length,
      valores: preenchiveis().map((c) => c.value),
    });
  }
  function recuperar() {
    let x;
    try {
      x = JSON.parse(sessionStorage.getItem(gaveta));
    } catch {
      return false;
    }
    if (!x || (x.contexto && !mapa.has(x.contexto))) return false;
    editor(x.contexto, { etapas: Array(x.etapas).fill("") });
    versaoOrigem = x.versaoOrigem;
    const tipo = $("#tipo");
    if (tipo) {
      tipo.value = x.valores[preenchiveis().indexOf(tipo)];
      tipo.dispatchEvent(new Event("change"));
    }
    preenchiveis().forEach((c, i) => {
      if (x.valores[i] !== undefined) c.value = x.valores[i];
    });
    $("#por-extenso").textContent = $("#principal [name=data]").value
      ? porExtenso($("#principal [name=data]").value)
      : "";
    preverCarga();
    avisar("Seu rascunho está aqui, como você deixou.");
    return true;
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
      !(await window.PrumoDialogo.confirmar(
        (existe ? "Substituir" : "Salvar") +
          " o modelo “" +
          m.nome +
          "” no seu perfil? Guarde apenas descrições genéricas. Clientes, processos e datas ficam de fora.",
      ))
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
    guardar(null);
    $("#novo").textContent = "Novo prazo";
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
    if (contexto && !n)
      return avisar("O vínculo mudou. Reabra a ficha antes de salvar.");
    if (n?.tipo === "publicacao") p.versao_origem = versaoOrigem;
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
      avisar("Prazo salvo. " + (r.alertas || []).join(" "));
    } finally {
      botao.disabled = false;
    }
  }
  return {
    recuperar,
    editor,
    preverCarga,
    alterarModelo,
    etapa,
    memorizar,
    descartar,
    get rascunho() {
      return rascunho;
    },
    atualizarModelos() {
      if ($("#modelo")) escolherModelos(contexto, null);
    },
  };
}
