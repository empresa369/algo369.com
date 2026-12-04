/* Família369 · Cloudflare Pages Function, com a base D1 «DB» (tabelas em familia369/schema.sql).
   POST /api/familia/<fid>/criar          {token_hash}  → regista a família (uma vez)
   POST /api/familia/<fid>/mudancas       {blobs: [...]} → guarda blobs cifrados, devolve a última seq
   GET  /api/familia/<fid>/mudancas?desde=N              → blobs com seq > N (até 500 de cada vez)
   DELETE /api/familia/<fid>                             → apaga a família e todas as mudanças (com o token)
   GET  /api/familia/estado                              → {servidor: true}; no GitHub Pages responde o ficheiro
                                                           estático api/familia/estado ({servidor: false})
   <fid> = SHA-256 (hex) do familiaId. Pedidos de mudanças levam «Authorization: Bearer <token>»;
   o servidor compara o SHA-256 do token com o guardado.
   O servidor nunca vê os dados: só recebe blobs cifrados nos aparelhos. Não escreve logs com conteúdo
   (não há console.log em lado nenhum deste ficheiro).
   Criar famílias tem limite por IP e por hora. O IP nunca é guardado: só um SHA-256 do IP + hora + um sal
   aleatório dessa hora, que é apagado ao fim de 2 horas (depois disso o código já não volta a dar o IP). */

const LIMITE_CRIAR_HORA = 10;             // famílias novas por IP e por hora (muda-se com a variável LIMITE_CRIAR_HORA)
const LIMITE_BLOB = 64 * 1024;            // caracteres por blob (base64url, por isso = bytes)
const LIMITE_POR_PEDIDO = 500;            // blobs por pedido (enviar e receber)
const LIMITE_FAMILIA = 50 * 1024 * 1024;  // bytes guardados por família
const LIMITE_CORPO = LIMITE_POR_PEDIDO * (LIMITE_BLOB + 8) + 1024; // corpo máximo de um POST
const HEX64 = /^[0-9a-f]{64}$/;
const BASE64URL = /^[A-Za-z0-9_-]+$/;

// CORS só para o nosso site e para testes no próprio PC
function origemPermitida(origem) {
  let u;
  try { u = new URL(origem); } catch { return false; }
  const h = u.hostname;
  if (h === "algo369.com" || h === "www.algo369.com") return u.protocol === "https:";
  return h === "localhost" || h === "127.0.0.1";
}

function respostaJson(dados, estado, origem) {
  // o _headers do Pages não chega às Functions: os cabeçalhos de segurança vão aqui
  const h = { "content-type": "application/json; charset=utf-8", "cache-control": "no-store", "vary": "Origin",
    "x-content-type-options": "nosniff", "content-security-policy": "default-src 'none'; frame-ancestors 'none'",
    "referrer-policy": "no-referrer", "cross-origin-resource-policy": "same-site" };
  if (origem && origemPermitida(origem)) h["access-control-allow-origin"] = origem;
  return new Response(JSON.stringify(dados), { status: estado, headers: h });
}

async function sha256Hex(texto) {
  const d = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(texto));
  return [...new Uint8Array(d)].map((b) => b.toString(16).padStart(2, "0")).join("");
}

// comparação em tempo constante (não deixa adivinhar o hash letra a letra pelo tempo de resposta)
function iguais(a, b) {
  if (typeof a !== "string" || typeof b !== "string" || a.length !== b.length) return false;
  let r = 0;
  for (let i = 0; i < a.length; i++) r |= a.charCodeAt(i) ^ b.charCodeAt(i);
  return r === 0;
}

// lê o corpo JSON com limite de tamanho; devolve {erro} ou {dados}
async function lerJson(request, limite) {
  const tipo = (request.headers.get("content-type") || "").toLowerCase();
  if (!tipo.startsWith("application/json")) return { erro: "so_json", estado: 415 };
  const tam = parseInt(request.headers.get("content-length") || "0", 10);
  if (tam > limite) return { erro: "grande_demais", estado: 413 };
  const texto = await request.text();
  if (texto.length > limite) return { erro: "grande_demais", estado: 413 };
  try { return { dados: JSON.parse(texto) }; } catch { return { erro: "json_invalido", estado: 400 }; }
}

// confirma o token do pedido; devolve a linha da família ou null
async function autorizar(request, db, fid) {
  const cab = request.headers.get("authorization") || "";
  const m = /^Bearer ([A-Za-z0-9_-]{20,200})$/.exec(cab);
  if (!m) return null;
  const fam = await db.prepare("SELECT fid, token_hash, bytes FROM familias WHERE fid = ?").bind(fid).first();
  if (!fam) return null;
  return iguais(await sha256Hex(m[1]), fam.token_hash) ? fam : null;
}

// conta quantas famílias este IP criou nesta hora; devolve true se ainda pode criar
async function dentroDoLimite(request, db, limite) {
  const ip = request.headers.get("CF-Connecting-IP") || "sem-ip";
  const agora = Date.now(), hora = Math.floor(agora / 3600000);
  // sal aleatório desta hora (o primeiro pedido da hora cria-o; os sais com mais de 2 horas apagam-se)
  await db.prepare("INSERT OR IGNORE INTO sais (hora, sal) VALUES (?, ?)").bind(hora, crypto.randomUUID()).run();
  const linha = await db.prepare("SELECT sal FROM sais WHERE hora = ?").bind(hora).first();
  const chave = await sha256Hex(ip + "|" + hora + "|" + linha.sal);
  const conta = await db.prepare(
    "INSERT INTO limites (chave, n, expira) VALUES (?, 1, ?) ON CONFLICT(chave) DO UPDATE SET n = n + 1 RETURNING n")
    .bind(chave, (hora + 1) * 3600000).first();
  await db.batch([
    db.prepare("DELETE FROM limites WHERE expira < ?").bind(agora),
    db.prepare("DELETE FROM sais WHERE hora < ?").bind(hora - 1),
  ]);
  return conta.n <= limite;
}

async function criar(request, env, fid, origem) {
  const db = env.DB;
  // criar só a partir do nosso site (ou do próprio endereço, p. ex. pré-visualização do Pages)
  const doProprio = origem && new URL(request.url).origin === origem;
  if (!origem || !(origemPermitida(origem) || doProprio)) return respostaJson({ ok: false, erro: "origem" }, 403, origem);
  const r = await lerJson(request, 1024);
  if (r.erro) return respostaJson({ ok: false, erro: r.erro }, r.estado, origem);
  const th = r.dados && r.dados.token_hash;
  if (typeof th !== "string" || !HEX64.test(th)) return respostaJson({ ok: false, erro: "token_hash" }, 400, origem);
  const limite = parseInt(env.LIMITE_CRIAR_HORA || "", 10) || LIMITE_CRIAR_HORA;
  if (!(await dentroDoLimite(request, db, limite))) return respostaJson({ ok: false, erro: "limite" }, 429, origem);
  const res = await db.prepare("INSERT OR IGNORE INTO familias (fid, token_hash, bytes, criada) VALUES (?, ?, 0, ?)")
    .bind(fid, th, Date.now()).run();
  if (!res.meta || res.meta.changes !== 1) {
    // já existe: repetir o mesmo pedido (p. ex. depois de uma falha de rede) não é erro
    const fam = await db.prepare("SELECT token_hash FROM familias WHERE fid = ?").bind(fid).first();
    if (fam && iguais(fam.token_hash, th)) return respostaJson({ ok: true }, 200, origem);
    return respostaJson({ ok: false, erro: "ja_existe" }, 409, origem);
  }
  return respostaJson({ ok: true }, 201, origem);
}

async function guardarMudancas(request, db, fid, origem) {
  const fam = await autorizar(request, db, fid);
  if (!fam) return respostaJson({ ok: false, erro: "nao_autorizado" }, 401, origem);
  const r = await lerJson(request, LIMITE_CORPO);
  if (r.erro) return respostaJson({ ok: false, erro: r.erro }, r.estado, origem);
  const blobs = r.dados && r.dados.blobs;
  if (!Array.isArray(blobs) || blobs.length === 0) return respostaJson({ ok: false, erro: "blobs" }, 400, origem);
  if (blobs.length > LIMITE_POR_PEDIDO) return respostaJson({ ok: false, erro: "demasiados" }, 413, origem);
  let total = 0;
  for (const b of blobs) {
    if (typeof b !== "string" || !b.length || !BASE64URL.test(b)) return respostaJson({ ok: false, erro: "blob_invalido" }, 400, origem);
    if (b.length > LIMITE_BLOB) return respostaJson({ ok: false, erro: "blob_grande_demais" }, 413, origem);
    total += b.length;
  }
  // reserva o espaço de forma atómica: só soma se não passar dos 50 MB
  const reserva = await db.prepare("UPDATE familias SET bytes = bytes + ? WHERE fid = ? AND bytes + ? <= ?")
    .bind(total, fid, total, LIMITE_FAMILIA).run();
  if (!reserva.meta || reserva.meta.changes !== 1) return respostaJson({ ok: false, erro: "familia_cheia" }, 413, origem);
  // poucas consultas por pedido (o D1 limita as consultas por invocação): cada INSERT leva um
  // grupo de blobs como uma lista JSON de até ~1,5 MB (o D1 aceita valores até 2 MB)
  const grupos = [];
  let grupo = [], tamGrupo = 0;
  for (const b of blobs) {
    if (grupo.length && tamGrupo + b.length > 1500000) { grupos.push(grupo); grupo = []; tamGrupo = 0; }
    grupo.push(b); tamGrupo += b.length + 3;
  }
  grupos.push(grupo);
  const agora = Date.now();
  const ins = db.prepare("INSERT INTO mudancas (fid, blob, criada) SELECT ?1, value, ?2 FROM json_each(?3) ORDER BY key");
  let resultados;
  try {
    // o batch é uma transação: ou ficam todos, ou nenhum
    resultados = await db.batch(grupos.map((g) => ins.bind(fid, agora, JSON.stringify(g))));
  } catch {
    await db.prepare("UPDATE familias SET bytes = MAX(0, bytes - ?) WHERE fid = ?").bind(total, fid).run();
    return respostaJson({ ok: false, erro: "falha_gravar" }, 500, origem);
  }
  const ultima = resultados[resultados.length - 1].meta.last_row_id;
  return respostaJson({ ok: true, seq: ultima, guardados: blobs.length }, 200, origem);
}

async function lerMudancas(request, db, fid, origem) {
  const fam = await autorizar(request, db, fid);
  if (!fam) return respostaJson({ ok: false, erro: "nao_autorizado" }, 401, origem);
  const desde = parseInt(new URL(request.url).searchParams.get("desde") || "0", 10);
  if (!Number.isSafeInteger(desde) || desde < 0) return respostaJson({ ok: false, erro: "desde" }, 400, origem);
  const { results } = await db.prepare("SELECT seq, blob FROM mudancas WHERE fid = ? AND seq > ? ORDER BY seq LIMIT ?")
    .bind(fid, desde, LIMITE_POR_PEDIDO + 1).all();
  const mais = results.length > LIMITE_POR_PEDIDO;
  return respostaJson({ ok: true, mudancas: results.slice(0, LIMITE_POR_PEDIDO), mais }, 200, origem);
}

// apaga tudo o que o servidor tem desta família (usado ao renovar a chave); só com o token
async function apagarFamilia(request, db, fid, origem) {
  const fam = await autorizar(request, db, fid);
  if (!fam) return respostaJson({ ok: false, erro: "nao_autorizado" }, 401, origem);
  await db.batch([
    db.prepare("DELETE FROM mudancas WHERE fid = ?").bind(fid),
    db.prepare("DELETE FROM familias WHERE fid = ?").bind(fid),
  ]);
  return respostaJson({ ok: true }, 200, origem);
}

export async function onRequest({ request, env, params }) {
  const origem = request.headers.get("Origin");
  if (request.method === "OPTIONS") {
    if (!origem || !origemPermitida(origem)) return new Response(null, { status: 403 });
    return new Response(null, {
      status: 204,
      headers: {
        "access-control-allow-origin": origem,
        "access-control-allow-methods": "GET, POST, DELETE, OPTIONS",
        "access-control-allow-headers": "authorization, content-type",
        "access-control-max-age": "86400",
        "vary": "Origin",
      },
    });
  }
  if (!env.DB) return respostaJson({ ok: false, erro: "sem_base" }, 503, origem);
  const rota = Array.isArray(params.rota) ? params.rota : [];
  if (rota.length === 1 && rota[0] === "estado") return respostaJson({ ok: true, servidor: true }, 200, origem);
  const [fid, acao] = rota;
  if (rota.length < 1 || rota.length > 2 || !HEX64.test(fid || "")) return respostaJson({ ok: false, erro: "rota" }, 404, origem);
  try {
    if (rota.length === 1 && request.method === "DELETE") return await apagarFamilia(request, env.DB, fid, origem);
    if (acao === "criar" && request.method === "POST") return await criar(request, env, fid, origem);
    if (acao === "mudancas" && request.method === "POST") return await guardarMudancas(request, env.DB, fid, origem);
    if (acao === "mudancas" && request.method === "GET") return await lerMudancas(request, env.DB, fid, origem);
  } catch {
    // sem detalhes no log nem na resposta: nada do pedido é registado
    return respostaJson({ ok: false, erro: "interno" }, 500, origem);
  }
  return respostaJson({ ok: false, erro: "metodo" }, 405, origem);
}
