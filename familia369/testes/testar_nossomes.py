"""Testes do Nosso Mês (versão produto) com Playwright + Chrome, servido localmente."""
import sys, os, json, threading, http.server, functools
from playwright.sync_api import sync_playwright
RAIZ = sys.argv[1]; OUT = sys.argv[2]; os.makedirs(OUT, exist_ok=True)
srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(http.server.SimpleHTTPRequestHandler, directory=RAIZ))
threading.Thread(target=srv.serve_forever, daemon=True).start()
URL = f"http://127.0.0.1:{srv.server_port}/index.html"
falhas = []
def ok(n, c, i=""):
    print(("OK   " if c else "FALHA"), n, i)
    if not c: falhas.append(n)
with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome")
    c = b.new_context(viewport={"width": 390, "height": 844}, locale="pt-PT", accept_downloads=True)  # PT de Portugal forçado: os testes procuram botões pelos textos PT
    c.route("**/*", lambda r: r.abort() if any(h in r.request.url for h in ("cloudflareinsights", "fonts.g")) else r.continue_())
    pg = c.new_page(); erros = []
    pg.on("pageerror", lambda e: erros.append(str(e)))
    pg.on("console", lambda m: erros.append(m.text) if m.type == "error" and "ERR_FAILED" not in m.text and "Failed to load resource" not in m.text else None)
    pg.goto(URL)
    ok("1.ª vez mostra configuração", pg.get_by_text("Quem faz parte da família?").is_visible())
    cx = b.new_context(viewport={"width": 390, "height": 844}, locale="de-CH"); px = cx.new_page(); px.goto(URL)
    ok("moeda adivinhada pelo país (de-CH → CHF)", px.locator("#sMoeda").input_value() == "CHF"); cx.close()
    ok("pt-PT → EUR e página em pt-PT", pg.locator("#sMoeda").input_value() == "EUR" and pg.evaluate("document.documentElement.lang") == "pt-PT")
    pg.get_by_label("Nome 1").fill("Ana"); pg.get_by_label("Nome 2").fill("Bruno")
    pg.get_by_role("button", name="+ Mais uma pessoa").click(); pg.get_by_label("Nome 3").fill("Leo")
    pg.screenshot(path=f"{OUT}/01_configurar.png", full_page=True)
    pg.get_by_role("button", name="Começar").click()
    ok("3 pessoas no topo", pg.locator("#eu button").count() == 3)
    ok("nenhum nome do Rui/Cindy na página", "Rui" not in pg.content() and "Cindy" not in pg.content())
    # entrada e gasto
    pg.get_by_role("button", name="+ Registar").click()
    pg.get_by_role("button", name="Entrada", exact=True).click(); pg.locator("#fValor").fill("4000"); pg.get_by_role("button", name="Guardar").click()
    pg.get_by_role("button", name="+ Registar").click()
    pg.locator("#fValor").fill("120,50"); pg.locator("#app form").get_by_role("button", name="Bruno").first.click()
    pg.get_by_role("button", name="Comer fora").click(); pg.locator("#fNota").fill("pizza"); pg.get_by_role("button", name="Guardar").click()
    t = pg.locator(".trio").first.inner_text()
    t0 = t.replace("’","").replace("'","").replace(" ","").replace(" ","").replace(" ","")
    ok("resumo do mês certo", "4000" in t0 and "120,50" in t0, t.replace("\n"," "))
    ok("quem gastou: Bruno do dinheiro comum", pg.get_by_text("do dinheiro comum").count() >= 1)
    # plano
    pg.get_by_role("tab", name="Plano").click(); pg.locator("#pRF").fill("4"); pg.locator("#o_comer").fill("100"); pg.get_by_role("button", name="Guardar o plano").click()
    ok("meta refeições fora aparece", pg.get_by_text("1 de 4 combinadas").is_visible())
    ok("limite ultrapassado a vermelho", pg.locator(".bar i.over").count() == 1)
    # compras
    pg.get_by_role("tab", name="Compras").click()
    pg.locator("#cNome").fill("Leite"); pg.locator("#cPreco").fill("1.6"); pg.locator("#cQtd").fill("3"); pg.get_by_role("button", name="+ Juntar").click()
    ok("lista com total", "4,80" in pg.locator(".trio").first.inner_text())
    pg.get_by_role("button", name="Marcar Leite como comprado").click()
    pg.get_by_role("button", name="registar").click(); pg.get_by_role("button", name="Guardar").click()
    ok("compra registada volta às compras", pg.get_by_text("registado no mês").is_visible())
    # casa
    pg.get_by_role("tab", name="Casa").click()
    pg.get_by_label("Tarefa").fill("Pôr a prateleira"); pg.get_by_role("button", name="+ Juntar tarefa").click()
    pg.get_by_label("O quê").fill("Candeeiro"); pg.locator("input[name=v]").fill("45"); pg.get_by_role("button", name="+ Juntar encomenda").click()
    pg.get_by_role("button", name="Marcar «Pôr a prateleira» como feita").click()
    pg.get_by_role("button", name="Chegou ✔").click(); pg.get_by_role("button", name="registar").click(); pg.get_by_role("button", name="Guardar").click()
    ok("tarefa feita e encomenda registada", pg.get_by_text("Feitas (últimas 10)").is_visible() and pg.get_by_text("ainda não está nas contas").count() == 0)
    pg.screenshot(path=f"{OUT}/02_casa.png", full_page=True)
    # histórico
    pg.get_by_role("tab", name="Mês a mês").click()
    ok("tabela com colunas por pessoa", pg.locator("th").all_inner_texts()[2:5] == ["Ana gastou", "Bruno gastou", "Leo gastou"])
    # recarregar = dados ficam
    pg.reload(); pg.get_by_role("tab", name="O mês").click()
    ok("dados ficam depois de recarregar", pg.locator(".lista .mov").count() == 4, str(pg.locator(".lista .mov").count()))
    pg.screenshot(path=f"{OUT}/03_mes.png", full_page=True)
    ok("sem scroll horizontal (390 px)", pg.evaluate("document.documentElement.scrollWidth<=innerWidth"))
    # cópia e reposição
    pg.get_by_role("tab", name="Plano").click()
    with pg.expect_download() as d: pg.get_by_role("button", name="Guardar cópia").click()
    caminho = f"{OUT}/copia.json"; d.value.save_as(caminho); j = json.load(open(caminho, encoding="utf-8"))
    ok("cópia JSON completa", j["app"] == "nossomes" and len(j["dados"]["movs"]) == 4 and len(j["cfg"]["membros"]) == 3)
    with pg.expect_download() as d2: pg.get_by_role("button", name="Folha para o Excel (CSV)").click()
    ok("CSV descarrega", d2.value.suggested_filename.endswith(".csv"))
    pg.get_by_role("button", name="Apagar tudo…").click(); pg.get_by_role("button", name="Sim, apagar tudo").click()
    ok("apagar tudo volta ao início", pg.get_by_text("Quem faz parte da família?").is_visible())
    pg.get_by_label("Nome 1").fill("X"); pg.get_by_role("button", name="Começar").click(); pg.get_by_role("tab", name="Plano").click()
    pg.locator("#reporIn").set_input_files(caminho)
    pg.get_by_role("button", name="Repor", exact=True).click()
    pg.get_by_role("tab", name="O mês").click()
    ok("repor a cópia devolve tudo", pg.locator(".lista .mov").count() == 4 and pg.locator("#eu button").count() == 3)
    pg.locator("#reporIn").set_input_files(files=[{"name": "mau.json", "mimeType": "application/json", "buffer": b'{"x":1}'}])
    pg.get_by_text("não é uma cópia do Mês 369").wait_for(timeout=4000); ok("ficheiro errado é recusado", True)
    mau = json.loads(open(caminho, encoding="utf-8").read())
    mau["cfg"]["membros"][0]["cor"] = "0;background:url(https://exemplo.invalid/x)"
    mau["dados"]["movs"].append({"tipo": "gasto", "valor": 5})
    mau["dados"]["movs"].append({"tipo": "gasto", "valor": "=1+1", "data": "2026-12-01"})
    pg.get_by_role("tab", name="Plano").click()
    pg.locator("#reporIn").set_input_files(files=[{"name": "mexido.json", "mimeType": "application/json", "buffer": json.dumps(mau).encode()}])
    pg.get_by_role("button", name="Repor", exact=True).click(); pg.get_by_role("tab", name="O mês").click()
    cfg = pg.evaluate("JSON.parse(localStorage.getItem('nm2_cfg'))")
    ok("cópia mexida: cor limpa e registos maus fora", cfg["membros"][0]["cor"] in range(6) and pg.locator(".lista .mov").count() == 4, str(cfg["membros"][0]["cor"]))
    mau2 = json.loads(open(caminho, encoding="utf-8").read())
    mau2["dados"]["movs"].append({"id": "__proto__", "tipo": "gasto", "valor": 7, "data": mau2["dados"]["movs"][0]["data"], "quem": "__proto__", "dinheiro": "constructor", "cat": "__proto__", "por": "__proto__"})
    pg.get_by_role("tab").nth(3).click()
    pg.locator("#reporIn").set_input_files(files=[{"name": "proto.json", "mimeType": "application/json", "buffer": json.dumps(mau2).encode()}])
    pg.locator(".btn.perigo").first.click(); pg.get_by_role("tab").first.click()
    ok("cópia com __proto__ não estraga a app", pg.evaluate("({}).ent===undefined && ({}).gas===undefined") and pg.locator(".trio").count() >= 1)
    # escuro + texto injetado
    pg.emulate_media(color_scheme="dark"); pg.reload()
    bg = pg.evaluate("getComputedStyle(document.body).backgroundColor"); ok("modo escuro", bg == "rgb(14, 21, 23)", bg)
    pg.get_by_role("tab", name="Compras").click(); pg.locator("#cNome").fill("<img src=x onerror=alert(1)>"); pg.get_by_role("button", name="+ Juntar").click()
    ok("texto com HTML aparece como texto", pg.locator("img[src=x]").count() == 0)
    pg.screenshot(path=f"{OUT}/04_escuro_compras.png", full_page=True)
    # uma pessoa só: sem «quem gastou»
    c2 = b.new_context(viewport={"width": 390, "height": 844}, locale="pt-BR"); c2.route("**/*", lambda r: r.abort() if any(h in r.request.url for h in ("cloudflareinsights", "fonts.g")) else r.continue_())
    p2 = c2.new_page(); p2.goto(URL)
    ok("pt-BR → BRL", p2.locator("#sMoeda").input_value() == "BRL")
    p2.locator("#lingua").select_option("pt")  # o resto deste bloco usa os textos de PT de Portugal
    p2.get_by_role("button", name="Só eu").click(); ok("só eu: um nome", p2.locator("input[aria-label^=Nome]").count() == 1); p2.get_by_label("Nome 1").fill("Maria"); p2.get_by_role("button", name="Começar").click()
    ok("1 pessoa: sem botões de pessoa", p2.locator("#eu button").count() == 0)
    p2.get_by_role("button", name="+ Registar").click(); ok("1 pessoa: formulário sem «quem»", p2.get_by_text("Quem gastou").count() == 0)
    p2.locator("#fValor").fill("10"); p2.get_by_role("button", name="Guardar").click()
    ok("valor em reais", "R$" in p2.locator(".trio").first.inner_text())
    # memória: gastos que se repetem, sugestões de notas e compras habituais
    import datetime
    hoje = datetime.date.today()
    def mes_antes(n):
        y, m = hoje.year, hoje.month - n
        while m < 1: m += 12; y -= 1
        return f"{y}-{m:02d}-05"
    for n in (1, 2):
        p2.get_by_role("button", name="+ Registar").click()
        p2.locator("#fValor").fill("800"); p2.get_by_role("button", name="Casa e contas").click()
        p2.locator("#fData").fill(mes_antes(n)); p2.locator("#fNota").fill("Renda"); p2.get_by_role("button", name="Guardar").click()
        for _ in range(n): p2.locator("#mSeg").click()
    ok("memória: «Renda» aparece como gasto que se repete", p2.get_by_text("Costumam repetir-se todos os meses").is_visible() and p2.locator("section", has_text="Costumam repetir").get_by_text("Renda").is_visible())
    p2.locator("section", has_text="Costumam repetir").get_by_role("button", name="registar").click()
    ok("memória: formulário já preenchido", p2.locator("#fValor").input_value() == "800")
    p2.get_by_role("button", name="Guardar").click()
    ok("memória: depois de registar, a sugestão sai", p2.get_by_text("Costumam repetir-se todos os meses").count() == 0)
    p2.get_by_role("button", name="+ Registar").click()
    p2.locator("#fNota").fill("Renda"); p2.locator("#fNota").dispatch_event("change")
    ok("memória: a nota conhecida escolhe a categoria e o valor", "on" in (p2.get_by_role("button", name="Casa e contas").get_attribute("class") or "") and p2.locator("#fValor").input_value() == "800")
    p2.get_by_role("button", name="Cancelar").click()
    p2.get_by_role("tab", name="Compras").click()
    p2.locator("#cNome").fill("Pão"); p2.locator("#cPreco").fill("2"); p2.get_by_role("button", name="+ Juntar").click()
    p2.get_by_role("button", name="Marcar Pão como comprado").click()
    p2.reload(); p2.get_by_role("tab", name="Compras").click()
    p2.get_by_role("button", name="+ Pão").click()
    ok("memória: compra habitual volta à lista com um toque (e sobrevive a recarregar)", p2.get_by_role("button", name="Marcar Pão como comprado").count() == 1)
    p2.get_by_role("button", name="Marcar Pão como comprado").click(); ok("memória: o atalho volta quando já foi comprado", p2.get_by_role("button", name="+ Pão").count() == 1)
    p2.get_by_role("tab", name="Plano").click(); p2.get_by_role("button", name="Esquecer as sugestões").click(); p2.get_by_role("tab", name="Compras").click()
    ok("memória: esquecer as sugestões", p2.get_by_text("Costumam comprar").count() == 0)
    p2.screenshot(path=f"{OUT}/05_memoria_compras.png", full_page=True)
    # ---------- línguas ----------
    def contexto(loc):
        cc = b.new_context(viewport={"width": 390, "height": 844}, locale=loc, accept_downloads=True)
        cc.route("**/*", lambda r: r.abort() if any(h in r.request.url for h in ("cloudflareinsights", "fonts.g")) else r.continue_())
        pp = cc.new_page()
        pp.on("pageerror", lambda e: erros.append(str(e)))
        pp.on("console", lambda m: erros.append(m.text) if m.type == "error" and "ERR_FAILED" not in m.text and "Failed to load resource" not in m.text else None)
        pp.goto(URL); return cc, pp
    est = pg.evaluate("""() => { const L = Object.keys(TXT), base = Object.keys(TXT.pt), marc = s => (s.match(/\\{\\w+\\}/g) || []).sort().join();
        return L.map(l => { const k = Object.keys(TXT[l]);
            return [l, base.filter(x => !(x in TXT[l])), k.filter(x => !(x in TXT.pt)), base.filter(x => x in TXT[l] && marc(TXT.pt[x]) !== marc(TXT[l][x])), k.filter(x => !String(TXT[l][x]).trim())] }) }""")
    ok("dicionário: 7 línguas com as mesmas chaves e os mesmos marcadores {…}", len(est) == 7 and all(not (a or c or d or e) for _, a, c, d, e in est), str([x for x in est if any(x[1:])]))
    # texto visível + aria-label/placeholder/title + opções (menos o seletor de língua, que mostra todas de propósito)
    VISIVEL = """() => [document.title, document.body.innerText, ...[...document.querySelectorAll('[aria-label],[placeholder],[title]')].flatMap(e => [e.getAttribute('aria-label'), e.getAttribute('placeholder'), e.getAttribute('title')]),
        ...[...document.querySelectorAll('option')].filter(o => !o.closest('#lingua')).map(o => o.textContent)].filter(Boolean).join('\\n')"""
    # pedaços PT (≥ 8 letras) que não existem em nenhum texto da língua testada: se aparecerem, ficou PT por traduzir
    RESTOS_PT = """lg => { const vals = Object.values(TXT[lg]), out = new Set();
        for (const [k, v] of Object.entries(TXT.pt)) { if (k === 'lingua_nome') continue;
            for (const p of v.split(/\\{\\w+\\}/)) { const f = p.trim(); if (f.length >= 8 && !vals.some(x => x.includes(f))) out.add(f) } }
        return [...out] }"""
    def restos(pp, lg):
        txt = pp.evaluate(VISIVEL); return [f for f in pp.evaluate(RESTOS_PT, lg) if f in txt]
    for lg, loc in (("en", "en-GB"), ("fr", "fr-FR"), ("de", "de-DE"), ("it", "it-IT"), ("es", "es-ES"), ("ptbr", "pt-BR")):
        cc, pp = contexto(loc)
        T = pp.evaluate(f"TXT[{json.dumps(lg)}]"); ui = pp.evaluate(f"LOC_LINGUA[{json.dumps(lg)}]")
        inicio = pp.evaluate("document.body.innerText")
        proibidas = ["Registar"] if lg == "ptbr" else ["Começar", "Registar", "Compras"]
        ok(f"{lg}: ecrã inicial nesta língua ({loc})", pp.evaluate("document.documentElement.lang") == ui and pp.title() == T["app"]
           and pp.get_by_role("button", name=T["comecar"], exact=True).is_visible() and pp.locator("#lingua").input_value() == lg
           and not [w for w in proibidas if w in inicio], [w for w in proibidas if w in inicio])
        if lg == "ptbr":
            ok("pt-BR: português do Brasil e moeda BRL", pp.locator("#sMoeda").input_value() == "BRL" and "Os vossos números" not in inicio
               and pp.get_by_text("Seus números ficam só neste aparelho", exact=False).is_visible() and pp.locator("#lingua option:checked").inner_text() == "Português (Brasil)")
        largura, sobras = [], []
        def ve(nome):
            if not pp.evaluate("document.documentElement.scrollWidth<=innerWidth"): largura.append(nome)
            sobras.extend(f"{nome}: {f}" for f in restos(pp, lg))
        ve("início")
        pp.get_by_label(T["nome_n"].replace("{n}", "1")).fill("Ana"); pp.get_by_label(T["nome_n"].replace("{n}", "2")).fill("Bruno")
        pp.get_by_role("button", name=T["comecar"], exact=True).click()
        mes = pp.evaluate("document.body.innerText")
        ok(f"{lg}: depois de começar, sem «Começar/Registar/Compras» em PT", pp.locator("#fab").inner_text() == T["fab"] and not [w for w in proibidas if w in mes], [w for w in proibidas if w in mes])
        pp.locator("#fab").click(); ve("formulário")
        pp.get_by_role("button", name=T["cat_comer"], exact=True).click(); pp.locator("#fValor").fill("12.5"); pp.locator("#fNota").fill("pizza")
        pp.locator("#app form button[type=submit]").click(); ve("o mês")
        pp.locator("#tabs button").nth(1).click(); ve("desafios"); pp.locator("#tabs button").nth(2).click(); pp.locator("input[name=t]").fill("Prateleira"); pp.locator("input[name=t]").press("Enter")
        pp.locator("input[name=o]").fill("Candeeiro"); pp.locator("input[name=o]").press("Enter"); ve("casa")
        pp.locator("#tabs button").nth(3).click(); pp.locator("#cNome").fill("Leite"); pp.locator("#cPreco").fill("2"); pp.locator("#cNome").press("Enter"); ve("compras")
        pp.locator("#tabs button").nth(4).click(); ve("plano")
        pp.screenshot(path=f"{OUT}/lingua_{lg}_plano.png", full_page=True)
        pp.locator("#tabs button").nth(5).click(); ve("mês a mês")
        pp.locator("#tabs button").nth(0).click(); pp.screenshot(path=f"{OUT}/lingua_{lg}_mes.png", full_page=True)
        ok(f"{lg}: categoria e meses na língua certa", pp.get_by_text(T["cat_comer"]).count() >= 1)
        ok(f"{lg}: nenhum ecrã passa dos 390 px", not largura, str(largura))
        ok(f"{lg}: nenhum texto PT esquecido nos 7 ecrãs", not sobras, "; ".join(sobras[:5]))
        cc.close()
    # mudar a língua no Plano (os dados e as chaves ficam iguais)
    cc, pp = contexto("pt-PT")
    pp.get_by_label("Nome 1").fill("Ana"); pp.get_by_label("Nome 2").fill("Bruno"); pp.get_by_role("button", name="Começar").click()
    pp.get_by_role("button", name="+ Registar").click(); pp.get_by_role("button", name="Comer fora").click(); pp.locator("#fValor").fill("30"); pp.get_by_role("button", name="Guardar").click()
    antes = pp.evaluate("[localStorage.getItem('nm2_cfg'), localStorage.getItem('nm2_dados')]")
    pp.get_by_role("tab", name="Plano").click(); pp.locator("#lingua").select_option("en")
    ok("mudar a língua no Plano → inglês na hora", pp.get_by_role("tab", name="Plan", exact=True).is_visible() and pp.evaluate("document.documentElement.lang") == "en-GB"
       and pp.title() == "Month 369" and pp.locator("#fab").inner_text() == "+ Add" and pp.evaluate("localStorage.getItem('nm2_lingua')") == "en")
    ok("mudar a língua não mexe nos dados guardados", pp.evaluate("[localStorage.getItem('nm2_cfg'), localStorage.getItem('nm2_dados')]") == antes)
    pp.get_by_role("tab", name="Month", exact=True).click()
    ok("registo antigo aparece com a categoria em inglês", pp.get_by_text("Eating out").count() >= 1 and pp.get_by_text("Comer fora").count() == 0)
    pp.reload()
    ok("a língua escolhida fica depois de recarregar", pp.get_by_role("tab", name="Shopping", exact=True).is_visible())
    pp.get_by_role("tab", name="Plan", exact=True).click(); pp.locator("#lingua").select_option("pt")
    ok("voltar a PT no Plano", pp.get_by_role("tab", name="Compras", exact=True).is_visible() and pp.evaluate("document.documentElement.lang") == "pt-PT")
    cc.close()
    cc, pp = contexto("en-GB")
    pp.get_by_label("Name 1").fill("Ana"); pp.locator("#lingua").select_option("de")
    ok("seletor no ecrã inicial muda a língua e guarda o que já foi escrito", pp.get_by_role("button", name="Los geht’s").is_visible() and pp.get_by_label("Name 1").input_value() == "Ana")
    cc.close()
    # mais de 3 desafios no mesmo mês (dois telemóveis da família ao mesmo tempo): contam os 3 escolhidos primeiro, os outros ficam de fora com aviso
    cc, pp = contexto("pt-PT")
    pp.get_by_label("Nome 1").fill("Ana"); pp.get_by_label("Nome 2").fill("Bruno"); pp.get_by_role("button", name="Começar").click()
    pp.evaluate("""() => { const d = JSON.parse(localStorage.getItem('nm2_dados')) || {movs: [], compras: [], tarefas: [], encomendas: [], desafios: [], mem: {compras: {}, notas: {}}}, m = new Date().toISOString().slice(0, 7);
      const ds = [["e", "semana", "12"], ["b", "comer", "09"], ["d", "poupar", "11"], ["a", "comer", "08"], ["c", "poupar", "10"]];
      d.desafios = ds.map(([id, tipo, h]) => ({ id: "dz" + id, tipo, mes: m, criado: m + "-01T" + h + ":00:00.000Z", por: "", alvo: tipo === "semana" ? 7 : tipo === "comer" ? 3 + id.charCodeAt(0) - 97 : 100 + id.charCodeAt(0) - 97 }));
      localStorage.setItem('nm2_dados', JSON.stringify(d)) }""")
    pp.reload(); pp.get_by_role("tab", name="Desafios").click()
    contam = pp.locator("section.card").first.locator(".desafio:not(.fora)")
    ok("5 desafios no mês: só 3 contam", contam.count() == 3, str(contam.count()))
    ok("contam os 3 escolhidos primeiro", "3 refeições" in contam.nth(0).inner_text() and "4 refeições" in contam.nth(1).inner_text() and "102" in contam.nth(2).inner_text(), " | ".join(contam.all_inner_texts()))
    ok("aviso com os 2 que ficam de fora", pp.locator("#dFora .desafio.fora").count() == 2 and pp.get_by_text("Contam só os 3 escolhidos primeiro").is_visible())
    ok("com 3 a contar não se pode escolher mais", pp.get_by_role("button", name="Aceitar").count() == 0)
    pp.locator("#dFora").get_by_role("button", name="Tirar o desafio").first.click()
    ok("tirar um dos de fora: fica 1 de fora e os 3 continuam", pp.locator("#dFora .desafio.fora").count() == 1 and contam.count() == 3 and len(pp.evaluate("JSON.parse(localStorage.getItem('nm2_dados')).desafios")) == 4)
    pp.locator(".desafio:not(.fora)").first.get_by_role("button", name="Tirar o desafio").click()
    ok("tirar um dos 3: o de fora passa a contar e o aviso sai", pp.locator("#dFora").count() == 0 and contam.count() == 3)
    pp.evaluate("""() => { const d = JSON.parse(localStorage.getItem('nm2_dados')), m = new Date().toISOString().slice(0, 7);
      d.desafios.push({ id: "dzf", tipo: "comer", mes: m, criado: m + "-01T13:00:00.000Z", por: "", alvo: 9 }); localStorage.setItem('nm2_dados', JSON.stringify(d)) }""")
    pp.reload(); pp.get_by_role("tab", name="O mês").click()
    ok("atalho no mês conta só os 3 (com 4 no mês)", pp.get_by_text("Em curso: 3").count() == 1, pp.locator(".atalho").inner_text().replace(chr(10), " "))
    cc.close()
    ok("sem erros na consola", not erros, "; ".join(erros[:3]))
    b.close()
print("\nFALHAS:", falhas or "nenhuma")
