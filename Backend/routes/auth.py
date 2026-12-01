"""
Blueprint de Autenticação
Endpoints: registro, login, logout, recuperação de senha, perfil
"""
import hashlib
import logging
import secrets
import uuid
from datetime import datetime, timedelta, timezone

from flask import Blueprint, after_this_request, request
from flask_jwt_extended import create_access_token, get_jwt, get_jwt_identity, jwt_required
from spectree import Response
from werkzeug.security import check_password_hash, generate_password_hash

import config
from banco import Conflito, consultar_um, executar, transacao
from config import APP_ENV, EM_PRODUCAO, REFRESH_TOKEN_EXPIRES
from contrato import AUTENTICADO, ERROS_AUTENTICADA, CodigoErro, Erro, Mensagem, contrato, resposta_erro
from repositories import AcessoRepository, RefreshTokenRepository, social
from routes.social import RESTRICAO_ARROBA, erro_do_conflito
from schemas.auth import (
    CorpoEsqueciSenha,
    CorpoLogin,
    CorpoLogout,
    CorpoRedefinirSenha,
    CorpoRefresh,
    CorpoRegistro,
    CorpoTrocarSenha,
    RespostaLogin,
    RespostaMe,
    RespostaRefresh,
    UsuarioCriado,
)

logger = logging.getLogger(__name__)

auth_bp = Blueprint('auth', __name__)

refresh_token_repository = RefreshTokenRepository()
# Também consultado pelos callbacks do JWT em app.py.
acesso_repository = AcessoRepository()


# ============================================
# REFRESH TOKEN (ADR-0006)
# ============================================

def _hash_refresh(token):
    """SHA-256 basta: o token tem 256 bits aleatórios, não é senha a ser adivinhada."""
    return hashlib.sha256(token.encode('utf-8')).hexdigest()


def _novo_refresh():
    """Devolve (token em claro, hash, expiração em UTC)."""
    token = secrets.token_urlsafe(32)
    expira_em = datetime.now(timezone.utc) + REFRESH_TOKEN_EXPIRES
    return token, _hash_refresh(token), expira_em


def _emitir_refresh(id_usuario):
    """Abre uma família de rotação nova: uma por login."""
    token, token_hash, expira_em = _novo_refresh()
    familia = str(uuid.uuid4())
    if not refresh_token_repository.criar(id_usuario, familia, token_hash, expira_em):
        return None
    return token

# ============================================
# REFRESH NO COOKIE (web)
# ============================================
# O web se identifica com `X-Cliente: web`: o refresh vai e volta num cookie httpOnly,
# fora do alcance de um script injetado, e o corpo leva `refresh_token: null`. O app
# não manda o cabeçalho e segue com o refresh no corpo. O cookie só é lido com o
# cabeçalho: um formulário de outro site manda o cookie, mas não um cabeçalho próprio
# (e o SameSite=Strict já o barra nos navegadores atuais).

CABECALHO_CLIENTE = 'X-Cliente'
COOKIE_REFRESH = 'medialist_refresh'
COOKIE_PATH = '/api/auth'
#: Em dev o web roda em http://localhost; nos outros ambientes, só HTTPS.
COOKIE_SEGURO = APP_ENV != 'development'


def _do_web():
    return request.headers.get(CABECALHO_CLIENTE) == 'web'


def _opcoes_do_cookie():
    return {'path': COOKIE_PATH, 'httponly': True, 'secure': COOKIE_SEGURO, 'samesite': 'Strict'}


def _gravar_cookie(token):
    @after_this_request
    def _gravar(resposta):
        resposta.set_cookie(
            COOKIE_REFRESH, token, max_age=int(REFRESH_TOKEN_EXPIRES.total_seconds()), **_opcoes_do_cookie(),
        )
        return resposta


def _apagar_cookie():
    @after_this_request
    def _apagar(resposta):
        resposta.delete_cookie(COOKIE_REFRESH, **_opcoes_do_cookie())
        return resposta


def _access_token(id_usuario, deve_trocar_senha):
    """O claim `deve_trocar_senha` só vai no access de quem tem a Senha temporária pendente."""
    claims = {'deve_trocar_senha': True} if deve_trocar_senha else None
    return create_access_token(identity=id_usuario, additional_claims=claims)


def _senha_confere(usuario, senha):
    """Senha temporária vencida não confere, como uma senha errada."""
    if not check_password_hash(usuario['senha_hash'], senha):
        return False
    expira_em = usuario['senha_temporaria_expira_em']
    return not (usuario['deve_trocar_senha'] and expira_em and expira_em <= datetime.now(timezone.utc))


def _revogar_access(claims):
    """Blocklist persistida: o jti fica recusado até o token expirar."""
    acesso_repository.revogar(claims['jti'], datetime.fromtimestamp(claims['exp'], timezone.utc))

# ============================================
# AUTENTICAÇÃO
# ============================================

@auth_bp.route('/registro', methods=['POST'])
@contrato.validate(
    resp=Response(HTTP_201=UsuarioCriado, HTTP_409=Erro), tags=['auth'],
)
def registro(json: CorpoRegistro):
    """Registrar novo usuário"""
    params = (
        json.nome_completo,
        json.email,
        generate_password_hash(json.senha),
        json.data_nascimento,
        json.biografia,
    )

    # O Nível de acesso fica no padrão da coluna (`usuario`). A conta e a identidade social, quando
    # veio, numa transação: @ em uso não deixa conta criada.
    try:
        with transacao() as t:
            user_id = t.consultar_um(
                """
                INSERT INTO usuarios (nome_completo, email, senha_hash, data_nascimento, biografia)
                VALUES (%s, %s, %s, %s, %s)
                RETURNING id_usuario
                """,
                params,
            )['id_usuario']
            if config.SOCIAL_ATIVO and json.arroba:
                social.criar(user_id, json.arroba, json.nome_exibicao, json.visibilidade, executor=t)
    except Conflito as conflito:
        if conflito.restricao == RESTRICAO_ARROBA:
            return erro_do_conflito(conflito)
        return resposta_erro(409, CodigoErro.CONFLITO, 'Email já cadastrado')

    return {'mensagem': 'Usuário criado com sucesso!', 'id_usuario': user_id}, 201


@auth_bp.route('/login', methods=['POST'])
@contrato.validate(resp=Response(HTTP_200=RespostaLogin, HTTP_401=Erro, HTTP_403=Erro), tags=['auth'])
def login(json: CorpoLogin):
    """Login de usuário"""
    usuario = consultar_um(
        """
        SELECT id_usuario, nome_completo, email, senha_hash, ativo, nivel_acesso,
               deve_trocar_senha, senha_temporaria_expira_em
        FROM usuarios WHERE lower(email) = %s
        """,
        (json.email,),
    )

    if not usuario or not _senha_confere(usuario, json.senha):
        return resposta_erro(401, CodigoErro.NAO_AUTENTICADO, 'Email ou senha incorretos')

    if not usuario['ativo']:
        return resposta_erro(403, CodigoErro.ACESSO_NEGADO, 'Usuário desativado')

    access_token = _access_token(usuario['id_usuario'], usuario['deve_trocar_senha'])

    # Sem refresh o login continua valendo: um banco momentaneamente fora não
    # deve derrubar o login.
    refresh_token = _emitir_refresh(usuario['id_usuario'])
    if not refresh_token:
        logger.warning('Refresh token não emitido para %s', usuario['id_usuario'])

    # Último acesso é escrito aqui, no único momento em que o usuário de fato
    # acessou o sistema (antes vinha de um trigger em qualquer UPDATE).
    executar("UPDATE usuarios SET ultimo_acesso = now() WHERE id_usuario = %s", (usuario['id_usuario'],))

    if refresh_token and _do_web():
        _gravar_cookie(refresh_token)
        refresh_token = None

    return {
        'access_token': access_token,
        'refresh_token': refresh_token,
        'usuario': {
            'id': usuario['id_usuario'],
            'nome': usuario['nome_completo'],
            'email': usuario['email'],
            'permissoes': {'nivel_acesso': usuario['nivel_acesso']},
        },
        'deve_trocar_senha': usuario['deve_trocar_senha'],
    }


@auth_bp.route('/refresh', methods=['POST'])
@contrato.validate(resp=Response(HTTP_200=RespostaRefresh, HTTP_401=Erro, HTTP_403=Erro), tags=['auth'])
def refresh(json: CorpoRefresh):
    """Trocar um refresh token por um par novo de access + refresh (rotação).

    O web (`X-Cliente: web`) manda e recebe o refresh no cookie `medialist_refresh`, e o
    corpo da resposta leva `refresh_token: null`; o app, no corpo. Recusado no web, o
    cookie é apagado.

    Banco fora do ar não diz nada sobre o token: `Indisponivel` sobe antes de
    qualquer revogação, vira 503, e o app pode tentar de novo com o mesmo refresh.
    """
    if not _do_web():
        return _renovar(json.refresh_token if json else None)

    resposta = _renovar(request.cookies.get(COOKIE_REFRESH))
    if isinstance(resposta, tuple):
        _apagar_cookie()
        return resposta
    _gravar_cookie(resposta['refresh_token'])
    return {**resposta, 'refresh_token': None}


def _renovar(token):
    """O par novo `{access_token, refresh_token}`, ou a resposta de erro."""
    if not token:
        return _refresh_invalido()

    atual = refresh_token_repository.buscar_por_hash(_hash_refresh(token))
    if not atual:
        return _refresh_invalido()

    if not atual['usuario_ativo']:
        # Antes da checagem de revogado: desativar pela moderação já revoga os
        # refresh do Usuário, e a resposta continua a do login (403). A família
        # é revogada para que reativar a conta exija um login novo.
        refresh_token_repository.revogar_familia(atual['familia'])
        return resposta_erro(403, CodigoErro.ACESSO_NEGADO, 'Usuário desativado')

    if atual['revogado']:
        # Já trocado por um sucessor: alguém está reapresentando um token
        # velho. Não dá para saber se é o ladrão ou a vítima, então a
        # família inteira morre. Revogado por logout não tem sucessor e
        # só é recusado.
        if atual['substituido_por']:
            refresh_token_repository.revogar_familia(atual['familia'])
        return _refresh_invalido()

    if atual['expira_em'] <= datetime.now(timezone.utc):
        return resposta_erro(401, CodigoErro.TOKEN_EXPIRADO, 'Refresh token expirado')

    novo_token, novo_hash, expira_em = _novo_refresh()
    if not refresh_token_repository.rotacionar(atual['id_refresh'], novo_hash, expira_em):
        # Outra requisição rotacionou este token entre a leitura e a troca:
        # é o mesmo caso do reuso.
        refresh_token_repository.revogar_familia(atual['familia'])
        return _refresh_invalido()

    return {
        'access_token': _access_token(atual['id_usuario'], atual['deve_trocar_senha']),
        'refresh_token': novo_token,
    }


def _refresh_invalido():
    return resposta_erro(401, CodigoErro.TOKEN_INVALIDO, 'Refresh token inválido')


@auth_bp.route('/me', methods=['GET'])
@jwt_required()
@contrato.validate(
    resp=Response(HTTP_200=RespostaMe, HTTP_404=Erro, **ERROS_AUTENTICADA), tags=['auth'], security=AUTENTICADO,
)
def obter_usuario_atual():
    """Obter informações do usuário autenticado"""
    usuario = consultar_um(
        """
        SELECT id_usuario, nome_completo, email, foto_perfil, deve_trocar_senha
        FROM usuarios WHERE id_usuario = %s
        """,
        (get_jwt_identity(),),
    )
    if not usuario:
        return resposta_erro(404, CodigoErro.NAO_ENCONTRADO, 'Usuário não encontrado')

    return {'usuario': usuario, 'deve_trocar_senha': usuario['deve_trocar_senha']}


@auth_bp.route('/logout', methods=['POST'])
@jwt_required()
@contrato.validate(resp=Response(HTTP_200=Mensagem, **ERROS_AUTENTICADA), tags=['auth'], security=AUTENTICADO)
def logout(json: CorpoLogout):
    """Fazer logout e revogar o token"""
    _revogar_access(get_jwt())

    # Opcional: o app manda o refresh do aparelho no corpo, e o web no cookie, para
    # encerrar a sessão de verdade. Só revoga token do próprio usuário. Sem corpo JSON,
    # `json` é None.
    if _do_web():
        refresh_token = request.cookies.get(COOKIE_REFRESH)
        _apagar_cookie()
    else:
        refresh_token = json.refresh_token if json is not None else None
    if refresh_token:
        refresh_token_repository.revogar(_hash_refresh(refresh_token), get_jwt_identity())

    return {'mensagem': 'Logout realizado com sucesso'}


@auth_bp.route('/trocar-senha', methods=['POST'])
@jwt_required()
@contrato.validate(
    resp=Response(HTTP_200=RespostaRefresh, HTTP_400=Erro, **ERROS_AUTENTICADA), tags=['auth'], security=AUTENTICADO,
)
def trocar_senha(json: CorpoTrocarSenha):
    """Trocar a própria senha; com a Senha temporária pendente, é a única saída além do logout.

    Encerra as outras sessões, revoga o access usado e devolve um par novo, sem o claim
    `deve_trocar_senha`. No web (`X-Cliente: web`) o refresh vai no cookie.
    """
    id_usuario = get_jwt_identity()
    usuario = consultar_um(
        "SELECT senha_hash, deve_trocar_senha, senha_temporaria_expira_em FROM usuarios WHERE id_usuario = %s",
        (id_usuario,),
    )
    # Senha temporária vencida não serve nem para trocá-la: o admin gera outra.
    if not usuario or not _senha_confere(usuario, json.senha_atual):
        return resposta_erro(
            400, CodigoErro.DADOS_INVALIDOS, 'Senha atual incorreta', {'senha_atual': 'Senha atual incorreta'},
        )
    if json.nova_senha == json.senha_atual:
        motivo = 'A nova senha precisa ser diferente da atual'
        return resposta_erro(400, CodigoErro.DADOS_INVALIDOS, motivo, {'nova_senha': motivo})

    # Senha nova e fim das sessões abertas juntos (ADR-0006): sem meia troca.
    with transacao() as t:
        t.executar(
            """
            UPDATE usuarios
            SET senha_hash = %s, deve_trocar_senha = FALSE, senha_temporaria_expira_em = NULL
            WHERE id_usuario = %s
            """,
            (generate_password_hash(json.nova_senha), id_usuario),
        )
        refresh_token_repository.revogar_do_usuario(id_usuario, t)
    _revogar_access(get_jwt())

    refresh_token = _emitir_refresh(id_usuario)
    if refresh_token and _do_web():
        _gravar_cookie(refresh_token)
        refresh_token = None
    return {'access_token': _access_token(id_usuario, False), 'refresh_token': refresh_token}


@auth_bp.route('/esqueci-senha', methods=['POST'])
@contrato.validate(resp=Response(HTTP_200=Mensagem), tags=['auth'])
def esqueci_senha(json: CorpoEsqueciSenha):
    """Solicitar redefinição de senha"""
    usuario = consultar_um(
        "SELECT id_usuario, nome_completo, email FROM usuarios WHERE lower(email) = %s AND ativo = TRUE",
        (json.email,),
    )

    if usuario:
        token_recuperacao = create_access_token(
            identity=usuario['id_usuario'],
            expires_delta=timedelta(hours=1),
            additional_claims={'tipo': 'recuperacao_senha'}
        )

        # Paliativo até o envio por email (ticket 25): em dev o token só sai
        # no log; em produção não sai em lugar nenhum.
        if not EM_PRODUCAO:
            logger.info('Token de recuperação para %s: %s', usuario['id_usuario'], token_recuperacao)

    return {'mensagem': 'Se o email existir, você receberá instruções.'}


@auth_bp.route('/redefinir-senha', methods=['POST'])
@jwt_required()
@contrato.validate(
    resp=Response(HTTP_200=Mensagem, HTTP_404=Erro, **ERROS_AUTENTICADA),
    tags=['auth'], security=AUTENTICADO,
)
def redefinir_senha(json: CorpoRedefinirSenha):
    """Redefinir senha com token de recuperação"""
    claims = get_jwt()
    if claims.get('tipo') != 'recuperacao_senha':
        return resposta_erro(403, CodigoErro.ACESSO_NEGADO, 'Token inválido para esta operação')

    alterados = executar(
        "UPDATE usuarios SET senha_hash = %s WHERE id_usuario = %s",
        (generate_password_hash(json.nova_senha), get_jwt_identity()),
    )
    if not alterados:
        return resposta_erro(404, CodigoErro.NAO_ENCONTRADO, 'Usuário não encontrado')

    # Uso único: o mesmo token não redefine a senha de novo.
    _revogar_access(claims)

    return {'mensagem': 'Senha redefinida com sucesso!'}
