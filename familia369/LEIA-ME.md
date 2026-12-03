# Família369 — partilhar os dados de uma app em família, sem o servidor ver nada

Primeira app a usar: **Mês 369** (`experimentar/nossomes/`). Ainda **não está ligada** à app nem no ar.

## Como funciona (em simples)

1. Quem cria a família recebe um **código** feito ao acaso no telemóvel: 48 bytes
   (16 de identificação da família + 32 de segredo).
2. Desse segredo o telemóvel tira duas coisas (com HKDF-SHA-256):
   - a **chave** que tranca os dados (AES-GCM de 256 bits);
   - um **token** que serve de «senha» para o servidor aceitar os pedidos.
3. O **link de convite** é `https://algo369.com/experimentar/nossomes/#familia=<código>`.
   Tudo o que vem depois do `#` **nunca vai ao servidor** — fica só no telemóvel de quem abre.
4. Cada registo (uma compra, um gasto, uma tarefa…) é trancado **sozinho**, no telemóvel,
   antes de sair. O servidor só guarda caixas fechadas (blobs) e a ordem em que chegaram.
5. Os outros telemóveis pedem «o que chegou desde a última vez», abrem as caixas com a chave
   e juntam ao que já têm. Se duas pessoas mudarem o mesmo registo, **ganha a mudança mais
   recente** (campo `upd`). Apagar também é uma mudança (e também ganha se for a mais recente).
6. **Sem internet** continua a funcionar: as mudanças ficam numa fila no telemóvel e seguem
   sozinhas quando a ligação volta.

O que o servidor sabe: o SHA-256 da identificação da família, o SHA-256 do token, quantas caixas
há, o tamanho e a hora de cada uma. **Não sabe** nomes, valores, listas, nem sequer que tipo de
registo é cada caixa. Os testes confirmam isto procurando «Leite» (e outras palavras) dentro da base.

### Peças

| Ficheiro | O que é |
|---|---|
| `familia369/familia369.js` | Biblioteca do navegador (`window.Familia369`), sem dependências |
| `functions/api/familia/[[rota]].js` | API no Cloudflare Pages Functions, com a base D1 `DB` |
| `familia369/schema.sql` | Cria as tabelas `familias` e `mudancas` |
| `wrangler.toml` | Liga a D1 ao site (o `database_id` lá está é **de exemplo**) |
| `familia369/testes/testar.py` | Testes com Playwright + Chrome contra o wrangler local |

### A biblioteca, para quem liga a app

```js
await Familia369.criar("experimentar/nossomes/")   // → link de convite
await Familia369.juntar(linkOuCodigo, aplicar)      // → registos que já existiam na família
await Familia369.enviar([{ id, col, upd, del, dados }])  // → {enviados, pendentes, erro?}
await Familia369.receber(aplicar)                   // → registos que mudaram
await Familia369.codigoRecuperacao()                // → «ABCDE-FGHJK-…» (16 grupos de 5)
Familia369.estado()                                 // → {ligada, pendentes, …}
Familia369.sair()
```

- `col` é a lista (`movs`, `compras`, `tarefas`, `encomendas`), `id` o id do registo,
  `upd` a hora da mudança em milissegundos (`Date.now()`).
- `aplicar(lista)` é a função da app que grava os registos recebidos. A biblioteca só dá a
  receção por feita **depois** de `aplicar` correr; se a app falhar a gravar, repete-se.
- Para abrir o link de convite: na app, se `location.hash` tiver `familia=`, chamar
  `Familia369.juntar(location.href, aplicar)` e limpar o endereço com
  `history.replaceState(null, "", location.pathname)`.
- Quem entra e já tinha dados seus deve enviá-los a seguir (`enviar` com todos os registos).
- O código de recuperação aceita minúsculas, espaços e traços, e tem uma verificação:
  uma letra trocada é apanhada logo no telemóvel.

### Limites do servidor

Caixa até 64 KB · até 500 caixas por pedido · até 50 MB por família · só JSON ·
CORS só para `algo369.com` e `localhost` (e o próprio endereço, p. ex. pré-visualização do Pages).
Não há registos (logs) com conteúdo.

## O que o Rui tem de fazer para pôr no ar

Só depois de o site estar no **Cloudflare Pages**. No GitHub Pages a API não existe: `enviar`
guarda tudo na fila (devolve `erro: "http_404"` ou `"http_405"`), e `receber`/`juntar` lançam esse
erro — a app deve tratá-lo como «sem servidor».

1. **Criar a base D1** (uma vez). No PC, na pasta do site:
   `npx wrangler d1 create familia369`
   (ou no painel: *Storage & Databases › D1 › Create*, nome `familia369`).
2. **Copiar o ID** que aparece (`database_id`) para o `wrangler.toml`, no lugar de
   `00000000-0000-0000-0000-000000000000`.
3. **Criar as tabelas**:
   `npx wrangler d1 execute familia369 --remote --file=familia369/schema.sql`
4. **Ligação (binding)**: com o `wrangler.toml` no repositório o Pages usa-o sozinho (nome `DB`).
   Se o painel pedir, em *Pages › algo369 › Definições › Ligações*: D1, nome `DB`, base `familia369`.
5. Juntar este ramo (`familia369`) ao `main` e publicar — **só com o «sim» do Rui**.
   Atenção: o ramo `gostos` também traz um `wrangler.toml` (com o KV `GOSTOS`). Ao juntar os dois,
   o ficheiro final tem de ter **as duas** ligações.

Testar no PC antes: `python familia369/testes/testar.py` (precisa de Node, Python com Playwright e Chrome).

## Limites honestos

- **Sem código, sem dados.** Se a família perder **todos** os telemóveis **e** o código
  (link ou código de recuperação), ninguém consegue abrir os dados — nem nós. É o preço de o
  servidor não ver nada. Por isso: imprimir o código de recuperação e guardá-lo em casa.
- **Quem sai continua a saber o código.** Uma pessoa que sai da família (separação, telemóvel
  perdido ou roubado) ainda pode ler o que for escrito depois, se ficar com o código antigo.
  A saída a sério precisa de **chave nova**. Ainda não está automático; na próxima versão:
  1. um dos que ficam carrega em «Renovar a família»: cria uma família nova (código novo) e
     envia para lá tudo o que tem;
  2. o link novo é passado aos que ficam **por fora** (em pessoa ou por mensagem) — nunca pela
     família antiga, que quem saiu ainda consegue ler;
  3. os que ficam entram no link novo e a app apaga o código antigo;
  4. a família antiga é apagada do servidor (falta um pedido «apagar família», com o token).
  O que quem saiu já tinha no telemóvel fica com ele: isso nenhuma chave nova desfaz.
  Hoje, o mesmo resultado faz-se à mão: todos «Sair», um cria família nova, os outros entram.
- **Os 50 MB enchem devagar mas enchem**: cada mudança fica guardada (o servidor não sabe
  quais são versões antigas do mesmo registo, por isso não as pode limpar). Uma família normal
  leva anos a chegar lá; «Renovar a família» também limpa (só leva o estado atual).
- **Hora errada no telemóvel**: o «mais recente» usa o relógio de cada aparelho. Um telemóvel
  com a hora muito adiantada ganha os conflitos até a hora real o alcançar.
- **Criar sem internet**: o link funciona, mas os outros só conseguem entrar depois de o
  telemóvel que criou a família se ligar à internet uma vez.
- **Criar famílias não tem limite por pessoa**: alguém pode criar muitas famílias vazias.
  Se isso acontecer, juntar um limite por IP (como nos gostos da loja) ou o Turnstile.
- O servidor vê o tamanho e a hora das caixas (quanto e quando a família usa a app), não o conteúdo.
