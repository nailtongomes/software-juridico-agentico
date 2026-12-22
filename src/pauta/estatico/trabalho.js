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

  // o alerta do envio fica na página até a pessoa sair: não some como um aviso
  JSON.parse(sessionStorage.getItem("pauta-alertas") || "[]").forEach((a) => {
    const p = document.createElement("p"); p.className = "atencao"; p.textContent = "Atenção: " + a;
    $("main").prepend(p);
  });
  sessionStorage.removeItem("pauta-alertas");
  retomar();
})();
