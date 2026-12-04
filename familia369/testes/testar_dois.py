"""Teste real a dois: dois «telemóveis» (390x844) na app Mês 369, contra o wrangler local ou um URL (pré-visualização).
Uso: python dois.py <pasta familia369/testes> local|https://familia.algo369.pages.dev <pasta de capturas>"""
import os, sys, traceback
os.environ.setdefault("FAMILIA369_PORTA", "8797")
sys.path.insert(0, sys.argv[1])
import testar as T
from playwright.sync_api import sync_playwright

ALVO, OUT = sys.argv[2], sys.argv[3]
os.makedirs(OUT, exist_ok=True)
LOCAL = ALVO == "local"
if not LOCAL and not __import__("re").fullmatch(r"https://[a-z0-9-]+\.algo369\.pages\.dev/?", ALVO):
    sys.exit("Só «local» ou uma pré-visualização https://<ramo>.algo369.pages.dev (usa a D1 de testes). Nunca algo369.com: lá estão as famílias reais.")
APP = T.APP_URL if LOCAL else ALVO.rstrip("/") + "/experimentar/nossomes/"
falhas = []
def ok(n, c, i=""):
    print(("OK   " if c else "FALHA"), n, i, flush=True); (None if c else falhas.append(n))

CSP_JS = "window.__csp=[];document.addEventListener('securitypolicyviolation',e=>window.__csp.push(e.violatedDirective+' '+e.blockedURI))"

class Tel:
    def __init__(self, br, nome, url):
        self.nome = nome
        self.ctx = br.new_context(viewport={"width": 390, "height": 844}, locale="pt-PT", is_mobile=True, has_touch=True)
        self.ctx.add_init_script(CSP_JS)
        self.erros, self.csp = [], []
        self.page = self.ctx.new_page()
        self.page.on("pageerror", lambda e: self.erros.append(str(e)))
        self.page.on("console", lambda m: (self.csp.append(m.text) if "Content Security Policy" in m.text else None) or
                     (self.erros.append(m.text) if m.type == "error" and "ERR_FAILED" not in m.text and "Failed to load resource" not in m.text and not (LOCAL and "cloudflareinsights" in m.text) else None))
        self.resp = self.page.goto(url)
    def aba(self, n): self.page.get_by_role("tab", name=n, exact=True).click()
    def dados(self): return self.page.evaluate("() => JSON.parse(localStorage.getItem('nm2_dados'))")
    def notas(self): return sorted(x.get("nota", "") for x in (self.dados() or {}).get("movs", []))
    def enviado(self): self.page.wait_for_function("() => window.Familia369 && Familia369.estado().pendentes === 0", timeout=30000)
    def sinc(self): self.page.evaluate("() => document.dispatchEvent(new Event('visibilitychange'))")
    def espera_notas(self, notas, t=30000):
        self.page.wait_for_function("ns => { const d = JSON.parse(localStorage.getItem('nm2_dados')); return d && JSON.stringify(d.movs.map(x => x.nota).sort()) === JSON.stringify(ns) }", arg=sorted(notas), timeout=t)
    def gasto(self, valor, nota):
        self.aba("O mês") if self.page.get_by_role("tab", name="O mês", exact=True).count() else None
        self.page.locator("#fab").click(); self.page.locator("#fValor").fill(valor)
        self.page.locator("#fNota").fill(nota); self.page.locator("#app form button[type=submit]").click()
    def foto(self, n): self.page.screenshot(path=f"{OUT}/{n}.png", full_page=True)
    def violacoes(self): return self.csp + self.page.evaluate("window.__csp || []")

amb = T.Ambiente() if LOCAL else None
ana = bruno = None
try:
    if amb: amb.arrancar()
    with sync_playwright() as p:
        br = p.chromium.launch(channel="chrome", headless=True)
        ana = Tel(br, "Ana", APP)
        h = ana.resp.headers
        ok("a página traz CSP", "default-src 'self'" in h.get("content-security-policy", ""), h.get("content-security-policy", "")[:80])
        ana.page.get_by_label("Nome 1").fill("Ana Teste"); ana.page.get_by_label("Nome 2").fill("Bruno Teste")
        ana.page.get_by_role("button", name="Começar").click()
        ana.aba("Plano")
        ana.page.locator("#famPriv").wait_for(timeout=15000)
        ok("Ana vê a caixa de privacidade (4 pontos) antes de criar", ana.page.locator("#famPriv li").count() == 4, ana.page.locator("#famPriv").inner_text().replace("\n", " | "))
        ana.foto("01_ana_plano_privacidade")
        ana.page.get_by_role("button", name="Criar a família").click()
        ana.page.locator("#famLink").wait_for(timeout=20000)
        link = ana.page.locator("#famLink").input_value()
        ok("link de convite aponta para este site", link.startswith("https://algo369.com/experimentar/nossomes/#familia=") if LOCAL else link.startswith(APP + "#familia="), link.split("#")[0])
        ana.foto("02_ana_familia_criada")
        ana.gasto("42,50", "Jantar teste"); ana.enviado()
        # o Bruno abre o link no outro telemóvel
        bruno = Tel(br, "Bruno", (T.link_local(link) if LOCAL else link))
        bruno.page.get_by_role("heading", name="Convite para a família").wait_for(timeout=15000)
        ok("Bruno vê o convite com a caixa de privacidade", bruno.page.locator("#famConvite #famPriv li").count() == 4)
        bruno.foto("03_bruno_convite")
        bruno.page.get_by_role("button", name="Juntar-me à família").click()
        bruno.espera_notas(["Jantar teste"])
        ok("gasto da Ana aparece no Bruno", True)
        ok("Bruno recebe os nomes da família", [m["nome"] for m in bruno.page.evaluate("JSON.parse(localStorage.getItem('nm2_cfg'))")["membros"]] == ["Ana Teste", "Bruno Teste"])
        bruno.foto("04_bruno_juntou")
        # gasto no Bruno → aparece na Ana
        bruno.gasto("12", "Pizza teste"); bruno.enviado(); ana.sinc()
        ana.espera_notas(["Jantar teste", "Pizza teste"])
        ok("gasto do Bruno aparece na Ana", True)
        ana.aba("O mês"); ok("Ana vê «Pizza teste» no ecrã", ana.page.get_by_text("Pizza teste").count() >= 1); ana.foto("05_ana_ve_pizza")
        # apagar na Ana → sai do Bruno
        ana.page.locator(".mov", has_text="Jantar teste").get_by_role("button", name="Apagar registo").click(); ana.page.locator(".conf .sim").click()
        ana.enviado(); bruno.sinc(); bruno.espera_notas(["Pizza teste"])
        ok("apagar na Ana apaga no Bruno", True)
        # o Bruno muda para inglês: dados e família ficam iguais, e continua a receber
        antes = bruno.dados()["movs"]
        bruno.aba("Plano"); bruno.page.locator("#lingua").select_option("en")
        ok("Bruno em inglês", bruno.page.get_by_role("tab", name="Plan", exact=True).is_visible() and bruno.page.locator("#famPriv li").count() == 4)
        bruno.foto("06_bruno_en_plano")
        ok("mudar a língua não mexe nos dados nem na família", bruno.dados()["movs"] == antes and bruno.page.evaluate("Familia369.estado().ligada") is True)
        ana.gasto("7", "Cafe teste"); ana.enviado(); bruno.sinc(); bruno.espera_notas(["Cafe teste", "Pizza teste"])
        ok("depois de mudar a língua continua a sincronizar", True)
        bruno.aba("Month"); ok("Bruno vê o gasto novo com o ecrã em inglês", bruno.page.get_by_text("Cafe teste").count() >= 1); bruno.foto("07_bruno_en_mes")
        bruno.gasto("3", "Agua teste"); bruno.enviado(); ana.sinc(); ana.espera_notas(["Agua teste", "Cafe teste", "Pizza teste"])
        ok("e o que o Bruno escreve em inglês chega à Ana", True)
        ok("sem largura a mais (390 px)", all(t.page.evaluate("document.documentElement.scrollWidth<=innerWidth") for t in (ana, bruno)))
        v = ana.violacoes() + bruno.violacoes()
        ok("nenhuma violação de CSP", not v, "; ".join(v[:4]))
        ok("sem erros na consola", not (ana.erros + bruno.erros), "; ".join((ana.erros + bruno.erros)[:4]))
        # limpeza: apaga a família de teste no servidor
        r = ana.page.evaluate("async () => { try { await Familia369.apagarFamilia(); return 'ok' } catch (e) { return String(e && (e.codigo || e.message)) } }")
        ok("família de teste apagada no servidor", r == "ok", r)
        br.close()
except Exception:
    traceback.print_exc(); falhas.append("exceção")
    for t in (ana, bruno):
        if t:
            try: t.foto("erro_" + t.nome)
            except Exception: pass
finally:
    if amb: amb.parar()
print("\nFALHAS:", falhas or "nenhuma")
