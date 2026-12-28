"""Classificação de conteúdo adulto na importação de jogos do RAWG."""
import pytest

from importacao.importar_jogos import _jogo_rawg_adulto


@pytest.mark.parametrize(
    ('basico', 'detalhe', 'esperado'),
    [
        ({'esrb_rating': {'name': 'Adults Only'}}, {}, True),
        ({'esrb_rating': {'name': 'Mature'}}, {'tags': [{'slug': 'nudity', 'name': 'Nudity'}]}, False),
        ({'esrb_rating': {'name': 'Mature'}}, {'tags': [{'slug': 'sexual-content', 'name': 'Sexual Content'}]}, False),
        ({}, {'tags': [{'slug': 'nsfw', 'name': 'NSFW'}]}, True),
        ({}, {'tags': [{'slug': 'hentai', 'name': 'Hentai'}]}, True),
        ({'tags': [{'slug': 'eroge', 'name': 'Eroge'}]}, {}, True),
        ({}, {'tags': [{'slug': 'rpg', 'name': 'RPG'}]}, False),
    ],
)
def test_jogo_rawg_adulto_distingue_explicito_de_mature(basico, detalhe, esperado):
    assert _jogo_rawg_adulto(basico, detalhe) is esperado
