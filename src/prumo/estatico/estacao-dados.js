import { tipo } from "./estacao-formato.js";
export let dados, mapa, todos;
export function atualizarDados(d) {
  dados = d;
  mapa = new Map(d.itens.map((n) => [n.id, n]));
  todos = d.itens
    .filter((n) => tipo[n.tipo])
    .sort((a, b) => (a.data || "9999").localeCompare(b.data || "9999"));
}
export function pessoa(id) {
  return dados.equipe.find((p) => p.id === id);
}
export function prazo(n) {
  return n.tipo === "prazo" || n.tipo === "tarefa";
}
export function cliente(n) {
  return mapa.get(n.cliente)?.titulo || mapa.get(n.caso)?.titulo || "";
}
export function rotulo(n) {
  return n.tipo === "publicacao" ? cliente(n) || n.titulo : n.titulo;
}
export function marcas(n) {
  return [
    ...new Set(
      [
        n,
        mapa.get(n.processo),
        mapa.get(n.cliente),
        mapa.get(n.origem),
      ].flatMap((i) => i?.etiquetas || []),
    ),
  ];
}
