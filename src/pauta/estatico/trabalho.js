/* Um prazo ou tarefa: baixar o material, enviar a peça, enviar o comprovante. */
(function () {
  const { $, $$, avisar, enviar, subir, recarregar, retomar } = window.Tela;
  const P = window.PAUTA;

  $$("input[type=file]").forEach((c) => c.addEventListener("change", () => {
    const f = c.files[0], form = c.closest("form");
    $(".soltar span", form).textContent = f ? f.name : "Toque para escolher o arquivo";
    $("[type=submit]", form).hidden = !f;
  }));

  $$("form[data-envio]").forEach((f) => f.addEventListener("submit", (ev) => { ev.preventDefault(); subir(f, ""); }));

  $$("[data-engano]").forEach((b) => b.addEventListener("click", async () => {
    if (!confirm("Este comprovante foi enviado por engano? O trabalho volta a ficar em aberto.")) return;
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
    if (!confirm(b.dataset.desistir)) return;
    try { const r = await enviar("/protocolar", { desistir: true }); recarregar(r.mensagem || "Demonstração: nada foi salvo."); }
    catch (e) { avisar(e.message, { erro: true }); }
  }));

  // o alerta do envio fica na página até a pessoa sair: não some como um aviso
  JSON.parse(sessionStorage.getItem("pauta-alertas") || "[]").forEach((a) => {
    const p = document.createElement("p"); p.className = "atencao"; p.textContent = "Atenção: " + a;
    $("main").prepend(p);
  });
  sessionStorage.removeItem("pauta-alertas");
  retomar();
})();
