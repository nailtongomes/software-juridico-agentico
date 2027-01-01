import { esc, opcoes, horas, br } from "./estacao-formato.js";
export function montarGestao(
  painel,
  op,
  n,
  { enviar, avisar, carregar, aposSalvar },
) {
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
      [...caixa.querySelectorAll("textarea")].map((el) => [el.name, el.value]),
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
          aposSalvar();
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
