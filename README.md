# Peladex ⚽

Registre as peladas do seu grupo: monte os times do dia, lance cada jogo com placar e
artilheiros, eleja o MVP e acompanhe tabela do dia, ranking, artilharia, evolução do
aproveitamento e com quem cada um joga melhor.

**Stack:** FastAPI + PostgreSQL (backend; SQLite em desenvolvimento) · SvelteKit (frontend) ·
Caddy + Docker Compose (deploy).

[![CI](https://github.com/viniaraujo68/peladex/actions/workflows/ci.yml/badge.svg)](https://github.com/viniaraujo68/peladex/actions/workflows/ci.yml)

## Conceitos

- **Grupo** — unidade central. Tem um **dono**: a conta que o criou.
- **Jogadores** — pessoas do grupo (não são usuários/contas), isolados por grupo.
- **Pelada** — cada encontro: uma data, um local opcional, os **times** daquele dia com suas escalações, os
  **jogos** entre eles e os **gols** com artilheiro. O MVP do dia é um campo — a votação
  acontece no grupo e aqui só se registra o eleito.
- **Times são da pelada, não do grupo.** BRANCO de uma quinta não é o BRANCO da seguinte.
- **O placar é a fonte da verdade; os artilheiros são atribuição.** Se os dois não fecham,
  o app **avisa** mas deixa salvar — anotar quem fez o gol nem sempre é possível.
- **Gol contra conta para o outro time** e não entra na artilharia de quem fez.
- **Acesso** — não existe vitrine nem busca de grupos: só vê quem recebeu o link. Um
  grupo **público** abre pelo slug legível (`/g/minha-pelada`); um **privado** só com o
  `share_token` rotacionável (`/g/minha-pelada?t=…`). As páginas públicas vão com
  `noindex`, para o Google não virar uma vitrine por fora.

### Como a tabela do dia é ordenada

No rei da mesa os times fazem números diferentes de jogos (ontem: 6, 5 e 5). Cada grupo
escolhe, em Config → Regras, o critério da tabela do dia:

- **Pontos** (padrão) — quem somou mais pontos fica na frente, mesmo tendo disputado mais jogos.
- **Aproveitamento** — `pontos ÷ pontos possíveis`, que não premia quem calhou de jogar mais.

Empate total na liderança deixa a pelada **sem campeão**, em vez de sortear um.

A pontuação é configurável por grupo (padrão 3/1/0) e vale para todo o histórico.

### Rei da mesa e jogo único

Nem toda pelada é rei da mesa. Com só dois times, ela vira **um jogo grande** — 12x10 em
noventa minutos não se compara com um 1x0 de dez. Por isso o Peladex separa as peladas em dois
tipos, sem nenhum campo a mais no cadastro:

- **Jogo único** — a pelada tem **um jogo só**;
- **Rei da mesa** — todo o resto, inclusive dois times fazendo vários jogos curtos.

Ranking, jogadores, estatísticas, duplas, gráficos e combinações têm o seletor
**Rei da mesa · Jogo único · Todas**, e cada visão é calculada só com as peladas daquele tipo — as
mesmas contas de sempre, sem regra especial. "Todas" mistura os dois, como antes, e avisa
que ali aproveitamento e médias por jogo comparam jogos de tamanhos diferentes. O padrão
é Rei da mesa; um grupo que nunca teve rei da mesa abre em Todas, e o seletor só aparece quando
existem os dois tipos. A escolha fica na URL (`?matchday_type=single`) e na API pelo mesmo
parâmetro (`winner_stays_on`, `single` ou `all`). A lista de peladas mostra todas, com um selo no
jogo único.

### O que as estatísticas de dupla medem — e o que não medem

Os times são **fixos a pelada inteira**. Para dois jogadores do mesmo time, o "aproveitamento jogando
junto" é a campanha daquele time naquela pelada. O aproveitamento junto **soma os jogos de
todas as peladas e divide uma vez**, como o Ranking: uma pelada de 8 jogos pesa mais que uma de 5.
O quadro de Duplas, as Rivalidades e o perfil contam do mesmo jeito. Por isso:

- `partners` soma pontos e jogos das peladas em que os dois estavam no mesmo time, e o
  "sem" soma os outros jogos do jogador;
- `opponents` soma os jogos em que os dois estavam em lados opostos, e o "sem" soma os
  outros jogos do jogador;
- pares com menos de `min_matchdays` peladas juntos **não aparecem** (padrão 3, ajustável na tela).

Com 21 jogadores são 210 duplas possíveis e ~63 observações de dupla por pelada. Só depois de
muitas peladas esses números param de ser ruído — o gate é o que impede um "100% em 1 pelada"
de encabeçar a lista.

## Rodando em desenvolvimento

**Backend** (porta 8000):
```bash
cd backend
uv venv --python 3.12 .venv          # ou: python3.12 -m venv .venv
uv pip install --python .venv/bin/python -r requirements-dev.txt
.venv/bin/uvicorn app.main:app --reload --port 8000
```

**Frontend** (porta 5173, com proxy de `/api` → 8000):
```bash
cd frontend
npm install
npm run dev
```

Acesse http://localhost:5173.

A interface é **bilíngue** (pt-BR/en, botão PT/EN): as strings ficam em
`src/lib/i18n/{pt,en}.js` e são lidas por `t()` — os dois dicionários têm exatamente as
mesmas chaves. O app é uma **SPA client-side**, com uma exceção: as páginas públicas
(`/g/<slug>` e `/g/<slug>/players/<id>`) são **renderizadas no servidor**, porque são
elas que o WhatsApp desdobra quando alguém manda o link. O SSR renderiza sempre em pt-BR
— o navegador corrige na hidratação — e busca a API pela rede interna
(`PELADEX_API_INTERNAL_URL`).

## Lançar uma pelada

Uma pelada entra por um de dois caminhos, e os dois passam pelas mesmas regras:

- **A tela** (`/groups/<id>/matchdays/new`): escala os times e lança cada jogo com placar,
  gols, assistências, quem completou ou ficou de fora e quem jogou no gol.
- **O MCP** (`/mcp`, veja [Servidor MCP](#servidor-mcp)): o assistente transforma a anotação
  da pessoa numa pelada estruturada — os times com os jogadores, os jogos com placar, gols e
  mudanças de escalação — e chama `preview_matchday`, que mostra a pelada e a tabela do dia
  **antes** de gravar qualquer coisa. Uma pelada por chamada.

No MCP, jogadores, times e local vão **por nome**:

- **Maiúscula, minúscula e acento não mudam nada.** `BRANCO`, `Branco` e `branco` são o mesmo
  time, e `TICO` e `Tíco` são o mesmo jogador que `tico`. Nomes de jogador e de time são
  guardados em minúscula; a interface é que desenha o placar em caixa alta. Nome de local
  mantém o que você escreveu.
- **Nome que o grupo ainda não tem é jogador novo.** O preview lista quem seria criado, e
  `commit_matchday` só cria com `create_missing_players`, depois que a pessoa confirma que não
  é erro de digitação. Local novo é criado direto; sem local, vale o local padrão do grupo.
- **Completante e quem ficou de fora são do jogo, não do dia.** Quem jogou um jogo por um time
  sem estar na escalação dele (do time que descansa, ou de ninguém) é uma mudança `in` naquele
  jogo; quem estava escalado e não jogou é `out`; "no lugar de" é um `in` e um `out` no mesmo
  time.
- **Goleiro fixo é do time; goleiro de rodízio é do jogo.** O goleiro que fica num time o dia
  todo vai em `goalkeeper` do time (e está na escalação dele). Quando os goleiros não são de
  nenhum time — cada um fica num gol, e o time que entra herda o goleiro do time que saiu —
  cada jogo lista o goleiro de cada time como uma mudança `goalkeeper`. Na tela, os goleiros
  de rodízio se escolhem no primeiro jogo e seguem sozinhos pelos jogos seguintes; trocar o
  goleiro de um jogo (escolher o do outro lado troca os dois) refaz o rodízio dali para
  frente. O goleiro de
  rodízio conta como jogador nos jogos em que pegou (vitórias, gols, duplas, rivais e
  presença), mas não leva título, como o completante.
- **Gol contra conta para o outro time** e vai com `own_goal`, no nome de quem fez.

A pelada é **recusada** quando há erro estrutural (time jogando contra si mesmo, jogo ou
mudança de um time que não está escalado, dois times com o mesmo nome, jogador em dois times,
mais gols do que o placar, gol de quem não joga aquele jogo, completante que já joga aquele
jogo, goleiro fixo fora da escalação do time, goleiro fixo de um time pegando por outro, goleiro
de rodízio que está na escalação de um dos times do jogo, dois goleiros no mesmo time num jogo,
goleiro de rodízio num time cujo goleiro fixo joga aquele jogo, assistência de alguém de outro
time, MVP fora da escalação, pelada sem nenhum jogo, data que já tem pelada no grupo) ou quando
algo passa dos limites: data antes de 01/01/2000 ou mais de um ano à frente, nome de jogador ou
local com mais de 80 caracteres, nome de time com mais de 40, mais de 40 jogadores num time, mais
de 20 times, 60 jogos, 300 gols ou 800 nomes de jogador numa pelada, observações com mais de 2000 caracteres. O preview do MCP apenas **avisa** quando algo é
suspeito mas plausível: gols anotados que não fecham com o placar, jogador novo com nome
parecido com o de um que já existe, data que ainda vai chegar.

`backend/scripts/seed_demo.py` gera uma temporada inteira de mentira e grava cada pelada pelo
mesmo caminho do MCP, para ver o app cheio. Ele é configurado por constantes no topo do
arquivo, vem com `APPLY = False` (só relata), só grava num banco **sem nenhum usuário** e cria
a conta dona de teste `teste` / `teste123`. Como a senha é conhecida, nunca rode o seed num
banco de um servidor acessível de fora.

## O que cada pelada anota

Cada pelada tem um **nível de anotação**, e cada nível contém o anterior:

- **Só o placar** — a pelada guarda os placares.
- **Quem fez os gols** — placar e artilheiros.
- **Gols e assistências** — cada gol pode ter no máximo uma assistência, de alguém do
  **mesmo time**, e gol contra nunca tem. É opcional gol a gol: registrar o gol sem saber
  quem deu o passe é normal.

Em **Config** o grupo escolhe o nível que as peladas novas recebem; trocar esse padrão não
mexe nas peladas que já existem. O formulário da pelada deixa trocar o nível daquele dia, e
é assim que se resolve o dia em que ninguém anotou as assistências.

**Uma estatística só conta as peladas cujo nível a cobre.** Gols, médias de gol, artilheiro
do dia e sequências de gol olham as peladas com artilheiros; assistências olham só as
peladas com assistências. O G+A soma os dois, cada um com os seus jogos. Quem não tem
nenhuma pelada coberta no filtro aparece com "—" e fica fora do ranking daquela métrica, e
as colunas de gol e de assistência só aparecem quando alguma pelada do filtro as cobre. O
mínimo de peladas para entrar no ranking das médias de gol e de assistência também conta
só as peladas cobertas.

Baixar o nível de uma pelada não apaga nada: o que foi anotado continua no card do dia e
só deixa de contar. O aviso de gols que não fecham com o placar vale para as peladas que
anotam artilheiros.

O grupo também escolhe um **local padrão**. Ele entra selecionado numa pelada nova e vale
quando o assistente lança uma pelada sem local — na prática, quem joga sempre no mesmo
campo nunca mais digita o nome dele.

Renomear o grupo **muda o link** (`/g/<slug>`) junto, e o link antigo para de funcionar —
a tela de Config avisa antes de salvar.

No formulário, cada gol vira uma etiqueta. **Tocar na etiqueta abre o editor daquele gol**,
onde se escolhe a assistência e se marca gol contra — marcar move o gol de lado no placar
sozinho.

Gols aparecem como em súmula: **bola** ao lado de quem marcou, **bola vermelha** para o
gol contra, e a assistência entre parênteses do lado de fora — `(bento) tico ⚽` no time
da esquerda, `⚽ tico (bento)` no da direita. A bola é SVG, não emoji, então segue a cor
do tema e não muda de desenho entre sistemas.

## Estatísticas

Além da tabela do dia, ranking e artilharia:

- **Aba Estatísticas** — números do grupo, não de jogador: peladas, jogos, jogos por pelada, % de empates,
  gols, gols por jogo e por pelada, e assistências quando alguma pelada do filtro as anota. Embaixo, os
  placares mais comuns e o gráfico de gols.
- **Aba Jogadores** — sete seções em abas: Destaques, Gols, Time, Sequências, Goleiros,
  Evolução e Elenco. As cinco primeiras são quadros de líderes: cada quadro mostra os cinco
  primeiros (empatados aparecem juntos) e "Ver todos" abre a lista inteira daquele quadro.
  A busca "Abrir o perfil de…" fica sempre no topo, ao lado do filtro de setor. As duplas e
  as rivalidades ficam na aba Combinações.
- **Gols pró, gols sofridos e saldo** — contados pelo placar dos times de cada jogador. São
  números do time, iguais para todo mundo que estava nele no dia. Na tabela seguem a unidade
  escolhida (total, por jogo ou por pelada). Nos quadros de líderes, "Mais gols pró", "Menos
  gols sofridos" e o saldo ficam sempre por jogo, porque no total mediriam só quem jogou mais
  ou menos.
- **Mínimo de presença** — médias, aproveitamento e "menos sofridos" só ranqueiam quem
  jogou um mínimo de peladas do período. O padrão é um terço (arredondado para cima) e o
  filtro "Mín. N peladas" muda esse corte no Ranking, em Jogadores e no perfil. Quem fica
  abaixo aparece à parte, em cinza: com poucas peladas, a média é de um ou dois dias.
- **Goleiros** — na aba Jogadores, quem jogou no gol no período: jogos no gol, gols sofridos
  por jogo, jogos sem sofrer gol e aproveitamento no gol, de quem sofre menos por jogo para
  quem sofre mais (empate desfeito por mais jogos no gol). Só contam os jogos em que a pelada
  registra o goleiro: o fixo do time, menos nos jogos em que foi marcado como fora, e o de
  rodízio daquele jogo. Pelada sem goleiro registrado não entra, e nenhum outro número muda.
  O mínimo é a mesma fração do filtro de presença, aplicada sobre quem mais foi ao gol no
  período; quem fica abaixo aparece à parte, e a coluna de jogos no gol mostra o tamanho da
  amostra. A página do jogador ganha o bloco "No gol" com os mesmos números e a maior
  sequência sem sofrer gol.
- **Filtro de período** (todo o período / este mês / mês passado / 6 meses / 12 meses /
  escolher as datas) que vale para o ranking e os gráficos.
- **Últimos 5** — aproveitamento nas cinco últimas peladas jogadas, e **presença** sobre as
  peladas do período.
- **Sequência** de peladas como campeão, atual e a maior.
- **Duplas do grupo** — quem rende mais e menos junto, contado por jogo e com mínimo de peladas.
- **Quem passa pra quem** — o par que mais produz gol, um dando o passe e o outro
  finalizando.
- **Combinações** — escolha quem joga junto e, se quiser, contra
  quem; o app acha as peladas em que isso aconteceu e compara a campanha com o que se
  esperaria dos jogadores separados.

### Os gráficos

O gráfico de linhas acumuladas troca de **métrica** — aproveitamento, gols ou assistências —
mantendo a mesma legenda. Ele abre com os cinco primeiros, e a legenda tem **Mostrar
todos** e **Esconder todos**: para comparar duas pessoas, é um clique em Esconder todos e
dois nomes, em vez de desligar dezenove.

Do lado do grupo, e não do jogador:

- **Placares mais comuns**, contando os dois lados juntos — `1x0` e `0x1` são o mesmo
  placar. É o gráfico que mostra o caráter do grupo: na temporada de demonstração, 47%
  dos jogos terminam 0x0. Por isso não existe "maior goleada": jogo que acaba em 2 gols
  ou 10 minutos quase nunca passa de 2x0.
- **Gols** em barras, alternando **por pelada** e **por jogo** (a média de cada pelada).

### A tela do jogador

Cada jogador tem a sua (`/groups/<id>/players/<id>`), e ali a comparação é **com ele
mesmo**, não com a média do grupo:

- **Com X / sem X** — o aproveitamento do seu time nas peladas com cada parceiro, contra as
  peladas sem ele. Um parceiro que nunca faltou não tem base de comparação, e a tabela diz
  isso em vez de inventar um número.
- **Contra X / sem enfrentar X** — o mesmo para adversários, usando só os jogos contra
  o time dele.

A diferença importa: comparar "com o fulano" contra a média do grupo mistura o efeito do
parceiro com a fase do próprio jogador. Comparar com as peladas sem ele controla isso.

## Servidor MCP

Um assistente (Claude, ChatGPT) pode consultar o grupo, e o dono pode lançar peladas por ele, via
[MCP](https://modelcontextprotocol.io). São dois servidores dentro do próprio backend, que viram
dois connectors:

| Endereço | Conta | O que faz |
|---|---|---|
| `https://<domínio>/mcp/public` | não precisa | só leitura, de grupo público ou privado com o link |
| `https://<domínio>/mcp` | a do Peladex, via OAuth | tudo do público, os grupos da conta pelo nome e lançar peladas neles |

No claude.ai, é adicionar um connector com a URL. No `/mcp`, o assistente abre o Peladex para
você entrar e autorizar.

Nenhum dos dois abre algo que o link já não abra. Cada tool recebe o grupo como argumento — o
link (`https://…/g/<slug>`, com o `?t=…` se for privado) ou o slug — e não existe busca nem
lista de grupos dos outros. Jogadores vão **por nome**; um nome que não fecha com ninguém
volta com as opções.

| Tool | Onde | O que devolve ou faz |
|---|---|---|
| `group_summary` | os dois | o nível de anotação das peladas novas e quantas peladas há em cada nível, a pontuação, quantas peladas de cada tipo e o elenco |
| `ranking` | os dois | o ranking do período, com as posições preferidas de cada jogador |
| `player` | os dois | os números de um jogador, as últimas peladas e com quem e contra quem ele rende |
| `pairs` | os dois | as duplas que mais e menos rendem juntas, e quem passa pra quem |
| `rivalries` | os dois | os confrontos mais desiguais, mais jogados e mais equilibrados |
| `goalkeepers` | os dois | quem jogou no gol no período, de quem sofre menos gols por jogo para quem sofre mais |
| `combo` | os dois | a campanha de um conjunto de jogadores no mesmo time, opcionalmente contra outro |
| `recent_matchdays` | os dois | as últimas peladas, com times, jogos e artilheiros |
| `my_groups` | `/mcp` | os grupos de que a conta é dona |
| `preview_matchday` | `/mcp` | confere uma pelada (times, jogos, gols) sem gravar e mostra a tabela do dia |
| `commit_matchday` | `/mcp` | grava a pelada, com o `preview_token` do preview que a pessoa confirmou |
| `set_player_positions` | `/mcp` | troca as posições preferidas de um jogador |

Mais o prompt `team_of_period`, que pede ao assistente o time do período montado por posição.

**O MCP não apaga nada.** Não há tool de apagar pelada, jogador, local ou grupo, e `commit_matchday`
recusa uma data que já tem pelada, do mesmo jeito que a tela: para corrigir uma pelada lançada, o
caminho é a tela. Só o dono escreve.

**Sem preview, não grava.** `preview_matchday` devolve um `preview_token` quando a pelada não tem
erro, e `commit_matchday` só aceita esse token: emitido nos últimos 15 minutos, para a mesma conta,
o mesmo grupo e exatamente a mesma pelada. Mudou um gol, precisa de outro preview. O token é
uma assinatura (HMAC) desses quatro dados, então o servidor não guarda nada entre as duas
chamadas.

As respostas são pequenas de propósito: cada tool devolve só o que a pergunta pede, nunca o
histórico inteiro. As regras para ler os números (rei da mesa e jogo único não se misturam, o corte
de `min_matchdays` nas duplas, o placar como fonte da verdade) vão nas instruções do servidor, para
o assistente não anunciar um "100% juntos" tirado de uma pelada só.

O limite de uso **não é por IP**: as chamadas de um connector saem todas da nuvem do
assistente. No `/mcp/public` cada grupo tem o seu limite e existe um teto para o servidor
inteiro; no `/mcp` o limite é por conta, e `preview_matchday`, `commit_matchday` e `set_player_positions`
dividem um limite próprio de escrita (`PELADEX_RATE_LIMIT_IMPORT`).

### OAuth

O Peladex é o próprio servidor de autorização do `/mcp` (OAuth 2.1 com PKCE e registro
dinâmico de cliente, pelo SDK oficial do MCP):

- O assistente se registra em `/mcp/register`, manda a pessoa para `/mcp/authorize` e ela cai
  em `/oauth/consent/…`, uma página do Peladex. Ela entra com o login de sempre e autoriza.
- **Só redirects de uma lista entram** (`PELADEX_OAUTH_REDIRECT_URIS`: claude.ai, ChatGPT) e
  `http://localhost`, para o Claude Code. Sem a lista, qualquer um registraria um cliente com
  redirect próprio e mandaria o link de consentimento para o dono.
- Tokens de acesso valem 1 hora e os de refresh 30 dias, trocados a cada uso. Ficam no banco
  só como hash, como a sessão.
- Um refresh token já trocado que reaparece depois de 1 minuto derruba a conexão inteira: é
  sinal de que alguém mais tem o token. Dentro do minuto ele só é recusado, para não punir
  uma retentativa do próprio app.
- Todo cliente é público (`token_endpoint_auth_method: none`), protegido por PKCE. Não existe
  `client_secret`.
- Em **Conta → Apps conectados** dá para desconectar um app. Trocar a senha e "sair de todos"
  também revogam todos, inclusive um código já autorizado e ainda não trocado por token.
- `PELADEX_PUBLIC_URL` precisa ser o endereço público do site: é o emissor dos tokens e a base
  de todos os links do fluxo.

O edge precisa mandar `/mcp`, `/mcp/*` e `/.well-known/oauth-*` para o backend, além do `/api/*`.

## Migrations (Alembic)

O schema vem **só do Alembic** — não existe `create_all`. No startup o app roda
`alembic upgrade head` sozinho (`app/db.py::run_migrations`), então subir o servidor já
migra o banco. A URL vem **sempre** de `PELADEX_DATABASE_URL`: `alembic.ini` não tem
`sqlalchemy.url`, quem define é `alembic/env.py`.

```bash
cd backend
export PELADEX_DATABASE_URL=sqlite:///./peladex.db
.venv/bin/alembic revision --autogenerate -m "descrição"
.venv/bin/alembic upgrade head
.venv/bin/alembic current
```

`tests/test_migrations.py` falha se os models e as migrations divergirem.

## Testes (backend)

```bash
cd backend
.venv/bin/pytest                     # suíte completa
.venv/bin/pytest -m "not ratelimit"  # sem os que mexem no limiter global
```

Cada execução usa um SQLite temporário, migrado pelo Alembic como o banco de produção.
`tests/test_queries.py` protege contra N+1: o número de queries de um request não pode
crescer com a quantidade de peladas.

## Deploy na VPS (Docker Compose + Cloudflare Tunnel)

O Peladex não sobe proxy nem publica porta: entra na rede externa `web` com os aliases
`peladex-backend` e `peladex-frontend`. Quem recebe o tráfego é o edge da VPS (Caddy atrás de
um Cloudflare Tunnel), que mora em [viniaraujo68/edge](https://github.com/viniaraujo68/edge) —
o bloco do Peladex é o `sites/peladex.caddy` de lá, e o README dele cobre Cloudflare, firewall
e como acrescentar uma app.

O banco é o Postgres compartilhado da VPS, que o repositório `infra-postgres` sobe na rede
externa `data`. É lá que o usuário `peladex` e o banco dele são criados, e o
`PELADEX_DB_PASSWORD` do `.env` daqui precisa ser a mesma senha de lá: o compose monta o
`PELADEX_DATABASE_URL` do backend com ela.

O repositório é privado: a VPS clona por SSH com a chave do usuário `vinicius`
(`~/.ssh/id_ed25519`, cadastrada na conta do GitHub), e o checkout em `/opt/peladex` é dele,
então `git pull` e `docker compose` rodam sem `sudo`.

```bash
git clone git@github.com:viniaraujo68/peladex.git /opt/peladex
cd /opt/peladex
cp .env.example .env   # preencha PELADEX_DOMAIN e PELADEX_DB_PASSWORD
docker compose up -d --build
```

O IP do visitante chega como um `X-Forwarded-For` de valor único, montado pelo edge a partir
do `Cf-Connecting-IP`: é o que o rate limit do backend e o `XFF_DEPTH: "1"` do frontend leem.
O backend só aceita `X-Forwarded-For` de quem conecta por uma faixa privada (os containers da
rede `web`) e usa o último endereço público da lista, então um IP inventado na frente do
header não escapa do rate limit, mesmo que o edge um dia passe a anexar em vez de substituir.

### Primeiro acesso

O banco sobe vazio e as migrations rodam sozinhas no startup. Então, pela interface:

1. `/register` — crie a sua conta.
2. Crie o grupo e deixe-o **público** se quiser mandar o link no grupo.
3. Em **Config**, escolha o que as peladas novas anotam (só o placar, quem fez os gols, ou
   gols e assistências) e o local padrão.
4. Lance as peladas pela tela (**Nova pelada**) ou peça ao assistente conectado no `/mcp`
   que lance o histórico, uma pelada por vez.
5. **Feche o cadastro.** Por padrão qualquer um que ache o site cria conta — não é perigoso
   (cada um só enxerga os próprios grupos), mas depois que a sua conta existe não há razão
   para deixar aberto:

   ```bash
   echo 'PELADEX_ALLOW_REGISTRATION=false' >> .env
   docker compose up -d
   ```

   Quem já tem conta continua entrando normalmente; só o `/register` passa a recusar.

### Backup

O backup do Postgres é feito fora deste repositório.

### Atualizando

```bash
cd /opt/peladex && git pull && docker compose up -d --build
```

As migrations pendentes rodam no startup. Tire um backup antes de subir uma versão que
mexa no schema.

### Variáveis de ambiente (backend)

| Variável | Padrão | Descrição |
|---|---|---|
| `PELADEX_DATABASE_URL` | `sqlite:///./peladex.db` | URL do banco. Em produção o compose monta a do Postgres com `PELADEX_DB_PASSWORD` |
| `PELADEX_COOKIE_SECURE` | `false` | **`true` em produção** — o cookie de sessão só viaja por HTTPS |
| `PELADEX_SESSION_TTL_DAYS` | `30` | Validade da sessão |
| `PELADEX_ALLOW_REGISTRATION` | `true` | `false` fecha o `/register` sem afetar quem já tem conta |
| `PELADEX_PUBLIC_URL` | `http://localhost:5173` | Endereço público do site. **Obrigatório em produção** para o OAuth do MCP; o compose monta com `PELADEX_DOMAIN` |
| `PELADEX_OAUTH_REDIRECT_URIS` | claude.ai e ChatGPT | Redirects de OAuth aceitos, separados por vírgula; um `*` no fim casa por prefixo. `http://localhost` vale sempre |
| `PELADEX_RATE_LIMIT_ENABLED` | `true` | `false` desliga todos os limites abaixo |
| `PELADEX_RATE_LIMIT_LOGIN` | `5/minute` | Tentativas de login, por IP |
| `PELADEX_RATE_LIMIT_REGISTER` | `3/minute` | Criações de conta, por IP |
| `PELADEX_RATE_LIMIT_PUBLIC` | `30/minute` | Páginas públicas, por IP |
| `PELADEX_RATE_LIMIT_PHOTO` | `300/minute` | Fotos públicas, por IP |
| `PELADEX_RATE_LIMIT_IMPORT` | `20/minute` | Escritas pelo `/mcp`, por conta |
| `PELADEX_RATE_LIMIT_MCP_PUBLIC_GROUP` | `60/minute` | Servidor MCP público, por grupo |
| `PELADEX_RATE_LIMIT_MCP_PUBLIC_TOTAL` | `300/minute` | Servidor MCP público, no total |
| `PELADEX_RATE_LIMIT_MCP_ACCOUNT` | `60/minute` | Servidor MCP com conta, por conta |
| `PELADEX_RATE_LIMIT_OAUTH_REGISTER` | `30/hour` | Registros de cliente OAuth, no servidor inteiro |
| `PELADEX_RATE_LIMIT_OAUTH_AUTHORIZE` | `20/minute` | Pedidos de autorização OAuth, por cliente |

### Variáveis de ambiente (frontend)

| Variável | Padrão | Descrição |
|---|---|---|
| `PORT` | `3000` | Porta do servidor Node (adapter-node) |
| `ORIGIN` | — | URL pública; o adapter-node precisa dela para links absolutos |
| `PELADEX_API_INTERNAL_URL` | `http://peladex-backend:8000` | Onde o **SSR** busca a API (o alias único na rede `web`, não o nome genérico `backend`) |

## Licença

MIT — veja [LICENSE](LICENSE).
