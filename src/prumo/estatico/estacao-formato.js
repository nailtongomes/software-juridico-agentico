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
  prazo: "Judicial",
  tarefa: "Interno",
  cliente: "Cliente",
  processo: "Processo",
  publicacao: "Publicação",
  compromisso: "Agenda",
};
export const vistas = {
  hoje: "Minha mesa",
  publicacao: "Publicações",
  cliente: "Clientes",
  processo: "Processos",
  prazo: "Prazos",
  ia: "Agenda das IAs",
  agenda: "Agenda do escritório",
};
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
