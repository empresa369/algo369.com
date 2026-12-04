/* Família369 · sincronização cifrada ponta a ponta para as apps da Algo369 (primeiro: Mês 369).
   Sem dependências; usa a Web Crypto do navegador. Fica disponível como window.Familia369.

   Ideia em poucas linhas:
   - O código da família (48 bytes ao acaso) = familiaId (16 bytes) + segredo (32 bytes = 256 bits).
     Só existe nos aparelhos da família e no link de convite, DEPOIS do «#» (o «#» nunca vai ao servidor).
   - Do segredo saem, com HKDF-SHA-256: a chave AES-GCM que cifra os dados e o token de acesso.
   - O servidor só conhece: SHA-256(familiaId), SHA-256(token) e blobs cifrados. Não consegue ler nada.
   - Cada registo {id, col, upd, del?, dados} é cifrado sozinho, com IV aleatório.
   - Conflitos: ganha o «upd» mais recente (milissegundos); um apagamento (del: true) também é uma mudança.
   - Sem rede: as mudanças ficam numa fila no aparelho e seguem quando a ligação voltar.

   Uso na app (exemplo):
     await Familia369.criar("experimentar/nossomes/")      → link de convite
     await Familia369.juntar(linkOuCodigo, aplicar)          → entra e recebe o que já existe
     await Familia369.enviar([{id, col, upd, del, dados}])   → {enviados, pendentes, erro?}
     await Familia369.receber(aplicar)                       → lista de registos que ganharam
     Familia369.codigoRecuperacao()                          → texto para copiar/imprimir (Promise)
     await Familia369.disponivel()                           → o servidor existe? (true / false / null sem rede)
     await Familia369.renovar(registosTodos)                 → chave nova quando alguém sai; devolve o link novo
     await Familia369.apagarFamilia()                        → apaga a família no servidor e sai
     Familia369.sair()
   «aplicar(lista)» (opcional) é chamada com os registos vencedores ANTES de a biblioteca dar a receção
   por concluída: se a app falhar a gravar (lançar erro), a mesma receção repete-se da próxima vez. */
(function () {
  "use strict";

  const enc = new TextEncoder();
  const dec = new TextDecoder();
  const VERSAO_BLOB = 1;              // 1.º byte de cada blob, para podermos mudar o formato no futuro
  const LIMITE_BLOB = 64 * 1024;      // igual ao do servidor
  const LOTE = 500;                   // blobs por pedido, igual ao do servidor
  const PREFIXO = "familia369:";      // chave no localStorage: familia369:<caminho da app>
  // o convite aponta para o algo369.com; numa pré-visualização do Cloudflare Pages (*.algo369.pages.dev) aponta para ela,
  // para a família de teste ficar toda no mesmo sítio (e na mesma base de dados)
  const SITE = location.protocol === "https:" && /(^|\.)algo369\.pages\.dev$/.test(location.hostname) ? location.origin + "/" : "https://algo369.com/";
  const B32 = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"; // Crockford: sem I, L, O, U (não se confundem a ler)

  const F = {};
  // endereço da API (no algo369.com é o próprio site); pode mudar-se antes de usar
  F.api = "/api/familia";
  // caminho da app no site, p. ex. «experimentar/nossomes/»; por omissão, o da página aberta
  F.app = normalizarApp(location.pathname);

  /* ---------- utilitários ---------- */

  function erro(codigo, mensagem, estado) {
    const e = new Error(mensagem || codigo);
    e.codigo = codigo;
    if (estado) e.estado = estado;
    return e;
  }

  function normalizarApp(caminho) {
    return String(caminho || "").replace(/^\/+/, "").replace(/index\.html?$/i, "");
  }

  function b64url(bytes) {
    let s = "";
    for (let i = 0; i < bytes.length; i++) s += String.fromCharCode(bytes[i]);
    return btoa(s).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
  }

  function deB64url(texto) {
    let t = texto.replace(/-/g, "+").replace(/_/g, "/");
    while (t.length % 4) t += "=";
    const s = atob(t);
    const u = new Uint8Array(s.length);
    for (let i = 0; i < s.length; i++) u[i] = s.charCodeAt(i);
    return u;
  }

  function paraBase32(bytes) {
    let bits = 0, valor = 0, out = "";
    for (const b of bytes) {
      valor = (valor << 8) | b; bits += 8;
      while (bits >= 5) { out += B32[(valor >>> (bits - 5)) & 31]; bits -= 5; }
      valor &= (1 << bits) - 1;
    }
    if (bits > 0) out += B32[(valor << (5 - bits)) & 31];
    return out;
  }

  function deBase32(texto) {
    const t = texto.toUpperCase().replace(/O/g, "0").replace(/[IL]/g, "1");
    let bits = 0, valor = 0;
    const out = [];
    for (const c of t) {
      const v = B32.indexOf(c);
      if (v < 0) return null;
      valor = (valor << 5) | v; bits += 5;
      if (bits >= 8) { out.push((valor >>> (bits - 8)) & 255); bits -= 8; }
      valor &= (1 << bits) - 1;
    }
    return new Uint8Array(out);
  }

  async function sha256(bytes) {
    return new Uint8Array(await crypto.subtle.digest("SHA-256", bytes));
  }

  function hex(bytes) {
    return [...bytes].map((b) => b.toString(16).padStart(2, "0")).join("");
  }

  // impressão digital curta e igual em todos os aparelhos (FNV-1a de 32 bits), só para desempatar conflitos
  function fnv(texto) {
    let h = 0x811c9dc5;
    for (let i = 0; i < texto.length; i++) { h ^= texto.charCodeAt(i); h = Math.imul(h, 0x01000193) >>> 0; }
    return h.toString(16).padStart(8, "0");
  }

  /* ---------- estado guardado no aparelho ---------- */
  // {v, codigo, seq, registada, versoes: {chave: {u, h}}, pendentes: {chave: registo}}
  // «versoes» guarda só a versão conhecida de cada registo (não duplica os dados da app).

  function chaveLocal() { return PREFIXO + F.app; }

  function lerEstado() {
    try {
      const v = localStorage.getItem(chaveLocal());
      return v ? JSON.parse(v) : null;
    } catch (e) { return null; }
  }

  function gravarEstado(e) {
    try { localStorage.setItem(chaveLocal(), JSON.stringify(e)); }
    catch (x) { throw erro("sem_espaco", "Este navegador não está a deixar guardar (modo privado ou espaço cheio?)."); }
  }

  function exigirEstado() {
    const e = lerEstado();
    if (!e) throw erro("sem_familia", "Este aparelho ainda não está numa família.");
    return e;
  }

  function chaveRegisto(r) { return r.col + "\n" + r.id; }

  function versao(r) {
    return { u: r.upd, h: fnv(JSON.stringify([r.del ? 1 : 0, r.dados === undefined ? null : r.dados])) };
  }

  // a é mais nova do que b? (mesmo «upd»: desempata a impressão digital, para todos decidirem igual)
  function maisNova(a, b) {
    if (!b) return true;
    if (a.u !== b.u) return a.u > b.u;
    return a.h > b.h;
  }

  /* ---------- chaves ---------- */

  const derivadas = new Map(); // codigo → Promise<{chave, token, fid}>

  function derivar(codigo) {
    if (!derivadas.has(codigo)) {
      derivadas.set(codigo, (async () => {
        const bruto = deB64url(codigo);
        const familiaId = bruto.slice(0, 16), segredo = bruto.slice(16, 48);
        const base = await crypto.subtle.importKey("raw", segredo, "HKDF", false, ["deriveKey", "deriveBits"]);
        const chave = await crypto.subtle.deriveKey(
          { name: "HKDF", hash: "SHA-256", salt: familiaId, info: enc.encode("familia369 cifra v1") },
          base, { name: "AES-GCM", length: 256 }, false, ["encrypt", "decrypt"]);
        const bitsToken = await crypto.subtle.deriveBits(
          { name: "HKDF", hash: "SHA-256", salt: familiaId, info: enc.encode("familia369 token v1") }, base, 256);
        const token = b64url(new Uint8Array(bitsToken));
        const fid = hex(await sha256(familiaId));
        return { chave, token, fid, aad: enc.encode("familia369|" + fid) };
      })());
    }
    return derivadas.get(codigo);
  }

  async function cifrar(d, registo) {
    const iv = crypto.getRandomValues(new Uint8Array(12));
    const ct = new Uint8Array(await crypto.subtle.encrypt(
      { name: "AES-GCM", iv, additionalData: d.aad }, d.chave, enc.encode(JSON.stringify(registo))));
    const out = new Uint8Array(1 + 12 + ct.length);
    out[0] = VERSAO_BLOB; out.set(iv, 1); out.set(ct, 13);
    return b64url(out);
  }

  async function decifrar(d, blob) {
    const b = deB64url(blob);
    if (b[0] !== VERSAO_BLOB || b.length < 13 + 16) throw erro("blob_invalido");
    const claro = await crypto.subtle.decrypt(
      { name: "AES-GCM", iv: b.slice(1, 13), additionalData: d.aad }, d.chave, b.slice(13));
    const r = JSON.parse(dec.decode(claro));
    if (!r || typeof r.id !== "string" || typeof r.col !== "string" || typeof r.upd !== "number") throw erro("blob_invalido");
    return r;
  }

  /* ---------- servidor ---------- */

  const semRede = () => typeof navigator !== "undefined" && navigator.onLine === false;

  async function pedido(metodo, caminho, corpo, token) {
    // o navegador já sabe que não há rede: nem tenta (poupa bateria e erros na consola)
    if (semRede()) throw erro("sem_rede", "Sem ligação ao servidor. Fica guardado e segue quando houver internet.");
    const h = {};
    if (token) h.authorization = "Bearer " + token;
    if (corpo !== undefined) h["content-type"] = "application/json";
    let r;
    try {
      r = await fetch(F.api + caminho, {
        method: metodo, headers: h, cache: "no-store", credentials: "omit",
        body: corpo === undefined ? undefined : JSON.stringify(corpo),
      });
    } catch (x) {
      throw erro("sem_rede", "Sem ligação ao servidor. Fica guardado e segue quando houver internet.");
    }
    let dados = null;
    try { dados = await r.json(); } catch (x) { /* resposta sem JSON */ }
    if (r.status === 401) throw erro("nao_autorizado", "O servidor não reconheceu esta família.", 401);
    if (!r.ok) throw erro((dados && dados.erro) || "http_" + r.status, "O servidor recusou o pedido.", r.status);
    return dados;
  }

  async function registar(e, d) {
    const th = hex(await sha256(enc.encode(d.token)));
    await pedido("POST", "/" + d.fid + "/criar", { token_hash: th });
  }

  /* ---------- envio (com fila para quando não há rede) ---------- */

  async function despachar() {
    let e = lerEstado();
    if (!e) return { enviados: 0, pendentes: 0 };
    const codigo = e.codigo;
    const d = await derivar(codigo);
    let enviados = 0;
    const contar = () => { const x = lerEstado(); return x && x.codigo === codigo ? Object.keys(x.pendentes).length : 0; };
    try {
      if (!e.registada) {
        await registar(e, d);
        e = lerEstado();
        if (!e || e.codigo !== codigo) return { enviados: 0, pendentes: 0 };
        e.registada = true;
        gravarEstado(e);
      }
      for (;;) {
        e = lerEstado();
        if (!e || e.codigo !== codigo) break;
        const chaves = Object.keys(e.pendentes).slice(0, LOTE);
        if (!chaves.length) break;
        const regs = chaves.map((k) => e.pendentes[k]);
        const blobs = await Promise.all(regs.map((r) => cifrar(d, r)));
        await pedido("POST", "/" + d.fid + "/mudancas", { blobs }, d.token);
        // relê: entretanto a app pode ter mudado um destes registos (esse fica na fila)
        e = lerEstado();
        if (!e || e.codigo !== codigo) break;
        chaves.forEach((k, i) => {
          const p = e.pendentes[k];
          if (p) { const a = versao(p), b = versao(regs[i]); if (a.u === b.u && a.h === b.h) delete e.pendentes[k]; }
        });
        gravarEstado(e);
        enviados += chaves.length;
      }
      return { enviados, pendentes: contar() };
    } catch (x) {
      return { enviados, pendentes: contar(), erro: x.codigo || "erro" };
    }
  }

  // um envio de cada vez; quem chega a meio espera e faz o seu a seguir (assim nada fica esquecido)
  let emCurso = null;
  F.enviarPendentes = async function () {
    while (emCurso) { try { await emCurso; } catch (x) { /* o seguinte tenta de novo */ } }
    emCurso = despachar();
    try { return await emCurso; } finally { emCurso = null; }
  };

  // valida e normaliza {id, col, upd (ms), del?, dados}; lança erro antes de mexer em alguma coisa
  function preparar(registos) {
    const lista = Array.isArray(registos) ? registos : [registos];
    return lista.map((r) => {
      if (!r || typeof r.id !== "string" || !r.id || typeof r.col !== "string" || !r.col || typeof r.upd !== "number" || !isFinite(r.upd))
        throw erro("registo_invalido", "Cada registo precisa de id e col (texto) e upd (número, em milissegundos).");
      const limpo = { id: r.id, col: r.col, upd: r.upd, del: !!r.del, dados: r.del ? null : (r.dados === undefined ? null : r.dados) };
      // tamanho do blob depois de cifrado: base64url(1 + 12 + texto + 16)
      const tam = Math.ceil((29 + enc.encode(JSON.stringify(limpo)).length) * 4 / 3);
      if (tam > LIMITE_BLOB) throw erro("grande_demais", "Este registo é grande demais para sincronizar (máximo 64 KB).");
      return limpo;
    });
  }

  function porNaFila(e, limpos) {
    for (const r of limpos) {
      const k = chaveRegisto(r), v = versao(r);
      if (maisNova(v, e.versoes[k])) { e.versoes[k] = v; e.pendentes[k] = r; }
    }
  }

  // registos: um ou uma lista de {id, col, upd (ms), del?, dados}
  // opcoes.soFila: só guarda na fila (já fica no aparelho); o envio fica para F.enviarPendentes() / F.receber()
  F.enviar = async function (registos, opcoes) {
    const limpos = preparar(registos);
    const e = exigirEstado();
    porNaFila(e, limpos);
    gravarEstado(e);
    if (opcoes && opcoes.soFila) return { enviados: 0, pendentes: Object.keys(e.pendentes).length };
    return F.enviarPendentes();
  };

  /* ---------- receção ---------- */

  F.receber = async function (aplicar) {
    await F.enviarPendentes(); // primeiro o que estava na fila (sem rede segue e falha no pedido abaixo)
    const inicio = exigirEstado();
    const codigo = inicio.codigo;
    const d = await derivar(codigo);
    // junta todas as páginas em memória; só grava depois de a app aplicar
    let seq = inicio.seq;
    const novas = [];
    for (;;) {
      const resp = await pedido("GET", "/" + d.fid + "/mudancas?desde=" + seq, undefined, d.token);
      for (const m of resp.mudancas) {
        seq = Math.max(seq, m.seq);
        try { novas.push(await decifrar(d, m.blob)); } catch (x) { /* blob que não é desta família ou estragado: ignora */ }
      }
      if (!resp.mais) break;
    }
    const e = lerEstado();
    if (!e || e.codigo !== codigo) return [];
    const vencedores = new Map();
    for (const r of novas) {
      const k = chaveRegisto(r), v = versao(r);
      if (maisNova(v, e.versoes[k])) {
        e.versoes[k] = v;
        vencedores.set(k, r);
        delete e.pendentes[k]; // a versão da fila perdeu: já não vale a pena enviá-la
      }
    }
    const lista = [...vencedores.values()];
    if (aplicar && lista.length) await aplicar(lista);
    e.seq = Math.max(e.seq, seq);
    gravarEstado(e);
    return lista;
  };

  /* ---------- criar, juntar, sair ---------- */

  F.criar = async function (app) {
    if (app !== undefined) F.app = normalizarApp(app);
    if (lerEstado()) throw erro("ja_em_familia", "Este aparelho já está numa família nesta app. Saia primeiro.");
    const bruto = crypto.getRandomValues(new Uint8Array(48)); // familiaId (16) + segredo (32)
    gravarEstado({ v: 1, codigo: b64url(bruto), seq: 0, registada: false, versoes: {}, pendentes: {} });
    // regista no servidor; sem rede, fica para o próximo envio; se o servidor recusar (p. ex. limite por hora), desfaz
    const r = await F.enviarPendentes();
    if (r.erro && r.erro !== "sem_rede") { F.sair(); throw erro(r.erro, "O servidor recusou criar a família.", 0); }
    return F.link();
  };

  // aceita o link de convite, o código base64url ou o código de recuperação (com ou sem traços)
  function lerCodigo(entrada) {
    let t = String(entrada || "").trim();
    let app = null;
    const i = t.indexOf("familia=");
    if (i >= 0) {
      try { const u = new URL(t); app = normalizarApp(u.pathname); } catch (x) { /* só o hash */ }
      t = t.slice(i + 8).split("&")[0];
      try { t = decodeURIComponent(t); } catch (x) { /* fica como está */ }
    }
    if (/^[A-Za-z0-9_-]{64}$/.test(t)) return { bruto: deB64url(t), app };
    const limpo = t.replace(/[\s-]/g, "");
    if (limpo.length === 80) {
      const b = deBase32(limpo);
      if (b && b.length === 50) return { bruto: b.slice(0, 48), app, soma: b.slice(48) };
    }
    throw erro("codigo_invalido", "Este código não está completo. Confirme letra a letra.");
  }

  F.juntar = async function (codigoOuLink, aplicar) {
    const { bruto, app, soma } = lerCodigo(codigoOuLink);
    if (soma) {
      const s = await sha256(bruto);
      if (s[0] !== soma[0] || s[1] !== soma[1]) throw erro("codigo_invalido", "O código tem uma letra trocada. Confirme letra a letra.");
    }
    if (app) F.app = app;
    const codigo = b64url(bruto);
    const atual = lerEstado();
    if (atual && atual.codigo !== codigo) throw erro("ja_em_familia", "Este aparelho já está noutra família nesta app. Saia primeiro.");
    if (!atual) gravarEstado({ v: 1, codigo, seq: 0, registada: true, versoes: {}, pendentes: {} });
    try {
      return await F.receber(aplicar);
    } catch (x) {
      if (x.codigo === "nao_autorizado" && !atual) {
        F.sair();
        throw erro("codigo_errado", "Código errado, ou a família ainda não chegou ao servidor (o aparelho que a criou tem de se ligar à internet).");
      }
      if (x.codigo === "sem_rede") return []; // fica na família; recebe quando houver rede
      throw x;
    }
  };

  // o servidor desta app existe? true = sim; false = não (p. ex. GitHub Pages); null = sem rede (não se sabe)
  F.disponivel = async function () {
    if (semRede()) return null;
    try {
      const r = await fetch(F.api + "/estado", { cache: "no-store", credentials: "omit" });
      if (!r.ok) return false;
      const j = await r.json();
      return !!(j && j.servidor === true);
    } catch (x) {
      return semRede() ? null : false;
    }
  };

  // apaga a família no servidor (todas as caixas) e sai neste aparelho; os dados da app ficam
  F.apagarFamilia = async function () {
    const e = exigirEstado();
    const d = await derivar(e.codigo);
    await pedido("DELETE", "/" + d.fid, undefined, d.token);
    F.sair();
  };

  // chave nova quando alguém sai: família nova com código novo, reenvia tudo cifrado com a chave nova
  // e apaga a família antiga do servidor. Devolve {link, antigaApagada}. Precisa de internet.
  // registos = o estado atual completo da app ({id, col, upd, del?, dados}).
  F.renovar = async function (registos) {
    const limpos = preparar(registos);
    const velho = exigirEstado();
    const bruto = crypto.getRandomValues(new Uint8Array(48));
    const novo = { v: 1, codigo: b64url(bruto), seq: 0, registada: false, versoes: {}, pendentes: {} };
    porNaFila(novo, limpos);
    gravarEstado(novo);
    const r = await F.enviarPendentes();
    if (r.erro || r.pendentes) {
      // não chegou tudo ao servidor: volta à família antiga, para ninguém ficar com metade
      gravarEstado(velho);
      throw erro(r.erro || "incompleto", "A renovação não chegou ao servidor. Nada mudou; tente outra vez com internet.");
    }
    let antigaApagada = true;
    try {
      const dv = await derivar(velho.codigo);
      await pedido("DELETE", "/" + dv.fid, undefined, dv.token);
    } catch (x) { antigaApagada = false; }
    return { link: F.link(), antigaApagada };
  };

  F.sair = function () {
    try { localStorage.removeItem(chaveLocal()); } catch (x) { /* nada a fazer */ }
  };

  /* ---------- mostrar ---------- */

  F.link = function () {
    const e = exigirEstado();
    return SITE + F.app + "#familia=" + e.codigo;
  };

  // código de recuperação: 80 letras/números em 16 grupos de 5 (os últimos 2 bytes conferem erros de escrita)
  F.codigoRecuperacao = function () {
    return (async () => {
      const bruto = deB64url(exigirEstado().codigo);
      const s = await sha256(bruto);
      const tudo = new Uint8Array(50);
      tudo.set(bruto, 0); tudo[48] = s[0]; tudo[49] = s[1];
      return paraBase32(tudo).match(/.{5}/g).join("-");
    })();
  };

  F.estado = function () {
    const e = lerEstado();
    if (!e) return { ligada: false, app: F.app, pendentes: 0, seq: 0 };
    return { ligada: true, app: F.app, pendentes: Object.keys(e.pendentes).length, seq: e.seq, registada: !!e.registada };
  };

  // quando a internet volta, envia o que ficou na fila
  window.addEventListener("online", () => { if (lerEstado()) F.enviarPendentes(); });

  window.Familia369 = F;
})();
