(function () {
  const { $, $$, enviar } = window.Tela;
  const criar = $("#criar");
  function mostrar() {
    const judicial = criar.elements.tipo.value === "prazo";
    $$("[data-judicial], [data-interno]", criar).forEach(el => {
      el.hidden = judicial !== el.hasAttribute("data-judicial");
      $$("select", el).forEach(s => s.disabled = el.hidden);
    });
    const quem = criar.elements.quem;
    $$("[data-papel]", quem).forEach(o => {
      o.disabled = o.hidden = judicial && !["advogado", "socio"].includes(o.dataset.papel);
    });
    if (quem.selectedOptions[0]?.disabled) quem.value = "";
  }
  criar.elements.tipo.addEventListener("change", mostrar);
  mostrar();
  window.Tela.mostrarAlertas();
  for (const form of [criar, $("#fila")].filter(Boolean)) {
    const b = $("button", form), aviso = $('[role="status"]', form);
    const inicial = b.textContent;
    let confirmar = "";
    function limpar() { confirmar = ""; b.textContent = inicial; aviso.replaceChildren(); }
    form.addEventListener("input", limpar);
    form.addEventListener("submit", async e => {
      e.preventDefault();
      const dados = Object.fromEntries(new FormData(form));
      const campos = $$("select,input,button", form).filter(c => !c.disabled);
      campos.forEach(c => c.disabled = true);
      try {
        const r = await enviar("/prazos", { ...dados, confirmar });
        limpar();
        if (r.confirmar) {
          confirmar = r.confirmar;
          const retomar = form.elements.quem.selectedOptions[0].hasAttribute("data-retomar");
          aviso.textContent = r.de + " → " + r.para + (retomar
            ? ". Os trabalhos voltam para você. As datas continuam iguais."
            : ". A nova IA terá acesso aos casos destas entregas. As datas continuam iguais.");
          const lista = document.createElement("ul");
          r.itens.forEach(t => { const li = document.createElement("li"); li.textContent = t; lista.append(li); });
          aviso.append(lista);
          b.textContent = "Confirmar transferência";
        } else if (form === criar) {
          const alvo = dados.tipo === "tarefa" && dados.origem ? dados.origem : r.id;
          window.Tela.levarAlertas(r.alertas);
          location.replace(window.PRUMO.base + "/prazos?origem=" + encodeURIComponent(alvo));
        } else {
          aviso.textContent = r.mensagem;
          form.reset();
        }
      } catch (err) { limpar(); aviso.textContent = err.message; }
      finally { campos.forEach(c => c.disabled = false); }
    });
  }
})();
