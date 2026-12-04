"""Botão «Apagar a família»: sem rede não apaga nada; com rede apaga no servidor para todos e os dados ficam nos aparelhos.
Uso: python testar_apagar.py <pasta familia369/testes> [local|https://familia.algo369.pages.dev]
Contra um URL, confirma também na D1 de testes (familia369_testes) que a família desapareceu (precisa do wrangler com sessão)."""
import os, sys, json, base64, hashlib, subprocess, traceback
os.environ["FAMILIA369_PORTA"] = "8796"
sys.path.insert(0, sys.argv[1])
import testar as T
from playwright.sync_api import sync_playwright

ALVO = sys.argv[2] if len(sys.argv) > 2 else "local"
LOCAL = ALVO == "local"
if not LOCAL and not __import__("re").fullmatch(r"https://[a-z0-9-]+\.algo369\.pages\.dev/?", ALVO):
    sys.exit("Só «local» ou uma pré-visualização https://<ramo>.algo369.pages.dev (usa a D1 de testes). Nunca algo369.com: lá estão as famílias reais.")
APP = T.APP_URL if LOCAL else ALVO.rstrip("/") + "/experimentar/nossomes/"
falhas = []
def ok(n, c, i=""):
    print(("OK   " if c else "FALHA"), n, i, flush=True); (None if c else falhas.append(n))

def fid_do_link(link):
    cod = link.split("familia=", 1)[1]
    bruto = base64.urlsafe_b64decode(cod + "=" * (-len(cod) % 4))
    return hashlib.sha256(bruto[:16]).hexdigest()

def na_d1(fid):
    """(famílias, mudanças) desta família na D1 de testes; None no teste local."""
    if LOCAL: return None
    assert all(c in "0123456789abcdef" for c in fid) and len(fid) == 64
    sql = f"SELECT (SELECT count(*) FROM familias WHERE fid='{fid}') AS f, (SELECT count(*) FROM mudancas WHERE fid='{fid}') AS m"
    r = subprocess.run(f'npx --yes wrangler@4.170.0 d1 execute familia369_testes --remote --json --command "{sql}"',
                       shell=True, capture_output=True, text=True, encoding="utf-8")
    linha = json.loads(r.stdout)[0]["results"][0]
    return linha["f"], linha["m"]

def toast(p): return p.page.locator("#toast").inner_text()
def ligada(p): return p.page.evaluate("Familia369.estado().ligada")
def erros(p): return [e for e in p.erros if "Failed to load resource" not in e]

amb = T.Ambiente() if LOCAL else None
try:
    if amb: amb.arrancar()
    with sync_playwright() as pw:
        br = pw.chromium.launch(channel="chrome", headless=True)
        ana = T.PessoaApp(br, APP); ana.configurar("Ana", "Bruno"); link = ana.criar_familia()
        fid = fid_do_link(link)
        ana.aba("O mês"); ana.page.get_by_role("button", name="+ Registar").click()
        ana.page.locator("#fValor").fill("9"); ana.page.locator("#fNota").fill("Apagar teste"); ana.page.get_by_role("button", name="Guardar").click()
        ana.espera_enviado()
        bruno = T.PessoaApp(br, T.link_local(link) if LOCAL else link)
        bruno.page.get_by_role("button", name="Juntar-me à família").click()
        bruno.page.wait_for_function("() => { const d = JSON.parse(localStorage.getItem('nm2_dados')); return d && d.movs.length === 1 }", timeout=20000)
        ok("Bruno recebeu o gasto da Ana", True)
        d = na_d1(fid)
        if d is not None: ok("a família está na D1 de testes", d[0] == 1 and d[1] >= 1, str(d))

        # 1) sem rede: aviso e nada apagado
        ana.aba("Plano")
        ana.page.get_by_role("button", name="Apagar a família").click()
        aviso = ana.page.locator("#famCartao .aviso[role=alert]").inner_text()
        ok("a confirmação diz «todos os membros», «não se pode desfazer» e que os números ficam",
           "todos os membros" in aviso and "Não se pode desfazer" in aviso and "ficam" in aviso, aviso)
        ana.ctx.set_offline(True)
        ana.page.get_by_role("button", name="Sim, apagar para todos").click()
        ana.page.wait_for_timeout(500)
        ok("sem rede: aviso de falha", "Não foi possível apagar" in toast(ana), toast(ana))
        ok("sem rede: continua na família", ligada(ana) is True)
        ana.ctx.set_offline(False)
        d = na_d1(fid)
        if d is not None: ok("sem rede: a família continua na D1", d[0] == 1, str(d))

        # 2) com rede: apaga para todos
        if ana.page.get_by_role("button", name="Sim, apagar para todos").count() == 0:
            ana.page.get_by_role("button", name="Apagar a família").click()
        ana.page.get_by_role("button", name="Sim, apagar para todos").click()
        ana.page.wait_for_function("() => !Familia369.estado().ligada", timeout=20000)
        ok("com rede: aviso de família apagada", "Família apagada do servidor" in toast(ana), toast(ana))
        ok("a Ana continua com os números", [m.get("nota") for m in ana.dados()["movs"]] == ["Apagar teste"])
        ok("o cartão volta a mostrar «Criar a família»", ana.page.get_by_role("button", name="Criar a família").count() == 1)
        d = na_d1(fid)
        if d is not None: ok("a família e as caixas desapareceram da D1 de testes", d == (0, 0), str(d))

        # 3) o Bruno vê que a família já não existe e fica com os números
        bruno.voltar_a_app(); bruno.aba("Plano")
        bruno.page.wait_for_function("() => (document.getElementById('famEstado')||{}).textContent?.includes('apagou a família')", timeout=20000)
        ok("o Bruno vê «… ou apagou a família»", True, bruno.page.locator("#famEstado").inner_text())
        ok("o Bruno continua com os números", [m.get("nota") for m in bruno.dados()["movs"]] == ["Apagar teste"])
        # 4) o Bruno carrega em apagar numa família que já não existe: sai deste aparelho sem erro
        bruno.page.get_by_role("button", name="Apagar a família").click()
        bruno.page.get_by_role("button", name="Sim, apagar para todos").click()
        bruno.page.wait_for_function("() => !Familia369.estado().ligada", timeout=20000)
        ok("família que já não existia: o Bruno sai sem erro", "Família apagada do servidor" in toast(bruno), toast(bruno))
        ok("sem erros na consola", not (erros(ana) + erros(bruno)), str(erros(ana) + erros(bruno)))
        br.close()
except Exception:
    traceback.print_exc(); falhas.append("exceção")
finally:
    if amb: amb.parar()
print("\nFALHAS:", falhas or "nenhuma")
