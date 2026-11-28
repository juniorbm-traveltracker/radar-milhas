"""Radar de milhas do Nelson.

Lê feeds de sites de promoção, filtra pelo que importa e avisa no Telegram.
Só usa a biblioteca padrão do Python.
"""
import html
import json
import os
import re
import urllib.request
import xml.etree.ElementTree as ET

TOKEN = os.environ["TELEGRAM_TOKEN"]
CHAT = os.environ["TELEGRAM_CHAT_ID"]

# --- Ajuste aqui ---------------------------------------------------------
LIMITE_BOM = 25.0          # R$ por milheiro: abaixo disso, avisa
LIMITE_EXCELENTE = 23.0    # R$ por milheiro: abaixo disso, avisa como excelente
BONUS_MIN = 100            # % de bônus de transferência: a partir disso, avisa
PROGRAMAS = ["latam pass", "smiles", "azul", "esfera"]
PRECO_PASSAGEM_MAX = 3000  # R$: passagem até esse valor para os destinos abaixo
DESTINOS = [
    "europa", "ásia", "asia", "lisboa", "porto", "madri", "barcelona", "paris", "londres",
    "roma", "milão", "veneza", "amsterdã", "bruxelas", "berlim", "frankfurt", "munique",
    "zurique", "genebra", "viena", "praga", "budapeste", "varsóvia", "atenas", "istambul",
    "dublin", "edimburgo", "copenhague", "estocolmo", "oslo", "helsinque", "reykjavik",
    "portugal", "espanha", "frança", "itália", "inglaterra", "alemanha", "grécia", "turquia",
    "tóquio", "osaka", "seul", "pequim", "xangai", "hong kong", "taipé", "bangkok", "phuket",
    "singapura", "bali", "kuala lumpur", "hanói", "ho chi minh", "manila", "dubai", "abu dhabi",
    "doha", "délhi", "mumbai", "japão", "coreia", "tailândia", "china", "vietnã", "índia",
]
FEEDS = [
    "https://www.melhoresdestinos.com.br/feed",
    "https://passageirodeprimeira.com/feed/",
    "https://pontospravoar.com/feed/",
]
# -------------------------------------------------------------------------

ARQ = "seen.json"


def baixar(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 radar-milhas"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read()


def limpar(t):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", t or ""))).strip()


def itens(url):
    try:
        raiz = ET.fromstring(baixar(url))
    except Exception as e:
        print("Falhou", url, e)
        return
    for it in raiz.iter("item"):
        titulo = limpar(it.findtext("title"))
        link = (it.findtext("link") or "").strip()
        resumo = limpar(it.findtext("description"))
        if link:
            yield link, titulo, resumo


def menor_milheiro(texto):
    achados = []
    for m in re.finditer(r"R\$\s?(\d{1,3}(?:[.,]\d{1,2})?)", texto):
        perto = texto[max(0, m.start() - 60): m.end() + 60].lower()
        if "milheiro" in perto:
            achados.append(float(m.group(1).replace(",", ".")))
    return min(achados) if achados else None


def menor_passagem(texto):
    achados = []
    for m in re.finditer(r"R\$\s?(\d{1,3}(?:\.\d{3})+|\d+)(?:,\d{2})?", texto):
        valor = float(m.group(1).replace(".", ""))
        perto = texto[max(0, m.start() - 40): m.end() + 40].lower()
        if 300 <= valor <= PRECO_PASSAGEM_MAX and "milheiro" not in perto:
            achados.append(valor)
    return min(achados) if achados else None


def maior_bonus(texto):
    achados = [int(x) for x in re.findall(r"(\d{2,3})\s?%\s*(?:de\s*)?b[oô]nus", texto.lower())]
    return max(achados) if achados else None


def avaliar(titulo, resumo):
    texto = f"{titulo}. {resumo}"
    baixo = texto.lower()
    motivos = []
    if any(p in baixo for p in PROGRAMAS):
        preco = menor_milheiro(texto)
        if preco is not None and preco <= LIMITE_BOM:
            nivel = "EXCELENTE" if preco <= LIMITE_EXCELENTE else "BOM"
            motivos.append(f"Milheiro a R$ {preco:.2f} ({nivel})".replace(".", ","))
        bonus = maior_bonus(texto)
        if bonus is not None and bonus >= BONUS_MIN:
            motivos.append(f"Bônus de até {bonus}%")
    if "passage" in baixo or "voo" in baixo:
        preco = menor_passagem(texto)
        if preco is not None:
            for d in DESTINOS:
                if re.search(r"\b" + re.escape(d.lower()) + r"\b", baixo):
                    motivos.append(f"Passagem para {d.title()} por R$ {preco:,.0f}".replace(",", "."))
                    break
    return motivos


def enviar(texto):
    dados = json.dumps({"chat_id": CHAT, "text": texto}).encode()
    req = urllib.request.Request(
        f"https://api.telegram.org/bot{TOKEN}/sendMessage",
        data=dados,
        headers={"Content-Type": "application/json"},
    )
    urllib.request.urlopen(req, timeout=30).read()


def main():
    primeira_vez = not os.path.exists(ARQ)
    vistos = set(json.load(open(ARQ))) if not primeira_vez else set()
    novos = []
    for url in FEEDS:
        for link, titulo, resumo in itens(url):
            if link in vistos:
                continue
            vistos.add(link)
            if not primeira_vez:
                motivos = avaliar(titulo, resumo)
                if motivos:
                    novos.append((titulo, link, motivos))
    if primeira_vez:
        enviar("✈️ Radar de milhas ligado. Daqui para a frente aviso só o que passar dos seus limites.")
    for titulo, link, motivos in novos:
        enviar("🔔 " + " | ".join(motivos) + "\n" + titulo + "\n" + link)
    json.dump(sorted(vistos)[-1000:], open(ARQ, "w"))


if __name__ == "__main__":
    main()
