# ADR-0018 — Livros via Open Library e 4º Recorte Livros

- **Status:** Aceito (2026-12-16)
- **Contexto:** Com Filmes (ADR-0016) e Séries (ADR-0017) concluídos, o próximo marco do catálogo é suportar **Livros (`livro`)** usando uma fonte gratuita, aberta e sem credenciais proprietárias.

## Decisões

1. **Fonte de catálogo:** **Open Library** (Internet Archive, CC0, sem chave de API, com `User-Agent` identificado respeitando <= 3 req/s). O modelo de **Works** (`/works/OL...W`) mapeia diretamente para 1 Obra = 1 Mídia no MediaList, evitando duplicatas de edições.
2. **Importação e curadoria:** Consulta paginada `GET /search.json?q=ratings_count:[5 TO *]&sort=readinglog&limit=20&page=N` (~18,5 mil obras populares), exigindo capa (`cover_i`), ano de publicação (`first_publish_year`) e autor (`author_name`). Sinopse hidratada via `GET /works/{olid}.json`. Nota convertida de 0–5 para 0–10 (`ratings_average × 2`, `Nota Open Library`). Gêneros mapeados por tabela curada de `subject` para português (ignorando tags de catalogação não mapeadas).
3. **Capas e CSP:** Capas servidas por `https://covers.openlibrary.org/b/id/{cover_i}-L.jpg`, host adicionado à `img-src` em `vercel.json` e `Web/nginx.conf`.
4. **Recorte de catálogo:** Novo 4º Recorte **`Livros`** (`chave: 'livros'`, `tipos: ['livro']`). No Web, a pílula horizontal fica visível em `lg+` e o seletor compacto abaixo de `lg`.
5. **Estados e progresso:** Reaproveita os 5 rótulos de `manga` (`planejado`, `lendo`, `pausado`, `abandonado`, `lido`; sem `platinado`; Recontagem `Relido N×`). Progresso em modo `unidades` por **páginas** (`progresso_atual` contra `numero_paginas`, unidade `pág`), com estatística `Páginas` no Perfil.
6. **Ficha e filtros:** Ficha enxuta de Obra (`Páginas`, `Autor`, `Idioma original` quando conhecido); filtro parcial por `Autor` no Explorar (`COALESCE(ma.autor, l.autor)`). `isbn13` fica guardado internamente na tabela `livros` para facilitar futura importação CSV (Goodreads/StoryGraph).
7. **Fora de escopo na v1:** Importação externa de lista do usuário, Relações e Sugestões de livros.

## Consequências

- Zero novas variáveis de ambiente ou segredos necessários no deploy/CI.
- `autor` e `idioma_original` são compartilhados via `COALESCE` em `SELECT_MIDIA`, mantendo o contrato enxuto e reaproveitando o motor de busca e progresso já existente.
