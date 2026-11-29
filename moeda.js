/* Preços da loja na moeda de quem visita (Algo369).
   Os produtos estão em CHF no Gumroad. No pagamento, o Gumroad soma o imposto do país do comprador
   (IVA, GST…) e, em muitos países, cobra na moeda local ao câmbio do dia. Aqui só mostramos uma
   estimativa desse total, para ninguém ser surpreendido no checkout.
   - Dados (câmbio do BCE com a data e tabela fuso horário -> país): moeda-dados.js, gerado por
     _ferramentas/atualizar_dados_moeda.py.
   - País: pelo fuso horário e pela língua do aparelho (não sai nada do browser, não se guarda nada).
     Se o Cloudflare estiver a mandar o cabeçalho X-Pais (ver o script), usa-se esse, que vem do IP.
   - Impostos: medidos no checkout do Gumroad a 29/11/2026. «iva» = taxa normal (Pacote 3·6·9),
     «ivr» = taxa dos produtos marcados no Gumroad como e-publicação (Livro de Colorir; na página,
     data-iva="r"). Nos países não medidos mostra-se o preço sem impostos, e diz-se isso.
   - Moeda: a do país, se o Gumroad cobrar nela e o BCE publicar o câmbio; senão USD (o Gumroad
     cobra em USD nesses países). Sem país conhecido: CHF, o preço do Gumroad. */
(function () {
  var D = window.ALGO369_DADOS || null;
  var EUR = D ? D.eur : { CHF: 0.9157, BRL: 6.0246, USD: 1.0957, GBP: 0.83504 };   // BCE 27/11/2026, de reserva
  function porCHF(m) { return m === "EUR" ? 1 / EUR.CHF : (EUR[m] ? EUR[m] / EUR.CHF : null); }

  var IMPOSTO = {
    CH: [0.081, 0.026], LI: [0.081, 0.026], PT: [0.23, 0.06], DE: [0.19, 0.07], AT: [0.20, 0.10],
    FR: [0.20, 0.055], IT: [0.22, 0.04], ES: [0.21, 0.04], BR: [0, 0], GB: [0.20, 0], IN: [0.18, 0.18],
    JP: [0.10, 0.10], AU: [0.10, 0.10], NL: [0.21, 0.09], BE: [0.21, 0.06], IE: [0.23, 0], PL: [0.23, 0.05], SE: [0.25, 0.06]
  };
  var MOEDA = {};
  (function (t) { for (var m in t) { var ps = t[m].split(" "); for (var i = 0; i < ps.length; i++) MOEDA[ps[i]] = m; } })({
    EUR: "AT BE CY DE EE ES FI FR GR HR IE IT LT LU LV MT NL PT SI SK AD MC SM VA ME XK GP MQ GF RE YT BL MF PM",
    CHF: "CH LI", GBP: "GB IM JE GG", USD: "US PR EC SV PA GU VI AS MP TL", JPY: "JP", INR: "IN", AUD: "AU",
    CAD: "CA", HKD: "HK", SGD: "SG", NZD: "NZ", BRL: "BR", ZAR: "ZA", ILS: "IL", PHP: "PH", PLN: "PL", CZK: "CZ",
    SEK: "SE", NOK: "NO", DKK: "DK FO GL", MXN: "MX", KRW: "KR", TRY: "TR", RON: "RO", THB: "TH", MYR: "MY", IDR: "ID"
  });
  function moedaDe(p) { var m = MOEDA[p] || "USD"; return (m === "EUR" || m === "CHF" || porCHF(m)) ? m : "USD"; }

  /* No Windows, vários países partilham o mesmo fuso e o Chrome escolhe a cidade pela região do
     Windows; se a região não tiver cidade nesse fuso, cai na cidade «por defeito» (um PC na Suíça com
     a região de outro país pode dizer «Europe/Berlin»). Nestes fusos o país só conta se a língua do
     aparelho o confirmar. */
  var FUSOS_DEFEITO = ["Europe/Berlin", "Europe/Paris", "Europe/Budapest", "Europe/Warsaw", "Europe/London",
    "Europe/Kiev", "Europe/Kyiv", "Europe/Bucharest", "Europe/Istanbul", "Europe/Moscow"];
  var EUROPA_CENTRAL = "DE AT FR IT ES NL BE LU CH LI PL CZ SK HU SI HR DK SE NO MT MC AD SM VA RS BA ME MK AL".split(" ");

  var T = {
    pt: { loc: "pt-PT", CHF: "Preços em francos suíços", EUR: "Preços aproximados em euros", BRL: "Preços aproximados em reais",
      aprox: "Preços aproximados em {m}", com: "IVA incluído", sem: "sem IVA (o Gumroad soma-o no pagamento)", zero: "sem impostos no pagamento",
      talvez: "sem impostos (o Gumroad acrescenta-os no pagamento, se houver)", cambio: "câmbio do BCE de {d}",
      p: { CH: "Suíça", PT: "Portugal", DE: "Alemanha", AT: "Áustria", FR: "França", IT: "Itália", ES: "Espanha", BR: "Brasil" } },
    br: { loc: "pt-BR", CHF: "Preços em francos suíços", EUR: "Preços aproximados em euros", BRL: "Preços aproximados em reais",
      aprox: "Preços aproximados em {m}", com: "imposto (IVA) incluído", sem: "sem impostos (o Gumroad soma no pagamento, se houver)", zero: "sem impostos no pagamento",
      talvez: "sem impostos (o Gumroad adiciona no pagamento, se houver)", cambio: "câmbio do BCE de {d}", iof: "o banco do cartão pode cobrar IOF",
      p: { CH: "Suíça", PT: "Portugal", DE: "Alemanha", AT: "Áustria", FR: "França", IT: "Itália", ES: "Espanha", BR: "Brasil" } },
    de: { loc: "de-CH", locE: "de-DE", CHF: "Preise in Schweizer Franken", EUR: "Ungefähre Preise in Euro", BRL: "Ungefähre Preise in Real",
      aprox: "Ungefähre Preise in {m}", com: "inkl. MWST", sem: "ohne MWST (Gumroad rechnet sie beim Bezahlen dazu)", zero: "ohne Steuern beim Bezahlen",
      talvez: "ohne Steuern (Gumroad rechnet sie beim Bezahlen dazu, falls welche anfallen)", cambio: "EZB-Kurs vom {d}",
      p: { CH: "Schweiz", PT: "Portugal", DE: "Deutschland", AT: "Österreich", FR: "Frankreich", IT: "Italien", ES: "Spanien", BR: "Brasilien" } },
    fr: { loc: "fr-CH", locE: "fr-FR", CHF: "Prix en francs suisses", EUR: "Prix approximatifs en euros", BRL: "Prix approximatifs en reais",
      aprox: "Prix approximatifs en {m}", com: "TVA incluse", sem: "hors TVA (Gumroad l’ajoute au paiement)", zero: "sans taxe ajoutée au paiement",
      talvez: "hors taxes (Gumroad les ajoute lors du paiement, le cas échéant)", cambio: "cours de la BCE du {d}",
      p: { CH: "Suisse", PT: "Portugal", DE: "Allemagne", AT: "Autriche", FR: "France", IT: "Italie", ES: "Espagne", BR: "Brésil" } },
    en: { loc: "en-GB", CHF: "Prices in Swiss francs", EUR: "Approximate prices in euros", BRL: "Approximate prices in reais",
      aprox: "Approximate prices in {m}", com: "VAT included", sem: "excluding VAT/sales tax (Gumroad adds it at checkout)", zero: "no tax added at checkout",
      talvez: "excluding taxes (Gumroad adds any that apply at checkout)", cambio: "ECB rate as of {d}",
      p: { CH: "Switzerland", PT: "Portugal", DE: "Germany", AT: "Austria", FR: "France", IT: "Italy", ES: "Spain", BR: "Brazil" } },
    it: { loc: "it-CH", locE: "it-IT", CHF: "Prezzi in franchi svizzeri", EUR: "Prezzi indicativi in euro", BRL: "Prezzi indicativi in real",
      aprox: "Prezzi indicativi in {m}", com: "IVA inclusa", sem: "IVA esclusa (Gumroad la aggiunge al pagamento)", zero: "nessuna imposta aggiunta al pagamento",
      talvez: "imposte escluse (Gumroad le aggiunge al pagamento, se dovute)", cambio: "cambio BCE del {d}",
      p: { CH: "Svizzera", PT: "Portogallo", DE: "Germania", AT: "Austria", FR: "Francia", IT: "Italia", ES: "Spagna", BR: "Brasile" } },
    es: { loc: "es-ES", CHF: "Precios en francos suizos", EUR: "Precios aproximados en euros", BRL: "Precios aproximados en reales",
      aprox: "Precios aproximados en {m}", com: "IVA incluido", sem: "sin IVA (Gumroad lo suma al pagar)", zero: "sin impuestos al pagar",
      talvez: "sin impuestos (Gumroad los suma al pagar, si corresponde)", cambio: "tipo de cambio del BCE del {d}",
      p: { CH: "Suiza", PT: "Portugal", DE: "Alemania", AT: "Austria", FR: "Francia", IT: "Italia", ES: "España", BR: "Brasil" } }
  };
  /* o imposto chama-se GST na Índia e na Austrália e «consumption tax» no Japão: nesses países
     diz-se «imposto incluído» de forma genérica */
  var COM_GEN = { pt: "imposto incluído", br: "imposto incluído", de: "inkl. Steuern", fr: "taxes incluses",
    en: "tax included", it: "imposte incluse", es: "impuestos incluidos" };

  var lang = (document.documentElement.lang || "pt").toLowerCase();
  var paginaBR = lang === "pt-br";
  var chave = paginaBR ? "br" : lang.slice(0, 2);
  var t = T[chave] || T.pt;

  function paisDoAparelho() {
    try {
      var fz = Intl.DateTimeFormat().resolvedOptions().timeZone || "";
      var ls = (navigator.languages && navigator.languages.length) ? navigator.languages : [navigator.language || ""];
      var regioes = [];
      for (var k = 0; k < ls.length; k++) {
        var r = String(ls[k] || "").split("-")[1];
        if (r && r.length === 2) regioes.push(r.toUpperCase());
      }
      if (fz === "Europe/Zurich" || fz === "Europe/Vaduz" || regioes.indexOf("CH") > -1 || regioes.indexOf("LI") > -1) return "CH";
      var pf = D && D.fusos ? (D.fusos[fz] || null) : null;
      if (FUSOS_DEFEITO.indexOf(fz) > -1) {
        if (pf && regioes.indexOf(pf) > -1) return pf;
        if (EUROPA_CENTRAL.indexOf(pf) > -1) {
          for (var q = 0; q < regioes.length; q++) if (EUROPA_CENTRAL.indexOf(regioes[q]) > -1) return regioes[q];
          return null;
        }
        return regioes.length ? null : pf;
      }
      return pf;
    } catch (e) { return null; }
  }

  var precos = document.querySelectorAll(".m[data-chf]:not([data-desde])");
  var linha = document.querySelector("[data-moeda-txt]");
  var grupo = document.querySelector(".moedas");
  if (!precos.length) return;
  for (var i = 0; i < precos.length; i++) precos[i].setAttribute("data-o", precos[i].innerHTML);

  var pais = paisDoAparelho();

  function fmt(v, moeda) {
    if (moeda === "CHF") {
      var locCHF = /^(de|fr|it)/.test(t.loc) ? "de-CH" : t.loc, c = Math.round(v * 100) % 100 ? 2 : 0;
      return "CHF " + new Intl.NumberFormat(locCHF, { minimumFractionDigits: c, maximumFractionDigits: c }).format(v) + (!c && locCHF === "de-CH" ? ".–" : "");
    }
    return "≈ " + new Intl.NumberFormat(t.locE || t.loc, { style: "currency", currency: moeda, minimumFractionDigits: 0, maximumFractionDigits: 0 }).format(v);
  }
  /* parte = [preço CHF, total medido na Suíça, "r" (imposto reduzido) ou "s"] */
  function valor(parte, moeda) {
    var chf = parseFloat(parte[0]), P = pais ? IMPOSTO[pais] : null;
    var taxa = P ? (parte[2] === "r" ? P[1] : P[0]) : 0;
    /* na Suíça, o total medido no checkout (o Gumroad arredonda o IVA de forma irregular) */
    var total = (pais === "CH" && parte[1]) ? parseFloat(parte[1]) : chf + Math.round(chf * taxa * 100) / 100;
    if (moeda === "CHF") return Math.round(total * 100) / 100;
    return Math.round(total * porCHF(moeda));
  }
  function nomePais(p) {
    if (t.p[p]) return t.p[p];
    try { return new Intl.DisplayNames([t.loc], { type: "region" }).of(p); } catch (e) { return p; }
  }
  function mostrar(moeda) {
    var P = pais ? IMPOSTO[pais] : null;
    for (var i = 0; i < precos.length; i++) {
      var el = precos[i];
      var partes = el.hasAttribute("data-partes")
        ? el.getAttribute("data-partes").split(",")
        : [el.getAttribute("data-chf") + ":" + (el.getAttribute("data-ch") || "") + ":" + (el.getAttribute("data-iva") || "s")];
      var v = 0;
      for (var q = 0; q < partes.length; q++) v += valor(partes[q].split(":"), moeda);
      el.setAttribute("data-v", v);
      if (moeda === "CHF" && !(P && P[0])) el.innerHTML = el.getAttribute("data-o");
      else el.textContent = fmt(v, moeda);
    }
    /* «desde …»: o mais barato dos preços mostrados nessa parte da loja */
    var ds = document.querySelectorAll("[data-desde]");
    for (var d = 0; d < ds.length; d++) {
      var cat = document.getElementById(ds[d].getAttribute("data-desde")), min = null;
      if (!cat) continue;
      var ps = cat.querySelectorAll(".preco > .m");
      for (var k = 0; k < ps.length; k++) if (!min || parseFloat(ps[k].getAttribute("data-v")) < parseFloat(min.getAttribute("data-v"))) min = ps[k];
      if (min) ds[d].innerHTML = min.innerHTML;
    }
    if (linha) {
      var imp;
      if (!pais) imp = t.sem;
      else if (!P) imp = nomePais(pais) + (chave === "fr" ? " : " : ": ") + t.talvez;
      else imp = (P[0] ? (IMPOSTO[pais] && /^(IN|AU|JP)$/.test(pais) ? COM_GEN[chave] : t.com) : t.zero) + " (" + nomePais(pais) + ")";
      var txt = (t[moeda] || t.aprox.replace("{m}", moeda)) + " · " + imp;
      if (moeda !== "CHF" && D) {
        var dt = new Date(D.data + "T12:00:00Z");
        txt += " · " + t.cambio.replace("{d}", new Intl.DateTimeFormat(t.locE || t.loc, { day: "numeric", month: "numeric", year: "numeric" }).format(dt));
      }
      if (moeda === "BRL" && t.iof) txt += " · " + t.iof;
      linha.textContent = txt;
    }
    if (grupo) {
      var bs = grupo.querySelectorAll("button");
      for (var j = 0; j < bs.length; j++) bs[j].setAttribute("aria-pressed", bs[j].getAttribute("data-m") === moeda ? "true" : "false");
    }
  }
  /* botões: CHF, EUR e a moeda do país (ou BRL na página brasileira) */
  function botoes() {
    if (!grupo) return;
    var local = pais ? moedaDe(pais) : null, querer = ["CHF", "EUR"];
    if (paginaBR) querer.push("BRL");
    if (local && querer.indexOf(local) < 0) querer.push(local);
    var bs = grupo.querySelectorAll("button");
    for (var j = 0; j < bs.length; j++) if (querer.indexOf(bs[j].getAttribute("data-m")) < 0) grupo.removeChild(bs[j]);
    for (var k = 0; k < querer.length; k++) {
      if (!grupo.querySelector('[data-m="' + querer[k] + '"]')) {
        var b = document.createElement("button"); b.type = "button"; b.setAttribute("data-m", querer[k]); b.textContent = querer[k];
        grupo.appendChild(b);
      }
    }
    grupo.hidden = false;
  }
  if (grupo) grupo.addEventListener("click", function (ev) {
    var b = ev.target.closest ? ev.target.closest("button[data-m]") : null;
    if (b) mostrar(b.getAttribute("data-m"));
  });
  botoes();
  mostrar(pais ? moedaDe(pais) : "CHF");

  /* País pelo IP, se o Cloudflare o mandar (cabeçalho X-Pais; só com D.cf ligado no script) */
  if (D && D.cf && window.fetch) {
    fetch(location.pathname, { method: "HEAD", cache: "no-store", credentials: "omit" }).then(function (r) {
      var p = (r.headers.get("x-pais") || "").toUpperCase();
      if (/^[A-Z]{2}$/.test(p) && p !== "XX" && p !== "T1" && p !== pais) { pais = p; botoes(); mostrar(moedaDe(p)); }
    }).catch(function () {});
  }
})();
