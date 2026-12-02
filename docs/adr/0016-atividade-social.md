# Atividade social: registro de mudanças confirmadas, com carimbos de audiência e marcos

A **Atividade** (`atividades`) anota as mudanças confirmadas na Lista: adição, mudança de estado,
avanço de Progresso, conclusão e, com consentimento, o delta de horas da Steam. Cada confirmação gera
no máximo uma entrada por obra, e avanços seguidos da mesma obra agrupam por até 10 minutos. Ela
existe para o dono e quem o segue verem o que aconteceu dali em diante. A Atividade **não é histórico
de passagens**: a Lista continua decidindo Estado, Progresso e datas, as estatísticas não leem a
Atividade, e o ADR-0003 segue valendo (a Recontagem é contada, não historiada). Não há reconstrução
do passado: o que veio antes do lançamento, de uma importação ou de uma integração não vira entrada.
Uma correção para baixo ajusta só a passagem atual, e falhar ao registrar não impede salvar a Lista.

**Quem vê cada entrada** é decidido na leitura, no `WHERE`, antes do `LIMIT` e do cursor. Dois fatos
ficam gravados na entrada quando ela é aberta e nunca são recalculados para cima: `perfil_publico` (o
autor tinha identidade e estava Público) e `item_compartilhavel` (o Item não estava privado). Reabrir o
perfil ou a obra não republica o que foi registrado fechado; privar a obra apaga o segundo carimbo de
todas as entradas dela.

**A ordem que decide as janelas é um marco, não o relógio.** Uma sequência só (`marcos_sociais`) dá o
`marco` da entrada, o `aceito_marco` do Seguimento e o `desde_marco` do consentimento da Atividade
Steam. "Desde o aceite" e "desde o consentimento" comparam marcos. O relógio de parede do Postgres pode
voltar (WSL2, NTP): comparando horários, um avanço logo depois do aceite sumia para o seguidor novo, e
uma entrada registrada com o relógio adiantado aparecia para quem foi aprovado depois dela. Um avanço
não agrupa numa entrada aberta antes de um aceite (ou de um consentimento Steam) do autor: abre entrada
nova, que cai na janela de quem acabou de chegar. A ordenação das páginas e o cursor continuam por
`(registrado_em, id)`, que é o que a tela mostra.

**Paginação por cursor**, exceção ao `Pagina[T]` do ADR-0011: a Atividade é um fluxo que cresce no
topo enquanto se lê, e a audiência é reavaliada a cada página. `{itens, proximo}`, 20 por página, com
o cursor `registrado_em|id` da última entrada. Sem `total`: contar exigiria aplicar a autorização à
tabela inteira e revelaria quanto existe além do que o leitor pode ver.

**Flag de servidor `SOCIAL_ATIVO`** (env, desligada por padrão). Desligada, as rotas sociais e da
Atividade respondem 404, a escrita da Lista não registra nada e os clientes escondem as entradas
sociais (`social_ativo` em `GET /usuario/perfil` e no `/ping`). Para voltar atrás no lançamento,
desliga-se a flag: Lista e tabelas sociais ficam como estão, sem downgrade destrutivo.

**`JWT_DECODE_LEEWAY = 10`** (`Backend/app.py`): o mesmo relógio que volta cerca de 1 s deixava o
token recém-emitido com `iat`/`nbf` no futuro, e a primeira requisição depois do login respondia 422.
Dez segundos de tolerância na leitura cobrem isso sem estender a validade do token.

## Considered Options

- **Tabela de eventos como fonte da Lista:** daria histórico completo, mas reescreveria a Lista e as
  estatísticas, contra o ADR-0003.
- **Audiência recalculada pelo estado atual:** reabrir o perfil ou a obra republicaria o passado
  fechado.
- **Comparar horários (`registrado_em >= aceito_em`):** depende de um relógio que volta. Foi a primeira
  versão, e o e2e social falhou 1 vez em 15 de um jeito compatível com essa causa.
- **`Pagina[T]` com `total`:** exigiria contar o autorizado inteiro a cada página, e a página 2 mudaria
  quando entradas novas chegassem no topo.

## Consequences

- Entradas de antes da 0026 ficam sem carimbo (`false`): só o dono e quem passar a segui-lo depois
  delas as veem.
- A 0028 deu marcos aos existentes na ordem do horário. No empate, o aceite fica antes da entrada,
  como fazia o `>=`.
- Uma entrada perdida numa falha de gravação não volta: não há fila nem reconstrução.
- A sequência é do usuário da aplicação pelos default privileges, como as tabelas.
