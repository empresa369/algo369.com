/* Loja 369 · gostos (❤️) · Cloudflare Pages Function, com o KV «GOSTOS».
   GET  /api/gostos  → {produto: total}, só dos produtos com 10 ou mais gostos (os outros não se mostram ao público)
   POST /api/gostos  → {produto, acao: "mais" | "menos"} soma ou tira 1
   Sem cookies nem dados pessoais. Contra abusos:
   - só aceita pedidos feitos pela própria loja (Origin = algo369.com ou o *.pages.dev do projeto);
   - por IP, produto e dia: 1 gosto (ou 1 «menos») e, no máximo, desfazê-lo uma vez.
     Para isso guarda-se durante 24 h só um código: SHA-256 do IP + sal do dia + produto.
     O sal é aleatório, fica no KV 2 dias e depois desaparece: o código não volta a dar o IP. O IP nunca é guardado.
   Chaves no KV: «t:<produto>» = total · «r:<código>» = o que esse IP já fez hoje · «sal:<dia>» = sal do dia. */

// ids dos cartões de loja/index.html (o id do cartão ou o valor de data-card); o teste confirma que batem certo
export const PRODUTOS = new Set([
  // os nossos produtos e as apps
  "pacote", "mentalidade", "arranque", "rastreador", "kitfoco", "diario", "corpo", "academia",
  "memorias", "combinado", "colorir", "cartazes", "segunda-opiniao", "bussola", "linguas",
  // escolhas de outras marcas (afiliados)
  "levoit-core-mini", "bedsure-manta", "bodum-pavina", "avental-kami", "tabua-oliveira", "moinho-cole-mason",
  "oura-ring-5", "philips-lumea", "pipoqueira-rosenstein", "simbye-esim",
  "dobble", "uno", "qwirkle", "ligretto",
  "time-timer", "leuchtturm-a5", "lamy-safari", "ohropax", "post-it-cubo",
  "sustee", "compo-cactos", "regador-emsa",
]);
export const MINIMO_PUBLICO = 10;
const DIA = 86400;

export function json(dados, estado = 200, extra = {}) {
  return new Response(JSON.stringify(dados), {
    status: estado,
    // «X-Gostos: 1» diz à loja que o servidor existe (no GitHub Pages esta resposta não aparece)
    headers: { "content-type": "application/json; charset=utf-8", "cache-control": "no-store", "x-gostos": "1", ...extra },
  });
}

export async function sha256(texto) {
  const d = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(texto));
  return [...new Uint8Array(d)].map((b) => b.toString(16).padStart(2, "0")).join("");
}

export async function lerTotais(kv, soPublicos) {
  const ids = [...PRODUTOS];
  const valores = await Promise.all(ids.map((id) => kv.get("t:" + id)));
  const totais = {};
  ids.forEach((id, i) => {
    const n = parseInt(valores[i] || "0", 10) || 0;
    if (!soPublicos || n >= MINIMO_PUBLICO) totais[id] = n;
  });
  return totais;
}

// a página e a API no mesmo endereço, e esse endereço é o nosso (localhost só existe no teste local com o wrangler)
function origemValida(request) {
  let o;
  try { o = new URL(request.headers.get("Origin") || ""); } catch { return false; }
  if (o.origin !== new URL(request.url).origin) return false;
  const h = o.hostname;
  return h === "algo369.com" || h === "www.algo369.com" || h.endsWith(".pages.dev") || h === "localhost" || h === "127.0.0.1";
}

async function salDoDia(kv, dia) {
  let sal = await kv.get("sal:" + dia);
  if (!sal) {
    sal = crypto.randomUUID();
    await kv.put("sal:" + dia, sal, { expirationTtl: 2 * DIA });
  }
  return sal;
}

export async function onRequestGet({ env }) {
  // sem KV ligado, a loja fica só com os favoritos locais (resposta sem «X-Gostos»)
  if (!env.GOSTOS) return new Response("{}", { headers: { "content-type": "application/json; charset=utf-8" } });
  return json(await lerTotais(env.GOSTOS, true), 200, { "cache-control": "public, max-age=60" });
}

export async function onRequestPost({ request, env }) {
  if (!env.GOSTOS) return json({ ok: false, erro: "sem_kv" }, 503);
  if (!origemValida(request)) return json({ ok: false, erro: "origem" }, 403);
  const ip = request.headers.get("CF-Connecting-IP");
  if (!ip) return json({ ok: false, erro: "sem_ip" }, 400);
  let pedido;
  try {
    const texto = await request.text();
    if (texto.length > 200) throw new Error("grande");
    pedido = JSON.parse(texto);
  } catch { return json({ ok: false, erro: "pedido" }, 400); }
  const produto = pedido && pedido.produto, acao = pedido && pedido.acao;
  if (typeof produto !== "string" || !PRODUTOS.has(produto)) return json({ ok: false, erro: "produto" }, 400);
  if (acao !== "mais" && acao !== "menos") return json({ ok: false, erro: "acao" }, 400);

  const kv = env.GOSTOS, dia = new Date().toISOString().slice(0, 10);
  const marca = "r:" + (await sha256(ip + "|" + (await salDoDia(kv, dia)) + "|" + produto));
  const antes = await kv.get(marca);
  // hoje ainda nada: aceita; hoje fez o contrário: aceita (é desfazer) e fecha o dia; o resto: recusa
  if (antes && antes !== (acao === "mais" ? "menos" : "mais")) return json({ ok: false, erro: "limite" }, 429);

  const n = parseInt((await kv.get("t:" + produto)) || "0", 10) || 0;
  await kv.put("t:" + produto, String(Math.max(0, n + (acao === "mais" ? 1 : -1))));
  await kv.put(marca, antes ? "fechado" : acao, { expirationTtl: DIA });
  return json({ ok: true });
}
