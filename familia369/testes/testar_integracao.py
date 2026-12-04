"""Integração do merge: desafios sincronizam na família; a foto do talão fica só no aparelho de quem a tirou.
Uso: python testar_integracao.py <pasta familia369/testes> [local|https://familia.algo369.pages.dev]"""
import os, sys, base64, traceback
os.environ["FAMILIA369_PORTA"] = "8798"
sys.path.insert(0, sys.argv[1])  # .../site_cf/familia369/testes
import testar as T
from playwright.sync_api import sync_playwright
ALVO = sys.argv[2] if len(sys.argv) > 2 else "local"
LOCAL = ALVO == "local"
if not LOCAL and not __import__("re").fullmatch(r"https://[a-z0-9-]+\.algo369\.pages\.dev/?", ALVO):
    sys.exit("Só «local» ou uma pré-visualização https://<ramo>.algo369.pages.dev (usa a D1 de testes). Nunca algo369.com: lá estão as famílias reais.")
APP = T.APP_URL if LOCAL else ALVO.rstrip("/") + "/experimentar/nossomes/"
PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAABAAAAAQCAIAAACQkWg2AAAAFklEQVR4nGP8z0AaYBxVMKpgVAGRCgB2JwEfPpm5gQAAAABJRU5ErkJggg==")
falhas = []
def ok(n, c, i=""):
    print(("OK   " if c else "FALHA"), n, i); (None if c else falhas.append(n))
amb = T.Ambiente() if LOCAL else None
try:
    if amb: amb.arrancar()
    with sync_playwright() as p:
        br = p.chromium.launch(channel="chrome", headless=True)
        ana = T.PessoaApp(br, APP); ana.configurar("Ana", "Bruno"); link = ana.criar_familia()
        # Ana: gasto com foto + um desafio
        ana.aba("O mês"); ana.page.get_by_role("button", name="+ Registar").click()
        ana.page.locator("#fValor").fill("12"); ana.page.locator("#fFoto").set_input_files(files=[{"name": "t.png", "mimeType": "image/png", "buffer": PNG}])
        ana.page.locator(".fotoPrev img").wait_for(); ana.page.get_by_role("button", name="Guardar").click()
        ana.page.wait_for_function("() => { const d = JSON.parse(localStorage.getItem('nm2_dados')); return d.movs.length === 1 && d.movs[0].foto === true }")
        mid = ana.dados()["movs"][0]["id"]
        ana.page.wait_for_function("async id => !!(await FOTOS.le(id))", arg=mid)
        ana.aba("Desafios"); ana.page.get_by_role("button", name="Aceitar").first.click()
        did = ana.dados()["desafios"][0]["id"]
        ok("desafio ganha upd (entra na sincronização)", "upd" in ana.dados()["desafios"][0])
        ana.espera_enviado()
        bruno = T.PessoaApp(br, T.link_local(link) if LOCAL else link)
        bruno.page.get_by_role("button", name="Juntar-me à família").click()
        bruno.page.wait_for_function("() => { const d = JSON.parse(localStorage.getItem('nm2_dados')); return d && d.movs.length === 1 && d.desafios.length === 1 }", timeout=15000)
        d = bruno.dados()
        ok("Bruno recebe o desafio da Ana", d["desafios"][0]["id"] == did and d["desafios"][0]["tipo"] == ana.dados()["desafios"][0]["tipo"], str(d["desafios"]))
        ok("Bruno recebe o gasto sem a marca da foto (a foto não está no aparelho dele)", d["movs"][0]["id"] == mid and "foto" not in d["movs"][0], str(d["movs"]))
        bruno.aba("O mês"); ok("Bruno não vê o 📎", bruno.page.locator("button.clip").count() == 0)
        bruno.aba("Desafios"); ok("Bruno vê o desafio no ecrã", bruno.page.get_by_role("button", name="Tirar o desafio").count() == 1)
        # Ana sincroniza de novo: a marca da foto continua
        ana.voltar_a_app(); ana.page.wait_for_timeout(1500)
        ok("Ana continua com a foto marcada depois de sincronizar", ana.dados()["movs"][0].get("foto") is True)
        # Bruno apaga o gasto e tira o desafio → na Ana desaparecem, e a foto sai do aparelho dela
        bruno.aba("Desafios"); bruno.page.get_by_role("button", name="Tirar o desafio").click()
        bruno.aba("O mês"); bruno.page.get_by_role("button", name="Apagar registo").click(); bruno.page.locator(".conf .sim").click()
        bruno.espera_enviado(); ana.voltar_a_app()
        ana.page.wait_for_function("() => { const d = JSON.parse(localStorage.getItem('nm2_dados')); return d.movs.length === 0 && d.desafios.length === 0 }", timeout=15000)
        ok("apagado no Bruno → apagado na Ana (gasto e desafio)", True)
        ana.page.wait_for_function("async id => !(await FOTOS.le(id))", arg=mid, timeout=5000)
        ok("a foto do gasto apagado saiu do aparelho da Ana", True)
        # cópia de segurança com desafios e foto continua a repor tudo (merge do limpaCopia)
        j = {"app": "nossomes", "v": 1, "cfg": ana.cfg(), "dados": {"movs": [{"id": "a1", "tipo": "gasto", "valor": 5, "data": "2026-12-01", "foto": True}, {"id": "a1", "tipo": "gasto", "valor": 6, "data": "2026-12-01", "foto": True}], "compras": [], "tarefas": [], "encomendas": [],
             "desafios": [{"id": "d1", "tipo": "semana", "mes": "2026-12"}, {"id": "d2", "tipo": "xxx", "mes": "2026-12"}], "mem": {"compras": {}, "notas": {}}}}
        r = ana.page.evaluate("j => limpaCopia(j)", j)
        ok("limpaCopia: foto mantida, id repetido renovado sem foto", r["dados"]["movs"][0]["foto"] is True and r["dados"]["movs"][1]["id"] != "a1" and "foto" not in r["dados"]["movs"][1], str(r["dados"]["movs"]))
        ok("limpaCopia: desafios bons entram, maus ficam fora", [x["id"] for x in r["dados"]["desafios"]] == ["d1"] and r["dados"]["desafios"][0]["alvo"] == 7, str(r["dados"]["desafios"]))
        ok("sem erros na consola", not (ana.erros + bruno.erros), str(ana.erros + bruno.erros))
        br.close()
except Exception:
    traceback.print_exc(); falhas.append("exceção")
finally:
    if amb: amb.parar()
print("\nFALHAS:", falhas or "nenhuma")
