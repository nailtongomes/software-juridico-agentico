/* Um prazo: baixar o material, anotar o link da peça e o do comprovante. */
(function () {
  const { $, $$, avisar, enviar, recarregar, retomar } = window.Tela;
  const P = window.PRUMO;

  $$("form[data-envio]").forEach((f) => f.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    const botao = $("[type=submit]", f), texto = botao.textContent, c = Object.fromEntries(new FormData(f));
    botao.disabled = true; botao.textContent = "Um momento…";
    try {
      const r = await enviar("", { link: c.link || "", texto: c.texto || "", comprovante: !!c.comprovante, rascunho: !!c.rascunho });
      if (r.demo) { avisar("Demonstração: nada foi salvo."); }
      else { sessionStorage.setItem(window.Tela.chaveAba("prumo-alertas"), JSON.stringify(r.alertas || [])); return recarregar(r.mensagem); }
    } catch (e) { avisar(e.message, { erro: true }); }
    botao.disabled = false; botao.textContent = texto;
  }));

  $$("[data-engano]").forEach((b) => b.addEventListener("click", async () => {
    if (!await window.PrumoDialogo.confirmar("Desfazer este registro de cumprimento? O trabalho volta a ficar em aberto.")) return;
    try { const r = await enviar("/engano", { id: b.dataset.engano }); recarregar(r.mensagem || "Demonstração: nada foi salvo."); }
    catch (e) { avisar(e.message, { erro: true }); }
  }));

  // protocolar não tem desfazer: primeiro mostra o que vai, depois envia
  const anexos = () => $$("[name=anexo]:checked").map((c) => c.value);
  const revisao = $("#revisao");
  if (revisao) {
    $$("[name=anexo]").forEach((c) => c.addEventListener("change", () => (revisao.hidden = true)));
    $("#revisar").addEventListener("click", async (ev) => {
      ev.target.disabled = true;
      try {
        let r = await enviar("/protocolar", { anexos: anexos() });
        if (r.demo) r = P.revisao;
        const dl = $("dl", revisao); dl.textContent = "";
        [["Processo", r.processo], ["Onde", r.orgao], ["Arquivos", r.arquivos.join(", ")], ["Quem assina", r.assina], ["Atenção", r.alertas.join(" ")]]
          .filter(([, v]) => v).forEach(([k, v]) => {
            const dt = document.createElement("dt"), dd = document.createElement("dd");
            dt.textContent = k; dd.textContent = v; dl.append(dt, dd);
          });
        revisao.hidden = false; revisao.scrollIntoView({ block: "nearest" });
      } catch (e) { avisar(e.message, { erro: true }); }
      ev.target.disabled = false;
    });
    $("#protocolar").addEventListener("click", async (ev) => {
      ev.target.disabled = true;
      try { const r = await enviar("/protocolar", { anexos: anexos(), confirmar: true }); window.scrollTo(0, 0); recarregar(r.mensagem || "Demonstração: nada foi enviado."); }
      catch (e) { avisar(e.message, { erro: true }); ev.target.disabled = false; }
    });
  }
  $$("[data-desistir]").forEach((b) => b.addEventListener("click", async () => {
    if (!await window.PrumoDialogo.confirmar(b.dataset.desistir)) return;
    try { const r = await enviar("/protocolar", { desistir: true }); recarregar(r.mensagem || "Demonstração: nada foi salvo."); }
    catch (e) { avisar(e.message, { erro: true }); }
  }));

  // o alerta do envio fica na página até a pessoa sair: não some como um aviso
  JSON.parse(sessionStorage.getItem(window.Tela.chaveAba("prumo-alertas")) || "[]").forEach((a) => {
    const p = document.createElement("p"); p.className = "atencao"; p.textContent = "Atenção: " + a;
    $("main").prepend(p);
  });
  sessionStorage.removeItem(window.Tela.chaveAba("prumo-alertas"));
  retomar();
})();
