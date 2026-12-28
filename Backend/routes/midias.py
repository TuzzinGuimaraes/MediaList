"""
Blueprint de mídias: adaptador HTTP do Catálogo (`repositories.catalogo`) e das
Atualizações de mídia (`repositories.atualizacoes`), as notas das Avaliações
(`repositories.avaliacoes`) e as Relações (`repositories.relacoes`, `dominio.relacoes`).

A rota lê os parâmetros, chama o módulo e responde; entrada e saída seguem os
modelos de `schemas/midias.py` (ADR 0011). Os testes trocam `catalogo` e
`atualizacoes` deste módulo.
"""
from __future__ import annotations

from flask import Blueprint
from flask_jwt_extended import get_jwt_identity, jwt_required
from spectree import Response

from contrato import (
    AUTENTICACAO_OPCIONAL,
    AUTENTICADO,
    ERROS_AUTENTICADA,
    CodigoErro,
    Erro,
    Mensagem,
    Pagina,
    contrato,
    montar_pagina,
    resposta_erro,
)
from decorators import admin_required
from dominio.relacoes import relacoes_da_midia
from repositories.atualizacoes import Atualizacoes
from repositories.avaliacoes import AvaliacaoRepository
from repositories.catalogo import Catalogo
from repositories.relacoes import Relacoes
from schemas.midias import (
    AtualizacaoPublicada,
    ConsultaCalendario,
    ConsultaFacetas,
    ConsultaMidias,
    ConsultaPopulares,
    ConsultaTrending,
    CorpoAtualizacao,
    CorpoMidia,
    Midia,
    MidiaDetalhe,
    RespostaAtividade,
    RespostaCalendario,
    RespostaDistribuicao,
    RespostaFacetas,
    RespostaNotas,
    RespostaPopulares,
    RespostaRelacoes,
    RespostaTrending,
)

midias_bp = Blueprint('midias', __name__)

catalogo = Catalogo()
atualizacoes = Atualizacoes()
avaliacoes = AvaliacaoRepository()
relacoes = Relacoes()

#: Filtros de GET /midias, repassados ao Catálogo com o mesmo nome.
FILTROS = (
    'busca', 'genero', 'status', 'autor', 'estudio', 'demografia', 'plataforma', 'desenvolvedor', 'modo_jogo',
    'artista', 'diretor', 'emissora', 'ano_min', 'ano_max', 'temporada_estacao', 'temporada_ano',
    'excluir_adulto',
)

ERROS_DE_ESCRITA = {**ERROS_AUTENTICADA, 'HTTP_404': Erro}


def midia_nao_encontrada():
    return resposta_erro(404, CodigoErro.NAO_ENCONTRADO, 'Mídia não encontrada')


@midias_bp.route('', methods=['GET'])
@contrato.validate(resp=Response(HTTP_200=Pagina[Midia]), tags=['midias'])
def listar_midias(query: ConsultaMidias):
    """Listar mídias com filtros por tipo, paginado; `total` conta todas as páginas."""
    filtros = {nome: getattr(query, nome) for nome in FILTROS}
    filtros['ordem'] = query.ordem

    midias = catalogo.buscar(query.tipo, pagina=query.pagina, limite=query.por_pagina, filtros=filtros)
    total = catalogo.contar(query.tipo, filtros)
    return montar_pagina(midias, total, query.pagina, query.por_pagina)


@midias_bp.route('/trending', methods=['GET'])
@contrato.validate(resp=Response(HTTP_200=RespostaTrending), tags=['midias'])
def trending_midias(query: ConsultaTrending):
    """Mídias mais bem avaliadas de um tipo, sem conteúdo adulto/sexual."""
    return {
        'midias': catalogo.buscar(
            query.tipo, pagina=1, limite=query.limite, filtros={'ordem': 'nota_media', 'excluir_adulto': True},
        ),
    }


@midias_bp.route('/populares', methods=['GET'])
@contrato.validate(resp=Response(HTTP_200=RespostaPopulares), tags=['midias'])
def midias_populares(query: ConsultaPopulares):
    """As Mídias com mais Usuários; a nota desempata."""
    return {'midias': catalogo.populares(query.tipo)}


@midias_bp.route('/facetas', methods=['GET'])
@contrato.validate(resp=Response(HTTP_200=RespostaFacetas), tags=['midias'])
def facetas_midias(query: ConsultaFacetas):
    """Plataformas e estúdios distintos e a Temporada mais antiga, para as opções dos filtros de `GET /midias`."""
    return catalogo.facetas(query.tipo)


@midias_bp.route('/calendario', methods=['GET'])
@jwt_required()
@contrato.validate(
    resp=Response(HTTP_200=RespostaCalendario, **ERROS_AUTENTICADA), tags=['midias'], security=AUTENTICADO,
)
def calendario_midias(query: ConsultaCalendario):
    """Calendário: os episódios de anime da janela (até 8 dias), os já exibidos e os próximos."""
    return {'episodios': catalogo.calendario(query.de, query.ate)}


@midias_bp.route('/<string:id_midia>', methods=['GET'])
@contrato.validate(resp=Response(HTTP_200=MidiaDetalhe, HTTP_404=Erro), tags=['midias'])
def detalhes_midia(id_midia):
    """Detalhes completos de qualquer mídia, com as Atualizações mais recentes."""
    midia = catalogo.obter(id_midia)
    if not midia:
        return midia_nao_encontrada()

    return {**midia, 'atualizacoes': atualizacoes.recentes(id_midia)}


@midias_bp.route('/<string:id_midia>', methods=['PUT'])
@jwt_required()
@admin_required
@contrato.validate(
    resp=Response(HTTP_200=Mensagem, **ERROS_DE_ESCRITA), tags=['midias'], security=AUTENTICADO,
)
def atualizar_midia(id_midia, json: CorpoMidia):
    """Atualizar qualquer mídia pelo id central; grava só os campos enviados do Tipo dela."""
    existente = catalogo.obter(id_midia)
    if not existente:
        return midia_nao_encontrada()

    if not catalogo.atualizar(id_midia, json.campos_do_tipo(existente['tipo'])):
        return midia_nao_encontrada()
    return {'mensagem': 'Mídia atualizada com sucesso'}


@midias_bp.route('/<string:id_midia>', methods=['DELETE'])
@jwt_required()
@admin_required
@contrato.validate(
    resp=Response(HTTP_200=Mensagem, **ERROS_DE_ESCRITA), tags=['midias'], security=AUTENTICADO,
)
def deletar_midia(id_midia):
    """Deletar mídia central."""
    if not catalogo.apagar(id_midia):
        return midia_nao_encontrada()
    return {'mensagem': 'Mídia removida com sucesso'}


@midias_bp.route('/<string:id_midia>/atualizacoes', methods=['POST'])
@jwt_required()
@admin_required
@contrato.validate(
    resp=Response(HTTP_201=AtualizacaoPublicada, **ERROS_DE_ESCRITA), tags=['midias'], security=AUTENTICADO,
)
def criar_atualizacao_midia(id_midia, json: CorpoAtualizacao):
    """Publicar uma Atualização de mídia, notificando quem tem a Mídia na Lista."""
    midia = catalogo.obter(id_midia)
    if not midia:
        return midia_nao_encontrada()

    enviadas = atualizacoes.publicar(
        id_midia, midia['tipo'], json.tipo, json.titulo, json.descricao, json.dados_adicionais,
    )
    return {'mensagem': 'Atualização adicionada!', 'notificacoes_enviadas': enviadas}, 201


@midias_bp.route('/<string:id_midia>/distribuicao', methods=['GET'])
@contrato.validate(resp=Response(HTTP_200=RespostaDistribuicao), tags=['midias'])
def distribuicao_midia(id_midia):
    """Distribuição de status dos usuários para uma mídia."""
    return {'distribuicao': catalogo.distribuicao(id_midia)}


@midias_bp.route('/<string:id_midia>/atividade', methods=['GET'])
@contrato.validate(resp=Response(HTTP_200=RespostaAtividade, HTTP_404=Erro), tags=['midias'])
def atividade_midia(id_midia):
    """Mapa de atividade: adições à Lista, Avaliações e conclusões por dia nas últimas 52 semanas."""
    if not catalogo.obter(id_midia):
        return midia_nao_encontrada()
    return catalogo.atividade(id_midia)


@midias_bp.route('/<string:id_midia>/notas', methods=['GET'])
@jwt_required(optional=True)
@contrato.validate(
    resp=Response(HTTP_200=RespostaNotas, HTTP_404=Erro, **ERROS_AUTENTICADA),
    tags=['midias'], security=AUTENTICACAO_OPCIONAL,
)
def notas_midia(id_midia):
    """Distribuição das notas das Avaliações e, com login, a Avaliação do Usuário."""
    if not catalogo.obter(id_midia):
        return midia_nao_encontrada()

    id_usuario = get_jwt_identity()
    return {
        'distribuicao': avaliacoes.distribuicao(id_midia),
        'minha_avaliacao': avaliacoes.do_usuario(id_midia, id_usuario) if id_usuario else None,
    }



@midias_bp.route('/<string:id_midia>/relacoes', methods=['GET'])
@jwt_required(optional=True)
@contrato.validate(
    resp=Response(HTTP_200=RespostaRelacoes, HTTP_404=Erro, **ERROS_AUTENTICADA),
    tags=['midias'], security=AUTENTICACAO_OPCIONAL,
)
def relacoes_midia(id_midia):
    """As Relações da Mídia nos dois sentidos e, com login, o Estado de consumo do Usuário em cada obra."""
    lidas = relacoes.da_midia(id_midia, get_jwt_identity())
    if lidas is None:
        return midia_nao_encontrada()
    return {'relacoes': relacoes_da_midia(*lidas)}
