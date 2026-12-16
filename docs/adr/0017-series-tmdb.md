# ADR-0017 — Séries via TMDB e expansão do recorte Filmes & Séries

- **Status:** Aceito (2026-12-16)
- **Contexto:** Após a entrada de Filmes (ADR-0016), o próximo passo do catálogo é suportar **Séries (`serie`)** aproveitando o mesmo provedor (`TMDB_ACCESS_TOKEN`), o modo de progresso em `unidades` já preparado na refatoração e o player embutido de trailer.

## Decisões

1. **Fonte e importação:** TMDB API (`/3/discover/tv`, `/3/tv/{id}?append_to_response=external_ids,videos` e Daily ID Export `tv_series_ids_MM_DD_YYYY.json.gz`), usando duas passadas com cursor (`tipo_midia = 'serie'`), sem credenciais novas.
2. **Filtro de elegibilidade:** A importação descarta obras adultas, sem pôster, sem `first_air_date`, tipos `Talk Show` e `News`, e animações japonesas (`origin_country` contendo `JP` + gênero `Animation`), evitando duplicar animes já mantidos pelo AniList com dados mais ricos (Temporadas, Relações, Sugestões).
3. **Progresso e episódios novos:** Progresso em contador único de episódios totais (`progresso_atual` contra `numero_episodios`, modo `unidades`, `+1` na Lista e Detalhe), com total de temporadas exibido na Ficha. Séries `em_exibicao` calculam `episodios_lancados` (a partir das temporadas regulares e `last_episode_to_air`) e `proximo_episodio_em` (de `next_episode_to_air`), alimentando "Para assistir agora" e "Episódio novo" já na v1.
4. **Recorte de catálogo:** A chave interna `'filmes'` permanece igual por retrocompatibilidade com preferências salvas em clientes, mudando o rótulo para **`Filmes & Séries`** e agrupando `['filme', 'serie']`.
5. **Estatísticas e filtros:** Estatísticas no Perfil seguem o bloco por Tipo (`Episódios assistidos` para `serie`, sem misturar com horas assistidas de `filme`). O Explorar oferece filtro parcial por `Emissora` (`emissora`).
6. **Fora de escopo na v1:** Progresso individual por temporada (`T2 E05`), Relações/Sugestões de séries e importação externa (Trakt/IMDb/TV Time).

## Consequências

- A tabela `series` espelha `animes` nos campos de episódios (`numero_episodios`, `episodios_lancados`, `proximo_episodio_em`, `duracao_episodio`), permitindo `COALESCE` transparente em `SELECT_MIDIA` e reaproveitamento integral de `dominio/assistirAgora.ts`, `dominio/itemLista.ts` e do player de trailer.
- A extração dos helpers comuns do TMDB para `Backend/importacao/tmdb.py` mantém `importar_filmes.py` e `importar_series.py` enxutos e consistentes.
