import { br, esc } from "./estacao-formato.js";

const hora = new Intl.DateTimeFormat("pt-BR", {
  dateStyle: "short",
  timeStyle: "short",
  timeZone: "America/Sao_Paulo",
});

export function mostrarCobertura(painel, dados) {
  painel.hidden = !dados;
  painel.replaceChildren();
  if (!dados) return;
  const { fontes, pendentes } = dados;
  const semCaderno = dados.nomes_nos_cadernos?.length === 0;
  const resumo = semCaderno
    ? "Sem busca por nome de advogado"
    : !fontes.length
      ? "Sem fontes configuradas"
      : pendentes
        ? `${pendentes} a conferir`
        : "Fontes em dia";
  painel.classList.toggle(
    "pendente",
    !!pendentes || !fontes.length || semCaderno,
  );
  painel.innerHTML = `<summary>Cobertura do DJEN · ${dados.escopo === "oabs" ? "Somente OABs · " : ""}${resumo}</summary>
    ${semCaderno ? "<p>Configure os cadernos dos tribunais ou confira os nomes no DJEN.</p>" : ""}
    ${dados.nomes_nos_cadernos?.length ? `<p>Nomes configurados nos cadernos · ${dados.nomes_nos_cadernos.map(esc).join(", ")}. Confira possíveis homônimos.</p>` : ""}
    ${!fontes.length ? "<p>Confira o cadastro da OAB e os tribunais monitorados.</p>" : ""}
    ${pendentes ? "<p>Consulte a fonte original. Uma lacuna na leitura pode esconder publicações.</p>" : ""}
    ${fontes
      .map(
        (f) => `<p><strong>${esc(f.chave)} · ${esc(f.estado)}</strong><br>
    Cobertura até ${br(f.coberta_ate) || "—"} · Última leitura bem-sucedida (Brasília) ${f.ultima_leitura ? hora.format(new Date(f.ultima_leitura)) : "sem registro"}
    ${f.estado === "em dia" ? "" : `<br>Conferência sugerida · ${esc(f.conferente_sugerido)}`}</p>`,
      )
      .join("")}`;
}
