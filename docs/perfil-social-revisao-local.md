# Perfil social: revisão local

Como subir a implementação do perfil social (spec `perfil-social`) num stack descartável, entrar com as
contas fictícias no Web e no app e desligar o social no servidor sem perder dados. Nada aqui usa
produção, `.env.producao` ou dados reais.

## Subir o stack

Projeto `medialist-social`, com portas próprias (não briga com o stack `medialist` padrão) e o social
ligado. As variáveis vão na mesma linha de cada comando do compose.

```bash
cd /caminho/do/repo   # na branch com o perfil social
cp -n .env.example .env   # se ainda não houver .env
POSTGRES_PORT=5450 BACKEND_PORT=5050 FRONTEND_PORT=3050 SOCIAL_ATIVO=true \
  docker compose -p medialist-social up -d --build --wait --wait-timeout 300
docker compose -p medialist-social exec -T backend python -m seed_dev
```

- O `migrate` roda `alembic upgrade head` (até `0028_marcos_sociais`) antes do backend subir.
- O seed é idempotente e recusa `APP_ENV=production`. `python -m seed_dev --recriar` apaga e recria os
  Usuários do seed (inclusive o que a revisão mudou neles); as Mídias ficam.
- Conferir: `curl --max-time 5 http://localhost:5050/api/ping` responde `{"social_ativo": true, ...}`.

## Web

- `http://localhost:3050` (o nginx do `frontend` encaminha `/api` ao backend).
- Perfil de alguém: `http://localhost:3050/u/ana`, `/u/bruno`, `/u/carla`. Sem login, o link manda entrar.
- Celular no navegador (browser responsivo): o mesmo endereço pelo IP da máquina na rede, porta 3050.
  É o Web em tela estreita, não o app.

## App (Expo Go)

O app precisa da URL da API do stack de revisão, porque a porta não é a 5000 padrão:

```bash
cd Mobile && npm install
EXPO_PUBLIC_API_URL=http://<ip-da-maquina-na-rede>:5050/api npx expo start
```

No WSL2 (modo NAT), o celular só alcança portas encaminhadas pelo Windows: acrescente a 5050 ao
portproxy de `Mobile/README.md` (ou suba o stack com `BACKEND_PORT=5000` se o stack `medialist` padrão
estiver parado) e use o IP do Windows na rede. Detalhes em `Mobile/README.md`.

## Contas fictícias

Senhas de desenvolvimento fixas, só do seed (`Backend/seed_dev.py`):

| Conta | Senha | Situação inicial |
|---|---|---|
| `ana@medialist.dev` (@ana) | `ana12345` | Pública; Lista com anime, mangá, jogo e uma obra privada (Steins;Gate); atividade gerada pela Lista; sem seguimento com Bruno |
| `bruno@medialist.dev` (@bruno) | `bruno123` | Privado; tem um pedido pendente da Carla |
| `carla@medialist.dev` (@carla) | `carla123` | Pública; segue a Ana; pedido pendente para o Bruno |
| `diego@medialist.dev` | `diego123` | Conta antiga, sem identidade social (privada, fora da busca): mostra a adesão no Perfil |
| `teste@medialist.dev` / `admin@medialist.dev` | `teste123` / `admin123` | As contas de sempre do seed; o admin publica Notícias |

Roteiro sugerido:

1. Entre como Bruno: sino (Web) ou Notícias → Notificações (app) mostra o pedido da Carla no topo. Aceite.
2. Entre como Ana: abra `/u/bruno` (privado, só identidade) e toque em Solicitar.
3. Entre como Bruno: aceite a Ana; ela passa a ver a Lista atual dele e só a atividade daqui em diante.
4. Entre como Carla: o Início mostra a atividade da Ana (segue desde antes das entradas do seed), sem a
   obra privada. Mude algo na Lista como Ana e veja aparecer para a Carla.
5. Entre como Diego: o Perfil oferece criar a identidade social (começa Privada).

## Parar e apagar

```bash
POSTGRES_PORT=5450 BACKEND_PORT=5050 FRONTEND_PORT=3050 docker compose -p medialist-social down -v
```

`-v` apaga o volume do Postgres deste projeto (só os dados fictícios). Não mexe no stack `medialist`.

## Desligar o social no servidor, preservando os dados

O social só existe com `SOCIAL_ATIVO=true` no backend (`Backend/config.py`; padrão desligado, e em
produção a variável não existe). Para desligar depois de um lançamento:

1. Remova `SOCIAL_ATIVO` (ou defina `false`) nas variáveis do backend e publique de novo. Não rode
   `alembic downgrade`: as migrações 0022–0028 só acrescentam tabelas, colunas e a sequência dos marcos
   (a 0028 também renomeia `vinculos` para `seguimentos`), e ficam.
2. Com a flag desligada, toda rota de `/api/social/*` e `/api/atividade*` responde 404 (inclusive o link
   direto de um perfil), a escrita da Lista não registra Atividade, a sincronização Steam não gera delta, e
   `GET /usuario/perfil` e `/ping` devolvem `social_ativo: false`. Web e app escondem as entradas sociais.
3. Lista, Recontagem, Notificações e integrações seguem como antes. Identidades, seguimentos, pedidos,
   bloqueios e Atividade ficam nas tabelas, sem leitura, até religar a flag.
4. Versões antigas do app (sem o social) não mandam os campos novos e não leem as rotas novas: funcionam
   com a flag ligada ou desligada. O cadastro sem @ cria conta sem identidade (privada, fora da busca).

O teste `Backend/tests/test_social_integracao_pg.py` cobre o 404 de todas as rotas novas com a flag
desligada, o cliente antigo, os grants e as migrações a partir de `0021` e do zero.
