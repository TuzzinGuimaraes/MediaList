"""Modelos do contrato das rotas do blueprint `atividade` (spec `perfil-social`, ticket 02)."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from contrato import Id, Instante, TextoOpcional, TipoDeMidia
from schemas.estado_consumo import RotuloDeEstado


class ConsultaAtividade(BaseModel):
    """`?escopo=eu&cursor=`: o histórico próprio, 20 por página."""

    escopo: Literal['eu'] = Field(description='Só eu; Todos é do Início social')
    cursor: TextoOpcional = Field(default=None, description='O `proximo` da página anterior')


class EntradaAtividade(BaseModel):
    """Uma mudança confirmada na Lista: adição, mudança de estado, avanço ou conclusão."""

    id_atividade: Id
    tipo: Literal['adicao', 'estado', 'avanco', 'conclusao']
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


class RespostaAtividade(BaseModel):
    itens: list[EntradaAtividade] = Field(description='Da mais recente; empates pelo id')
    proximo: str | None = Field(description='Cursor da página seguinte; nulo na última')


class EdicaoAtividade(BaseModel):
    oculta: bool
