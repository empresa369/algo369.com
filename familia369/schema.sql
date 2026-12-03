-- Família369 · base D1 (binding «DB»)
-- Aplicar uma vez: npx wrangler d1 execute familia369 --remote --file=familia369/schema.sql
-- O servidor só guarda o que não revela nada: códigos SHA-256 e blobs cifrados no aparelho.

-- Uma linha por família.
--   fid        = SHA-256 (hex) do familiaId; o familiaId verdadeiro nunca sai dos aparelhos
--   token_hash = SHA-256 (hex) do token de acesso; o token verdadeiro só existe nos aparelhos
--   bytes      = total guardado (para o limite de 50 MB por família)
CREATE TABLE IF NOT EXISTS familias (
  fid        TEXT PRIMARY KEY,
  token_hash TEXT NOT NULL,
  bytes      INTEGER NOT NULL DEFAULT 0,
  criada     INTEGER NOT NULL
);

-- Uma linha por mudança enviada. «blob» é base64url(versão + IV + texto cifrado AES-GCM):
-- o id, a coleção, a data e os dados do registo estão todos lá dentro, cifrados.
-- «seq» é a ordem de chegada; cada aparelho pede «tudo o que veio depois da seq N».
CREATE TABLE IF NOT EXISTS mudancas (
  seq    INTEGER PRIMARY KEY AUTOINCREMENT,
  fid    TEXT NOT NULL REFERENCES familias(fid),
  blob   TEXT NOT NULL,
  criada INTEGER NOT NULL
);

CREATE INDEX IF NOT EXISTS mudancas_fid_seq ON mudancas (fid, seq);

-- Limite de famílias novas por IP e por hora. O IP NUNCA é guardado:
--   chave = SHA-256(IP + hora + sal da hora); a linha expira no fim da hora.
CREATE TABLE IF NOT EXISTS limites (
  chave  TEXT PRIMARY KEY,
  n      INTEGER NOT NULL,
  expira INTEGER NOT NULL
);

-- Um sal aleatório por hora; apaga-se ao fim de 2 horas, e então as chaves antigas já não voltam a dar o IP.
CREATE TABLE IF NOT EXISTS sais (
  hora INTEGER PRIMARY KEY,
  sal  TEXT NOT NULL
);
