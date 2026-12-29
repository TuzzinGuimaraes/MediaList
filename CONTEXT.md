# Contexto: MediaList

Glossário do domínio do MediaList. Define os termos que o código, a API e as conversas
sobre o projeto devem usar. Não descreve implementação: para *como* algo é feito, leia o
código; para *por que* uma decisão foi tomada, leia `docs/adr/`.

O idioma canônico do domínio é o **português**. Rótulos em inglês que aparecem na interface
são texto de apresentação, não sinônimos (ver **Rótulo de estado**).

---

## Mídia

Uma obra do catálogo: um anime, um mangá, um jogo, um filme, uma série ou um livro. É a entidade que os usuários
acompanham, avaliam e colocam nas suas listas.

Toda Mídia tem exatamente um **Tipo de mídia** e existe uma única vez no catálogo,
independente de quantos usuários a acompanham. Título, sinopse, data de lançamento, pôster
e gêneros pertencem à Mídia; nada do que um usuário faz com ela pertence à Mídia.

A **Nota média** e o **Total de avaliações** são as únicas exceções: são propriedades da
Mídia derivadas das **Avaliações** que ela recebeu. A **Nota da fonte** também pertence à
Mídia, mas vem da Importação, não dos Usuários.

### Título

Um anime ou mangá tem até três títulos, todos da fonte: o **inglês**, o **romanizado** (romaji)
e o **original** (japonês). Um filme ou uma série tem até dois títulos: o **inglês** e o **original**. Onde quer
que a Mídia apareça, o **título exibido** é o inglês; sem ele, o romanizado; sem os dois, o original.
O Detalhe mostra os outros títulos abaixo do principal, e a busca procura nos três. Um jogo ou um livro tem um
título só. Não existe título em português.

## Tipo de mídia

Uma das seis naturezas de obra que o sistema conhece: `anime`, `manga`, `jogo`, `filme`, `serie`, `livro`.

O Tipo determina quais atributos específicos a Mídia tem (episódios para anime, capítulos
e demografia para mangá, plataformas para jogo, duração e diretor para filme, temporadas, episódios e emissora para série, páginas e autor para livro), quais **Gêneros**
se aplicam a ela, e quais **Rótulos de estado** são válidos na lista de um usuário.

O Tipo é imutável: uma Mídia não muda de tipo. A adaptação de um mangá em anime são duas
Mídias distintas, não uma que mudou.

## Relação

A ligação entre duas Mídias da mesma obra ou franquia, como a fonte a descreve. Vale nos dois
sentidos, cada um com o seu nome: Sequência ↔ Prequel, Adaptação ↔ Original, Principal ↔ História
paralela ou Spin-off; Versão alternativa, Resumo, Compilação, Contém e Mesmo universo completam as
de anime e mangá, que vêm do AniList e podem cruzar Tipos (a Adaptação de um mangá em anime). Entre jogos há uma só,
**Mesma série**, porque o RAWG não diz qual veio antes nem de que jeito; a ordem é a de lançamento.

A Relação vem da **Importação** e ninguém a edita: cada reimportação de uma Mídia troca as Relações
dela pelas da fonte. Uma obra relacionada que ainda não está no Catálogo aparece só com título, Tipo
e o link da fonte; obra adulta não aparece.

## Sugestão

Um anime ou mangá do Catálogo indicado ao Usuário pelo gosto dele, com o motivo. Parte das
**sementes**: os Itens de anime e mangá com **Nota pessoal** 8 ou mais, ou Favoritos. Cada semente
traz as obras que o AniList recomenda a partir dela (as 10 mais votadas, gravadas pela
**Importação**). Pesa mais a recomendação mais votada e a semente de nota mais alta (o Favorito sem
nota pesa como 9), e a obra recomendada por várias sementes soma os pesos. O motivo cita a semente
que mais pesou: "porque você deu 9 a Frieren" ou "porque Frieren é Favorito". O Favorito com Nota
pessoal abaixo de 8 pesa a nota (e o motivo diz "é Favorito"). No empate de pesos, vem antes a obra
mais popular na fonte, o que só vale para anime (o mangá não guarda popularidade).

Não vira Sugestão a obra que já está na **Lista pessoal** (em qualquer Estado de consumo), a adulta,
a que não está no Catálogo e a ligada a uma semente por uma **Relação**. Sem 12 Sugestões, a faixa
completa com o Em alta, com o motivo "Em alta". É calculada na leitura: uma nota nova já muda as
Sugestões. Jogo não tem Sugestão. O destaque "Continue com a Sequência" do Detalhe não é Sugestão.

## Catálogo

O conjunto de todas as Mídias conhecidas pelo sistema. O Catálogo é populado por
**Importação** a partir de fontes externas, não por cadastro manual de usuários comuns.

### Conteúdo adulto no Início

Obras com conteúdo adulto ou sexual continuam no Catálogo (acháveis no Explorar, na Busca e na
Lista pessoal de quem já as acompanha), mas ficam de fora das faixas de descoberta e ranking do
**Início** (Destaques, Em alta, Top 10, Maiores notas, Lançamentos recentes, Porque você curte,
Mais adicionados, Mais concluídos e Sugestões) e das **Relações**. As faixas da Lista pessoal do
próprio Usuário no Início (Continuar e Para assistir agora) mantêm os itens que ele acompanha.

O critério combina a marcação da fonte de cada Tipo de mídia com os gêneros bloqueados (`Ecchi`,
`Hentai`, `Erotica`):
- **Anime / Mangá:** `isAdult` do AniList (`classificacao_etaria = '18'` / `adulto`) ou gênero bloqueado.
- **Filme / Série:** `adulto` do TMDB.
- **Jogo:** `ESRB: Adults Only` (mantendo `ESRB: Mature`) ou `adulto` (tags NSFW/eroge/hentai no RAWG ou descritor explícito da loja Steam).
- **Livro:** `adulto` (assuntos eróticos/pornográficos no Open Library).

Os gêneros bloqueados também não geram carrossel "Porque você curte \<gênero\>" no Início.

## Importação

O processo de trazer Mídias de uma fonte externa para o Catálogo. Uma Mídia importada
carrega o identificador da fonte de origem, o que torna a Importação repetível: reimportar
atualiza a Mídia existente em vez de duplicá-la.

Cada execução retoma, por Tipo de mídia, de onde a anterior parou (o cursor da Importação),
em vez de recomeçar do início. Uma página que falha (ou o banco fora do ar no meio dela) não
avança o cursor e encerra aquele Tipo, para não abrir buracos; um item que falha sozinho não
derruba a página. Ao chegar ao fim da fonte, o cursor volta ao início e a Importação passa a
atualizar as Mídias já importadas.

No RAWG (jogos) o cursor é a próxima página, na ordem de popularidade do RAWG, sem teto: cresce
até a fonte acabar. Jogo sem capa ou sem data de lançamento é pulado (contado à parte, não é
falha). Antes de criar um jogo, a Importação procura entre os jogos que vieram da loja da Steam
(sem identificador do RAWG) um com o mesmo título (sem caixa, acento nem pontuação) e o mesmo
ano; se o RAWG confirmar a mesma `steam_appid` nas lojas do jogo, os dois são a mesma Mídia, que
ganha os dados do RAWG. O AniList (anime e mangá) não dá página acima de
100 (5000 obras por consulta), então tem duas passadas por Tipo, cada uma com o seu cursor:

- **Crescimento**, sem fim: segue a ordem de popularidade a partir da última obra importada
  (a **fronteira**: popularidade, id e quantas obras com essa popularidade já vieram), em
  janelas que nunca passam da página 100. As obras empatadas na popularidade da fronteira vêm
  antes das menos populares. No fim do AniList, recomeça do topo e atualiza as obscuras na volta.
- **Atualização das populares**: algumas páginas por dia (10 por padrão), em rodízio pelas
  páginas 1–100 por popularidade, para as 5000 mais populares não ficarem paradas.

Se o AniList recusar uma página pelo limite de páginas, é o fim da janela, não uma falha. Uma
obra que muda de popularidade entre execuções e pula a fronteira pode ficar de fora até a volta
seguinte (meses, nos mangás); as 5000 mais populares não sofrem com isso, porque a atualização
as cobre.

Nos animes há ainda uma terceira passada, sem cursor: a **Temporada** atual e as 4 seguintes vêm
inteiras todo dia (sem os adultos), para o Catálogo ter todos os animes anunciados e não só os
populares. Uma Temporada que falha não impede as outras nem mexe no cursor. Temporadas passadas
não são completadas.

No TMDB (**filmes** e **séries**), a Importação também usa duas passadas com cursor (ADR-0016 e ADR-0017), porque o
`/discover/*` trava em 500 páginas: **Atualização dos populares** em rodízio de páginas por
popularidade e **Crescimento** ordenado por popularidade a partir do Daily ID Export diário do TMDB
(`movie_ids_*.json.gz` e `tv_series_ids_*.json.gz`), pulando obras adultas, sem pôster ou sem data de
lançamento (além de `video=true` em filmes e `Talk Show`, `News` e animações japonesas em séries).
Cada filme traz detalhes, diretor, `imdb_id`, coleção e trailer; cada série traz temporadas, episódios,
episódios lançados, próximo episódio, emissora, criador, `imdb_id` e trailer.

No Open Library (**livros**), a Importação percorre páginas ordenadas por popularidade
(`ratings_count:[5 TO *]`, `sort=readinglog`) com cursor (`tipo_midia = 'livro'`), pulando obras sem capa,
sem ano de publicação ou sem autor, e hidrata a sinopse em `/works/{olid}.json` (ADR-0018).

## Integração

A conta pública do Usuário numa plataforma externa (AniList, MyAnimeList, Steam) ou o arquivo oficial
exportado dela (XML do MyAnimeList, `.zip` do Letterboxd), sem senha nem OAuth (ADR-0015, ADR-0016). Importar por uma
Integração traz os itens da lista dele na plataforma para a **Lista pessoal**: primeiro uma
**prévia** (novos, atualizados e "Não encontrados"), que só grava ao confirmar. Confirmar é
tudo ou nada: falhou no meio, nenhum Item muda e a prévia continua valendo. Uma importação lê
no máximo 5000 itens da plataforma; lista maior é recusada (`lista_grande_demais`).

A Integração **nunca apaga trabalho do Usuário**: o Progresso fica com o maior valor, o Estado
de consumo só muda se o Progresso subiu, a nota da plataforma só entra onde não há Nota
pessoal, e comentário, Favorito, Recontagem e Avaliações não são tocados (nem quando a
plataforma leva ao total um Item que já tinha conclusão: vira Concluído sem somar Recontagem). Em jogos, só as horas
(a maior) e `na_fila` → `jogando`; Zerado e Platinado nunca vêm da plataforma.

Obra da lista que falta no Catálogo entra por **Importação** sob demanda, da mesma fonte do
Catálogo (AniList para anime e mangá, RAWG para jogo, TMDB para filme). O que não casa com segurança fica em
**Não encontrados** (título e link), sem palpite; `idMal` que o AniList dá para mais de uma
obra também. O link só sai se for `https://` da própria plataforma (AniList, MyAnimeList, Steam, RAWG, Letterboxd, TMDB).

No **Letterboxd**, a importação usa o `.zip` oficial exportado pelo Usuário (`watched.csv`,
`watchlist.csv`, `ratings.csv` e `diary.csv`; curtidas e resenhas ficam de fora), com notas
multiplicadas por 2 (0,5–5 → 1–10), sem regressão de `assistido` para `planejado`, preenchendo data
de conclusão vazia e mantendo o maior valor de Recontagem do diário. O casamento procura primeiro no
Catálogo local, depois no TMDB (ano exato único, ou ±1 ano somente com título normalizado idêntico e
candidato único) e por fim no Vínculo global (`boxd.it`); o que excede o orçamento de buscas externas
fica pendente para reenvio após confirmar.

Da Steam vêm os jogos já abertos (`playtime_forever` > 0), com as horas arredondadas e no mínimo 1,
gravadas no `progresso_atual` como em todo jogo. Ela não tem prévia: **sincroniza** todo dia e por "Sincronizar agora"; jogo
ainda não casado com o Catálogo fica **pendente** para a próxima sincronização. Jogo que o RAWG
não reconhece entra pela loja da Steam (a Mídia guarda a `steam_appid`, e a Importação do RAWG
que trouxer a mesma appid atualiza essa Mídia em vez de criar outra); o que a loja diz que não é
jogo (software, DLC, trilha sonora) é ignorado, fora de "Não encontrados".

A sincronização da Steam também lê as **Conquistas** de cada jogo casado: no job diário, as do jogo
nunca lido e as do jogo cujas horas subiram desde a última leitura; no "Sincronizar agora", só as
dos jogos de horas que subiram, com o que sobrar do orçamento. Jogo sem conquistas e "Detalhes dos
jogos" privados não são falha; a leitura que falha mantém a anterior e não impede as horas.

Um Não encontrado pode ser **vinculado** pelo próprio Usuário a uma Mídia do Catálogo do mesmo
Tipo (Steam só jogo; AniList e MAL, o anime ou o mangá do item). O **Vínculo** é global: vale na
hora para todo Usuário com o mesmo item na mesma plataforma, é reserva (só vale quando a fonte
não casa o item; nunca troca um casamento que a fonte fez) e já leva o Item para a Lista de quem
vinculou, pelas mesmas regras da importação. O
admin vê os Vínculos com autor e data e pode desfazer um errado; desfazer não apaga Itens, só faz
a próxima importação voltar a dar Não encontrado.

O **Casamento** é achar a Mídia de cada item da plataforma, sempre na mesma ordem: a **busca**
da plataforma casa primeiro e o Vínculo só vale para o que ela não casa; o que nenhum dos dois
casa é Não encontrado. Ao aplicar, os casados pela busca vêm antes dos casados pelo Vínculo.
A busca varia por plataforma: no AniList e no MAL é o Catálogo mais a obra que a fonte traz para
importar; na Steam é o casamento já gravado da appid, a appid no Catálogo, o RAWG e a loja, nessa
ordem e dentro do orçamento (o que não coube fica pendente, e o ignorado some). "Busca" é o
casamento da plataforma; "fonte" continua sendo a fonte externa de onde a obra vem.
O **Resultado da integração** é o que uma prévia, um confirmar ou uma sincronização deixa para o
Usuário: novos, atualizados, os Não encontrados e o total deles (na Steam, também os pendentes).
O último fica guardado na conta com **todos** os Não encontrados (até 5000), e qualquer um deles
pode ser vinculado; a tela recebe só os 100 primeiros e o total ("e mais N"). Vincular tira o
item do Resultado e baixa o total.

## Recorte de catálogo

O agrupamento de Tipos de mídia que o usuário está visualizando no momento: `animanga`
(animes e mangás juntos), `jogos`, `filmes` (filmes e séries juntos) ou `livros`.

**É estado de interface, não de domínio.** Não existe no backend, não é persistido na conta
do usuário e não altera o que está armazenado — apenas filtra o que a tela mostra. Duas
pessoas com Recortes diferentes veem o mesmo Catálogo.

> Não confundir com **sessão**, que neste projeto significa a sessão autenticada (login,
> token, logout). O Recorte de catálogo não tem relação com autenticação.

Na interface aparece só como o valor ("Anime & Mangá", "Jogos", "Filmes & Séries", "Livros"); a palavra Recorte não vai
para a tela, e o leitor de tela diz "Catálogo".

---

## Usuário

Uma pessoa cadastrada no sistema. Tem uma **Lista pessoal**, escreve **Avaliações**,
tem um único **Nível de acesso** e, se escolher, um **Perfil social**.

## Senha temporária

A senha que o admin gera para um Usuário que esqueceu a dele (`make redefinir-senha
EMAIL=...`), já que o sistema não manda email. É aleatória, vale por 24 h e encerra as
sessões abertas do Usuário. Quem entra com ela só consegue trocar a senha ou sair da conta:
na interface aparece a tela "Defina sua nova senha", e a API recusa o resto com
`troca_de_senha_obrigatoria`. Vencida, não vale para nada: não entra nem serve para a
troca, como uma senha errada, e o admin gera outra.

Não confundir com a recuperação por token (`/auth/esqueci-senha`), que depende de email e
fica para o ticket 25.

## Nível de acesso

O que o Usuário pode fazer além do uso comum, em ordem crescente: `usuario` < `admin`. Todo
cadastro novo é `usuario`.

O `admin` pode tudo: moderar Avaliações, ativar ou desativar Usuários, criar, editar e excluir Notícias,
registrar Atualizações de mídia, editar e excluir Mídias e mudar o Nível dos outros. O
`usuario` não pode nada disso. Ninguém ativa, desativa ou muda o Nível de si mesmo, nem de
outro `admin`.

---

## Lista pessoal

O conjunto de Mídias que um Usuário acompanha. Cada Mídia aparece **no máximo uma vez** na
Lista de um Usuário, como um **Item de lista**.

A Lista pessoal é lida pelos outros membros pelo **Perfil social**, conforme a **Audiência**. Itens
individuais podem ser marcados como **privados** e ficam ocultos para todos menos o dono, em qualquer
Audiência.

## Item de lista

O vínculo entre um Usuário e uma Mídia: o registro de que aquela pessoa acompanha aquela
obra. Carrega o **Estado de consumo**, o **Progresso**, a **Nota pessoal**, se é Favorito,
se é privado, as datas de início e conclusão, e um comentário particular.

Um Item de lista representa o **estado atual**, não o histórico. Ver **Recontagem**.

## Conquista

Um objetivo de um jogo na plataforma (hoje só a Steam), com nome, descrição, ícone, se é oculta e a
**raridade** (quantos % dos jogadores a têm). É da plataforma e só de leitura: só a sincronização da
**Integração** escreve, e o Usuário não marca nem desmarca conquista. O jogo tem o esquema das
conquistas (compartilhado entre os Usuários); o **Item de lista** do jogo guarda quais o Usuário
obteve e quando ("34/50 conquistas"). Conquista oculta não obtida não mostra nome nem descrição.
O Usuário pode **destacar** no Perfil até 6 conquistas obtidas; a que a Steam deixa de listar
como obtida sai dos destaques. Ter todas as conquistas sugere **Platinado**, sem marcar sozinho.

## Estado de consumo

Em que ponto do acompanhamento o Usuário está com aquela Mídia. São seis estados,
independentes de Tipo de mídia:

| Estado | Significado |
|---|---|
| **Planejado** | Pretende consumir, ainda não começou |
| **Em progresso** | Está consumindo agora |
| **Pausado** | Começou, parou temporariamente, pretende voltar |
| **Abandonado** | Começou, parou, não pretende voltar |
| **Concluído** | Chegou ao fim |
| **Platinado** | Concluído com completude total. Exclusivo de jogos |

**Platinado é um refinamento de Concluído**, não um sétimo estado paralelo: todo Item
platinado está concluído. Qualquer contagem de "concluídos" inclui os platinados.

Na interface aparece como **Status** ("Status: Em progresso"). O código e o domínio seguem
com Estado de consumo; o status de lançamento da obra (em exibição, finalizado...) aparece
como **Situação**, para não colidir.

## Rótulo de estado

O nome que um **Estado de consumo** recebe para um **Tipo de mídia** específico. O estado é
o mesmo; a palavra muda com o tipo da obra.

| Estado de consumo | anime | manga | jogo | filme | serie | livro |
|---|---|---|---|---|---|---|
| Planejado | `planejado` | `planejado` | `na_fila` | `planejado` | `planejado` | `planejado` |
| Em progresso | `assistindo` | `lendo` | `jogando` | `assistindo` | `assistindo` | `lendo` |
| Pausado | `pausado` | `pausado` | `pausado` | `pausado` | `pausado` | `pausado` |
| Abandonado | `abandonado` | `abandonado` | `abandonado` | `abandonado` | `abandonado` | `abandonado` |
| Concluído | `completo` | `lido` | `zerado` | `assistido` | `assistido` | `lido` |
| Platinado | — | — | `platinado` | — | — | — |

Um Rótulo só é válido para o Tipo da Mídia do Item: um anime nunca está `platinado` nem
`jogando`.

Os textos em inglês da interface (`Current`, `Completed`, `Planning`, `Paused`, `Dropped`,
`Platinum`) são a tradução de apresentação do **Estado de consumo**, não Rótulos de estado
e não termos do domínio.

## Progresso

Quanto da Mídia o Usuário já consumiu, em unidades do Tipo: episódios para anime e série, capítulos
para mangá, páginas para livro.

**Jogos e filmes não têm Progresso mensurável** — não existe uma contagem total contra a qual medir,
então um Item de jogo ou de filme tem Estado de consumo mas não fração completada. Um Item de jogo
aceita o número de horas jogadas, mas **horas não medem Progresso**: nenhuma quantidade
delas leva o Item a Concluído. Filmes não têm campo de progresso nem horas no Item; nas Estatísticas
do Perfil, exibem **Horas assistidas** calculadas pela duração dos filmes concluídos e suas recontagens.

O Progresso nunca excede o total da Mídia. Quando o total é conhecido, **Concluído ⇔
Progresso = total** (ADR-0009): atingir o total leva o Item a **Concluído**, baixar dele
devolve o Item a **Em progresso**, e escolher Concluído leva o Progresso ao total. Sem total
conhecido, o Estado de consumo não segue o Progresso.

## Episódios lançados

Quantos episódios de um anime ou série em exibição já foram ao ar. Em animes, quem grava é a leitura de hora em hora
da **Atualização de mídia** de episódio novo; em séries, a Importação diária do TMDB (a partir das temporadas regulares e `last_episode_to_air`). Enquanto ainda não foi lido, o número é
desconhecido (não zero). Não é o total da Mídia: o total é quantos episódios a obra terá.

## Atraso

Quantos episódios o Usuário está atrás num anime ou série em exibição: **Episódios lançados − Progresso**
de um Item em **Em progresso**. Zero é **em dia** (Progresso à frente dos Episódios lançados
também conta como em dia). Sem Episódios lançados conhecidos, não há Atraso.

## Recontagem

Quantas vezes o Usuário reconsumiu uma Mídia depois de concluí-la pela primeira vez —
reassistir um anime, reler um mangá, rejogar um jogo.

Na interface aparece pelo Tipo: "Reassistido N×" (anime, filme e série), "Relido N×" (mangá e livro) e
"Rejogado N×" (jogo).

**O sistema conta recontagens, não guarda o histórico delas.** Um Item de lista tem um único
par de datas de início e conclusão, sobrescrito a cada nova passagem. Consequência
deliberada: as datas de um Item recontado descrevem a passagem mais recente, não a primeira.

Voltar a **Concluído** um Item que já tinha data de conclusão é uma nova passagem: soma uma
Recontagem e a data de conclusão passa a ser a de hoje, salvo se o Usuário informar outra
(ADR-0009). Sair de Concluído não apaga a data. Voltar a Concluído no mesmo dia da conclusão
anterior não soma Recontagem: é desfazer um toque errado, não uma nova passagem.

---

## Escala das notas

**Avaliação**, **Nota pessoal** e **Nota da fonte** usam a mesma escala: de 0 a 10, com no
máximo uma casa decimal (8,5 vale; 8,55 é recusada, não arredondada). A **Nota média**, que
é calculada, pode ter mais casas, e a interface a mostra com uma.

## Nota pessoal

A nota que o Usuário dá a uma Mídia dentro da sua **Lista pessoal**. É só um número, sem
texto, e pertence ao **Item de lista**.

Serve para o próprio Usuário: alimenta as estatísticas e a nota média do perfil dele. **Não
influencia a Nota média da Mídia.**

## Avaliação

A resenha pública que um Usuário escreve sobre uma Mídia: nota, título e texto. Recebe
curtidas e descurtidas de outros Usuários.

Cada Usuário escreve **no máximo uma** Avaliação por Mídia. As Avaliações de uma Mídia são
o que produz a sua **Nota média**.

> **Nota pessoal e Avaliação são conceitos distintos e podem divergir.** O mesmo Usuário
> pode ter Nota pessoal 9 e Avaliação 6 para a mesma Mídia: a primeira conta no perfil dele,
> a segunda na nota pública da obra. Não são sinônimos e não devem ser sincronizadas.

## Nota média

A média das notas das **Avaliações** de uma Mídia. É a nota pública da obra, e na interface
aparece como "Nota dos Usuários".

É calculada das Avaliações, nunca gravada: criar, editar ou apagar uma Avaliação muda a Nota
média na hora. Deriva exclusivamente de Avaliações: uma Mídia que ninguém avaliou não tem
Nota média (nem zero), mesmo que muitos Usuários tenham dado **Nota pessoal** a ela, e mesmo
que ela tenha **Nota da fonte**.

Ordenar por "mais bem avaliadas" usa a Nota média e, quando a Mídia não tem Avaliações, a
**Nota da fonte** no lugar dela. Mídia sem nenhuma das duas vai para o fim. Na tela, cada
nota aparece com o seu rótulo, sem se misturarem.

## Nota da fonte

A nota que a fonte externa dá à Mídia: a do AniList para animes e mangás, a da RAWG para
jogos, a do TMDB para filmes e séries e a do Open Library para livros. Chega pela **Importação**, que é a única que a grava, e cada reimportação a atualiza.
A origem é a fonte de onde a Mídia foi importada.

Não é **Nota média** (não vem de Avaliações do MediaList e não entra na conta delas) nem
**Nota pessoal** (não pertence a nenhum Usuário). Aparece com o nome da fonte ("Nota
AniList", "Nota RAWG", "Nota TMDB", "Nota Open Library"), separada da Nota média. Uma Mídia sem Nota média mostra só a Nota da
fonte; sem nenhuma das duas, não mostra nota alguma.

## Popularidade

Quantos Usuários têm a Mídia na sua **Lista pessoal**, em qualquer Estado de consumo.

Mede alcance, não qualidade — é independente da **Nota média**. Uma Mídia muito adicionada
e mal avaliada é popular.

## Popularidade da fonte

Quantas pessoas acompanham a Mídia na fonte externa: a popularidade do AniList, para animes.
Chega pela **Importação**, que é a única que a grava. Não é **Popularidade** (que conta Usuários
do MediaList), como a **Nota da fonte** não é a **Nota média**. Ordena os "Mais esperados" da
**Temporada**, já que poucos Usuários do MediaList não bastam para ordenar o que ainda vai estrear.

## Temporada

O trimestre de estreia de um anime, como a indústria japonesa divide o ano: **inverno**
(janeiro–março), **primavera** (abril–junho), **verão** (julho–setembro) e **outono**
(outubro–dezembro). É a estação mais o ano, e na interface aparece só assim ("Inverno 2027"),
sem os meses. Só anime tem Temporada.

A Temporada vem do AniList pela **Importação**. Sem ela, é **estimada** pelo mês da data de estreia,
e a interface avisa ("temporada estimada": pela data de estreia, pode estar errada) até a
Importação trazer a do AniList. Estreia sem mês conhecido não dá Temporada.

A página Temporada mostra os animes de uma Temporada: séries na grade principal (TV, TV curto,
ONA e formato desconhecido) e filmes, especiais, OVAs e clipes musicais à parte, em "Filmes e especiais". Vai da
mais antiga do Catálogo até 4 depois da atual.

### Calendário

Na Temporada atual, a aba Calendário mostra os episódios de anime dos próximos 7 dias, de "Hoje"
em diante, no fuso de quem vê (o horário é o da exibição no Japão, convertido). Os já exibidos vêm
das **Atualizações de mídia** de episódio; o próximo episódio de cada anime, da data em que
ele sai. O que já saiu aparece marcado "foi ao ar". O filtro "Só os meus" deixa só os animes da
**Lista pessoal** em Em progresso ou Planejado, ou Favoritos, e começa ligado quando algum episódio
da semana é de um deles. "A seguir dos seus" é o próximo episódio, ainda não exibido, de um desses.

---

## Notícia

Uma publicação editorial dirigida a todos os Usuários, escrita por quem tem poder de criar
conteúdo. Não pertence a nenhuma Mídia específica.

Qualquer `admin` edita ou exclui qualquer Notícia. Editar não gera Notificação: a Notícia só
passa a mostrar "editada em <data>". Excluir apaga de vez, com as Notificações dela.

## Atualização de mídia

Um aviso vinculado a uma Mídia específica — episódio novo, capítulo novo, mudança de status
da obra. Diferente da **Notícia**, que é geral.

A de **episódio novo** de anime é automática: de hora em hora, o MediaList lê no AniList os
episódios que foram ao ar desde a última leitura (uma hora sem leitura é recuperada na seguinte,
até 7 dias) e publica "Episódio N de <anime> foi ao ar" para cada anime do Catálogo, uma vez só
por episódio. A estreia (episódio 1) vai a quem tem o anime em Em progresso ou Planejado; os
outros episódios, só a Em progresso; quem o favoritou recebe sempre, qualquer que seja o Estado de consumo.
Na mesma leitura, o anime fica com a Situação, o total de episódios, quantos já foram ao ar e
quando sai o próximo. O admin ainda pode registrar uma Atualização à mão; nela, recebe quem tem a
Mídia em Em progresso ou Planejado, ou como Favorito.

## Notificação

A entrega de uma **Atualização de mídia** ou de uma **Notícia** a um Usuário, com a marca de
lida ou não lida. A Atualização (ou a Notícia) é o fato; a Notificação é o fato chegando a
alguém. A de Notícia vai a todo Usuário ativo, menos o autor.

No app, a Notificação de Notícia também chega como **push**, para quem deixou ligado "Avisar
sobre Notícias" (`avisar_noticias`). A de episódio novo chega como push para quem deixou ligado
"Avisar sobre episódios novos" (`avisar_episodios`): até 2 episódios numa leitura, um push por
episódio; 3 ou mais, um só ("3 episódios novos na sua lista"). O antigo `notificacoes_ativas` das
preferências não tem efeito.


---

## Perfil social

A face do Usuário para os outros membros: **nome de exibição** (editável), **@** e **Audiência**.
Só quem tem conta e está logado lê perfis; não há leitura anônima. A conta antiga não tem Perfil
social até escolher um: fica privada e fora da busca. O visitante autorizado vê a Lista atual sem os
Itens privados, com estado, Progresso e Favoritos, e a Atividade que pode ver. Nunca vê e-mail, notas
pessoais, comentários, datas, integrações, estatísticas, conquistas nem contatos.

### @

O identificador público e único do Perfil social: de 3 a 20 letras minúsculas, dígitos ou `_`. É
escolhido uma vez e não muda (o link do perfil é `/u/<@>`). A busca de pessoas é só pelo começo do
@, nunca por e-mail ou nome.

### Audiência

Quem vê a Lista e a Atividade de um Perfil social: **Público** (qualquer membro logado; seguir é
imediato) ou **Privado** (só quem tem o Pedido aceito; os outros veem só nome, @ e o estado do próprio
Pedido). Fechar o perfil tira o acesso de todos os seguidores, menos os que o dono mantém. Publicar
converte os Pedidos pendentes em Seguimentos a partir dali. O Item marcado como privado fica só do dono
em qualquer Audiência.

### Seguimento

Um membro seguindo um Perfil social, para receber a Atividade dele no Início. É unilateral (não é
amizade) e começa no **aceite**: o seguidor só vê a Atividade aberta depois dele, inclusive no Perfil
de um Privado. Deixar de seguir, ser removido pelo dono ou bloquear apaga o Seguimento, e seguir de
novo começa outro, sem o passado. O dono vê os próprios seguidores e quem segue; ninguém vê os de
outra pessoa. Não confundir com o **Vínculo** das Integrações (o casamento global de um Não
encontrado com uma Mídia).

### Pedido

O pedido para seguir um Perfil Privado, aceito ou recusado só pelo dono, nas Notificações, mas fora
delas: marcar avisos como lidos não decide um Pedido. Há um por par. Cancelar não impõe espera; a
recusa não é anunciada e impede novo Pedido por 7 dias (seguir o perfil que ficou Público não é Pedido
e vale na hora).

### Bloqueio

Um membro impedindo outro, nos dois sentidos: nenhum acha o outro na busca, lê o perfil ou segue. Bloquear
desfaz os Seguimentos e Pedidos entre os dois; desbloquear não os restaura.

### Atividade

O registro social das mudanças confirmadas na Lista: adição, mudança de estado, avanço de Progresso,
conclusão e, só com autorização separada, o aumento de horas da Steam entre duas sincronizações. Uma
confirmação gera no máximo uma entrada por obra, e avanços seguidos da mesma obra agrupam por até 10
minutos. Não é histórico de passagens nem substitui a Lista (ver **Recontagem** e o ADR-0019): o que veio
antes, as importações e as integrações não viram entrada. O dono vê toda a própria Atividade e pode
ocultar uma entrada; os outros veem só o que a Audiência e o Seguimento permitem.

Não confundir com a **Notificação**: a Notificação é um aviso entregue a alguém (Atualização de mídia,
Notícia), com lida e não lida; a Atividade é o que uma pessoa fez, lido por quem tem acesso, sem aviso
nem push.
