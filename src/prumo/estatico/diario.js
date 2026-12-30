/* O navegador da pessoa lê o CNJ e entrega ao Prumo: o servidor, em hospedagem, é recusado. */
(function () {
  const { $, $$, avisar, enviar } = window.Tela;
  const POR_PAGINA = 100, dormir = (ms) => new Promise((r) => setTimeout(r, ms));
  const paraConferir = (n) => (n ? `${n} não deu para ler por inteiro: veja em “Chegou”. ` : "");
  const processosNovos = (n) => (n ? `${n === 1 ? "1 processo novo" : `${n} processos novos`} contra clientes: veja em “Chegou”. ` : "");
  const quantas = (n) => (n === 1 ? "1 publicação nova" : `${n} publicações novas`);
  const botao = $("#buscar"), andamento = $("#andamento");

  $("#preparar").addEventListener("click", async (ev) => {
    if (window.PRUMO.demo) return avisar("Demonstração: o comando só existe no seu escritório.");
    const caixa = $("#comando");
    ev.target.disabled = true;
    try {
      if (!caixa.value) caixa.value = (await enviar("/preparar", {})).comando;
      caixa.hidden = false; caixa.select();
      await navigator.clipboard.writeText(caixa.value).then(
        () => avisar("Copiado. Agora cole na janela do PowerShell."),
        () => avisar("Selecione o texto abaixo e copie."));
    } catch (e) { avisar(e.message, { erro: true }); }
    ev.target.disabled = false;
  });
  if (!botao) return;

  const MAX_POR_NOME = 1000;
  const deQuem = (j) => (j.nome ? `processos novos de ${j.nome}` : j.processo ? `processo ${j.processo}` : `OAB ${j.oab}`);

  function endereco(j, pagina) {
    const [ufOab, numeroOab] = (j.oab || "").split(" ");
    return window.PRUMO.cnj + "/api/v1/comunicacao?" + new URLSearchParams({
      ...(j.nome ? { nomeParte: j.nome } : j.processo ? { numeroProcesso: j.processo } : { numeroOab, ufOab }), dataDisponibilizacaoInicio: j.de, dataDisponibilizacaoFim: j.ate,
      itensPorPagina: POR_PAGINA, pagina,
    });
  }

  async function pagina(j, n) {
    for (let vez = 0; vez < 3; vez++) {
      await dormir(1000);
      const r = await fetch(endereco(j, n), { headers: { Accept: "application/json" }, referrerPolicy: "no-referrer" });
      if (r.status === 429) { andamento.textContent = "O CNJ pediu uma pausa de um minuto. Continuo sozinho."; await dormir(61000); continue; }
      if (!r.ok) throw new Error("O CNJ não respondeu");
      const d = await r.json();
      if (d.status !== "success" || !Array.isArray(d.items)) throw new Error("O CNJ respondeu diferente");
      return d;
    }
    throw new Error("O CNJ não respondeu");
  }

  async function ler(j) {
    const itens = [];
    for (let n = 1; ; n++) {
      const d = await pagina(j, n);
      if (j.nome && d.count > MAX_POR_NOME) return { itens: [], total: d.count }; // nome comum demais
      itens.push(...d.items);
      if (!d.items.length || (d.items.length < POR_PAGINA && itens.length >= d.count) || n >= 100) return { itens, total: d.count || 0 };
    }
  }

  async function faltam(passado) {
    const r = await fetch(window.PRUMO.base + "/janelas" + (passado ? "?processos=1" : "")).catch(() => null);
    if (!r || !r.ok) throw new Error("Sem conexão com o Prumo. Tente de novo.");
    return (await r.json()).janelas;
  }

  botao.addEventListener("click", async () => {
    if (window.PRUMO.demo) return avisar("Demonstração: nada foi buscado.");
    botao.disabled = true;
    const feitas = new Set(), falhas = [];
    let novas = 0, conferir = 0, processos = 0;
    try {
      // o passado dos processos vai em poucos por vez: o resto fica para a próxima leitura
      for (let vez = 0; ; vez++) {
        const fila = (await faltam(!vez)).filter((j) => !feitas.has(deQuem(j) + j.de + j.ate));
        if (!fila.length) break;
        for (const j of fila) {
          feitas.add(deQuem(j) + j.de + j.ate);
          andamento.textContent = `Lendo ${j.tipo === "historico" ? "o histórico até " + j.ate.split("-").reverse().join("/") : j.tipo === "processo" ? "o passado" : "os últimos dias"}, ${deQuem(j)}. ${quantas(novas)}. Deixe esta página aberta.`;
          let lido;
          try { lido = await ler(j); } catch {
            $("#manual").hidden = false;
            andamento.textContent = `Não consegui falar com o CNJ por aqui.${novas ? ` Já guardei ${quantas(novas)}.` : ""}`;
            botao.disabled = false; botao.textContent = "Tentar de novo";
            return;
          }
          const r = await enviar("/entregar", { ...j, ...lido });
          novas += r.novas; conferir += r.conferir || 0; processos += r.processos || 0; falhas.push(...r.falhas);
        }
      }
      $("#resumo").textContent = falhas.length ? "Uma parte não foi lida." : "Tudo lido até hoje.";
      andamento.textContent = `${quantas(novas)}. ${processosNovos(processos)}${paraConferir(conferir)}${falhas.join(" ")}`;
      botao.hidden = !falhas.length; botao.disabled = false; botao.textContent = "Tentar de novo";
    } catch (e) {
      andamento.textContent = ""; avisar(e.message, { erro: true }); botao.disabled = false;
    }
  });

  $$("[data-janela]").forEach((passo) => {
    const j = JSON.parse(passo.dataset.janela), diz = $("[data-diz]", passo), lista = $("[data-lista]", passo);
    const lidos = new Map();
    let n = 1;
    lista.href = endereco(j, 1);
    $("input", passo).addEventListener("change", async (ev) => {
      const arquivo = ev.target.files[0];
      if (!arquivo) return;
      if (window.PRUMO.demo) return avisar("Demonstração: nada foi enviado.");
      try {
        let d;
        try { d = JSON.parse(await arquivo.text()); } catch { d = {}; }
        if (!Array.isArray(d.items)) throw new Error("Este não é o arquivo da lista do CNJ. Salve a página e tente de novo.");
        d.items.forEach((x) => lidos.set(x.id || JSON.stringify(x), x));
        if (lidos.size < d.count && d.items.length) {
          n += 1; lista.href = endereco(j, n); ev.target.value = "";
          diz.textContent = `Li ${lidos.size} de ${d.count}. Abra a lista de novo e envie a parte ${n}.`;
          return;
        }
        const r = await enviar("/entregar", { ...j, itens: [...lidos.values()], total: d.count || 0 });
        diz.textContent = `Pronto: ${quantas(r.novas)}. ${paraConferir(r.conferir)}${r.falhas.join(" ")}`;
      } catch (e) { avisar(e.message, { erro: true }); }
    });
  });
})();
