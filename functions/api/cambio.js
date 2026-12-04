/* Mês 369 · câmbio do dia · Cloudflare Pages Function.
   GET /api/cambio → {base:"EUR", data:"AAAA-MM-DD", taxas:{CHF:0.92, BRL:6.16, …}, fontes:{CHF:"bce", AOA:"er", …}}
   (taxas = quanto vale 1 euro em cada moeda; a app divide duas taxas para passar de uma moeda a outra)
   Fontes: o Banco Central Europeu (pelo serviço Frankfurter) e, para as moedas que o BCE não publica, a ExchangeRate-API (open.er-api.com, pede o crédito «Rates By Exchange Rate API» na app).
   O pedido da app não leva nada da pessoa; quem fala com as fontes é este servidor, por isso elas nunca recebem o IP de quem usa a app.
   A resposta fica 6 h na cache da Cloudflare: as fontes só são chamadas umas poucas vezes por dia. */

// as mesmas moedas da app (experimentar/nossomes/index.html, MOEDAS); o teste confirma que batem certo
export const MOEDAS = ["EUR", "CHF", "BRL", "USD", "GBP", "AED", "AOA", "ARS", "AUD", "BOB", "CAD", "CLP", "CNY", "COP", "CVE", "CZK", "DKK", "DOP", "EGP", "GHS", "HKD", "HUF", "ILS", "INR", "JPY", "KES", "MAD", "MXN", "MZN", "NGN", "NOK", "NZD", "PEN", "PLN", "PYG", "RON", "SEK", "SGD", "TND", "TRY", "UAH", "UYU", "XAF", "XOF", "ZAR"];
const SEIS_HORAS = 6 * 3600;
const FONTES = [
  ["bce", "https://api.frankfurter.dev/v1/latest"],
  ["er", "https://open.er-api.com/v6/latest/EUR"],
];

function json(dados, estado, segundos) {
  return new Response(JSON.stringify(dados), {
    status: estado,
    headers: {
      "content-type": "application/json; charset=utf-8",
      "cache-control": "public, max-age=" + segundos,
      "content-security-policy": "default-src 'none'; frame-ancestors 'none'",
      "x-content-type-options": "nosniff",
    },
  });
}

async function pede(url) {
  try {
    const r = await fetch(url, { headers: { accept: "application/json" }, signal: AbortSignal.timeout(8000) });
    if (!r.ok) return null;
    const j = await r.json();
    return j && typeof j === "object" && j.rates && typeof j.rates === "object" ? j : null;
  } catch {
    return null;
  }
}

// junta as fontes: o BCE manda; a segunda fonte só preenche as moedas que faltam
export function junta(respostas) {
  const taxas = { EUR: 1 }, fontes = { EUR: "bce" };
  let data = "";
  respostas.forEach((j, i) => {
    if (!j) return;
    const nome = FONTES[i][0];
    if (!data) {
      if (nome === "bce" && /^\d{4}-\d{2}-\d{2}$/.test(String(j.date))) data = j.date;
      if (nome === "er" && j.time_last_update_unix) {
        try { const d = new Date(j.time_last_update_unix * 1000).toISOString().slice(0, 10); if (/^\d{4}-\d{2}-\d{2}$/.test(d)) data = d; } catch {}
      }
    }
    for (const m of MOEDAS) {
      const v = +j.rates[m];
      if (!(m in taxas) && isFinite(v) && v > 0 && v < 1e7) { taxas[m] = v; fontes[m] = nome; }
    }
  });
  return Object.keys(taxas).length > 1 && data ? { base: "EUR", data, taxas, fontes } : null;
}

export async function onRequestGet({ request }) {
  const chave = new Request(new URL("/api/cambio", request.url).toString());
  const cache = caches.default;
  const guardada = await cache.match(chave);
  if (guardada) return guardada;
  const resultado = junta(await Promise.all(FONTES.map(([, url]) => pede(url))));
  // sem fontes: a falha também fica 10 min em cache, para não chamar as fontes a cada pedido
  const resposta = resultado ? json(resultado, 200, SEIS_HORAS) : json({ erro: "sem_cambio" }, 503, 600);
  await cache.put(chave, resposta.clone());
  return resposta;
}
