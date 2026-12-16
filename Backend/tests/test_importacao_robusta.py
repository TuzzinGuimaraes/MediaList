"""Importação robusta (ticket 08): rate limit, páginas com falha, RAWG sem chave, segredo fora do log."""
import pytest
import requests

from importacao import anilist
from importacao.utils import ImportStats


class _Resposta:
    def __init__(self, status_code, corpo=None, headers=None, url='https://exemplo.test/'):
        self.status_code = status_code
        self._corpo = corpo
        self.headers = headers or {}
        self.url = url

    def json(self):
        return self._corpo

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(f'{self.status_code} Client Error for url: {self.url}', response=self)


class _SessaoFixa:
    """Sessão simulada que devolve sempre a mesma resposta."""

    def __init__(self, resposta):
        self.resposta = resposta
        self.chamadas = 0

    def post(self, *args, **kwargs):
        self.chamadas += 1
        if self.chamadas > 10:
            raise KeyboardInterrupt('sessão chamada demais: laço sem limite')
        return self.resposta

    get = post

    def close(self):
        pass


class _SemEspera:
    def wait(self):
        pass


@pytest.fixture(autouse=True)
def cursor_em_memoria(monkeypatch):
    """Estes testes não têm banco: o cursor da Importação fica num dict
    (o comportamento dele no PostgreSQL está em test_importacao_cursor_pg)."""
    from importacao import cursor

    paginas = {}
    monkeypatch.setattr(cursor, 'ler', lambda tipo: paginas.get(tipo, 1))
    monkeypatch.setattr(cursor, 'gravar', lambda tipo, pagina: paginas.__setitem__(tipo, pagina))
    monkeypatch.setattr(cursor, 'ler_anilist', lambda tipo: {
        'fronteira': paginas.get(tipo), 'pagina_topo': 1, 'atualizacao_pagina': paginas.get((tipo, 'atualizacao'), 1),
    })
    monkeypatch.setattr(cursor, 'gravar_crescimento', lambda tipo, fronteira: paginas.__setitem__(tipo, fronteira))
    monkeypatch.setattr(
        cursor, 'gravar_atualizacao', lambda tipo, pagina: paginas.__setitem__((tipo, 'atualizacao'), pagina)
    )
    return paginas


class _AniListPaginas:
    """AniList que responde, chamada a chamada, as `respostas` (página com `media`, ou um status de erro)."""

    def __init__(self, *respostas):
        self.respostas = list(respostas)

    def post(self, url, json=None, timeout=None):
        resposta = self.respostas.pop(0) if self.respostas else []
        if isinstance(resposta, int):
            return _Resposta(resposta)
        corpo = {'data': {'Page': {'pageInfo': {'hasNextPage': bool(self.respostas)}, 'media': resposta}}}
        return _Resposta(200, corpo)

    def close(self):
        pass


def _anilist(monkeypatch, sessao):
    from importacao import importar_animes, importar_mangas

    for modulo in (importar_animes, importar_mangas):
        monkeypatch.setattr(modulo, 'criar_sessao_http', lambda **kw: sessao)
        monkeypatch.setattr(modulo, 'RateLimiter', lambda *a: _SemEspera())


@pytest.mark.parametrize('passada', ['crescimento', 'atualizacao'])
def test_anilist_429_persistente_vira_pagina_com_falha_e_encerra_a_passada(passada):
    """O Retry da sessão já trata 429; esgotado, a página falha e a passada para nela."""
    sessao = _SessaoFixa(_Resposta(429, headers={'Retry-After': '60'}))

    def buscar(pagina, sort, filtros):
        return anilist.buscar_pagina(sessao, _SemEspera(), 'ANIME', pagina, sort, filtros)

    gerador = anilist.crescimento(buscar, 2, None) if passada == 'crescimento' else anilist.atualizacao(buscar, 2)
    try:
        paginas = list(gerador)
    except KeyboardInterrupt as exc:
        raise AssertionError(str(exc)) from None

    assert [p['pagina'] for p in paginas] == [1]
    assert paginas[0]['erro'] is not None
    assert 'cursor' not in paginas[0]
    assert sessao.chamadas == 1


def test_anilist_nunca_pede_pagina_acima_da_100():
    with pytest.raises(ValueError):
        anilist.buscar_pagina(_SessaoFixa(None), _SemEspera(), 'ANIME', 101, anilist.POR_POPULARIDADE, {})


def test_sessao_http_desiste_do_429_apos_limite_de_tentativas():
    """Servidor local que sempre responde 429: a sessão tenta 1 + 3 vezes e devolve o 429."""
    import threading
    from http.server import BaseHTTPRequestHandler, HTTPServer

    from importacao.utils import criar_sessao_http

    hits = []

    class Sempre429(BaseHTTPRequestHandler):
        def do_POST(self):
            hits.append(1)
            self.rfile.read(int(self.headers.get('Content-Length', 0)))
            self.send_response(429)
            self.send_header('Retry-After', '0')
            self.send_header('Content-Length', '0')
            self.end_headers()

        def log_message(self, *args):
            pass

    servidor = HTTPServer(('127.0.0.1', 0), Sempre429)
    threading.Thread(target=servidor.serve_forever, daemon=True).start()
    try:
        sessao = criar_sessao_http(total_retries=3, backoff_factor=0)
        resposta = sessao.post(f'http://127.0.0.1:{servidor.server_port}/', json={}, timeout=5)
    finally:
        servidor.shutdown()

    assert resposta.status_code == 429
    assert len(hits) == 4



def _rodar_main(monkeypatch, *argv):
    import sys

    from importacao import run_import

    monkeypatch.setattr(sys, 'argv', ['run_import', *argv])
    run_import.main()


def test_pagina_com_falha_aparece_no_resumo(monkeypatch, capsys, tmp_path):
    from importacao import utils

    monkeypatch.setattr(utils, 'ERROR_LOG_PATH', tmp_path / 'erros.jsonl')

    # Página com falha (fonte fora do ar) sai com erro: o workflow importacao fica vermelho.
    for tipo in ('anime', 'manga'):
        _anilist(monkeypatch, _AniListPaginas([], 504))
        with pytest.raises(SystemExit) as saiu:
            _rodar_main(monkeypatch, '--tipo', tipo)
        assert saiu.value.code == 1

    saida = capsys.readouterr().out
    assert 'anime: processados=0 sucessos=0 falhas=0 ja_existia=0 paginas_com_falha=[2]' in saida
    assert 'manga: processados=0 sucessos=0 falhas=0 ja_existia=0 paginas_com_falha=[2]' in saida



CHAVE = 'chave-rawg-secreta-123'


def _preparar_jogos(monkeypatch, tmp_path, sessao, chave=CHAVE):
    from importacao import importar_jogos, utils

    monkeypatch.setattr(utils, 'ERROR_LOG_PATH', tmp_path / 'erros.jsonl')
    monkeypatch.setattr(importar_jogos, 'RAWG_API_KEY', chave)
    monkeypatch.setattr(importar_jogos, 'criar_sessao_http', lambda **kw: sessao)
    return importar_jogos


def test_pagina_de_jogos_com_falha_aparece_no_resumo_e_encerra_os_jogos(monkeypatch, capsys, tmp_path):
    url = f'https://api.rawg.io/api/games?key={CHAVE}&page=1'
    _preparar_jogos(monkeypatch, tmp_path, _SessaoFixa(_Resposta(502, url=url)))

    with pytest.raises(SystemExit) as saiu:
        _rodar_main(monkeypatch, '--tipo', 'jogo', '--paginas', '2')
    assert saiu.value.code == 1

    saida = capsys.readouterr().out
    assert 'jogo: processados=0 sucessos=0 falhas=0 ja_existia=0 paginas_com_falha=[1]' in saida



def test_sem_chave_rawg_jogos_sao_pulados_e_import_all_nao_sai_com_erro(monkeypatch, capsys, tmp_path, caplog):
    def sem_banco(*args):
        raise AssertionError('jogos sem chave não devem gravar no banco')

    importar_jogos = _preparar_jogos(monkeypatch, tmp_path, _SessaoFixa(None), chave='')
    monkeypatch.setattr(importar_jogos, 'salvar_jogo', sem_banco)
    monkeypatch.setenv('TMDB_ACCESS_TOKEN', '')
    monkeypatch.setattr('importacao.tmdb.TMDB_ACCESS_TOKEN', '')
    monkeypatch.setattr(
        'importacao.run_import.importar_livros',
        lambda **kw: ImportStats(tipo_midia='livro', origem='Open Library'),
    )

    _anilist(monkeypatch, _AniListPaginas([]))

    with caplog.at_level('WARNING'):
        _rodar_main(monkeypatch, '--tipo', 'todos')  # SystemExit(1) aqui falha o teste

    saida = capsys.readouterr().out
    assert 'jogo: pulado (RAWG_API_KEY não configurada)' in saida
    assert 'anime: processados=0' in saida
    assert any('RAWG_API_KEY' in r.getMessage() for r in caplog.records if r.levelname == 'WARNING')



def test_chave_rawg_nao_aparece_no_log_de_erros(monkeypatch, capsys, tmp_path, caplog):
    url = f'https://api.rawg.io/api/games?key={CHAVE}&page=1'
    _preparar_jogos(monkeypatch, tmp_path, _SessaoFixa(_Resposta(502, url=url)))

    with caplog.at_level('INFO'), pytest.raises(SystemExit):
        _rodar_main(monkeypatch, '--tipo', 'jogo', '--paginas', '1')

    jsonl = (tmp_path / 'erros.jsonl').read_text(encoding='utf-8')
    assert 'key=***' in jsonl
    assert CHAVE not in jsonl
    assert caplog.records
    assert all(CHAVE not in r.getMessage() for r in caplog.records)
    assert CHAVE not in capsys.readouterr().err


def test_filtro_de_log_oculta_chave_em_mensagens_de_terceiros_e_tracebacks():
    import io
    import logging

    from importacao.utils import FiltroSegredos

    destino = io.StringIO()
    handler = logging.StreamHandler(destino)
    handler.addFilter(FiltroSegredos())
    log = logging.getLogger('teste.urllib3.connectionpool')
    log.addHandler(handler)
    log.propagate = False
    try:
        log.warning('Retrying (%r) after connection broken: %s', 'Retry(total=2)', f'/api/games?key={CHAVE}&page=3')
        try:
            raise requests.HTTPError(f'502 for url: https://api.rawg.io/api/games/zelda?key={CHAVE}')
        except requests.HTTPError:
            log.exception('falhou')
    finally:
        log.removeHandler(handler)

    texto = destino.getvalue()
    assert '/api/games?key=***&page=3' in texto
    assert 'zelda?key=***' in texto
    assert CHAVE not in texto



def test_config_da_importacao_vem_do_config_do_backend():
    import config
    from importacao import config as config_importacao

    assert config_importacao.ANILIST_URL == config.ANILIST_API_URL
    assert config_importacao.RAWG_API_KEY == config.RAWG_API_KEY
    assert config_importacao.RAWG_BASE_URL == config.RAWG_API_URL


def test_falha_http_real_com_a_chave_na_url_nao_vaza_no_jsonl_nem_no_log(monkeypatch, tmp_path, capsys):
    """Sessão real (urllib3 com retry) contra um servidor local que derruba a conexão: o aviso
    de retry e o erro levam a URL com `?key=`; nem o jsonl nem o arquivo de log levam a chave."""
    import threading
    from http.server import BaseHTTPRequestHandler, HTTPServer

    from importacao import importar_jogos, utils

    class DerrubaAConexao(BaseHTTPRequestHandler):
        """Fecha a conexão sem responder: o urllib3 avisa `Retrying ... after connection
        broken ...: /api/games?key=...` e, esgotado, o requests levanta ConnectionError."""

        def do_GET(self):
            self.close_connection = True

        def log_message(self, *args):
            pass

    servidor = HTTPServer(('127.0.0.1', 0), DerrubaAConexao)
    threading.Thread(target=servidor.serve_forever, daemon=True).start()

    sessao_real = utils.criar_sessao_http
    monkeypatch.setattr(utils, 'LOG_PATH', tmp_path / 'importacao.log')
    monkeypatch.setattr(utils, 'ERROR_LOG_PATH', tmp_path / 'erros.jsonl')
    monkeypatch.setattr(importar_jogos, 'RAWG_API_KEY', CHAVE)
    monkeypatch.setattr(importar_jogos, 'RAWG_BASE_URL', f'http://127.0.0.1:{servidor.server_port}/api')
    monkeypatch.setattr(
        importar_jogos, 'criar_sessao_http', lambda **kw: sessao_real(total_retries=2, backoff_factor=0)
    )
    try:
        with pytest.raises(SystemExit):
            _rodar_main(monkeypatch, '--tipo', 'jogo', '--paginas', '1')
    finally:
        servidor.shutdown()
        utils.remover_log()

    jsonl = (tmp_path / 'erros.jsonl').read_text(encoding='utf-8')
    log = (tmp_path / 'importacao.log').read_text(encoding='utf-8')
    assert 'key=***' in jsonl
    assert 'Retrying' in log  # o aviso do urllib3 passou pelo handler da Importação
    for texto in (jsonl, log, capsys.readouterr().err):
        assert CHAVE not in texto



def test_banco_fora_do_ar_no_meio_da_pagina_encerra_o_tipo_sem_avancar_o_cursor(monkeypatch, cursor_em_memoria):
    """Indisponível não é falha do item: a página não conta como importada e o cursor fica."""
    from contextlib import contextmanager

    import banco
    from importacao import importar_animes

    class _SemBanco:
        def consultar_um(self, *args):
            raise banco.Indisponivel('Banco indisponível')

    @contextmanager
    def autocommit():
        yield _SemBanco()

    monkeypatch.setattr(importar_animes, 'autocommit', autocommit)
    _anilist(monkeypatch, _AniListPaginas([{'id': 1, 'popularity': 10, 'title': {'romaji': 'A'}}]))

    with pytest.raises(banco.Indisponivel):
        importar_animes.importar_animes(paginas=1)
    assert 'anime' not in cursor_em_memoria
