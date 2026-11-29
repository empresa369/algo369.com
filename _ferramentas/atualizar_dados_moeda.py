"""Gera moeda-dados.js (raiz do site), que o moeda.js usa para mostrar os preços na moeda de cada país.

Contém:
- o câmbio de referência do Banco Central Europeu (BCE) do último dia publicado, com a data;
- a tabela fuso horário -> país (dados IANA, via pytz), para saber o país sem pedir nada a ninguém.

Uso (na pasta do site):  python -X utf8 _ferramentas/atualizar_dados_moeda.py
Precisa de: pip install pytz
Correr de vez em quando (por exemplo uma vez por semana) e publicar o moeda-dados.js novo.
Opção --cf: liga a leitura do país pelo cabeçalho X-Pais do Cloudflare (só depois de criada a regra; ver o fim do ficheiro).
"""
import json, sys, urllib.request, xml.etree.ElementTree as ET
from pathlib import Path

import pytz

URL_BCE = "https://www.ecb.europa.eu/stats/eurofxref/eurofxref-daily.xml"
SAIDA = Path(__file__).resolve().parent.parent / "moeda-dados.js"

# nomes antigos que alguns browsers ainda devolvem (o Chrome diz «Asia/Calcutta», por exemplo)
ALIASES = {"Asia/Calcutta": "IN", "Asia/Katmandu": "NP", "Asia/Saigon": "VN", "Asia/Rangoon": "MM",
           "Europe/Kiev": "UA", "America/Buenos_Aires": "AR", "Atlantic/Faeroe": "FO", "Asia/Dacca": "BD",
           "Asia/Thimbu": "BT", "Asia/Ulan_Bator": "MN", "America/Godthab": "GL", "Pacific/Ponape": "FM",
           "Pacific/Truk": "FM", "America/Indianapolis": "US", "America/Louisville": "US", "Asia/Ujung_Pandang": "ID"}


def cambios():
    with urllib.request.urlopen(URL_BCE, timeout=30) as r:
        raiz = ET.fromstring(r.read())
    ns = {"e": "http://www.ecb.int/vocabulary/2002-08-01/eurofxref"}
    dia = raiz.find(".//e:Cube[@time]", ns)
    taxas = {c.get("currency"): float(c.get("rate")) for c in dia.findall("e:Cube", ns)}
    assert "CHF" in taxas and len(taxas) > 20, "resposta do BCE inesperada"
    return dia.get("time"), taxas


def fusos():
    m = {}
    for pais, zonas in pytz.country_timezones.items():
        for z in zonas:
            m[z] = pais.upper()
    for z, p in ALIASES.items():
        m.setdefault(z, p)
    return dict(sorted(m.items()))


def main():
    data, taxas = cambios()
    dados = {"data": data, "fonte": "BCE", "eur": taxas, "fusos": fusos(), "cf": "--cf" in sys.argv}
    js = ("/* Gerado por _ferramentas/atualizar_dados_moeda.py. Não editar à mão.\n"
          f"   Câmbio de referência do BCE de {data} (1 EUR = x) e tabela fuso horário -> país (IANA). */\n"
          "window.ALGO369_DADOS=" + json.dumps(dados, ensure_ascii=False, separators=(",", ":")) + ";\n")
    SAIDA.write_text(js, encoding="utf-8")
    print(f"ok: {SAIDA.name} · câmbio de {data} · {len(taxas)} moedas · {len(dados['fusos'])} fusos · cf={dados['cf']}")


if __name__ == "__main__":
    main()

# País pelo IP (opcional, mais certo que o fuso): no painel do Cloudflare do domínio algo369.com,
# Rules > Transform Rules > Modify Response Header > Create rule:
#   quando: Hostname é igual a algo369.com
#   Set dynamic  ·  Header name: X-Pais  ·  Value: ip.src.country
# Depois correr este script com --cf. O moeda.js faz um pedido HEAD à própria página e lê o cabeçalho.
