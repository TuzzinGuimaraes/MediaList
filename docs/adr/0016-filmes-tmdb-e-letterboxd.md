# Filmes via TMDB, progresso em três modos e integração Letterboxd por arquivo ZIP

O MediaList passa a suportar o Tipo de mídia **`filme`**, alimentado pela **TMDB API** (uso gratuito não-comercial, com atribuição obrigatória), acompanhado sem campo de progresso nem horas jogadas, e com importação da lista do **Letterboxd** via upload do arquivo `.zip` oficial exportado pelo Usuário.

## Decisões

1. **Fonte do Catálogo — TMDB API (`TMDB_ACCESS_TOKEN`):**
   - Traz títulos (`en-US` + `original_title`, seguindo a convenção sem português do `CONTEXT.md`), sinopse, duração, diretor, idioma original, trailer, pôster, backdrop, nota (`0–10`), popularidade, flag `adult`, `imdb_id` e `belongs_to_collection` (salvo desde a v1 em `colecao_tmdb_id` para habilitar Relações na v2 sem reimportar tudo).
   - Como `/3/discover/movie` trava em 500 páginas (10.000 obras), a Importação roda em **duas passadas** com o mesmo `importacao_cursor` do AniList: rodízio de populares no discover + crescimento contínuo via **Daily ID Exports** (`movie_ids_*.json.gz` ordenado por popularidade, pulando `adult`, `video`, sem pôster ou sem data de lançamento).
   - Filmes de animação japonesa também entram normalmente em `filme` (catálogos independentes por Tipo; coerente com Tipo imutável e evita "Não encontrados" na importação do Letterboxd).
   - O mesmo token e padrão atendem o próximo escopo de **Séries** (`/3/tv/*` e `tv_series_ids_*.json.gz`).

2. **Modelo de acompanhamento em três modos:**
   - Em vez do binário anterior (`temProgresso` vs jogo em horas), o domínio distingue três modos: **`unidades`** (anime, mangá e futuros série/livro), **`horas`** (jogo) e **`nenhum`** (filme).
   - `filme` adota os cinco estados comuns (`planejado`, `assistindo`, `pausado`, `abandonado`, `assistido`), sem `Platinado`.
   - Ao marcar um filme como `assistido`, `ListaPessoal` grava `data_conclusao` automaticamente e soma **Recontagem** ao reconcluir em outro dia (sem depender de progresso).
   - Nas Estatísticas do Perfil, `filme` devolve **Horas assistidas** (soma da duração dos filmes assistidos multiplicada pelas passagens) em `progresso_total_consumido`.

3. **Recorte de catálogo preparado para Séries e Livros:**
   - Entra o Recorte **`filmes`** ("Filmes"), preservando o design system unificado (sem cores por Tipo). Quando **Séries** entrar no próximo escopo, o mesmo Recorte vira "Filmes & Séries" (espelho de "Anime & Mangá"), fechando em quatro recortes com **Livros**.

4. **Integração Letterboxd via `.zip` oficial (sem OAuth e sem scraping):**
   - A API oficial do Letterboxd é fechada a parceiros e os Termos de Uso proíbem scraping.
   - O Usuário envia no Web o `.zip` oficial (`Export Your Data`: `watched.csv`, `watchlist.csv`, `ratings.csv`, `diary.csv`), passando pelo mesmo pipeline de prévia, confirmação tudo-ou-nada e Vínculos globais do XML do MyAnimeList (ADR-0015).
   - `likes/films.csv` (curtidas) e `reviews.csv` (resenhas) são ignorados. Notas (`0.5–5.0`) são multiplicadas por 2 (`1.0–10.0`) e só preenchem Nota pessoal vazia; `diary.csv` preenche `data_conclusao` vazia e `total_rewatches` pelo maior valor (`max`).
   - Como o CSV não contém `tmdb_id`, o casamento segue ordem segura: Catálogo local → busca TMDB (ano exato único, com fallback ±1 ano *somente* quando título normalizado é idêntico e único) → Vínculo global (`boxd.it/<codigo>`). Ambíguos, ausentes e minisséries/TV vão para Não encontrados.
   - Dentro do timeout serverless da Vercel, o casamento local roda inteiro primeiro e as buscas externas no TMDB respeitam um orçamento de tempo, sinalizando pendentes para reenvio do ZIP após a confirmação.

## Considered Options

- **OMDb API:** teto de 1.000 req/dia e sem descoberta de catálogo; descartada como fonte principal.
- **Trakt API:** permite uso comercial gratuito, mas proíbe hotlink de imagens (exigiria re-hospedar pôsteres) e não modela coleções nativamente.
- **IMDb Non-Commercial Datasets:** proíbem construir banco de dados público e não têm pôsteres nem sinopses.
- **Scraping de perfil público do Letterboxd:** viola Seção 6.11 dos Termos de Uso e enfrenta Cloudflare WAF.
- **RSS público do Letterboxd na v1:** traz `<tmdb:movieId>` exato, mas limita-se às ~50 entradas recentes de diário e omite `watchlist` e histórico antigo; adiado como complemento v2.

## Consequences

- O Web (rodapé) e o Mobile (Sobre/Integrações) devem exibir o logo oficial e o aviso de atribuição do TMDB.
- Uso futuro comercial exigirá licença comercial do TMDB ou migração da fonte de catálogo.
- Depende de mais uma chave gratuita: `TMDB_ACCESS_TOKEN` (configurada no `.env`, GitHub Actions e sincronizada na Vercel pelo `deploy.yml`).
- A refatoração para 3 modos de progresso e listas dinâmicas de Tipo/Recorte evita retrabalho quando entrarem **Séries** e **Livros**.
