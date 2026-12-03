"""Família369 · testes locais (Playwright em Python + Chrome) contra «wrangler pages dev» com D1 local.

Correr, a partir da raiz do repositório:
    python familia369/testes/testar.py

O que faz:
  1. cria uma pasta temporária para a D1 local e aplica familia369/schema.sql;
  2. arranca «npx wrangler pages dev . --d1 DB=<id do wrangler.toml>» em 127.0.0.1;
  3. abre o Chrome com dois (ou três) contextos = pessoas diferentes, cada um com o seu localStorage;
  4. no fim desliga o wrangler e apaga a pasta temporária.
Não toca em nada fora do PC: nem Cloudflare, nem algo369.com.
"""
import base64
import hashlib
import hmac
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
import traceback
import urllib.error
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

RAIZ = Path(__file__).resolve().parents[2]
PORTA = int(os.environ.get("FAMILIA369_PORTA", "8799"))
BASE = f"http://127.0.0.1:{PORTA}"
APP = "experimentar/nossomes/"
APP_URL = BASE + "/experimentar/nossomes/"
LIMITE_TESTE = 40
PAGINA = BASE + "/familia369/testes/pagina-de-teste"  # servida pelo próprio teste (não existe no site)

# página mínima: carrega a biblioteca verdadeira do servidor e simula a «app» (os dados dela)
HTML_PAGINA = """<!doctype html><meta charset="utf-8"><title>teste</title>
<script src="/familia369/familia369.js"></script>
<script>
  window.app = {};  // os dados da app neste aparelho: "col|id" -> registo
  window.aplicar = (lista) => { for (const r of lista) app[r.col + "|" + r.id] = r; };
  window.escrever = (r) => { app[r.col + "|" + r.id] = r; return Familia369.enviar(r); };
</script>"""


def database_id():
    texto = (RAIZ / "wrangler.toml").read_text(encoding="utf-8")
    return re.search(r'database_id\s*=\s*"([^"]+)"', texto).group(1)


def npx(*args):
    return ["npx.cmd" if os.name == "nt" else "npx", *args]


def matar_arvore(proc):
    if proc.poll() is not None:
        return
    if os.name == "nt":
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True)
    else:
        proc.terminate()
    try:
        proc.wait(timeout=15)
    except subprocess.TimeoutExpired:
        proc.kill()


def b64url_dec(t):
    return base64.urlsafe_b64decode(t + "=" * (-len(t) % 4))


def b64url(b):
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def hkdf(segredo, sal, info, tam=32):
    # HKDF-SHA-256 (RFC 5869), igual ao que o navegador faz com a Web Crypto
    prk = hmac.new(sal, segredo, hashlib.sha256).digest()
    return hmac.new(prk, info + b"\x01", hashlib.sha256).digest()[:tam]


def credenciais_do_link(link):
    """fid e token calculados aqui em Python, a partir do link (prova também que a derivação é HKDF padrão)."""
    bruto = b64url_dec(link.split("#familia=")[1])
    familia_id, segredo = bruto[:16], bruto[16:48]
    fid = hashlib.sha256(familia_id).hexdigest()
    token = b64url(hkdf(segredo, familia_id, b"familia369 token v1"))
    return fid, token


def http(metodo, caminho, corpo=None, token=None, tipo="application/json", origem=None, ip=None):
    dados = None
    if corpo is not None:
        dados = corpo if isinstance(corpo, bytes) else json.dumps(corpo).encode()
    pedido = urllib.request.Request(BASE + caminho, data=dados, method=metodo)
    if dados is not None:
        pedido.add_header("content-type", tipo)
    if token:
        pedido.add_header("authorization", "Bearer " + token)
    if origem:
        pedido.add_header("origin", origem)
    if ip:
        pedido.add_header("CF-Connecting-IP", ip)  # no wrangler local passa; no Cloudflare é sempre o IP verdadeiro
    try:
        with urllib.request.urlopen(pedido, timeout=60) as r:
            return r.status, dict(r.headers), r.read().decode()
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers), e.read().decode()


class Ambiente:
    def __init__(self):
        self.pasta = Path(tempfile.mkdtemp(prefix="familia369_d1_"))
        self.proc = None

    def arrancar(self):
        did = database_id()
        r = subprocess.run(npx("wrangler", "d1", "execute", "DB", "--local", "--persist-to", str(self.pasta),
                               "--file", "familia369/schema.sql"), cwd=RAIZ, capture_output=True, text=True,
                           encoding="utf-8", errors="replace")
        if r.returncode != 0:
            raise RuntimeError("schema falhou:\n" + r.stdout + r.stderr)
        self.log = open(self.pasta / "wrangler.log", "w", encoding="utf-8", errors="replace")
        # limite de criação mais alto nos testes (muitas famílias do mesmo IP); o teste do limite usa outro IP
        self.proc = subprocess.Popen(npx("wrangler", "pages", "dev", ".", "--d1", f"DB={did}",
                                         "--binding", f"LIMITE_CRIAR_HORA={LIMITE_TESTE}",
                                         "--persist-to", str(self.pasta), "--port", str(PORTA), "--ip", "127.0.0.1"),
                                     cwd=RAIZ, stdout=self.log, stderr=subprocess.STDOUT)
        limite = time.time() + 120
        while time.time() < limite:
            if self.proc.poll() is not None:
                raise RuntimeError("o wrangler parou; ver " + str(self.pasta / "wrangler.log"))
            try:
                urllib.request.urlopen(BASE + "/robots.txt", timeout=2)
                return
            except Exception:
                time.sleep(0.5)
        raise RuntimeError("o wrangler não arrancou a tempo")

    def ficheiros_d1(self):
        return [p for p in (self.pasta / "v3" / "d1").rglob("*") if p.is_file()]

    def parar(self):
        if self.proc:
            matar_arvore(self.proc)
        if getattr(self, "log", None):
            self.log.close()
        # no Windows os ficheiros da D1 podem ficar presos uns instantes depois de o wrangler sair
        for _ in range(20):
            shutil.rmtree(self.pasta, ignore_errors=True)
            if not self.pasta.exists():
                break
            time.sleep(0.5)


class Pessoa:
    """Uma pessoa = um contexto do Chrome (localStorage próprio) com a página de teste aberta."""

    def __init__(self, browser):
        self.ctx = browser.new_context()
        self.ctx.route(PAGINA, lambda rota: rota.fulfill(status=200, content_type="text/html; charset=utf-8", body=HTML_PAGINA))
        self.page = self.ctx.new_page()
        self.page.goto(PAGINA)
        self.page.wait_for_function("() => !!window.Familia369")

    def js(self, codigo, arg=None):
        return self.page.evaluate(codigo, arg)

    def criar(self):
        return self.js("(app) => Familia369.criar(app)", APP)

    def juntar(self, codigo):
        return self.js("(c) => Familia369.juntar(c, aplicar)", codigo)

    def escrever(self, registo):
        return self.js("(r) => escrever(r)", registo)

    def receber(self):
        return self.js("() => Familia369.receber(aplicar)")

    def registo(self, col, id_):
        return self.js("(k) => app[k] || null", f"{col}|{id_}")

    def fechar(self):
        self.ctx.close()


# ---------------------------------------------------------------- testes

def familia(browser):
    a, b = Pessoa(browser), Pessoa(browser)
    link = a.criar()
    assert link.startswith("https://algo369.com/experimentar/nossomes/#familia="), link
    assert b.juntar(link) == []
    return a, b, link


def teste_criar_juntar_e_ver_o_que_o_outro_escreve(browser, amb):
    a, b, link = familia(browser)
    t = int(time.time() * 1000)
    r = a.escrever({"id": "c1", "col": "compras", "upd": t, "dados": {"nome": "Leite", "qtd": 2}})
    assert r == {"enviados": 1, "pendentes": 0}, r
    recebidos = b.receber()
    assert len(recebidos) == 1 and recebidos[0]["dados"]["nome"] == "Leite", recebidos
    assert b.registo("compras", "c1")["dados"] == {"nome": "Leite", "qtd": 2}
    # e no sentido contrário
    b.escrever({"id": "m1", "col": "movs", "upd": t + 1, "dados": {"valor": 42.5, "desc": "Supermercado"}})
    assert [x["id"] for x in a.receber()] == ["m1"]
    assert a.registo("movs", "m1")["dados"]["valor"] == 42.5
    # receber outra vez não traz nada de novo (nem os próprios envios)
    assert a.receber() == [] and b.receber() == []
    # uma 3.ª pessoa entra só com o código de recuperação (com traços, minúsculas) e recebe tudo
    codigo = a.js("() => Familia369.codigoRecuperacao()")
    assert re.fullmatch(r"([0-9A-HJKMNP-TV-Z]{5}-){15}[0-9A-HJKMNP-TV-Z]{5}", codigo), codigo
    c = Pessoa(browser)
    recebidos_c = c.juntar(codigo.lower())
    assert sorted(x["id"] for x in recebidos_c) == ["c1", "m1"], recebidos_c
    # um código de recuperação com uma letra trocada é recusado antes de ir ao servidor
    errado = ("1" if codigo[0] != "1" else "2") + codigo[1:]
    d = Pessoa(browser)
    msg = d.js("(c) => Familia369.juntar(c).then(() => 'entrou', (e) => e.codigo)", errado)
    assert msg == "codigo_invalido", msg
    for p in (a, b, c, d):
        p.fechar()


def teste_apagar_sincroniza(browser, amb):
    a, b, _ = familia(browser)
    t = int(time.time() * 1000)
    a.escrever({"id": "x1", "col": "tarefas", "upd": t, "dados": {"txt": "Lavar o carro"}})
    b.receber()
    assert b.registo("tarefas", "x1")["dados"]["txt"] == "Lavar o carro"
    b.escrever({"id": "x1", "col": "tarefas", "upd": t + 5, "del": True})
    rec = a.receber()
    assert len(rec) == 1 and rec[0]["del"] is True and rec[0]["dados"] is None, rec
    assert a.registo("tarefas", "x1")["del"] is True
    a.fechar(); b.fechar()


def teste_conflito_ganha_o_mais_recente(browser, amb):
    a, b, _ = familia(browser)
    t = int(time.time() * 1000)
    a.escrever({"id": "e1", "col": "encomendas", "upd": t, "dados": {"o": "base"}})
    b.receber()
    # os dois mudam o mesmo registo sem se verem; o mais recente (B) chega PRIMEIRO ao servidor
    b.escrever({"id": "e1", "col": "encomendas", "upd": t + 2000, "dados": {"o": "versão B (mais recente)"}})
    a.escrever({"id": "e1", "col": "encomendas", "upd": t + 1000, "dados": {"o": "versão A (mais antiga)"}})
    rec_a = a.receber()
    rec_b = b.receber()
    assert [x["dados"]["o"] for x in rec_a] == ["versão B (mais recente)"], rec_a
    assert rec_b == [], rec_b  # a versão de A chegou depois mas é mais antiga: B não muda
    assert a.registo("encomendas", "e1")["dados"]["o"] == "versão B (mais recente)"
    assert b.registo("encomendas", "e1")["dados"]["o"] == "versão B (mais recente)"
    # um apagamento mais antigo também perde; um mais recente ganha
    a.escrever({"id": "e1", "col": "encomendas", "upd": t + 1500, "del": True})
    assert b.receber() == []
    a.escrever({"id": "e1", "col": "encomendas", "upd": t + 3000, "del": True})
    rec = b.receber()
    assert len(rec) == 1 and rec[0]["del"] is True, rec
    a.fechar(); b.fechar()


def teste_sem_rede_envia_depois(browser, amb):
    a, b, _ = familia(browser)
    t = int(time.time() * 1000)
    a.ctx.set_offline(True)
    r = a.escrever({"id": "c9", "col": "compras", "upd": t, "dados": {"nome": "Pão"}})
    assert r == {"enviados": 0, "pendentes": 1, "erro": "sem_rede"}, r
    r = a.escrever({"id": "c10", "col": "compras", "upd": t + 1, "dados": {"nome": "Ovos"}})
    assert r["pendentes"] == 2, r
    # a fila sobrevive a fechar o separador: um separador novo (mesmo aparelho) ainda a vê
    novo = a.ctx.new_page()
    novo.goto(PAGINA)
    guardado = novo.evaluate("() => JSON.parse(localStorage.getItem('familia369:experimentar/nossomes/'))")
    assert sorted(guardado["pendentes"]) == ["compras\nc10", "compras\nc9"], guardado
    novo.close()
    assert b.receber() == []
    erro = a.js("() => Familia369.receber().then(() => 'ok', (e) => e.codigo)")
    assert erro == "sem_rede", erro
    # volta a rede: o evento «online» do navegador envia a fila sozinho
    a.ctx.set_offline(False)
    a.page.wait_for_function("() => Familia369.estado().pendentes === 0", timeout=15000)
    assert sorted(x["dados"]["nome"] for x in b.receber()) == ["Ovos", "Pão"]
    a.fechar(); b.fechar()


def teste_token_errado_da_401(browser, amb):
    a = Pessoa(browser)
    link = a.criar()
    fid, token = credenciais_do_link(link)
    # o token certo (calculado aqui em Python com HKDF) funciona
    estado, _, corpo = http("GET", f"/api/familia/{fid}/mudancas?desde=0", token=token)
    assert estado == 200 and json.loads(corpo)["ok"] is True, (estado, corpo)
    errado = b64url(os.urandom(32))
    for tk in (errado, None, token[:-1] + ("A" if token[-1] != "A" else "B")):
        estado, _, corpo = http("GET", f"/api/familia/{fid}/mudancas?desde=0", token=tk)
        assert estado == 401, (tk, estado, corpo)
        estado, _, _ = http("POST", f"/api/familia/{fid}/mudancas", {"blobs": ["AAAA"]}, token=tk)
        assert estado == 401, estado
    # família que não existe: também 401 (não se distingue de token errado)
    estado, _, _ = http("GET", "/api/familia/" + "0" * 64 + "/mudancas?desde=0", token=token)
    assert estado == 401, estado
    # juntar com um código bem formado mas que não é de família nenhuma: recusado e não fica guardado
    b = Pessoa(browser)
    falso = "https://algo369.com/experimentar/nossomes/#familia=" + b64url(os.urandom(48))
    res = b.js("(c) => Familia369.juntar(c).then(() => 'entrou', (e) => e.codigo)", falso)
    assert res == "codigo_errado", res
    assert b.js("() => Familia369.estado().ligada") is False
    # recriar a mesma família com outro token: 409; repetir com o mesmo token: 200
    th = hashlib.sha256(token.encode()).hexdigest()
    assert http("POST", f"/api/familia/{fid}/criar", {"token_hash": th}, origem=BASE)[0] == 200
    assert http("POST", f"/api/familia/{fid}/criar", {"token_hash": "f" * 64}, origem=BASE)[0] == 409
    # CORS: só algo369.com e localhost
    assert http("OPTIONS", f"/api/familia/{fid}/mudancas", origem="https://algo369.com")[0] == 204
    assert http("OPTIONS", f"/api/familia/{fid}/mudancas", origem="https://site-mau.example")[0] == 403
    assert http("POST", f"/api/familia/{'1' * 64}/criar", {"token_hash": th}, origem="https://site-mau.example")[0] == 403
    _, cab, _ = http("GET", f"/api/familia/{fid}/mudancas?desde=0", token=token, origem="https://site-mau.example")
    assert "access-control-allow-origin" not in {k.lower() for k in cab}, cab
    a.fechar(); b.fechar()


def teste_blob_grande_demais_recusado(browser, amb):
    a = Pessoa(browser)
    link = a.criar()
    fid, token = credenciais_do_link(link)
    caminho = f"/api/familia/{fid}/mudancas"
    # no limite (64 KB) passa; 1 byte acima é recusado
    assert http("POST", caminho, {"blobs": ["A" * 65536]}, token=token)[0] == 200
    estado, _, corpo = http("POST", caminho, {"blobs": ["A" * 65537]}, token=token)
    assert estado == 413 and json.loads(corpo)["erro"] == "blob_grande_demais", (estado, corpo)
    # mais de 500 por pedido
    estado, _, corpo = http("POST", caminho, {"blobs": ["AAAA"] * 501}, token=token)
    assert estado == 413 and json.loads(corpo)["erro"] == "demasiados", (estado, corpo)
    # 500 por pedido passam (e chegam todos, pela ordem)
    estado, _, corpo = http("POST", caminho, {"blobs": [b64url(bytes([i % 256]) * 3) for i in range(500)]}, token=token)
    assert estado == 200 and json.loads(corpo)["guardados"] == 500, (estado, corpo)
    # só JSON
    estado, _, _ = http("POST", caminho, b"blobs=AAAA", token=token, tipo="text/plain")
    assert estado == 415, estado
    # o que não é base64url é recusado
    assert http("POST", caminho, {"blobs": ["<script>"]}, token=token)[0] == 400
    # a biblioteca recusa logo no aparelho, sem ir à fila
    res = a.js("""() => escrever({id: "g1", col: "movs", upd: Date.now(), dados: {txt: "x".repeat(70000)}})
                  .then(() => "aceitou", (e) => e.codigo)""")
    assert res == "grande_demais", res
    assert a.js("() => Familia369.estado().pendentes") == 0
    a.fechar()


def teste_limite_50mb_por_familia(browser, amb):
    a = Pessoa(browser)
    fid, token = credenciais_do_link(a.criar())
    # simula uma família quase cheia mexendo só no contador da D1 local (não se enviam 50 MB a sério)
    base = [p for p in amb.ficheiros_d1() if p.suffix == ".sqlite" and p.name != "metadata.sqlite"]
    alterado = 0
    for p in base:
        con = sqlite3.connect(p)
        try:
            alterado += con.execute("UPDATE familias SET bytes = ? WHERE fid = ?", (50 * 1024 * 1024 - 10, fid)).rowcount
            con.commit()
        except sqlite3.OperationalError:
            pass
        finally:
            con.close()
    assert alterado == 1, alterado
    estado, _, corpo = http("POST", f"/api/familia/{fid}/mudancas", {"blobs": ["A" * 100]}, token=token)
    assert estado == 413 and json.loads(corpo)["erro"] == "familia_cheia", (estado, corpo)
    assert http("POST", f"/api/familia/{fid}/mudancas", {"blobs": ["A" * 8]}, token=token)[0] == 200
    a.fechar()


def teste_base_d1_sem_texto_em_claro(browser, amb):
    # corre no fim: a D1 local já tem tudo o que os testes anteriores enviaram (com «Leite», «Pão», «Supermercado»…)
    a = Pessoa(browser)
    link = a.criar()
    fid, _ = credenciais_do_link(link)
    a.escrever({"id": "c1", "col": "compras", "upd": int(time.time() * 1000), "dados": {"nome": "Leite"}})
    a.fechar()
    ficheiros = amb.ficheiros_d1()
    assert ficheiros, "não encontrei a D1 local"
    tudo = b"".join(p.read_bytes() for p in ficheiros)
    # controlo positivo: o que o servidor guarda em claro (o fid) aparece mesmo na pesquisa
    assert fid.encode() in tudo, "a pesquisa não está a ver a base"
    proibidos = ["Leite", "Pão", "Ovos", "Supermercado", "Lavar o carro", "versão B", "compras", "encomendas", "tarefas",
                 "Jantar de anos", "prateleira", "Café", "Bruno"]
    for palavra in proibidos:
        for codificacao in ("utf-8", "utf-16-le"):
            assert palavra.encode(codificacao) not in tudo, f"«{palavra}» aparece em claro na D1 ({codificacao})"
    # e, lendo as tabelas a sério, só há hashes, números e blobs base64url
    for p in ficheiros:
        if p.suffix != ".sqlite" or p.name == "metadata.sqlite":
            continue
        con = sqlite3.connect(f"file:{p.as_posix()}?mode=ro", uri=True)
        try:
            tabelas = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if "mudancas" not in tabelas:
                continue
            n = 0
            for (blob,) in con.execute("SELECT blob FROM mudancas"):
                n += 1
                assert re.fullmatch(r"[A-Za-z0-9_-]+", blob)
                assert "Leite" not in blob
                # nem escondido em base64: descodificado, continua sem texto legível
                cru = b64url_dec(blob)
                for palavra in proibidos:
                    assert palavra.encode() not in cru, f"«{palavra}» aparece num blob só codificado (não cifrado)"
            for fid_, th in con.execute("SELECT fid, token_hash FROM familias"):
                assert re.fullmatch(r"[0-9a-f]{64}", fid_) and re.fullmatch(r"[0-9a-f]{64}", th)
            assert n > 0
        finally:
            con.close()


# ---------------------------------------------------------------- a app Mês 369 ligada à família

IGNORAR = ("cloudflareinsights", "fonts.g")


class PessoaApp:
    """Uma pessoa a usar a app verdadeira (experimentar/nossomes/) no telemóvel, em português de Portugal."""

    def __init__(self, browser, url=APP_URL):
        self.ctx = browser.new_context(viewport={"width": 390, "height": 844}, locale="pt-PT")
        self.ctx.route("**/*", lambda r: r.abort() if any(h in r.request.url for h in IGNORAR) else r.continue_())
        self.erros = []
        self.page = self.ctx.new_page()
        self.page.on("pageerror", lambda e: self.erros.append(str(e)))
        self.page.on("console", lambda m: self.erros.append(m.text) if m.type == "error" and "ERR_FAILED" not in m.text else None)
        self.page.goto(url)

    def configurar(self, *nomes):
        pg = self.page
        for i, n in enumerate(nomes, 1):
            if i > 2:
                pg.get_by_role("button", name="+ Mais uma pessoa").click()
            pg.get_by_label(f"Nome {i}").fill(n)
        pg.get_by_role("button", name="Começar").click()

    def aba(self, nome):
        self.page.get_by_role("tab", name=nome, exact=True).click()

    def dados(self):
        return self.page.evaluate("() => JSON.parse(localStorage.getItem('nm2_dados'))")

    def cfg(self):
        return self.page.evaluate("() => JSON.parse(localStorage.getItem('nm2_cfg'))")

    def espera_enviado(self):
        # tudo o que estava na fila chegou ao servidor (o envio sai uns segundos depois de cada mudança)
        self.page.wait_for_function("() => window.Familia369 && Familia369.estado().pendentes === 0", timeout=20000)

    def voltar_a_app(self):
        # como quem volta à app (visibilitychange): sincroniza
        self.page.evaluate("() => document.dispatchEvent(new Event('visibilitychange'))")

    def criar_familia(self):
        self.aba("Plano")
        self.page.get_by_role("button", name="Criar a família").click()
        self.page.locator("#famLink").wait_for()
        return self.page.locator("#famLink").input_value()

    def fechar(self):
        self.ctx.close()


def link_local(link):
    return APP_URL + link[link.index("#"):]


def teste_app_ana_cria_bruno_junta_e_tudo_sincroniza(browser, amb):
    ana = PessoaApp(browser)
    ana.configurar("Ana", "Bruno")
    ana.aba("Plano")
    assert ana.page.get_by_role("heading", name="Partilhar com a família").is_visible()
    link = ana.criar_familia()
    assert link.startswith("https://algo369.com/experimentar/nossomes/#familia="), link
    # a Ana regista um gasto, uma compra e uma tarefa
    ana.aba("O mês")
    ana.page.get_by_role("button", name="+ Registar").click()
    ana.page.locator("#fValor").fill("42,50")
    ana.page.get_by_role("button", name="Comer fora").click()
    ana.page.locator("#fNota").fill("Jantar de anos")
    ana.page.get_by_role("button", name="Guardar").click()
    ana.aba("Compras")
    ana.page.locator("#cNome").fill("Leite"); ana.page.locator("#cPreco").fill("1.2"); ana.page.get_by_role("button", name="+ Juntar").click()
    ana.aba("Casa")
    ana.page.get_by_label("Tarefa").fill("Pôr a prateleira"); ana.page.get_by_role("button", name="+ Juntar tarefa").click()
    assert all("upd" in x for k in ("movs", "compras", "tarefas") for x in ana.dados()[k]), "cada registo ganha upd"
    ana.espera_enviado()
    # o Bruno abre o link: a app pergunta dentro da página
    bruno = PessoaApp(browser, link_local(link))
    bruno.page.get_by_role("heading", name="Convite para a família").wait_for()
    assert bruno.page.get_by_text("Quem faz parte da família?").is_visible()  # ainda não configurou nada
    bruno.page.get_by_role("button", name="Juntar-me à família").click()
    bruno.page.get_by_text("Jantar de anos").wait_for(timeout=15000)
    assert bruno.page.evaluate("location.hash") == "", "o endereço fica sem o #familia="
    assert bruno.page.locator("#famConvite").count() == 0
    assert bruno.page.locator("#eu button").all_inner_texts() == ["Ana", "Bruno"]
    d = bruno.dados()
    assert [m["valor"] for m in d["movs"]] == [42.5] and [c["nome"] for c in d["compras"]] == ["Leite"], d
    assert [x["titulo"] for x in d["tarefas"]] == ["Pôr a prateleira"], d["tarefas"]
    bruno.aba("Compras"); assert bruno.page.get_by_role("button", name="Marcar Leite como comprado").is_visible()
    bruno.aba("Casa"); assert bruno.page.get_by_text("Pôr a prateleira", exact=True).is_visible()
    # o Bruno apaga a compra: desaparece na Ana (e fica a marca de apagamento)
    bruno.aba("Compras")
    bruno.page.get_by_role("button", name="Tirar Leite da lista").click()
    bruno.espera_enviado()
    ana.voltar_a_app()
    ana.page.wait_for_function("() => JSON.parse(localStorage.getItem('nm2_dados')).compras.length === 0", timeout=15000)
    ana.aba("Compras")
    assert ana.page.get_by_role("button", name="Marcar Leite como comprado").count() == 0
    sinc = ana.page.evaluate("() => JSON.parse(localStorage.getItem('nm2_sinc'))")
    assert [v[2] for k, v in sinc.items() if k.startswith("compras\n")] == [1], sinc
    # a moeda e os membros também sincronizam
    ana.aba("Plano")
    ana.page.locator("select[name=moeda]").select_option("CHF")
    ana.page.locator("input[name=novo]").fill("Leo")
    ana.page.get_by_role("button", name="Guardar a família").click()
    ana.espera_enviado()
    bruno.voltar_a_app()
    bruno.page.wait_for_function("() => JSON.parse(localStorage.getItem('nm2_cfg')).moeda === 'CHF'", timeout=15000)
    bruno.aba("O mês")
    assert bruno.page.locator("#eu button").all_inner_texts() == ["Ana", "Bruno", "Leo"]
    assert "CHF" in bruno.page.locator(".trio").first.inner_text()
    # o estado da partilha no cartão
    ana.aba("Plano")
    assert ana.page.locator("#famEstado").inner_text().startswith("Sincronizado"), ana.page.locator("#famEstado").inner_text()
    # sem internet: o cartão diz que envia depois, e envia quando volta
    ana.ctx.set_offline(True)
    ana.aba("Compras"); ana.page.locator("#cNome").fill("Ovos"); ana.page.get_by_role("button", name="+ Juntar").click()
    ana.page.evaluate("() => famSinc()")
    ana.aba("Plano")
    ana.page.wait_for_function("() => document.getElementById('famEstado').textContent.startsWith('Sem internet')", timeout=10000)
    ana.ctx.set_offline(False)
    ana.espera_enviado()
    bruno.voltar_a_app()
    bruno.page.wait_for_function("() => JSON.parse(localStorage.getItem('nm2_dados')).compras.some(c => c.nome === 'Ovos')", timeout=15000)
    erros = ana.erros + bruno.erros
    assert not erros, erros
    ana.fechar(); bruno.fechar()


def teste_app_renovar_a_chave_quando_alguem_sai(browser, amb):
    ana = PessoaApp(browser); ana.configurar("Ana", "Bruno")
    link_velho = ana.criar_familia()
    fid_velho, token_velho = credenciais_do_link(link_velho)
    # o Bruno entra com o código de recuperação, escrito à mão no campo
    ana.page.get_by_role("button", name="Mostrar o código de recuperação").click()
    codigo = ana.page.locator("#famRec").inner_text()
    bruno = PessoaApp(browser); bruno.configurar("Bruno")
    bruno.aba("Plano")
    bruno.page.get_by_role("button", name="Juntar-me com um código").click()
    bruno.page.locator("#famCodigo").fill(codigo.lower().replace("-", " "))
    bruno.page.get_by_role("button", name="Juntar-me", exact=True).click()
    bruno.page.wait_for_function("() => JSON.parse(localStorage.getItem('nm2_cfg')).membros.length === 2", timeout=15000)
    # a Ana renova a chave: família nova, tudo reenviado cifrado, a antiga apagada do servidor
    ana.aba("O mês"); ana.page.get_by_role("button", name="+ Registar").click()
    ana.page.locator("#fValor").fill("9"); ana.page.locator("#fNota").fill("Café"); ana.page.get_by_role("button", name="Guardar").click()
    ana.espera_enviado()
    ana.aba("Plano")
    ana.page.get_by_role("button", name="Renovar a chave").click()
    ana.page.get_by_role("button", name="Sim, renovar").click()
    ana.page.locator("#famLink").wait_for()
    link_novo = ana.page.locator("#famLink").input_value()
    assert link_novo != link_velho
    assert http("GET", f"/api/familia/{fid_velho}/mudancas?desde=0", token=token_velho)[0] == 401, "a família antiga devia estar apagada"
    # o Bruno (com o código antigo) fica a saber que a família mudou e já não recebe nada
    bruno.aba("Plano"); bruno.voltar_a_app()
    bruno.page.wait_for_function("() => document.getElementById('famEstado').textContent.includes('já não existe')", timeout=15000)
    assert not any(m.get("nota") == "Café" for m in bruno.dados()["movs"])
    # sai e entra no convite novo: recebe tudo, incluindo o que a Ana registou antes de renovar
    bruno.page.get_by_role("button", name="Sair da família").click()
    bruno.page.get_by_role("button", name="Sim, sair").click()
    bruno.page.get_by_role("button", name="Juntar-me com um código").click()
    bruno.page.locator("#famCodigo").fill(link_novo)
    bruno.page.get_by_role("button", name="Juntar-me", exact=True).click()
    bruno.page.wait_for_function("() => JSON.parse(localStorage.getItem('nm2_dados')).movs.some(m => m.nota === 'Café')", timeout=15000)
    # o único erro aceite: o navegador regista o 401 da família antiga (é a resposta certa do servidor)
    erros = [e for e in ana.erros + bruno.erros if "status of 401" not in e]
    assert not erros, erros
    ana.fechar(); bruno.fechar()


def teste_app_sem_servidor_diz_em_breve(browser, amb):
    # como no GitHub Pages: o site estático, sem Functions (a biblioteca carrega, /api/familia/estado é o ficheiro estático)
    import functools, http.server, threading
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(RAIZ)))
    srv.RequestHandlerClass.log_message = lambda *a: None
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        url = f"http://127.0.0.1:{srv.server_port}/experimentar/nossomes/"
        p = PessoaApp(browser, url)
        p.configurar("Ana", "Bruno")
        p.page.wait_for_function("() => window.Familia369 && FAM.servidor === false", timeout=10000)
        p.aba("Plano")
        cartao = p.page.locator("#famCartao").inner_text()
        assert "chega em breve" in cartao, cartao
        assert p.page.get_by_role("button", name="Criar a família").count() == 0
        # a app continua a funcionar só no aparelho
        p.aba("O mês"); p.page.get_by_role("button", name="+ Registar").click()
        p.page.locator("#fValor").fill("5"); p.page.get_by_role("button", name="Guardar").click()
        assert len(p.dados()["movs"]) == 1 and p.page.evaluate("localStorage.getItem('nm2_sinc')") is None
        # um convite aberto aqui também diz «em breve», sem erros
        q = PessoaApp(browser, url + "#familia=" + b64url(os.urandom(48)))
        q.page.get_by_role("heading", name="Convite para a família").wait_for()
        q.page.wait_for_function("() => FAM.servidor === false", timeout=10000)
        assert "chega em breve" in q.page.locator("#famConvite").inner_text()
        q.page.get_by_role("button", name="Agora não").click()
        assert q.page.evaluate("location.hash") == "" and q.page.locator("#famConvite").count() == 0
        erros = p.erros + q.erros
        assert not erros, erros
        p.fechar(); q.fechar()
    finally:
        srv.shutdown()


def teste_limite_de_criacao_por_ip_e_hora(browser, amb):
    th = hashlib.sha256(b"x").hexdigest()
    estados = []
    for i in range(LIMITE_TESTE + 1):
        fid = hashlib.sha256(f"limite-{i}-{time.time()}".encode()).hexdigest()
        estados.append(http("POST", f"/api/familia/{fid}/criar", {"token_hash": th}, origem=BASE, ip="203.0.113.9")[0])
    assert estados[:LIMITE_TESTE] == [201] * LIMITE_TESTE and estados[-1] == 429, estados[-3:]
    # outro IP não fica bloqueado
    fid = hashlib.sha256(f"outro-{time.time()}".encode()).hexdigest()
    assert http("POST", f"/api/familia/{fid}/criar", {"token_hash": th}, origem=BASE, ip="198.51.100.4")[0] == 201
    # o IP nunca fica guardado (só o SHA-256 com o sal da hora)
    tudo = b"".join(p.read_bytes() for p in amb.ficheiros_d1())
    assert b"203.0.113.9" not in tudo and b"198.51.100.4" not in tudo


def teste_apagar_familia_no_servidor(browser, amb):
    a = Pessoa(browser)
    link = a.criar()
    fid, token = credenciais_do_link(link)
    a.escrever({"id": "z1", "col": "compras", "upd": int(time.time() * 1000), "dados": {"nome": "Sal"}})
    assert http("DELETE", f"/api/familia/{fid}", token=b64url(os.urandom(32)))[0] == 401
    assert http("DELETE", f"/api/familia/{fid}", token=token)[0] == 200
    assert http("GET", f"/api/familia/{fid}/mudancas?desde=0", token=token)[0] == 401
    for p in amb.ficheiros_d1():
        if p.suffix == ".sqlite" and p.name != "metadata.sqlite":
            con = sqlite3.connect(f"file:{p.as_posix()}?mode=ro", uri=True)
            try:
                if "mudancas" in {r[0] for r in con.execute("SELECT name FROM sqlite_master")}:
                    assert con.execute("SELECT COUNT(*) FROM mudancas WHERE fid = ?", (fid,)).fetchone()[0] == 0
                    assert con.execute("SELECT COUNT(*) FROM familias WHERE fid = ?", (fid,)).fetchone()[0] == 0
            finally:
                con.close()
    a.fechar()


def teste_app_confere_o_que_chega_de_outro_aparelho(browser, amb):
    # um membro com a app mexida (ou um aparelho estragado) manda registos maus; a app da Ana tem de os conferir
    ana = PessoaApp(browser); ana.configurar("Ana", "Bruno")
    link = ana.criar_familia()
    # o cartão aberto (link e código) cabe nos 390 px
    ana.page.get_by_role("button", name="Mostrar o código de recuperação").click()
    ana.page.locator("#famRec").wait_for()
    assert ana.page.evaluate("document.documentElement.scrollWidth<=innerWidth"), "o cartão passa dos 390 px"
    ana.page.screenshot(path=str(Path(tempfile.gettempdir()) / "familia369_cartao.png"), full_page=True)
    m = Pessoa(browser)
    m.juntar(link)
    t = int(time.time() * 1000) + 60000
    maus = [
        {"id": "cfg", "col": "cfg", "upd": t, "dados": {"membros": [{"id": "__proto__", "nome": "Mal", "cor": "0;background:url(https://exemplo.invalid/x)"}], "moeda": "XXX"}},
        {"id": "__proto__", "col": "movs", "upd": t, "dados": {"tipo": "gasto", "valor": 7, "data": "2026-12-01", "quem": "__proto__", "dinheiro": "constructor", "cat": "__proto__"}},
        {"id": "m-2", "col": "movs", "upd": t, "dados": {"tipo": "gasto", "valor": "=1+1", "data": "2026-12-01"}},
        {"id": "x y", "col": "compras", "upd": t, "dados": {"nome": "id com espaço"}},
        {"id": "bom", "col": "compras", "upd": t, "dados": {"id": "outro", "nome": "<img src=x onerror=alert(1)>", "qtd": "9999", "por": "__proto__", "preco": -5}},
        {"id": "k:__proto__", "col": "mem_compras", "upd": t, "dados": {"nome": "x", "preco": "abc"}},
        {"id": "a", "col": "lixo", "upd": t, "dados": {"x": 1}},
    ]
    r = m.js("(l) => Familia369.enviar(l)", maus)
    assert r["pendentes"] == 0, r
    ana.voltar_a_app()
    ana.page.wait_for_function("() => (JSON.parse(localStorage.getItem('nm2_dados')) || {compras: []}).compras.length === 1", timeout=15000)
    cfg, d = ana.cfg(), ana.dados()
    assert cfg["membros"][0]["id"] != "__proto__" and cfg["membros"][0]["cor"] in range(6) and cfg["moeda"] == "EUR", cfg
    assert d["movs"] == [], d["movs"]  # «__proto__» e «=1+1» ficaram de fora
    c = d["compras"][0]
    assert c["id"] == "bom" and c["por"] == "" and c["qtd"] == 99 and c["preco"] == 0, c
    assert "lixo" not in d
    ana.aba("Compras")
    assert ana.page.locator("img[src=x]").count() == 0 and ana.page.get_by_text("<img src=x onerror=alert(1)>").count() == 1
    assert ana.page.evaluate("({}).ent===undefined && ({}).gas===undefined && ({}).nome===undefined && Object.getPrototypeOf({})===Object.prototype")
    assert not ana.erros, ana.erros
    ana.fechar(); m.fechar()


TESTES = [
    teste_criar_juntar_e_ver_o_que_o_outro_escreve,
    teste_apagar_sincroniza,
    teste_conflito_ganha_o_mais_recente,
    teste_sem_rede_envia_depois,
    teste_token_errado_da_401,
    teste_blob_grande_demais_recusado,
    teste_limite_50mb_por_familia,
    teste_apagar_familia_no_servidor,
    teste_app_ana_cria_bruno_junta_e_tudo_sincroniza,
    teste_app_renovar_a_chave_quando_alguem_sai,
    teste_app_confere_o_que_chega_de_outro_aparelho,
    teste_app_sem_servidor_diz_em_breve,
    teste_limite_de_criacao_por_ip_e_hora,
    teste_base_d1_sem_texto_em_claro,  # sempre o último
]


def main():
    amb = Ambiente()
    passaram, falharam = 0, 0
    try:
        amb.arrancar()
        with sync_playwright() as p:
            browser = p.chromium.launch(channel="chrome", headless=True)
            for teste in TESTES:
                inicio = time.time()
                try:
                    teste(browser, amb)
                    passaram += 1
                    print(f"PASSOU  {teste.__name__}  ({time.time() - inicio:.1f} s)", flush=True)
                except Exception:
                    falharam += 1
                    print(f"FALHOU  {teste.__name__}", flush=True)
                    traceback.print_exc()
            browser.close()
    finally:
        amb.parar()
    print(f"\n{passaram} passaram, {falharam} falharam, de {len(TESTES)}")
    sys.exit(1 if falharam else 0)


if __name__ == "__main__":
    main()
