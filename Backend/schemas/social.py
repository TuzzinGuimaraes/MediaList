"""Modelos do contrato das rotas do blueprint `social` (spec `perfil-social`, ticket 01).

O visitante só recebe o que está aqui: identidade mínima e, no perfil público, a projeção do Item.
Nunca e-mail, nome de cadastro, notas, comentários, datas, Recontagem, integrações, conquistas ou totais.
"""
from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, BeforeValidator, Field, model_validator

from contrato import Id, Instante, TipoDeMidia

Visibilidade = Literal['publico', 'privado']

#: Os caracteres do @ (o CHECK `ck_identidades_sociais_arroba` da 0022 repete a regra no banco).
_CARACTERE_DO_ARROBA = '[a-z0-9_]'
#: O @ como o banco guarda.
PADRAO_ARROBA = rf'^{_CARACTERE_DO_ARROBA}{{3,20}}$'
#: O começo de um @, para a busca.
PADRAO_PREFIXO_ARROBA = rf'^{_CARACTERE_DO_ARROBA}{{1,20}}$'


def normalizar_arroba(valor):
    """Sem espaços nas pontas, sem o `@` da frente e em minúsculas."""
    return valor.strip().removeprefix('@').lower() if isinstance(valor, str) else valor


Arroba = Annotated[str, BeforeValidator(normalizar_arroba), Field(pattern=PADRAO_ARROBA)]
NomeExibicao = Annotated[
    str, BeforeValidator(lambda v: v.strip() if isinstance(v, str) else v), Field(min_length=1, max_length=50),
]


class NovaIdentidade(BaseModel):
    arroba: Arroba = Field(description='Único e estável: 3 a 20 letras minúsculas, dígitos ou `_`')
    nome_exibicao: NomeExibicao
    visibilidade: Visibilidade


class EdicaoIdentidade(BaseModel):
    """O nome e a audiência mudam; o @ é estável. Só o nome: a audiência fica como está."""

    nome_exibicao: NomeExibicao | None = None
    visibilidade: Visibilidade | None = Field(
        default=None, description='Fechar (`privado`) ou publicar (`publico`) o perfil (ticket 04)',
    )
    manter: list[Annotated[str, BeforeValidator(normalizar_arroba)]] = Field(
        default_factory=list, max_length=10000,
        description='Ao fechar: os @ dos seguidores que continuam; todo outro seguimento aceito é apagado',
    )
    pendentes_vistos: int | None = Field(
        default=None, ge=0,
        description='Ao publicar: obrigatório, a quantidade da prévia; se mudou, 409 e o cliente confirma de novo',
    )

    @model_validator(mode='after')
    def _algo_muda(self):
        if self.nome_exibicao is None and self.visibilidade is None:
            raise ValueError('Informe o nome de exibição ou a visibilidade')
        if self.visibilidade == 'publico' and self.pendentes_vistos is None:
            raise ValueError('Publicar exige a quantidade de pedidos pendentes vista na confirmação')
        return self


class Pessoa(BaseModel):
    arroba: str
    nome_exibicao: str


class RespostaPessoas(BaseModel):
    pessoas: list[Pessoa] = Field(description='Só do dono, do mais recente ao mais antigo; sem total')


class RespostaPublicacao(BaseModel):
    pendentes: int = Field(description='Pedidos pendentes que viram seguidores, a partir de agora, ao publicar')


class ConsultaBusca(BaseModel):
    busca: Annotated[str, BeforeValidator(normalizar_arroba)] = Field(
        pattern=PADRAO_PREFIXO_ARROBA,
        description='Começo do @, com ou sem `@`: 1 a 20 letras minúsculas, dígitos ou `_`; fora disso, 400',
    )


class Identidade(BaseModel):
    arroba: str
    nome_exibicao: str
    visibilidade: Visibilidade


class RespostaIdentidade(BaseModel):
    identidade: Identidade | None = Field(description='Nula enquanto a conta não aderiu: privada e fora da busca')


class RespostaBusca(BaseModel):
    usuarios: list[Identidade] = Field(description='Até 10, em ordem do @')


#: A relação de quem visita com o perfil (ticket 03). O recusado aparece como `nenhuma`: a recusa não é anunciada.
Relacao = Literal['nenhuma', 'solicitado', 'seguindo']


class PerfilVisitado(Identidade):
    proprio: bool = Field(description='O @ é de quem está logado: o cliente abre o Perfil próprio')
    relacao: Relacao = Field(description='Do visitante com o perfil; `nenhuma` também depois de uma recusa')


class RespostaRelacao(BaseModel):
    relacao: Relacao


class Pedido(BaseModel):
    """Pedido pendente para seguir o perfil privado de quem está logado."""

    arroba: str
    nome_exibicao: str
    pedido_em: Instante


class RespostaPedidos(BaseModel):
    pedidos: list[Pedido] = Field(
        description='Todos os pendentes, do mais recente ao mais antigo; não são Notificações',
    )


class Decisao(BaseModel):
    decisao: Literal['aceitar', 'recusar']


class ItemVisivel(BaseModel):
    """Item não privado da Lista de um perfil público."""

    id_midia: Id
    titulo: str
    tipo: TipoDeMidia
    capa: str | None
    total: int | None = Field(description='Episódios ou capítulos da Mídia; nulo no jogo')
    status_consumo: str
    progresso_atual: int
    favorito: bool


class RespostaPerfilVisitado(BaseModel):
    perfil: PerfilVisitado
    lista: list[ItemVisivel] | None = Field(
        description='Nula no perfil privado sem aprovação; senão, só os Itens não privados',
    )



class AtividadeSteam(BaseModel):
    """O consentimento da Atividade Steam (ticket 06): desligado por padrão."""

    ativa: bool = Field(description='Vale para a conta Steam conectada agora; trocar de conta desliga')
