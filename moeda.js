/* Preços da loja na moeda de quem visita (Algo369).
   Os produtos estão em CHF no Gumroad. No pagamento, o Gumroad soma o IVA do país do comprador
   e, em muitos países, cobra na moeda local ao câmbio do dia. Aqui só mostramos uma estimativa
   desse total, para ninguém ser surpreendido no checkout.
   - O país vem do fuso horário do aparelho (não sai nada do browser, não se guarda nada).
   - IVA: taxas medidas no checkout do Gumroad a 29/11/2026. «iva» é a taxa normal (medida com o
     Pacote 3·6·9) e «ivr» a reduzida dos produtos marcados no Gumroad como e-publicação (medida com
     o Livro de Colorir). Na página, esses produtos têm data-iva="r" no preço.
     Só estão aqui os países medidos; nos outros mostra-se o preço em CHF sem IVA.
   - Câmbio: taxas de referência do BCE de 27/11/2026 (1 EUR = 0,9157 CHF = 6,0246 BRL).
     Atualizar EUR_POR_CHF e BRL_POR_CHF de vez em quando. */
(function () {
  var EUR_POR_CHF = 1 / 0.9157;        // 1,0921
  var BRL_POR_CHF = 6.0246 / 0.9157;   // 6,5792
  var PAISES = {
    CH: { m: "CHF", iva: 0.081, ivr: 0.026 }, PT: { m: "EUR", iva: 0.23, ivr: 0.06 },
    DE: { m: "EUR", iva: 0.19, ivr: 0.07 }, AT: { m: "EUR", iva: 0.20, ivr: 0.10 },
    FR: { m: "EUR", iva: 0.20, ivr: 0.055 }, IT: { m: "EUR", iva: 0.22, ivr: 0.04 },
    ES: { m: "EUR", iva: 0.21, ivr: 0.04 }, BR: { m: "BRL", iva: 0, ivr: 0 }
  };
  /* No Windows, o fuso da Europa Central é o mesmo para Berlim, Berna, Roma, Viena, Paris e Madrid:
     o Chrome escolhe a cidade pela região do Windows (um PC na Suíça com a região de outro país
     pode dizer «Europe/Berlin»). Por isso, nestes fusos o país só conta se a língua do aparelho o confirmar
     (de-DE, fr-FR, it-IT, es-ES, de-AT). Lisboa e o Brasil têm fusos próprios e chegam sozinhos. */
  var FUSOS_CENTRO = ["Europe/Berlin", "Europe/Vienna", "Europe/Paris", "Europe/Rome", "Europe/Madrid",
    "Europe/Zurich", "Europe/Vaduz", "Europe/Busingen", "Europe/Brussels", "Europe/Amsterdam",
    "Europe/Luxembourg", "Europe/Monaco", "Europe/Andorra", "Europe/San_Marino", "Europe/Vatican"];
  var REGIOES_CENTRO = { DE: "DE", AT: "AT", FR: "FR", IT: "IT", ES: "ES" };
  var FUSOS_BR = ["Sao_Paulo", "Fortaleza", "Recife", "Bahia", "Belem", "Manaus", "Cuiaba", "Campo_Grande",
    "Porto_Velho", "Boa_Vista", "Rio_Branco", "Araguaina", "Maceio", "Santarem", "Noronha", "Eirunepe"];

  var T = {
    pt: { loc: "pt-PT", CHF: "Preços em francos suíços", EUR: "Preços aproximados em euros", BRL: "Preços aproximados em reais",
      com: "IVA incluído", sem: "sem IVA (o Gumroad soma-o no pagamento)", zero: "sem impostos no pagamento",
      p: { CH: "Suíça", PT: "Portugal", DE: "Alemanha", AT: "Áustria", FR: "França", IT: "Itália", ES: "Espanha", BR: "Brasil" } },
    br: { loc: "pt-BR", CHF: "Preços em francos suíços", EUR: "Preços aproximados em euros", BRL: "Preços aproximados em reais",
      com: "imposto (IVA) incluído", sem: "sem impostos (o Gumroad soma no pagamento, se houver)", zero: "sem impostos no pagamento", iof: "o banco do cartão pode cobrar IOF",
      p: { CH: "Suíça", PT: "Portugal", DE: "Alemanha", AT: "Áustria", FR: "França", IT: "Itália", ES: "Espanha", BR: "Brasil" } },
    de: { loc: "de-CH", locE: "de-DE", CHF: "Preise in Schweizer Franken", EUR: "Ungefähre Preise in Euro", BRL: "Ungefähre Preise in Real",
      com: "inkl. MWST", sem: "ohne MWST (Gumroad rechnet sie beim Bezahlen dazu)", zero: "ohne Steuern beim Bezahlen",
      p: { CH: "Schweiz", PT: "Portugal", DE: "Deutschland", AT: "Österreich", FR: "Frankreich", IT: "Italien", ES: "Spanien", BR: "Brasilien" } },
    fr: { loc: "fr-CH", locE: "fr-FR", CHF: "Prix en francs suisses", EUR: "Prix approximatifs en euros", BRL: "Prix approximatifs en reais",
      com: "TVA incluse", sem: "hors TVA (Gumroad l’ajoute au paiement)", zero: "sans taxe ajoutée au paiement",
      p: { CH: "Suisse", PT: "Portugal", DE: "Allemagne", AT: "Autriche", FR: "France", IT: "Italie", ES: "Espagne", BR: "Brésil" } },
    en: { loc: "en-GB", CHF: "Prices in Swiss francs", EUR: "Approximate prices in euros", BRL: "Approximate prices in reais",
      com: "VAT included", sem: "excluding VAT/sales tax (Gumroad adds it at checkout)", zero: "no tax added at checkout",
      p: { CH: "Switzerland", PT: "Portugal", DE: "Germany", AT: "Austria", FR: "France", IT: "Italy", ES: "Spain", BR: "Brazil" } },
    it: { loc: "it-CH", locE: "it-IT", CHF: "Prezzi in franchi svizzeri", EUR: "Prezzi indicativi in euro", BRL: "Prezzi indicativi in real",
      com: "IVA inclusa", sem: "IVA esclusa (Gumroad la aggiunge al pagamento)", zero: "nessuna imposta aggiunta al pagamento",
      p: { CH: "Svizzera", PT: "Portogallo", DE: "Germania", AT: "Austria", FR: "Francia", IT: "Italia", ES: "Spagna", BR: "Brasile" } },
    es: { loc: "es-ES", CHF: "Precios en francos suizos", EUR: "Precios aproximados en euros", BRL: "Precios aproximados en reales",
      com: "IVA incluido", sem: "sin IVA (Gumroad lo suma al pagar)", zero: "sin impuestos al pagar",
      p: { CH: "Suiza", PT: "Portugal", DE: "Alemania", AT: "Austria", FR: "Francia", IT: "Italia", ES: "España", BR: "Brasil" } }
  };

  var lang = (document.documentElement.lang || "pt").toLowerCase();
  var paginaBR = lang === "pt-br";
  var t = T[paginaBR ? "br" : lang.slice(0, 2)] || T.pt;

  var pais = null;
  try {
    var fz = Intl.DateTimeFormat().resolvedOptions().timeZone || "";
    var ls = (navigator.languages && navigator.languages.length) ? navigator.languages : [navigator.language || ""];
    var regioes = [];
    for (var k = 0; k < ls.length; k++) {
      var r = String(ls[k] || "").split("-")[1];
      if (r && r.length === 2) regioes.push(r.toUpperCase());
    }
    if (fz === "Europe/Zurich" || regioes.indexOf("CH") > -1 || regioes.indexOf("LI") > -1) pais = "CH";
    else if (fz === "Europe/Lisbon") pais = "PT";
    else if (fz.indexOf("America/") === 0 && FUSOS_BR.indexOf(fz.slice(8)) > -1) pais = "BR";
    else if (FUSOS_CENTRO.indexOf(fz) > -1) {
      for (var q = 0; q < regioes.length && !pais; q++) pais = REGIOES_CENTRO[regioes[q]] || null;
    }
  } catch (e) {}

  var precos = document.querySelectorAll(".m[data-chf]:not([data-desde])");
  var linha = document.querySelector("[data-moeda-txt]");
  var grupo = document.querySelector(".moedas");
  if (!precos.length) return;
  for (var i = 0; i < precos.length; i++) precos[i].setAttribute("data-o", precos[i].innerHTML);

  function fmt(v, moeda) {
    if (moeda === "CHF") {
      var locCHF = /^(de|fr|it)/.test(t.loc) ? "de-CH" : t.loc, c = Math.round(v * 100) % 100 ? 2 : 0;
      /* nas páginas suíças (de/fr/it) um valor redondo escreve-se «CHF 6.–», como no resto da página */
      return "CHF " + new Intl.NumberFormat(locCHF, { minimumFractionDigits: c, maximumFractionDigits: c }).format(v) + (!c && locCHF === "de-CH" ? ".–" : "");
    }
    return "≈ " + new Intl.NumberFormat(t.locE || t.loc, { style: "currency", currency: moeda, minimumFractionDigits: 0, maximumFractionDigits: 0 }).format(v);
  }
  /* parte = [preço CHF, total medido na Suíça, "r" (IVA reduzido) ou "s"] */
  function valor(parte, moeda) {
    var chf = parseFloat(parte[0]), P = pais ? PAISES[pais] : null;
    var taxa = P ? (parte[2] === "r" ? P.ivr : P.iva) : 0;
    var total = (pais === "CH") ? parseFloat(parte[1]) : chf + Math.round(chf * taxa * 100) / 100;
    if (moeda === "CHF") return Math.round(total * 100) / 100;
    return Math.round(total * (moeda === "EUR" ? EUR_POR_CHF : BRL_POR_CHF));
  }
  function mostrar(moeda) {
    var P = pais ? PAISES[pais] : null;
    for (var i = 0; i < precos.length; i++) {
      var el = precos[i], chf = parseFloat(el.getAttribute("data-chf"));
      var taxa = P ? (el.getAttribute("data-iva") === "r" ? P.ivr : P.iva) : 0;
      /* «em separado»: soma das peças, cada uma calculada e arredondada como aparece no site */
      if (el.hasAttribute("data-partes")) {
        var ps = el.getAttribute("data-partes").split(","), soma = 0;
        for (var q = 0; q < ps.length; q++) soma += valor(ps[q].split(":"), moeda);
        el.setAttribute("data-v", soma);
        if (moeda === "CHF" && !P) el.innerHTML = el.getAttribute("data-o"); else el.textContent = fmt(soma, moeda);
        continue;
      }
      /* Na Suíça usa-se o total medido no checkout (data-ch), porque o Gumroad arredonda o IVA de forma
         irregular (CHF 5 → 0,41; CHF 15 → 1,21). Nos outros casos, preço + IVA arredondado ao cêntimo. */
      var total = (pais === "CH" && el.hasAttribute("data-ch")) ? parseFloat(el.getAttribute("data-ch"))
        : chf + Math.round(chf * taxa * 100) / 100, v;
      if (moeda === "CHF") v = total;
      else v = Math.round(total * (moeda === "EUR" ? EUR_POR_CHF : BRL_POR_CHF));
      el.setAttribute("data-v", v);
      if (moeda === "CHF" && !taxa) el.innerHTML = el.getAttribute("data-o");
      else el.textContent = fmt(v, moeda);
    }
    /* «desde …» de cada categoria: o mais barato dos preços mostrados nessa categoria */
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
      if (!P) imp = t.sem;
      else imp = (P.iva ? t.com : t.zero) + " (" + t.p[pais] + ")";
      if (moeda === "BRL" && t.iof) imp += " · " + t.iof;
      linha.textContent = t[moeda] + " · " + imp;
    }
    if (grupo) {
      var bs = grupo.querySelectorAll("button");
      for (var j = 0; j < bs.length; j++) bs[j].setAttribute("aria-pressed", bs[j].getAttribute("data-m") === moeda ? "true" : "false");
    }
  }

  var inicial = pais ? PAISES[pais].m : "CHF";
  if (grupo) {
    if (!(paginaBR || pais === "BR")) { var bb = grupo.querySelector('[data-m="BRL"]'); if (bb) bb.parentNode.removeChild(bb); }
    grupo.hidden = false;
    grupo.addEventListener("click", function (ev) {
      var b = ev.target.closest ? ev.target.closest("button[data-m]") : null;
      if (b) mostrar(b.getAttribute("data-m"));
    });
  }
  mostrar(inicial);
})();
