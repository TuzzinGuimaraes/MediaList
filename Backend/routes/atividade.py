"""
Blueprint de Atividade: o histórico próprio (spec `perfil-social`, ticket 02).

Só o autor lê e oculta as entradas dele; a gravação é da escrita da Lista
(`routes/lista.py`, `dominio.atividade`). Com `SOCIAL_ATIVO` desligada, tudo responde 404.
"""
import uuid
from datetime import datetime

from flask import Blueprint
from flask_jwt_extended import get_jwt_identity, jwt_required
from spectree import Response

import config
from contrato import AUTENTICADO, ERROS_AUTENTICADA, CodigoErro, Erro, Mensagem, contrato, resposta_erro
from repositories.atividades import POR_PAGINA, Atividades
from schemas.atividade import (
    ConsultaHistorico,
    ConsultaPagina,
    EdicaoHistorico,
    PaginaDeAtividade,
    RespostaHistorico,
)

atividade_bp = Blueprint('atividade', __name__)

atividades = Atividades()

ERRO_NAO_ENCONTRADA = 'Atividade não encontrada'


@atividade_bp.before_request
def _social_desligado():
    if not config.SOCIAL_ATIVO:
        return resposta_erro(404, CodigoErro.NAO_ENCONTRADO, 'Recurso não encontrado')
    return None


def _cursor(texto: str) -> tuple[datetime, str] | None:
    """`registrado_em|id_atividade` da última entrada da página anterior, ou None se malformado."""
    instante, _, id_atividade = texto.partition('|')
    try:
        return datetime.fromisoformat(instante), str(uuid.UUID(id_atividade))
    except ValueError:
        return None


@atividade_bp.route('', methods=['GET'])
@jwt_required()
@contrato.validate(
    resp=Response(HTTP_200=RespostaHistorico, HTTP_400=Erro, HTTP_404=Erro, **ERROS_AUTENTICADA),
    tags=['atividade'], security=AUTENTICADO,
)
def listar_atividade(query: ConsultaHistorico):
    """Histórico próprio (Só eu), 20 por página, do registro mais recente; empates pelo id."""
    depois_de = None
    if query.cursor:
        depois_de = _cursor(query.cursor)
        if depois_de is None:
            return resposta_erro(400, CodigoErro.DADOS_INVALIDOS, 'Cursor inválido', {'cursor': 'Valor inválido'})
    linhas = atividades.listar(get_jwt_identity(), depois_de)
    return pagina(linhas)


def pagina(linhas):
    """A página de 20 de uma leitura que trouxe até 21 linhas, com o cursor da seguinte."""
    itens, mais = linhas[:POR_PAGINA], len(linhas) > POR_PAGINA
    ultima = itens[-1] if mais else None
    proximo = f"{ultima['registrado_em'].isoformat()}|{ultima['id_atividade']}" if ultima else None
    return {'itens': itens, 'proximo': proximo}


ERRO_CURSOR = (400, CodigoErro.DADOS_INVALIDOS, 'Cursor inválido', {'cursor': 'Valor inválido'})


def autorizadas(id_leitor: str, cursor: str | None, id_autor: str | None = None):
    """A página das entradas que o leitor pode ver (Início ou, com `id_autor`, Perfil); 400 no cursor ruim."""
    depois_de = None
    if cursor:
        depois_de = _cursor(cursor)
        if depois_de is None:
            return resposta_erro(*ERRO_CURSOR)
    return pagina(atividades.autorizadas(id_leitor, depois_de, id_autor=id_autor))


@atividade_bp.route('/todos', methods=['GET'])
@jwt_required()
@contrato.validate(
    resp=Response(HTTP_200=PaginaDeAtividade, HTTP_400=Erro, HTTP_404=Erro, **ERROS_AUTENTICADA),
    tags=['atividade'], security=AUTENTICADO,
)
def listar_todos(query: ConsultaPagina):
    """Início (Todos): as entradas próprias, todas, e as de quem a pessoa segue registradas desde o vínculo,
    20 por página. A audiência é reavaliada a cada página."""
    return autorizadas(get_jwt_identity(), query.cursor)


@atividade_bp.route('/<string:id_atividade>', methods=['PUT'])
@jwt_required()
@contrato.validate(
    resp=Response(HTTP_200=Mensagem, HTTP_400=Erro, HTTP_404=Erro, **ERROS_AUTENTICADA),
    tags=['atividade'], security=AUTENTICADO,
)
def editar_atividade(id_atividade, json: EdicaoHistorico):
    """Ocultar (`oculta: true`) ou reexibir uma entrada própria. De outro autor, 404."""
    try:
        uuid.UUID(id_atividade)
    except ValueError:
        return resposta_erro(404, CodigoErro.NAO_ENCONTRADO, ERRO_NAO_ENCONTRADA)
    if not atividades.ocultar(get_jwt_identity(), id_atividade, json.oculta):
        return resposta_erro(404, CodigoErro.NAO_ENCONTRADO, ERRO_NAO_ENCONTRADA)
    return {'mensagem': 'Atividade ocultada' if json.oculta else 'Atividade reexibida'}
