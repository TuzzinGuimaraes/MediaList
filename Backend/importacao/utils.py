"""
Utilitários compartilhados pelos importadores.
"""
from __future__ import annotations

import json
import logging
import os
import re
import time
import traceback
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from threading import Lock
from urllib.parse import urlsplit

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

LOG_DIR = Path(__file__).resolve().parent.parent / 'importacao_logs'

LOG_PATH = LOG_DIR / 'importacao.log'
ERROR_LOG_PATH = LOG_DIR / 'importacao_erros.jsonl'

_PADRAO_CHAVE = re.compile(r'(\bkey=)[^&\s\'"]+', re.IGNORECASE)


def ocultar_segredos(texto: str) -> str:
    """Troca o valor de `key=` (chaves da RAWG e da Steam na query string) e as chaves cruas por ***.

    Chaves cruas: RAWG, Steam, `MAL_CLIENT_ID` e `TMDB_ACCESS_TOKEN`.
    """
    texto = _PADRAO_CHAVE.sub(r'\1***', texto)
    from config import STEAM_API_KEY
    from importacao.config import RAWG_API_KEY, TMDB_ACCESS_TOKEN

    for chave in (
        RAWG_API_KEY,
        STEAM_API_KEY,
        TMDB_ACCESS_TOKEN,
        (os.getenv('MAL_CLIENT_ID') or '').strip(),
        (os.getenv('TMDB_ACCESS_TOKEN') or '').strip(),
    ):
        if chave:
            texto = texto.replace(chave, '***')
    return texto


class FiltroSegredos(logging.Filter):
    """Filtro de handler: oculta segredos na mensagem e no traceback de qualquer logger."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.msg = ocultar_segredos(record.getMessage())
        record.args = None
        if record.exc_info and not record.exc_text:
            record.exc_text = logging.Formatter().formatException(record.exc_info)
        if record.exc_text:
            record.exc_text = ocultar_segredos(record.exc_text)
        return True


_handlers_instalados: list[logging.Handler] = []


def remover_log() -> None:
    """Tira do logger raiz (e fecha) os handlers instalados por `configurar_log`."""
    raiz = logging.getLogger()
    while _handlers_instalados:
        handler = _handlers_instalados.pop()
        raiz.removeHandler(handler)
        handler.close()


def configurar_log() -> None:
    """Liga o log da importação em arquivo (LOG_PATH) e no stderr.

    Chamado na execução (run_import.main), nunca no import do módulo: importar
    `importacao.utils` não cria diretório nem arquivo. Chamar de novo troca os
    handlers em vez de duplicá-los.
    """
    remover_log()
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    formato = logging.Formatter('%(asctime)s [%(levelname)s] %(message)s')
    raiz = logging.getLogger()
    for handler in (logging.FileHandler(LOG_PATH, encoding='utf-8'), logging.StreamHandler()):
        handler.setFormatter(formato)
        handler.addFilter(FiltroSegredos())
        raiz.addHandler(handler)
        _handlers_instalados.append(handler)
    raiz.setLevel(logging.INFO)


logger = logging.getLogger(__name__)


@dataclass
class ImportStats:
    """Resumo acumulado de uma importação."""

    tipo_midia: str
    origem: str
    processados: int = 0
    sucessos: int = 0
    falhas: int = 0
    ja_existia: int = 0
    paginas_com_falha: list[int] = field(default_factory=list)
    pulado: str | None = None
    #: Itens da fonte deixados de fora por um filtro de qualidade (não são falha nem processados).
    pulados: int = 0

    def registrar_sucesso(self, *, ja_existia: bool = False):
        self.processados += 1
        self.sucessos += 1
        if ja_existia:
            self.ja_existia += 1

    def registrar_falha(self):
        self.processados += 1
        self.falhas += 1

    def registrar_pulados(self, quantos: int):
        self.pulados += quantos

    def registrar_falha_pagina(self, pagina: int):
        """Página da fonte que não veio: os itens dela não entram nas contagens."""
        self.paginas_com_falha.append(pagina)

    def merge(self, other: 'ImportStats'):
        self.processados += other.processados
        self.sucessos += other.sucessos
        self.falhas += other.falhas
        self.ja_existia += other.ja_existia
        self.pulados += other.pulados
        self.paginas_com_falha.extend(other.paginas_com_falha)

    def resumo(self) -> str:
        if self.pulado:
            return f'{self.tipo_midia}: pulado ({self.pulado})'
        resumo = (
            f'{self.tipo_midia}: processados={self.processados} sucessos={self.sucessos} '
            f'falhas={self.falhas} ja_existia={self.ja_existia} '
            f'paginas_com_falha={self.paginas_com_falha}'
        )
        return f'{resumo} pulados={self.pulados}' if self.pulados else resumo

    def to_dict(self) -> dict:
        return asdict(self)


class RateLimiter:
    """Garante um intervalo mínimo entre chamadas de API."""

    def __init__(self, min_interval_seconds: float):
        self.min_interval = min_interval_seconds
        self._last_call = 0.0
        self._lock = Lock()

    def wait(self):
        with self._lock:
            elapsed = time.monotonic() - self._last_call
            if elapsed < self.min_interval:
                time.sleep(self.min_interval - elapsed)
            self._last_call = time.monotonic()


def executar_em_paralelo(itens, worker_fn, max_workers: int = 1):
    """Executa tarefas em paralelo e retorna item, resultado e exceção."""
    itens = list(itens)
    if max_workers <= 1:
        for item in itens:
            try:
                yield item, worker_fn(item), None
            except Exception as exc:
                yield item, None, exc
        return

    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        future_to_item = {executor.submit(worker_fn, item): item for item in itens}
        for future in as_completed(future_to_item):
            item = future_to_item[future]
            try:
                yield item, future.result(), None
            except Exception as exc:
                yield item, None, exc


def criar_sessao_http(
    *,
    total_retries: int = 3,
    backoff_factor: float = 1.0,
    pool_connections: int = 10,
    pool_maxsize: int = 10,
) -> requests.Session:
    """Cria uma sessão HTTP com retry e reaproveitamento de conexão."""
    retry = Retry(
        total=total_retries,
        read=total_retries,
        connect=total_retries,
        backoff_factor=backoff_factor,
        status_forcelist=(429, 500, 502, 503, 504),
        allowed_methods=None,
        raise_on_status=False,
    )
    adapter = HTTPAdapter(
        max_retries=retry,
        pool_connections=pool_connections,
        pool_maxsize=pool_maxsize,
    )

    session = requests.Session()
    session.mount('http://', adapter)
    session.mount('https://', adapter)
    return session


def registrar_falha_importacao(
    *,
    tipo_midia: str,
    origem: str,
    exc: Exception,
    identificador: str | int | None = None,
    titulo: str | None = None,
    payload: dict | list | str | None = None,
    extra: dict | None = None,
):
    """Registra falhas de importação sem interromper a execução."""
    traceback_text = (
        ''.join(traceback.format_exception(exc.__class__, exc, exc.__traceback__))
        if exc.__traceback__ is not None
        else ''
    )
    record = {
        'timestamp': datetime.now(timezone.utc).isoformat(),
        'tipo_midia': tipo_midia,
        'origem': origem,
        'identificador': identificador,
        'titulo': titulo,
        'erro_tipo': exc.__class__.__name__,
        'erro': ocultar_segredos(str(exc)),
        'payload': payload,
        'extra': extra or {},
        'traceback': ocultar_segredos(traceback_text),
    }

    ERROR_LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    # Campos já ocultados acima (a chave crua não depende do escape do JSON) e a linha
    # inteira de novo, para o payload e o extra.
    with ERROR_LOG_PATH.open('a', encoding='utf-8') as handle:
        handle.write(ocultar_segredos(json.dumps(record, ensure_ascii=False, default=str)))
        handle.write('\n')

    logger.error(
        'Falha ao importar %s (%s/%s): %s',
        titulo or identificador or 'item_sem_identificador',
        tipo_midia,
        origem,
        record['erro'],
    )


def imagem_https(url, hosts: tuple[str, ...]) -> str | None:
    """A URL sem espaços nas pontas, se for `https://` sem credenciais num dos `hosts`; senão None.

    O host com ponto na frente (`.anilist.co`) aceita os subdomínios; sem ponto, só ele mesmo. A imagem
    vem da fonte e vai para a tela.
    """
    if not isinstance(url, str):
        return None
    try:
        partes = urlsplit(url.strip())
    except ValueError:
        return None
    host = (partes.hostname or '').lower()
    if partes.scheme != 'https' or partes.username or partes.password:
        return None
    if not any(host.endswith(h) if h.startswith('.') else host == h for h in hosts):
        return None
    return url.strip()


def remover_html(texto: str | None) -> str | None:
    """Remove tags HTML simples de uma string."""
    if not texto:
        return None
    return re.sub(r'<[^>]+>', '', texto).replace('&quot;', '"').replace('&#039;', "'").strip()


def truncar(texto: str | None, max_len: int) -> str | None:
    if texto and len(texto) > max_len:
        return texto[: max_len - 3] + '...'
    return texto


def formatar_data_parcial(data_raw: str | None) -> str | None:
    """Normaliza datas parciais YYYY ou YYYY-MM."""
    if not data_raw:
        return None

    partes = data_raw.split('-')
    if len(partes) == 1:
        return f'{partes[0]}-01-01'
    if len(partes) == 2:
        return f'{partes[0]}-{partes[1]}-01'
    return data_raw


_NOTA_MAXIMA = Decimal('10.0')


def _nota_fonte(valor, fator: Decimal) -> Decimal | None:
    """Nota da fonte na escala 0..10 com uma casa (numeric(3,1)); 0 ou ausente é sem nota."""
    if not valor:
        return None
    nota = (Decimal(str(valor)) * fator).quantize(Decimal('0.1'), rounding=ROUND_HALF_UP)
    return min(nota, _NOTA_MAXIMA)


def nota_fonte_anilist(mean_score: int | None) -> Decimal | None:
    """meanScore do AniList (0..100) / 10."""
    return _nota_fonte(mean_score, Decimal('0.1'))


def nota_fonte_rawg(rating: float | None) -> Decimal | None:
    """rating da RAWG (0..5) * 2. A RAWG manda 0 para jogo sem avaliações."""
    return _nota_fonte(rating, Decimal('2'))


def nota_fonte_tmdb(vote_average: float | None) -> Decimal | None:
    """vote_average do TMDB (0..10), arredondado a uma casa; 0 ou ausente é sem nota."""
    return _nota_fonte(vote_average, Decimal('1'))


def nota_fonte_openlibrary(ratings_average: float | None) -> Decimal | None:
    """ratings_average do Open Library (0..5) * 2; 0 ou ausente é sem nota."""
    return _nota_fonte(ratings_average, Decimal('2'))


def formatar_data_anilist(start_date: dict | None) -> str | None:
    """Monta YYYY-MM-DD a partir da estrutura do AniList."""
    if not start_date or not start_date.get('year'):
        return None

    mes = start_date.get('month') or 1
    dia = start_date.get('day') or 1
    return f"{start_date['year']}-{mes:02d}-{dia:02d}"
