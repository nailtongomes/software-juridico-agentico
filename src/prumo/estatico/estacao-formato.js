export const esc = (v) =>
  String(v ?? "").replace(
    /[&<>"']/g,
    (c) =>
      ({
        "&": "&amp;",
        "<": "&lt;",
        ">": "&gt;",
        '"': "&quot;",
        "'": "&#39;",
      })[c],
  );
export const br = (s) => (s ? s.split("-").reverse().join("/") : "");
export const tipo = {
  prazo: "Prazo processual",
  tarefa: "Prazo interno",
  cliente: "Cliente",
  processo: "Processo",
  publicacao: "Publicação",
  compromisso: "Compromisso",
};
export const vistas = {
  prazo: "Prazos",
  publicacao: "Publicações",
  processo: "Processos",
  cliente: "Clientes",
  escritorio: "Escritório",
};
/* As datas como a pessoa fala. O ano aparece sempre que não for o corrente. */
const dia = (s) => new Date(s + "T12:00:00");
const no = (opcoes) => (s) =>
  new Intl.DateTimeFormat("pt-BR", opcoes).format(dia(s));
const semana = no({ weekday: "long" });
const diaMes = no({ day: "numeric", month: "long" });
const curto = no({ day: "numeric", month: "short" });
const ano = (s, hoje) =>
  s.slice(0, 4) === hoje.slice(0, 4) ? "" : " de " + s.slice(0, 4);
export const somar = (s, n) => {
  const d = dia(s);
  d.setDate(d.getDate() + n);
  return d.toLocaleDateString("sv-SE");
};
export const falar = (s, hoje) =>
  semana(s).replace("-feira", "") + ", " + diaMes(s) + ano(s, hoje);
export const porExtenso = (s) =>
  no({ dateStyle: "full" })(s);
export const diaSemana = (s) => semana(s).replace("-feira", "");
export const curta = (s, hoje) =>
  curto(s).replace(" de ", " ").replace(".", "") +
  (ano(s, hoje) ? " " + s.slice(0, 4) : "");
export function falta(s, hoje) {
  const n = Math.round((dia(s) - dia(hoje)) / 864e5);
  if (!n) return "hoje";
  if (Math.abs(n) === 1) return n > 0 ? "amanhã" : "ontem";
  return n > 0 ? "em " + n + " dias" : "há " + -n + " dias";
}
/* Domingo fecha a semana. */
export const fimDaSemana = (hoje) =>
  somar(hoje, (7 - dia(hoje).getDay()) % 7);
export function duracao(min) {
  if (min < 1) return "menos de 1 min";
  if (min < 60) return min + " min";
  const horas = Math.floor(min / 60);
  return horas + " h" + (min % 60 ? " " + (min % 60) + " min" : "");
}
export const horas = (min) => (min ? duracao(min) : "0 min");
export function opcoes(lista, atual, vazio) {
  return (
    (vazio ? '<option value="">' + esc(vazio) + "</option>" : "") +
    lista
      .map(
        (o) =>
          '<option value="' +
          esc(o.id) +
          '" ' +
          (o.id === atual ? "selected" : "") +
          ">" +
          esc(o.nome) +
          "</option>",
      )
      .join("")
  );
}

/* O título sem o que a tela já diz: “Prazo:” e data em número de máquina. */
export const nome = (n, hoje) =>
  n.titulo
    .replace(/^Prazo: /, "")
    .replace(/^(Publicação de )(\d{4}-\d\d-\d\d)/, (_, a, d) => a + falar(d, hoje));
