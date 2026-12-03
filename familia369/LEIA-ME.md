# Família369 — partilhar os dados de uma app em família, sem o servidor ver nada

Primeira app a usar: **Mês 369** (`experimentar/nossomes/`). Neste ramo já está **ligada à app** (cartão
«Partilhar com a família» no separador Plano). **Ainda não está no ar.**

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
| `familia369/schema.sql` | Cria as tabelas `familias`, `mudancas`, `limites` e `sais` |
| `api/familia/estado` | Ficheiro estático `{"servidor":false}`: no GitHub Pages a app sabe logo que não há servidor (no Cloudflare a Function responde antes dele) |
| `wrangler.toml` | Liga a D1 ao site (o `database_id` lá está é **de exemplo**) |
| `familia369/testes/testar.py` | Testes com Playwright + Chrome contra o wrangler local (biblioteca, servidor e app) |
| `familia369/testes/testar_nossomes.py` | Os testes de sempre da app Mês 369, contra a cópia deste ramo |

### A biblioteca, para quem liga a app

```js
await Familia369.criar("experimentar/nossomes/")   // → link de convite
await Familia369.juntar(linkOuCodigo, aplicar)      // → registos que já existiam na família
await Familia369.enviar([{ id, col, upd, del, dados }])  // → {enviados, pendentes, erro?}
await Familia369.receber(aplicar)                   // → registos que mudaram
await Familia369.codigoRecuperacao()                // → «ABCDE-FGHJK-…» (16 grupos de 5)
Familia369.estado()                                 // → {ligada, pendentes, …}
await Familia369.disponivel()                       // → true / false (sem servidor) / null (sem internet)
await Familia369.renovar(todosOsRegistos)           // → {link, antigaApagada}: chave nova
await Familia369.apagarFamilia()                    // apaga a família no servidor e sai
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

### Como a app Mês 369 a usa

- Cada registo das listas (`movs`, `compras`, `tarefas`, `encomendas`) ganha `upd`. O `cfg`
  (membros, moeda, plano) vai como um registo só (`cfg`/`cfg`) e a memória da app como um registo
  por sugestão (`mem_compras`, `mem_notas`).
- A app guarda em `nm2_sinc` a «impressão digital» da última versão de cada registo; depois de cada
  gravação compara e envia só o que mudou (apagados vão como lápides `del:true`). A fila fica gravada
  logo; o envio sai 3 s depois, ao abrir a app e ao voltar a ela (`visibilitychange`, `online`).
- O que chega de outros telemóveis passa **pelas mesmas verificações da «Repor uma cópia»** (ids e
  pessoas com `ident()`, números limitados, textos só como texto, mapas `Object.create(null)`).
  Um teste manda registos maus (`__proto__`, `<img onerror>`, cor e moeda inventadas) e confirma.
- «Apagar tudo» sai da família **só neste telemóvel** (não apaga nada aos outros).
  «Repor uma cópia» dentro de uma família envia a cópia para todos (incluindo o que ela apaga).
- Sem servidor (GitHub Pages) o cartão diz «chega em breve» e a app funciona como antes.

### Limites do servidor

Caixa até 64 KB · até 500 caixas por pedido · até 50 MB por família · só JSON ·
CORS só para `algo369.com` e `localhost` (e o próprio endereço, p. ex. pré-visualização do Pages).
Não há registos (logs) com conteúdo.

**Criar famílias: até 10 por IP e por hora** (muda-se com a variável `LIMITE_CRIAR_HORA`). O IP
(`CF-Connecting-IP`) **nunca é guardado**: guarda-se só `SHA-256(IP | hora | sal)`, com um sal
ao acaso por hora (tabela `sais`) que é apagado ao fim de duas horas — depois disso nem nós
conseguimos ligar a contagem a um IP. Acima do limite: `429 {"erro":"limite"}`.

**Apagar a família**: `DELETE /api/familia/<id>` com o token apaga a família e todas as caixas.

## O que o Rui tem de fazer para pôr no ar

Só depois de o site estar no **Cloudflare Pages**. No GitHub Pages a API não existe: `enviar`
guarda tudo na fila (devolve `erro: "http_404"` ou `"http_405"`), e `receber`/`juntar` lançam esse
erro — a app deve tratá-lo como «sem servidor».

1. **Criar a base D1** (uma vez). No PC, na pasta do site:
   `npx wrangler d1 create familia369`
   (ou no painel: *Storage & Databases › D1 › Create*, nome `familia369`).
2. **Copiar o ID** que aparece (`database_id`) para o `wrangler.toml`, no lugar de
   `00000000-0000-0000-0000-000000000000`.
3. **Criar as tabelas** (as quatro, incluindo `limites` e `sais`):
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
  A saída a sério precisa de **chave nova**: botão «Renovar a chave» no cartão.
  1. cria uma família nova (código novo) e envia para lá tudo o que este telemóvel tem;
  2. só se tudo chegar ao servidor é que apaga a família antiga (se falhar, fica tudo como estava);
  3. os outros telemóveis veem «Esta família já não existe no servidor (alguém renovou a chave)» e têm de entrar com o link novo, que
     tem de lhes chegar **por fora** (em pessoa ou por mensagem) — nunca pela família antiga.
  O que quem saiu já tinha no telemóvel fica com ele: isso nenhuma chave nova desfaz.
- **Os 50 MB enchem devagar mas enchem**: cada mudança fica guardada (o servidor não sabe
  quais são versões antigas do mesmo registo, por isso não as pode limpar). Uma família normal
  leva anos a chegar lá; «Renovar a família» também limpa (só leva o estado atual).
- **Hora errada no telemóvel**: o «mais recente» usa o relógio de cada aparelho. Um telemóvel
  com a hora muito adiantada ganha os conflitos até a hora real o alcançar.
- **O limite de criação é por IP**: muitas pessoas atrás do mesmo IP (escola, empresa) partilham as
  10 por hora; quem tem muitos IPs passa à frente. Se houver abuso a sério, juntar o Turnstile.
- **Criar e entrar precisam de internet** na app (para não dar um link que ainda não funciona).
- **Depois de entrar** a app não pergunta «quem és tu?»: fica a primeira pessoa escolhida no topo.
- O servidor vê o tamanho e a hora das caixas (quanto e quando a família usa a app), não o conteúdo.
