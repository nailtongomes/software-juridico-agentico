export function preferenciasDoPerfil(perfil, avisar) {
  const chave = "prumo:mesa:" + perfil + ":";
  function ler(k, padrao) {
    try {
      return JSON.parse(localStorage.getItem(chave + k)) ?? padrao;
    } catch {
      return padrao;
    }
  }
  function salvar(k, valor) {
    try {
      localStorage.setItem(chave + k, JSON.stringify(valor));
    } catch {
      avisar("O navegador bloqueou o salvamento neste aparelho.");
    }
  }
  return { ler, salvar };
}
