/* Loja 369 · relatório dos gostos para o numeros369: GET /api/gostos/relatorio?chave=…
   Dá os totais de TODOS os produtos (também os abaixo de 10). A chave é o secret CHAVE_RELATORIO do Cloudflare;
   não está escrita em lado nenhum do código. */
import { json, lerTotais, sha256, MINIMO_PUBLICO } from "../gostos.js";

export async function onRequestGet({ request, env }) {
  const chave = new URL(request.url).searchParams.get("chave") || "";
  // compara os resumos SHA-256 (mesmo tamanho), para a comparação não dar pistas pelo tempo
  const certa = env.CHAVE_RELATORIO && chave && (await sha256(chave)) === (await sha256(env.CHAVE_RELATORIO));
  if (!certa) return json({ ok: false, erro: "chave" }, 401);
  if (!env.GOSTOS) return json({ ok: false, erro: "sem_kv" }, 503);
  return json({ ok: true, gerado: new Date().toISOString(), minimo_publico: MINIMO_PUBLICO, totais: await lerTotais(env.GOSTOS, false) });
}
