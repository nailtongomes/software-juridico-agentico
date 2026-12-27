# Cópia de segurança no computador do escritório
> "faz um backup", "e se alguém apagar tudo?", "quero uma cópia aqui comigo", "confere a cópia de segurança"

Uma vez por semana, baixa tudo o que está no Têmis, abre para conferir e guarda com a data. Se quiser, guarda também os documentos do Drive que já aparecem numa pasta do computador. Nunca apaga nem grava por cima: arquivo que alguém excluiu ou estragou continua lá, na versão de antes.

1. Crie a pasta da cópia: HD externo ou uma pasta que só o sócio abre. Nunca uma pasta compartilhada, e nunca dentro da pasta dos documentos.
2. Grave nela `endereco.txt`, com o endereço que o Têmis deu. Não tem? Um sócio pede `importar` com `levar` "cópia de segurança".
3. Rode agora. Conte à pessoa a data e quantos clientes vieram.
4. Agende. No Windows (PowerShell), com `-StartWhenAvailable`, que roda ao ligar se o computador estava desligado na hora:
   `Register-ScheduledTask -TaskName "Copia do Temis" -Action (New-ScheduledTaskAction -Execute "uv" -Argument 'run "D:\Copia\copia.py" "D:\Copia"') -Trigger (New-ScheduledTaskTrigger -Weekly -DaysOfWeek Monday -At 12:00) -Settings (New-ScheduledTaskSettingsSet -StartWhenAvailable)`
   No Mac ou Linux, o agendador do sistema. Dispare uma vez pelo agendador e veja o arquivo novo na pasta.

Falhou ou ficou 10 dias sem fazer? O Têmis avisa os sócios. Arquivo do próprio Google (Documentos, Planilhas) aparece no computador só como atalho: baixe os importantes em Word ou PDF. Pouco espaço: mostre as cópias mais velhas, e a pessoa apaga.

`uv run copia.py "D:/Copia" "G:/Meu Drive/Escritorio"` (a segunda pasta é opcional)
```python
# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
import json, shutil, sqlite3, sys, tempfile, zipfile
from datetime import datetime
from pathlib import Path
from urllib.request import Request, urlopen


def baixar(url, pasta):
    with tempfile.TemporaryFile() as solto:
        with urlopen(url + "/copia", timeout=600) as r:
            shutil.copyfileobj(r, solto)
        with zipfile.ZipFile(solto) as z, sqlite3.connect(":memory:") as banco:
            if ruim := z.testzip():
                raise ValueError(f"o arquivo veio com defeito em {ruim}")
            banco.deserialize(z.read("temis.db"))
            sql = "SELECT count(*) FROM nota WHERE tipo = 'cliente' AND arquivada = 0"
            clientes = banco.execute(sql).fetchone()[0]
        nome = f"temis-{datetime.now():%Y-%m-%d-%H%M%S}.zip"
        solto.seek(0)
        with open(pasta / nome, "xb") as fim:  # só depois de conferida ganha nome
            shutil.copyfileobj(solto, fim)
    lista = pasta / "copias.csv"
    antes = lista.read_text("utf-8").split()[-1:] if lista.exists() else []
    era = int(antes[0].split(";")[1]) if antes else 0
    with open(lista, "a", encoding="utf-8") as f:
        f.write(f"{nome};{clientes}\n")
    sumiu = f". ATENÇÃO: eram {era}, confira se alguém excluiu" if clientes < era * 0.9 else ""
    return f"{nome} conferida, {clientes} clientes{sumiu}"


def guardar_documentos(origem, destino):
    if not origem.is_dir():
        raise ValueError(f"não achei a pasta {origem}")
    if destino.resolve().is_relative_to(origem.resolve()):
        raise ValueError("a cópia não pode ficar dentro da pasta dos documentos")
    novos, falhas = 0, []
    for arq in origem.rglob("*"):
        if not arq.is_file() or arq.name.startswith((".", "~$")):
            continue
        try:
            para, de = destino / arq.relative_to(origem), arq.stat()
            if para.exists():
                ja = para.stat()
                if ja.st_size == de.st_size and abs(ja.st_mtime - de.st_mtime) < 3:
                    continue
                dia = datetime.fromtimestamp(de.st_mtime)  # mudou: a de antes fica
                para = para.with_name(f"{arq.stem} ({dia:%Y-%m-%d %H%M%S}){arq.suffix}")
                if para.exists():
                    continue
            para.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(arq, para)
            novos += 1
        except OSError as erro:
            falhas.append(f"{arq.name}: {erro.strerror}")
    if falhas:
        raise ValueError(f"{len(falhas)} documentos não foram copiados, como {falhas[0]}")
    return f"; {novos} documentos novos"


def contar(url, situacao, recado):
    dados = json.dumps({"situacao": situacao, "recado": recado[:300]}).encode()
    urlopen(Request(url + "/visita", dados, {"Content-Type": "application/json"}), timeout=60)


def main():
    pasta = Path(sys.argv[1])
    url = (pasta / "endereco.txt").read_text("utf-8").strip().rstrip("/")
    try:
        feito = baixar(url, pasta)
        for origem in map(Path, sys.argv[2:]):
            feito += guardar_documentos(origem, pasta / "documentos" / origem.name)
    except Exception as erro:
        contar(url, "parou", f"{erro}")
        sys.exit(f"NÃO TERMINOU: {erro}")
    contar(url, "feita", feito)
    print("Cópia guardada:", feito)


main()
```
