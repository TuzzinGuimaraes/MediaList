"""
Blueprint social (spec `perfil-social`, ticket 01): adesão à identidade, busca por @ e Perfil de visitante.

Tudo exige login. Com `config.SOCIAL_ATIVO` desligado, toda rota daqui responde 404. A leitura do
visitante é própria (`repositories.social`): nada da rota ou da consulta do dono, nenhum campo para o
cliente filtrar.
"""
import re

from flask import Blueprint
from flask_jwt_extended import get_jwt_identity, jwt_required
from spectree import Response

import config
from banco import Conflito
from contrato import AUTENTICADO, ERROS_AUTENTICADA, CodigoErro, Erro, contrato, resposta_erro
from repositories import social
from schemas.social import (
    PADRAO_ARROBA,
    ConsultaBusca,
    EdicaoIdentidade,
    NovaIdentidade,
    RespostaBusca,
    RespostaIdentidade,
    RespostaPerfilVisitado,
    normalizar_arroba,
)

social_bp = Blueprint('social', __name__)

ERRO_ARROBA_EM_USO = 'Esse @ já está em uso. Escolha outro.'
ERRO_JA_ADERIU = 'A conta já tem identidade social; o @ não muda'
ERRO_SEM_IDENTIDADE = 'A conta ainda não tem identidade social'
#: O mesmo para @ inexistente, de conta sem identidade e de conta desativada.
ERRO_PERFIL = 'Perfil não encontrado'
#: A restrição do @ único; a da conta já aderida é a chave primária.
RESTRICAO_ARROBA = 'uq_identidades_sociais_arroba'


@social_bp.before_request
def _so_com_o_social_ativo():
    if not config.SOCIAL_ATIVO:
        return resposta_erro(404, CodigoErro.NAO_ENCONTRADO, 'Endpoint não encontrado')
    return None


def erro_do_conflito(conflito: Conflito):
    """409 do @ em uso ou da conta já aderida; também usado pelo cadastro."""
    mensagem = ERRO_ARROBA_EM_USO if conflito.restricao == RESTRICAO_ARROBA else ERRO_JA_ADERIU
    return resposta_erro(409, CodigoErro.CONFLITO, mensagem)


@social_bp.route('/identidade', methods=['GET'])
@jwt_required()
@contrato.validate(resp=Response(HTTP_200=RespostaIdentidade, **ERROS_AUTENTICADA), tags=['social'],
                   security=AUTENTICADO)
def obter_identidade():
    """A identidade social de quem está logado, ou nula."""
    return {'identidade': social.da_conta(get_jwt_identity())}


@social_bp.route('/identidade', methods=['POST'])
@jwt_required()
@contrato.validate(
    resp=Response(HTTP_201=RespostaIdentidade, HTTP_400=Erro, HTTP_409=Erro, **ERROS_AUTENTICADA),
    tags=['social'], security=AUTENTICADO,
)
def aderir(json: NovaIdentidade):
    """Aderir: confirmar nome de exibição, @ e visibilidade. @ em uso ou segunda adesão: 409."""
    try:
        identidade = social.criar(get_jwt_identity(), json.arroba, json.nome_exibicao, json.visibilidade)
    except Conflito as conflito:
        return erro_do_conflito(conflito)
    return {'identidade': identidade}, 201


@social_bp.route('/identidade', methods=['PATCH'])
@jwt_required()
@contrato.validate(
    resp=Response(HTTP_200=RespostaIdentidade, HTTP_400=Erro, HTTP_404=Erro, **ERROS_AUTENTICADA),
    tags=['social'], security=AUTENTICADO,
)
def renomear(json: EdicaoIdentidade):
    """Mudar o nome de exibição; o @ e o link continuam os mesmos."""
    identidade = social.renomear(get_jwt_identity(), json.nome_exibicao)
    if not identidade:
        return resposta_erro(404, CodigoErro.NAO_ENCONTRADO, ERRO_SEM_IDENTIDADE)
    return {'identidade': identidade}


@social_bp.route('/usuarios', methods=['GET'])
@jwt_required()
@contrato.validate(resp=Response(HTTP_200=RespostaBusca, **ERROS_AUTENTICADA), tags=['social'], security=AUTENTICADO)
def buscar(query: ConsultaBusca):
    """Buscar pelo começo do @: só contas com identidade, até 10, só nome, @ e visibilidade."""
    prefixo = normalizar_arroba(query.busca)
    if not re.fullmatch(r'[a-z0-9_]{1,20}', prefixo):
        return {'usuarios': []}
    return {'usuarios': social.buscar(prefixo)}


@social_bp.route('/perfis/<arroba>', methods=['GET'])
@jwt_required()
@contrato.validate(
    resp=Response(HTTP_200=RespostaPerfilVisitado, HTTP_404=Erro, **ERROS_AUTENTICADA),
    tags=['social'], security=AUTENTICADO,
)
def obter_perfil(arroba):
    """Perfil pelo @: a identidade mínima sempre; no público, os Itens não privados da Lista."""
    arroba = normalizar_arroba(arroba)
    dono = social.por_arroba(arroba) if re.fullmatch(PADRAO_ARROBA, arroba) else None
    if not dono:
        return resposta_erro(404, CodigoErro.NAO_ENCONTRADO, ERRO_PERFIL)
    id_dono = dono.pop('id_usuario')
    lista = social.lista_visivel(id_dono) if dono['visibilidade'] == 'publico' else None
    return {'perfil': {**dono, 'proprio': id_dono == get_jwt_identity()}, 'lista': lista}
