#!/usr/bin/env python3
"""Gera o site (pasta _site) a partir de modelo.html + conteudo.txt.

Uso local:   python3 build.py
No GitHub:   roda sozinho a cada alteração (veja .github/workflows/publicar.yml).
Se houver qualquer erro, o script para e o site publicado continua como estava.
"""
import html
import re
import shutil
import sys
from pathlib import Path
from urllib.parse import quote

RAIZ = Path(__file__).resolve().parent
SAIDA = RAIZ / "_site"
ROMANOS = ["I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X"]
CORES = ["var(--ochre)", "var(--mauve)", "var(--sage)"]
BASE_ATRASO = {"autoridade": 0.05}
BRUTAS = {"whatsapp.link"}


def erro(msg):
    print("ERRO: " + msg)
    sys.exit(1)


def ler_conteudo(caminho):
    dados, chave, linhas = {}, None, []
    texto = caminho.read_text(encoding="utf-8-sig")
    for num, linha in enumerate(texto.splitlines(), 1):
        if linha.startswith("##"):
            continue
        if linha.startswith("# "):
            if chave is not None:
                dados[chave] = " ".join(l.strip() for l in linhas if l.strip())
            chave = linha[2:].strip()
            linhas = []
            if chave in dados:
                erro("a chave '%s' aparece duas vezes em conteudo.txt (linha %d)" % (chave, num))
        elif chave is None:
            if linha.strip():
                erro("conteudo.txt, linha %d: há texto antes da primeira chave" % num)
        else:
            linhas.append(linha)
    if chave is not None:
        dados[chave] = " ".join(l.strip() for l in linhas if l.strip())
    return dados


def formatar(texto):
    """Escapa o texto e aplica **negrito** e *itálico*."""
    texto = html.escape(texto)
    texto = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", texto)
    texto = re.sub(r"\*(.+?)\*", r"<em>\1</em>", texto)
    return texto


def atraso(nome, n):
    v = round((n - 1) * 0.1 + BASE_ATRASO.get(nome, 0), 2)
    return "0s" if v == 0 else str(v).lstrip("0") + "s"


def indices(dados, nome):
    n = 1
    while any(k == "%s.%d" % (nome, n) or k.startswith("%s.%d." % (nome, n)) for k in dados):
        yield n
        n += 1


def expandir_listas(modelo, dados):
    def trocar(m):
        nome, bloco = m.group(1), m.group(2)
        itens = list(indices(dados, nome))
        fora = sorted({int(k.split(".")[1]) for k in dados
                       if k.startswith(nome + ".") and k.split(".")[1].isdigit() and int(k.split(".")[1]) > len(itens)})
        if itens and fora:
            erro("a numeração de '%s' tem um buraco: existem %d itens seguidos (1 a %d), mas também há o item %s. "
                 "Renumere para não pular nenhum número." % (nome, len(itens), len(itens), ", ".join(map(str, fora))))
        if not itens:
            erro("nenhum item encontrado para '%s' em conteudo.txt (esperado %s.1, %s.2...)" % (nome, nome, nome))
        saida = []
        for n in itens:
            b = bloco.replace("{{.}}", "{{%s.%d}}" % (nome, n))
            b = re.sub(r"\{\{\.(\w+)\}\}", lambda x: "{{%s.%d.%s}}" % (nome, n, x.group(1)), b)
            b = b.replace("{{atraso}}", atraso(nome, n))
            b = b.replace("{{romano}}", ROMANOS[n - 1] if n <= len(ROMANOS) else str(n))
            b = b.replace("{{cor}}", CORES[(n - 1) % len(CORES)])
            b = b.replace("{{classe}}", "lead reveal" if n == 1 else "reveal")
            saida.append(b)
        return "".join(saida)

    return re.sub(r"\{\{#(\w+)\}\}(.*?)\{\{/\1\}\}", trocar, modelo, flags=re.S)


def aplicar_opcionais(modelo, dados):
    """Blocos {{?chave}}...{{/?chave}} só aparecem se a chave existir e tiver texto."""
    padrao = re.compile(r"\{\{\?([\w.]+)\}\}(.*?)\{\{/\?\1\}\}", re.S)
    while True:
        novo = padrao.sub(lambda m: m.group(2) if dados.get(m.group(1), "").strip() else "", modelo)
        if novo == modelo:
            return novo
        modelo = novo


def main():
    dados = ler_conteudo(RAIZ / "conteudo.txt")
    modelo = (RAIZ / "modelo.html").read_text(encoding="utf-8")

    numero = re.sub(r"\D", "", dados.get("whatsapp.numero", ""))
    if len(numero) < 12:
        erro("whatsapp.numero deve ter 55 + DDD + número, só dígitos (ex.: 5586912345678)")
    dados["whatsapp.link"] = "https://wa.me/%s?text=%s" % (numero, quote(dados.get("whatsapp.mensagem", "")))

    pagina = expandir_listas(aplicar_opcionais(modelo, dados), dados)

    faltando, usadas = [], set()

    def preencher(m):
        chave = m.group(1)
        if chave not in dados:
            faltando.append(chave)
            return m.group(0)
        usadas.add(chave)
        return dados[chave] if chave in BRUTAS else formatar(dados[chave])

    pagina = re.sub(r"\{\{([\w.]+)\}\}", preencher, pagina)
    if faltando:
        erro("faltam estas chaves em conteudo.txt: " + ", ".join(sorted(set(faltando))))

    if SAIDA.exists():
        shutil.rmtree(SAIDA)
    SAIDA.mkdir()
    (SAIDA / "index.html").write_text(pagina, encoding="utf-8")
    if (RAIZ / "img").is_dir():
        shutil.copytree(RAIZ / "img", SAIDA / "img")
    for arq in RAIZ.iterdir():
        if arq.is_file() and (arq.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp", ".ico", ".txt"} or arq.name == "CNAME"):
            if arq.name in {"conteudo.txt", "LEIA-ME.txt"}:
                continue
            shutil.copy(arq, SAIDA / arq.name)

    sobras = [k for k in dados if k not in usadas and not re.match(r"^(\w+)\.\d+(\.|$)", k)]
    for k in sobras:
        if k not in {"whatsapp.numero", "whatsapp.mensagem"}:
            print("aviso: a chave '%s' não é usada no modelo" % k)
    print("OK: site gerado em _site/index.html (%d KB)" % (len(pagina) // 1024))


if __name__ == "__main__":
    main()
