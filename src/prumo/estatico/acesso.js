/* Convite (a pessoa liga a IA dela) e equipe (o sócio convida). */
(function () {
  const { $, $$, avisar, enviar, recarregar, copiar, retomar } = window.Tela;
  const demo = window.PRUMO.demo;

  document.addEventListener("click", (ev) => {
    const b = ev.target.closest("[data-copiar]");
    if (b) copiar(b.dataset.copiar);
  });

  async function com(botao, fazer) {
    botao.disabled = true;
    try { await fazer(); } catch (e) { avisar(e.message, { erro: true }); }
    botao.disabled = false;
  }

  const gerar = $("#gerar");
  if (gerar) gerar.addEventListener("click", () => com(gerar, async () => {
    const r = await enviar("/codigo", {});
    $("#codigo").textContent = r.demo ? "K7MPX-3RHTB" : r.codigo;
    gerar.textContent = "Mostrar outro código";
  }));

  const recado = $("#recado");
  if (recado) recado.addEventListener("click", () => com(recado, async () => {
    const r = await enviar("/codigo", {});
    const texto = r.demo ? "Conecte-se ao Prumo… (exemplo: na demonstração não há código)" : r.recado;
    $("#recado-texto").textContent = texto; $("#recado-ver").hidden = false;
    if (!r.demo) $("#codigo").textContent = r.codigo;
    copiar(texto);
    recado.textContent = "Copiar outro recado";
  }));

  const token = $("#token");
  if (token) token.addEventListener("click", () => {
    com(token, async () => {
      if (!await window.PrumoDialogo.confirmar("O token aparece uma vez só, e este convite se encerra. Continuar?")) return;
      const r = await enviar("/token", {});
      const v = $("#token-valor");
      v.textContent = r.demo ? "prumo_exemplo" : r.token; v.hidden = false; token.hidden = true;
      if (!r.demo) gerar.hidden = true;
    });
  });

  function mostrar(item, r) {
    const caixa = $(".convite", item);
    $("[data-whatsapp]", caixa).href = r.demo ? "#" : r.whatsapp;
    $("[data-copiar]", caixa).dataset.copiar = r.demo ? "Convite de demonstração" : r.mensagem;
    item.open = true; caixa.hidden = false; $("[data-convidar]", item).hidden = true;
  }
  // convidar é só nome e função: o resto vem da função e se ajusta depois (R-488)
  $$("select[name=papel]").forEach((campo) => {
    const aviso = campo.form.querySelector("[data-permissoes]");
    if (!aviso) return;
    const explicar = () => { aviso.textContent = campo.selectedOptions[0].dataset.pode; };
    campo.addEventListener("change", explicar);
    campo.form.addEventListener("reset", () => setTimeout(explicar, 0));
    explicar();
  });

  const chamar = $("#chamar");
  if (chamar) chamar.addEventListener("submit", (ev) => {
    ev.preventDefault();
    com($("[type=submit]", chamar), async () => {
      if (chamar.papel.value === "socio" && !await window.PrumoDialogo.confirmar(
        `Convidar ${chamar.nome.value} como sócio, com acesso aos casos sigilosos e à administração?`
      )) return;
      const r = await enviar("/incluir", { nome: chamar.nome.value, papel: chamar.papel.value });
      const pronto = $("#chamado");
      $("b", pronto).textContent = r.demo ? "Convite de exemplo" : `Convite de ${r.nome} (${r.funcao})`;
      $("[data-whatsapp]", pronto).href = r.demo ? "#" : r.whatsapp;
      $("[data-copiar]", pronto).dataset.copiar = r.demo ? "Convite de demonstração" : r.mensagem;
      pronto.hidden = false; chamar.reset();
      pronto.scrollIntoView({ block: "nearest" });
    });
  });
  $$("[data-funcao]").forEach((f) => f.addEventListener("submit", (ev) => {
    ev.preventDefault();
    com($("[type=submit]", f), async () => {
      const pessoa = f.closest("[data-id]").querySelector("summary b").textContent;
      const opcao = f.papel.selectedOptions[0];
      if (!await window.PrumoDialogo.confirmar(`Alterar a função de ${pessoa} para ${opcao.textContent}? ${opcao.dataset.pode}`)) return;
      const r = await enviar("/funcao", { id: f.closest("[data-id]").dataset.id, papel: f.papel.value });
      if (r.demo) return avisar("Demonstração: nada foi salvo.");
      recarregar(r.mensagem);
    });
  }));
  const nome = $("#nome-da-casa");
  if (nome) nome.addEventListener("submit", (ev) => {
    ev.preventDefault();
    com($("[type=submit]", nome), async () => {
      const r = await enviar("/nome", { nome: nome.nome.value });
      if (r.demo) return avisar("Demonstração: nada foi salvo.");
      recarregar(r.mensagem);
    });
  });
  $$("[data-convidar]").forEach((b) => b.addEventListener("click", () => com(b, async () => {
    const item = b.closest(".item");
    const r = await enviar("/convidar", { id: item.dataset.id });
    if (r.demo) avisar("Demonstração: nenhum convite foi criado.");
    mostrar(item, r);
  })));
  const todos = $("#todos");
  if (todos) todos.addEventListener("click", () => com(todos, async () => {
    const r = await enviar("/convidar-todos", {});
    if (r.demo) return avisar("Demonstração: nenhum convite foi criado.");
    r.convites.forEach((c) => mostrar($(`.pessoa[data-id="${c.id}"]`), c));
    const p = document.createElement("p"); p.textContent = r.mensagem; todos.replaceWith(p);
  }));

  $$("[data-por-email]").forEach((b) => b.addEventListener("click", () => com(b, async () => {
    const r = await enviar("/por-email", { id: b.dataset.porEmail });
    if (r.demo) return avisar("Demonstração: nenhum e-mail foi enviado.");
    recarregar(r.mensagem);
  })));

  $$("[data-tirar]").forEach((b) => b.addEventListener("click", async () => {
    if (!await window.PrumoDialogo.confirmar(`${b.dataset.tirar} deixa de entrar agora, em todos os aparelhos. Continuar?`)) return;
    com(b, async () => {
      const r = await enviar("/tirar", { id: b.closest(".item").dataset.id });
      if (r.demo) return avisar("Demonstração: nada foi salvo.");
      recarregar(r.mensagem);
    });
  }));

  const minha = $("#minha-chave");
  if (minha) minha.addEventListener("click", async () => {
    if (!await window.PrumoDialogo.confirmar("Param agora todas as suas IAs e links, em todos os aparelhos, e as IAs por quem você responde. Em seguida abre o seu convite novo, para ligar a sua IA de novo. Continuar?")) return;
    com(minha, async () => {
      const r = await enviar("/minha-chave", {});
      if (r.demo) return avisar("Demonstração: nada foi salvo.");
      window.location.replace(r.url);
    });
  });

  const saida = $("#saida");
  if (saida) saida.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    const { id, nome, ativo } = saida.dataset, para = saida.para ? saida.para.value : "";
    if (!ativo && !para) return avisar("Escolha quem recebe.");
    if (ativo && !await window.PrumoDialogo.confirmar(`${nome} deixa de fazer parte da equipe agora.${saida.para && !para ? " Prazos e casos ficam sem ninguém cuidando." : ""} Continuar?`)) return;
    com($("[type=submit]", saida), async () => {
      const r = await enviar("/saida", { id, para, so_passar: !ativo });
      if (r.demo) return avisar("Demonstração: nada foi salvo.");
      avisar(r.mensagem);
      saida.hidden = true;
      $(".resumo").textContent = r.mensagem;
      $$("main > details").forEach((x) => x.remove());
      const caixa = $("#ficaram");
      r.ficaram.forEach((x) => {
        const li = document.createElement("li");
        li.textContent = `${x.titulo}: ${x.motivo}.`;
        $("ul", caixa).append(li);
      });
      caixa.hidden = !r.ficaram.length;
    });
  });

  $$("[data-acesso]").forEach((b) => b.addEventListener("click", async () => {
    const todos = Boolean(b.dataset.acesso);
    const pergunta = todos
      ? `${b.dataset.nome} passa a ver todos os casos e clientes, menos os sigilosos. Continuar?`
      : `${b.dataset.nome} passa a ver só os casos em que está. Continuar?`;
    if (!await window.PrumoDialogo.confirmar(pergunta)) return;
    com(b, async () => {
      const r = await enviar("/acesso", { id: b.closest("[data-id]").dataset.id, sim: todos });
      if (r.demo) return avisar("Demonstração: nada foi salvo.");
      recarregar(r.mensagem);
    });
  }));

  const ligar = $("#ligar");
  if (ligar) ligar.addEventListener("submit", (ev) => {
    ev.preventDefault();
    com($("[type=submit]", ligar), async () => {
      const r = await enviar("/executor", { nome: ligar.nome.value });
      const caixa = $("#chave"), chave = r.demo ? "porta_exemplo" : r.token;
      $(".endereco", caixa).textContent = chave; $("[data-copiar]", caixa).dataset.copiar = chave;
      caixa.hidden = false; ligar.hidden = true;
    });
  });
  const correio = $("#email-documentos");
  if (correio) correio.addEventListener("submit", (ev) => {
    ev.preventDefault();
    com($("[type=submit]", correio), async () => {
      const r = await enviar("/email", { email: correio.email.value });
      avisar(r.demo ? "Demonstração: nada foi salvo." : r.mensagem);
    });
  });
  const levar = $("#levar");
  if (levar) levar.addEventListener("submit", (ev) => {
    if (demo) { ev.preventDefault(); return avisar("Demonstração: nada para baixar."); }
    const b = $("[type=submit]", levar);
    b.textContent = "Preparando…";
    avisar("Preparando. O arquivo aparece nos seus downloads.");
    setTimeout(() => { b.disabled = true; }, 0);
    setTimeout(() => { b.disabled = false; b.textContent = "Baixar de novo"; }, 15000);
  });
  const desligar = $("#desligar");
  if (desligar) desligar.addEventListener("click", async () => {
    if (!await window.PrumoDialogo.confirmar("O sistema para de protocolar agora. Continuar?")) return;
    com(desligar, async () => {
      const r = await enviar("/executor", { desligar: true });
      recarregar(r.mensagem || "Demonstração: nada foi salvo.");
    });
  });

  // calendário: a página nova traz o endereço novo
  const trocar = $("#trocar");
  if (trocar) trocar.addEventListener("click", async () => {
    if (!await window.PrumoDialogo.confirmar("O endereço atual para de funcionar, e você precisa assinar de novo. Continuar?")) return;
    com(trocar, async () => {
      const r = await enviar("/trocar", {});
      if (r.demo) return avisar("Demonstração: nada foi salvo.");
      location.replace(r.ir);
    });
  });
  retomar();
})();
