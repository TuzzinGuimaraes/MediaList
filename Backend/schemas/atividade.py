"""Modelos do contrato das rotas do blueprint `atividade` (spec `perfil-social`, ticket 02)."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from contrato import Id, Instante, TextoOpcional, TipoDeMidia
from schemas.estado_consumo import RotuloDeEstado


class ConsultaHistorico(BaseModel):
    """`?escopo=eu&cursor=`: o histórico próprio, 20 por página."""

    escopo: Literal['eu'] = Field(description='Só eu; Todos é `GET /atividade/todos`')
    cursor: TextoOpcional = Field(default=None, description='O `proximo` da página anterior')


class EntradaHistorico(BaseModel):
    """Uma mudança confirmada na Lista: adição, mudança de estado, avanço ou conclusão."""

    id_atividade: Id
    tipo: Literal['adicao', 'estado', 'avanco', 'conclusao', 'horas'] = Field(
        description='`horas`: delta de horas entre duas leituras da Steam (de→para), só com consentimento')
    status_consumo: RotuloDeEstado = Field(description='O Rótulo de estado depois da mudança')
    progresso_de: int | None = Field(description='Avanço e conclusão: o Progresso antes')
    progresso_para: int | None = Field(description='Avanço, conclusão e adição: o Progresso depois; nulo em jogo')
    oculta: bool = Field(description='Ocultada pelo dono: só ele a vê ("Só você")')
    registrado_em: Instante = Field(description='Quando a mudança foi registrada, não quando foi consumida')
    atualizado_em: Instante = Field(description='Último avanço agrupado na entrada')
    id_lista: Id
    id_midia: Id
    tipo_midia: TipoDeMidia
    titulo: str
    poster_url: str | None


class RespostaHistorico(BaseModel):
    itens: list[EntradaHistorico] = Field(description='Da mais recente; empates pelo id')
    proximo: str | None = Field(description='Cursor da página seguinte; nulo na última')


class EdicaoHistorico(BaseModel):
    oculta: bool


class ConsultaPagina(BaseModel):
    cursor: TextoOpcional = Field(default=None, description='O `proximo` da página anterior')


class Autor(BaseModel):
    arroba: str
    nome_exibicao: str


class EntradaAtividade(BaseModel):
    """Entrada que o leitor pode ver (Início e Perfil, ticket 05). De terceiro, só isto: autor, Mídia, verbo,
    de/para e horários; nada do Item nem da escolha do dono."""

    id_atividade: Id
    autor: Autor | None = Field(description='Nulo só na entrada própria de quem ainda não tem identidade social')
    proprio: bool = Field(description='Entrada de quem está logado')
    so_voce: bool = Field(description='Própria e ninguém mais a vê (ocultada ou do Item privado)')
    tipo: Literal['adicao', 'estado', 'avanco', 'conclusao', 'horas'] = Field(
        description='`horas`: delta de horas entre duas leituras da Steam (de→para), só com consentimento')
    status_consumo: RotuloDeEstado
    progresso_de: int | None
    progresso_para: int | None
    registrado_em: Instante = Field(description='Quando a mudança foi registrada, não quando foi consumida')
    atualizado_em: Instante
    id_midia: Id
    tipo_midia: TipoDeMidia
    titulo: str


class PaginaDeAtividade(BaseModel):
    itens: list[EntradaAtividade] = Field(description='Da mais recente; empates pelo id; 20 por página')
    proximo: str | None = Field(description='Cursor da página seguinte; nulo na última')
