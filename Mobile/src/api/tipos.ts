// Tipos da API: reexportados de contrato/api.d.ts, gerado do OpenAPI do Backend com
// `make api-tipos` (ADR 0011). Não escrever tipo de resposta à mão aqui; os que não vêm
// da API (CartaoMidia, NotasDaMidia, DadosAvaliacao) são recortes dos gerados.

import type { components } from '../../../contrato/api';
import type { TipoMidia } from '@dominio/estadoConsumo';
import type { TitulosDaMidia } from '@dominio/midia';
import type { DadosAvaliacao, Midia, NivelAcesso, NotasDaMidia, RelacaoDaMidia, Sugestao } from '@dominio/tipos';

type Esquemas = components['schemas'];

// Os recortes que o domínio também lê moram em dominio/tipos.ts.
export type { DadosAvaliacao, Midia, NivelAcesso, NotasDaMidia, RelacaoDaMidia, Sugestao, TipoMidia };

// Erro

/** Envelope de todo erro da API: `{erro, codigo, detalhes?}`. */
export type Erro = Esquemas['Erro'];
export type CodigoErro = Esquemas['CodigoErro'];

// Sessão e Usuário

/** `usuario` da resposta de POST /auth/login. */
export type UsuarioSessao = Esquemas['UsuarioDaSessao'];
/** POST /auth/login. `refresh_token` é null quando o banco não gravou o refresh (ADR 0006). */
export type RespostaLogin = Esquemas['RespostaLogin'];
export type RespostaRefresh = Esquemas['RespostaRefresh'];
/** O que o formulário de registro do app manda em POST /auth/registro. */
export type DadosRegistro = Pick<Esquemas['CorpoRegistro'], 'nome_completo' | 'email' | 'senha'> &
  Partial<Pick<Esquemas['CorpoRegistro'], 'arroba' | 'nome_exibicao' | 'visibilidade'>>;
export type RespostaRegistro = Esquemas['UsuarioCriado'];
export type RespostaMe = Esquemas['RespostaMe'];
export type RespostaPermissoes = Esquemas['RespostaPermissoes'];
/** GET /usuario/estatisticas: uma linha por Tipo de mídia presente na Lista pessoal. */
export type RespostaEstatisticas = Esquemas['RespostaEstatisticas'];
/** GET /usuario/perfil: o Perfil com `social_ativo`, a flag dos recursos sociais no servidor. */
export type RespostaPerfil = Esquemas['RespostaPerfil'];
/** GET /atividade?escopo=eu: o histórico próprio, 20 por página, com o cursor da seguinte. */
export type RespostaHistorico = Esquemas['RespostaHistorico'];
export type EntradaHistorico = Esquemas['EntradaHistorico'];
export type EntradaAtividade = Esquemas['EntradaAtividade'];
export type PaginaDeAtividade = Esquemas['PaginaDeAtividade'];

/** GET /ping: `social_ativo` antes do login, para o cadastro. */
export type Ping = Esquemas['Ping'];
export type AtividadeSteam = Esquemas['AtividadeSteam'];

// Perfil social (spec perfil-social)

export type Identidade = Esquemas['Identidade'];
export type RespostaIdentidade = Esquemas['RespostaIdentidade'];
export type RespostaBusca = Esquemas['RespostaBusca'];
/** GET /social/perfis/<arroba>: identidade mínima e, no público, os Itens não privados. */
export type RespostaPerfilVisitado = Esquemas['RespostaPerfilVisitado'];
export type ItemVisivel = Esquemas['ItemVisivel'];
/** POST /social/perfis/<arroba>/seguir e DELETE .../pedido: a relação do visitante depois da ação. */
export type RespostaRelacao = Esquemas['RespostaRelacao'];
/** GET /social/pedidos: os pendentes recebidos, fora das Notificações. */
export type RespostaPedidos = Esquemas['RespostaPedidos'];
export type Pedido = Esquemas['Pedido'];
/** GET /social/{seguidores,seguindo,bloqueios}: as listas do dono (ticket 04). */
export type RespostaPessoas = Esquemas['RespostaPessoas'];
export type Pessoa = Esquemas['Pessoa'];
/** GET /social/identidade/publicacao: quantos pedidos pendentes viram seguidores ao publicar. */
export type RespostaPublicacao = Esquemas['RespostaPublicacao'];
export type EdicaoIdentidade = Esquemas['EdicaoIdentidade'];

// Mídias

/** GET /midias/<id>: a Mídia com as Atualizações de mídia recentes. */
export type MidiaDetalhe = Esquemas['MidiaDetalhe'];
/** Linha de GET /midias/populares (view vw_midias_populares). */
export type MidiaPopular = Esquemas['MidiaPopular'];
export type RespostaTrending = Esquemas['RespostaTrending'];
export type RespostaPopulares = Esquemas['RespostaPopulares'];
/**
 * O envelope `Pagina[T]` do contrato (`Backend/contrato.py`): `total` conta todas as páginas.
 * O OpenAPI só tem as instâncias (`PaginaMidia`, `PaginaNoticia`...), cada uma com nome próprio;
 * o genérico fica aqui, conferido contra elas logo abaixo.
 */
export type Pagina<T> = { itens: T[]; pagina: number; por_pagina: number; total: number };
/** Uma página de GET /midias. */
export type PaginaMidias = Esquemas['PaginaMidia'];
/** GET /midias/<id>/distribuicao: quantos Usuários têm a Mídia em cada Rótulo de estado. */
export type RespostaDistribuicao = Esquemas['RespostaDistribuicao'];
/** GET /midias/<id>/relacoes: as Relações já nos dois sentidos, com o Status do Usuário em cada obra. */
export type RespostaRelacoes = Esquemas['RespostaRelacoes'];
/** GET /sugestoes: até 12 Sugestões em ordem, cada uma com o motivo. */
export type RespostaSugestoes = Esquemas['RespostaSugestoes'];
export type Genero = Esquemas['Genero'];
export type RespostaGeneros = Esquemas['RespostaGeneros'];
/** GET /midias/facetas: os valores dos filtros e a Temporada mais antiga do Catálogo. */
export type RespostaFacetas = Esquemas['RespostaFacetas'];
export type OrigemNota = NonNullable<Midia['origem_nota']>;
/** GET /midias/calendario: os episódios exibidos e os próximos da janela, pelo instante. */
export type RespostaCalendario = Esquemas['RespostaCalendario'];

/**
 * Valores de `ordem` de GET /midias que o app usa. `popularidade` fica de fora: é a mesma
 * chave de `mais_adicionados` (total_usuarios) no Backend.
 */
export type OrdemCatalogo = Exclude<NonNullable<Esquemas['ConsultaMidias']['ordem']>, 'popularidade'>;

/** O que o card de Mídia lê: serve para qualquer listagem (Mídia, populares, Item de lista). */
export type CartaoMidia = TitulosDaMidia & Pick<Midia, 'id_midia' | 'tipo' | 'poster_url'> & NotasDaMidia;

// Avaliações

/** Item de GET /avaliacoes/<id_midia>. */
export type Avaliacao = Esquemas['AvaliacaoDaMidia'];
/** Uma página de GET /avaliacoes/<id_midia>. */
export type PaginaAvaliacoes = Esquemas['PaginaAvaliacaoDaMidia'];
/** GET /midias/<id>/notas: as 10 faixas de nota e a Avaliação do Usuário logado (ou null). */
export type RespostaNotas = Esquemas['RespostaNotas'];
export type AvaliacaoCriada = Esquemas['AvaliacaoCriada'];
export type AvaliacaoEditada = Esquemas['AvaliacaoEditada'];

// Lista pessoal

/** Item de GET /lista: a Mídia (parte dos campos) mais os campos do Item de lista. */
export type ItemLista = Esquemas['ItemLista'];
export type RespostaLista = Esquemas['RespostaLista'];
/** GET /lista/<id_lista>/conquistas: as conquistas da Steam do jogo do Item, na ordem do Detalhe. */
export type RespostaConquistasDoItem = Esquemas['RespostaConquistasDoItem'];
export type ConquistaDoItem = Esquemas['ConquistaDoItem'];
export type RespostaDestaques = Esquemas['RespostaDestaques'];
export type ConquistaEmDestaque = Esquemas['ConquistaEmDestaque'];
export type ConquistaDoSeletor = Esquemas['ConquistaDoSeletor'];
export type PaginaConquistasDoSeletor = Esquemas['PaginaConquistaDoSeletor'];
export type RespostaJogosComConquistas = Esquemas['RespostaJogosComConquistas'];

// Integrações

/** Uma plataforma e a conta do Usuário nela (`disponivel` false sem a chave no servidor). */
export type Integracao = Esquemas['Integracao'];
export type ResultadoImportacao = Esquemas['ResultadoImportacao'];
export type RespostaIntegracoes = Esquemas['RespostaIntegracoes'];
/** POST /integracoes/<plataforma>/previa: o que a importação faria, até `expira_em`. */
export type PreviaImportacao = Esquemas['PreviaImportacao'];
/** POST /integracoes/steam/sincronizar: grava direto; `pendentes` ficam para a sincronização diária. */
export type ResultadoSincronizacao = Esquemas['ResultadoSincronizacao'];
/** Um Não encontrado; `origem_id` e `tipo` são null nos resultados antigos (sem Vincular). */
export type NaoEncontrado = Esquemas['NaoEncontrado'];
export type VinculoCriado = Esquemas['VinculoCriado'];

// Notícias e Notificações

export type Noticia = Esquemas['Noticia'];
/** Uma página de GET /noticias. */
export type PaginaNoticias = Esquemas['PaginaNoticia'];
/** Item de GET /notificacoes: a entrega de uma Atualização de mídia. */
export type Notificacao = Esquemas['Notificacao'];
export type RespostaNotificacoes = Esquemas['RespostaNotificacoes'];

// Preferências e push

/** GET /preferencias: as completas, com os padrões no que o Usuário não mudou. */
export type RespostaPreferencias = Esquemas['RespostaPreferencias'];
/** PUT /preferencias: só os campos enviados mudam. */
export type CorpoPreferencias = Esquemas['CorpoPreferencias'];
/** PUT /push/token: o token Expo do aparelho. */
export type CorpoRegistrarToken = Esquemas['CorpoRegistrarToken'];
export type CorpoRemoverToken = Esquemas['CorpoRemoverToken'];

// `Pagina<T>` escrito à mão tem de continuar igual às instâncias geradas: se o envelope mudar
// no Backend, o tsc para aqui.
type Igual<A, B> = [A] extends [B] ? ([B] extends [A] ? true : false) : false;
type Confere<T extends true> = T;
export type PaginasConferidas = [
  Confere<Igual<PaginaMidias, Pagina<Midia>>>,
  Confere<Igual<PaginaAvaliacoes, Pagina<Avaliacao>>>,
  Confere<Igual<PaginaNoticias, Pagina<Noticia>>>,
];
