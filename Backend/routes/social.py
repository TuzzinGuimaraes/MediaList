"""
Blueprint social (spec `perfil-social`, tickets 01, 03, 04 e 06): adesão à identidade, busca por @, Perfil de
visitante, seguir/solicitar, os pedidos recebidos, a revogação (deixar de seguir, remover, bloquear, fechar e
publicar) e o consentimento da Atividade Steam. Toda checagem de acesso a um perfil passa por
`social.acesso`; bloqueio, em qualquer sentido, é o mesmo 404 do @ inexistente.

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
from contrato import AUTENTICADO, ERROS_AUTENTICADA, CodigoErro, Erro, Mensagem, contrato, resposta_erro
from integracoes import atividade_steam
from repositories import social
from routes.atividade import autorizadas
from schemas.atividade import ConsultaPagina, PaginaDeAtividade
from schemas.social import (
    PADRAO_ARROBA,
    AtividadeSteam,
    ConsultaBusca,
    Decisao,
    EdicaoIdentidade,
    NovaIdentidade,
    RespostaBusca,
    RespostaIdentidade,
    RespostaPedidos,
    RespostaPerfilVisitado,
    RespostaPessoas,
    RespostaPublicacao,
    RespostaRelacao,
    normalizar_arroba,
)

social_bp = Blueprint('social', __name__)

ERRO_ARROBA_EM_USO = 'Esse @ já está em uso. Escolha outro.'
ERRO_JA_ADERIU = 'A conta já tem identidade social; o @ não muda'
ERRO_SEM_IDENTIDADE = 'A conta ainda não tem identidade social'
ERRO_SEGUIR_SEM_IDENTIDADE = 'Crie sua identidade social no Perfil para seguir pessoas.'
#: Recusa recente: texto neutro, a recusa não é anunciada.
ERRO_SOLICITAR_AGORA = 'Não é possível solicitar acesso agora.'
ERRO_NAO_PENDENTE = 'Este pedido não está mais pendente.'
ERRO_NAO_SEGUE = 'Você não segue este perfil.'
ERRO_NAO_SEGUIDOR = 'Esta pessoa não segue você.'
ERRO_NAO_BLOQUEADO = 'Esta pessoa não está bloqueada.'
ERRO_BLOQUEAR_A_SI = 'Não é possível bloquear a si mesmo.'
ERRO_PENDENTES_MUDARAM = 'Os pedidos pendentes mudaram. Confirme de novo.'
#: O mesmo para @ inexistente, de conta sem identidade e de conta desativada.
ERRO_PERFIL = 'Perfil não encontrado'
ERRO_PERFIL_PRIVADO = 'Este perfil é privado.'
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
    resp=Response(HTTP_200=RespostaIdentidade, HTTP_400=Erro, HTTP_404=Erro, HTTP_409=Erro, **ERROS_AUTENTICADA),
    tags=['social'], security=AUTENTICADO,
)
def editar_identidade(json: EdicaoIdentidade):
    """Mudar o nome de exibição (o @ e o link continuam os mesmos) e/ou a audiência.

    Fechar: só os seguidores em `manter` continuam. Publicar: `pendentes_vistos` é a quantidade da prévia
    (`GET /identidade/publicacao`); se mudou, 409 e nada muda.
    """
    id_usuario = get_jwt_identity()
    if json.visibilidade:
        try:
            if not social.mudar_visibilidade(id_usuario, json.visibilidade, json.manter, json.pendentes_vistos):
                return resposta_erro(404, CodigoErro.NAO_ENCONTRADO, ERRO_SEM_IDENTIDADE)
        except social.PendentesMudaram:
            return resposta_erro(409, CodigoErro.CONFLITO, ERRO_PENDENTES_MUDARAM)
    identidade = social.renomear(id_usuario, json.nome_exibicao) if json.nome_exibicao else social.da_conta(id_usuario)
    if not identidade:
        return resposta_erro(404, CodigoErro.NAO_ENCONTRADO, ERRO_SEM_IDENTIDADE)
    return {'identidade': identidade}


@social_bp.route('/identidade/publicacao', methods=['GET'])
@jwt_required()
@contrato.validate(resp=Response(HTTP_200=RespostaPublicacao, **ERROS_AUTENTICADA), tags=['social'],
                   security=AUTENTICADO)
def previa_da_publicacao():
    """A prévia de publicar: quantos pedidos pendentes viram seguidores. Volta no `PATCH` como `pendentes_vistos`."""
    return {'pendentes': social.pendentes(get_jwt_identity())}


@social_bp.route('/usuarios', methods=['GET'])
@jwt_required()
@contrato.validate(resp=Response(HTTP_200=RespostaBusca, **ERROS_AUTENTICADA), tags=['social'], security=AUTENTICADO)
def buscar(query: ConsultaBusca):
    """Buscar pelo começo do @: só contas com identidade e sem bloqueio com quem busca, até 10, só nome, @ e
    visibilidade."""
    prefixo = normalizar_arroba(query.busca)
    if not re.fullmatch(r'[a-z0-9_]{1,20}', prefixo):
        return {'usuarios': []}
    return {'usuarios': social.buscar(prefixo, get_jwt_identity())}


@social_bp.route('/perfis/<arroba>', methods=['GET'])
@jwt_required()
@contrato.validate(
    resp=Response(HTTP_200=RespostaPerfilVisitado, HTTP_404=Erro, **ERROS_AUTENTICADA),
    tags=['social'], security=AUTENTICADO,
)
def obter_perfil(arroba):
    """Perfil pelo @: a identidade mínima e a relação do visitante sempre; a Lista atual não privada só para
    quem tem acesso (`social.acesso`)."""
    dono = _perfil_alvo(arroba)
    if not dono:
        return resposta_erro(404, CodigoErro.NAO_ENCONTRADO, ERRO_PERFIL)
    id_dono = dono.pop('id_usuario')
    acesso = social.acesso(get_jwt_identity(), id_dono, dono['visibilidade'])
    if acesso is None:
        return resposta_erro(404, CodigoErro.NAO_ENCONTRADO, ERRO_PERFIL)
    relacao, ve_a_lista = acesso
    lista = social.lista_visivel(id_dono) if ve_a_lista else None
    return {'perfil': {**dono, 'proprio': id_dono == get_jwt_identity(), 'relacao': relacao}, 'lista': lista}


def _perfil_alvo(arroba):
    """A identidade ativa do @ (com `id_usuario`), ou None."""
    arroba = normalizar_arroba(arroba)
    return social.por_arroba(arroba) if re.fullmatch(PADRAO_ARROBA, arroba) else None


@social_bp.route('/perfis/<arroba>/atividade', methods=['GET'])
@jwt_required()
@contrato.validate(
    resp=Response(HTTP_200=PaginaDeAtividade, HTTP_400=Erro, HTTP_404=Erro, **ERROS_AUTENTICADA),
    tags=['social'], security=AUTENTICADO,
)
def atividade_do_perfil(arroba, query: ConsultaPagina):
    """A atividade do Perfil que o visitante pode ver, 20 por página (ticket 05). Perfil público: o
    registrado Público e o que veio depois do vínculo; privado aprovado: só depois da aprovação. Privado sem
    acesso: 403; bloqueio ou @ inexistente: 404. A audiência é reavaliada a cada página."""
    dono = _perfil_alvo(arroba)
    acesso = dono and social.acesso(get_jwt_identity(), dono['id_usuario'], dono['visibilidade'])
    if not acesso:
        return resposta_erro(404, CodigoErro.NAO_ENCONTRADO, ERRO_PERFIL)
    if not acesso[1]:
        return resposta_erro(403, CodigoErro.ACESSO_NEGADO, ERRO_PERFIL_PRIVADO)
    return autorizadas(get_jwt_identity(), query.cursor, dono['id_usuario'])


@social_bp.route('/perfis/<arroba>/seguir', methods=['POST'])
@jwt_required()
@contrato.validate(
    resp=Response(HTTP_200=RespostaRelacao, HTTP_400=Erro, HTTP_404=Erro, HTTP_409=Erro, **ERROS_AUTENTICADA),
    tags=['social'], security=AUTENTICADO,
)
def seguir(arroba):
    """Seguir o público (na hora) ou solicitar o privado (pendente). Repetir não duplica.

    Exige identidade própria (403). A si mesmo: 400. Recusado há menos de sete dias: 409, sem dizer por quê.
    Bloqueio em qualquer sentido: 404, como o @ inexistente.
    """
    id_visitante = get_jwt_identity()
    alvo = _perfil_alvo(arroba)
    if not alvo:
        return resposta_erro(404, CodigoErro.NAO_ENCONTRADO, ERRO_PERFIL)
    if not social.da_conta(id_visitante):
        return resposta_erro(403, CodigoErro.ACESSO_NEGADO, ERRO_SEGUIR_SEM_IDENTIDADE)
    estado = social.seguir(id_visitante, alvo['id_usuario'])
    if estado is None:
        return resposta_erro(404, CodigoErro.NAO_ENCONTRADO, ERRO_PERFIL)
    if estado not in social.RELACAO:
        return resposta_erro(409, CodigoErro.CONFLITO, ERRO_SOLICITAR_AGORA)
    return {'relacao': social.RELACAO[estado]}


@social_bp.route('/perfis/<arroba>/pedido', methods=['DELETE'])
@jwt_required()
@contrato.validate(resp=Response(HTTP_200=RespostaRelacao, HTTP_404=Erro, **ERROS_AUTENTICADA), tags=['social'],
                   security=AUTENTICADO)
def cancelar_pedido(arroba):
    """O solicitante cancela o pedido pendente; pode pedir de novo na hora. Sem pedido pendente: 404."""
    alvo = _perfil_alvo(arroba)
    if not alvo or not social.cancelar(get_jwt_identity(), alvo['id_usuario']):
        return resposta_erro(404, CodigoErro.NAO_ENCONTRADO, ERRO_NAO_PENDENTE)
    return {'relacao': 'nenhuma'}


@social_bp.route('/pedidos', methods=['GET'])
@jwt_required()
@contrato.validate(resp=Response(HTTP_200=RespostaPedidos, **ERROS_AUTENTICADA), tags=['social'],
                   security=AUTENTICADO)
def listar_pedidos():
    """Os pedidos pendentes para seguir quem está logado. Não são Notificações: marcar lidas não os resolve."""
    return {'pedidos': social.pedidos_recebidos(get_jwt_identity())}


@social_bp.route('/pedidos/<arroba>', methods=['POST'])
@jwt_required()
@contrato.validate(
    resp=Response(HTTP_200=Mensagem, HTTP_400=Erro, HTTP_404=Erro, **ERROS_AUTENTICADA),
    tags=['social'], security=AUTENTICADO,
)
def decidir_pedido(arroba, json: Decisao):
    """Aceitar ou recusar o pedido de `arroba`. Só o destinatário; sem aviso a ninguém.

    Cancelado, já decidido ou de outra pessoa: 404.
    """
    aceitar = json.decisao == 'aceitar'
    if not social.decidir(get_jwt_identity(), normalizar_arroba(arroba), aceitar):
        return resposta_erro(404, CodigoErro.NAO_ENCONTRADO, ERRO_NAO_PENDENTE)
    return {'mensagem': 'Pedido aceito' if aceitar else 'Pedido recusado'}


@social_bp.route('/perfis/<arroba>/seguir', methods=['DELETE'])
@jwt_required()
@contrato.validate(resp=Response(HTTP_200=RespostaRelacao, HTTP_404=Erro, **ERROS_AUTENTICADA), tags=['social'],
                   security=AUTENTICADO)
def deixar_de_seguir(arroba):
    """O seguidor deixa de seguir (ou desfaz o pedido). Seguir de novo começa agora. Sem vínculo: 404."""
    alvo = _perfil_alvo(arroba)
    if not alvo or not social.deixar_de_seguir(get_jwt_identity(), alvo['id_usuario']):
        return resposta_erro(404, CodigoErro.NAO_ENCONTRADO, ERRO_NAO_SEGUE)
    return {'relacao': 'nenhuma'}


@social_bp.route('/seguidores/<arroba>', methods=['DELETE'])
@jwt_required()
@contrato.validate(resp=Response(HTTP_200=Mensagem, HTTP_404=Erro, **ERROS_AUTENTICADA), tags=['social'],
                   security=AUTENTICADO)
def remover_seguidor(arroba):
    """O dono remove um seguidor. No público, a pessoa ainda visita e pode voltar a seguir; no privado, perde o
    acesso. Quem não segue (inclusive pedido pendente): 404."""
    if not social.remover_seguidor(get_jwt_identity(), normalizar_arroba(arroba)):
        return resposta_erro(404, CodigoErro.NAO_ENCONTRADO, ERRO_NAO_SEGUIDOR)
    return {'mensagem': 'Seguidor removido'}


@social_bp.route('/bloqueios/<arroba>', methods=['POST'])
@jwt_required()
@contrato.validate(
    resp=Response(HTTP_200=Mensagem, HTTP_400=Erro, HTTP_404=Erro, **ERROS_AUTENTICADA),
    tags=['social'], security=AUTENTICADO,
)
def bloquear(arroba):
    """Bloquear: desfaz vínculos e pedidos nos dois sentidos; nenhum dos dois acha, lê ou segue o outro.
    Repetir não duplica. A si mesmo: 400. Inexistente, ou quem já bloqueou você: 404."""
    id_autor = get_jwt_identity()
    alvo = _perfil_alvo(arroba)
    if alvo and str(alvo['id_usuario']) == str(id_autor):
        return resposta_erro(400, CodigoErro.REQUISICAO_INVALIDA, ERRO_BLOQUEAR_A_SI)
    if not alvo or not social.bloquear(id_autor, alvo['id_usuario']):
        return resposta_erro(404, CodigoErro.NAO_ENCONTRADO, ERRO_PERFIL)
    return {'mensagem': 'Perfil bloqueado'}


@social_bp.route('/bloqueios/<arroba>', methods=['DELETE'])
@jwt_required()
@contrato.validate(resp=Response(HTTP_200=Mensagem, HTTP_404=Erro, **ERROS_AUTENTICADA), tags=['social'],
                   security=AUTENTICADO)
def desbloquear(arroba):
    """Desbloquear: nada é restaurado. Sem bloqueio seu: 404."""
    if not social.desbloquear(get_jwt_identity(), normalizar_arroba(arroba)):
        return resposta_erro(404, CodigoErro.NAO_ENCONTRADO, ERRO_NAO_BLOQUEADO)
    return {'mensagem': 'Perfil desbloqueado'}


_LISTA = dict(resp=Response(HTTP_200=RespostaPessoas, **ERROS_AUTENTICADA), tags=['social'], security=AUTENTICADO)


@social_bp.route('/seguidores', methods=['GET'])
@jwt_required()
@contrato.validate(**_LISTA)
def listar_seguidores():
    """Quem segue quem está logado (nome e @). Só do dono: não há lista nem total alheio."""
    return {'pessoas': social.pessoas(get_jwt_identity(), 'seguidores')}


@social_bp.route('/seguindo', methods=['GET'])
@jwt_required()
@contrato.validate(**_LISTA)
def listar_seguindo():
    """Quem quem está logado segue (nome e @). Só do dono."""
    return {'pessoas': social.pessoas(get_jwt_identity(), 'seguindo')}


@social_bp.route('/bloqueios', methods=['GET'])
@jwt_required()
@contrato.validate(**_LISTA)
def listar_bloqueios():
    """Quem quem está logado bloqueou (nome e @). Só do dono."""
    return {'pessoas': social.pessoas(get_jwt_identity(), 'bloqueios')}



ERRO_SEM_STEAM = 'Conecte a Steam antes de compartilhar a atividade dela.'


@social_bp.route('/atividade-steam', methods=['GET'])
@jwt_required()
@contrato.validate(resp=Response(HTTP_200=AtividadeSteam, **ERROS_AUTENTICADA), tags=['social'], security=AUTENTICADO)
def obter_atividade_steam():
    """Se a Atividade Steam está ligada para a conta Steam conectada agora."""
    return {'ativa': atividade_steam.ativa(get_jwt_identity())}


@social_bp.route('/atividade-steam', methods=['PUT'])
@jwt_required()
@contrato.validate(
    resp=Response(HTTP_200=AtividadeSteam, HTTP_409=Erro, **ERROS_AUTENTICADA), tags=['social'], security=AUTENTICADO,
)
def mudar_atividade_steam(json: AtividadeSteam):
    """Ligar: a próxima leitura de cada jogo só marca a referência; depois, o que subiu entre sincronizações.
    Desligar esconde as entradas Steam antigas de quem não é o dono; religar começa outra referência.
    Ligar sem a Steam conectada: 409."""
    id_usuario = get_jwt_identity()
    if not json.ativa:
        atividade_steam.desligar(id_usuario)
        return {'ativa': False}
    try:
        atividade_steam.consentir(id_usuario)
    except atividade_steam.SemSteam:
        return resposta_erro(409, CodigoErro.CONFLITO, ERRO_SEM_STEAM)
    return {'ativa': True}
