"""O mapa Tipo de mídia → tabela/colunas, que o Catálogo e a Importação dividem."""
import json
import pathlib
import re

import pytest

from schemas.estado_consumo import ROTULOS_POR_TIPO
from tipos_midia import TIPOS, valor_de_coluna

RAIZ = pathlib.Path(__file__).resolve().parents[2]


@pytest.mark.parametrize('valor, esperado', [
    ('PC, Switch ,', ['PC', 'Switch']),
    (['PC', ' PS5 ', ''], ['PC', 'PS5']),
    (None, []),
])
def test_plataformas_viram_lista(valor, esperado):
    assert valor_de_coluna('plataformas', valor) == esperado


@pytest.mark.parametrize('valor, esperado', [(None, False), (True, True), (False, False)])
def test_temporada_estimada_nunca_e_nula(valor, esperado):
    assert valor_de_coluna('temporada_estimada', valor) is esperado


def test_outras_colunas_passam_como_vieram():
    assert valor_de_coluna('autor', 'Urasawa, Naoki') == 'Urasawa, Naoki'


def test_jogo_e_filme_nao_tem_total_de_progresso():
    assert {nome: tipo.coluna_total for nome, tipo in TIPOS.items()} == {
        'anime': 'numero_episodios', 'manga': 'numero_capitulos', 'jogo': None, 'filme': None,
        'serie': 'numero_episodios', 'livro': 'numero_paginas',
    }


def test_chave_da_fonte_e_gravavel_e_nao_se_repete():
    for tipo in TIPOS.values():
        assert tipo.colunas_gravaveis.count(tipo.chave_fonte) == 1


def test_todo_tipo_tem_rotulos_no_backend_e_no_dominio():
    rotulos_dominio = json.loads((RAIZ / 'dominio' / 'rotulosDeEstado.json').read_text(encoding='utf-8'))
    assert set(ROTULOS_POR_TIPO) == set(TIPOS)
    assert set(rotulos_dominio) == set(TIPOS)


def test_todo_tipo_esta_no_workflow_de_importacao():
    """Novo TipoMidia precisa entrar nas opções e na matriz de `.github/workflows/importacao.yml`."""
    wf = (RAIZ / '.github' / 'workflows' / 'importacao.yml').read_text(encoding='utf-8')
    opcoes = re.search(r'options:\s*\[([^\]]+)\]', wf)
    assert opcoes is not None
    lista_opcoes = {item.strip() for item in opcoes.group(1).split(',')}
    assert set(TIPOS) <= lista_opcoes

    matriz = re.search(r'\'(\["[^\']+"\])\'', wf)
    assert matriz is not None
    assert set(json.loads(matriz.group(1))) == set(TIPOS)
