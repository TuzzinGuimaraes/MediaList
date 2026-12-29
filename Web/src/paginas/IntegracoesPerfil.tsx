// Integrações no Perfil (ADR 0015): conectar a conta pública de cada plataforma, importar com
// prévia e confirmação, ver os Não encontrados, desconectar. Uma linha por plataforma que a
// API registra (GET /integracoes), então o MAL e a Steam entram sem mudar esta tela; o que é
// próprio de uma plataforma (o XML do MAL, o "Sincronizar agora" da Steam) vai em `extras`.
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { type FormEvent, type ReactNode, useId, useState } from 'react';

import { formatarData } from '@dominio/datas';
import {
  chaveDoNaoEncontrado,
  type NomePlataforma,
  naoEncontradosForaDaAmostra,
  PEDIDO_DE_CONTA,
  resumoDaImportacao,
  SINCRONIZA_SEM_PREVIA,
  temOQueConfirmar,
  TEXTOS_DA_ATIVIDADE_STEAM,
  textoDePendentes,
  textoDePendentesArquivo,
  vinculavel,
} from '@dominio/integracoes';

import { chaves } from '../api/chaves';
import { exigir } from '../api/cliente';
import { mensagemDeErro } from '../api/erros';
import type { Esquemas } from '../api/tipos';
import { Botao } from '../componentes/Botao';
import { Campo } from '../componentes/Campo';
import { Carregando, ErroTela } from '../componentes/Estados';
import { useApi } from '../sessao/SessaoContext';
import { VincularNaoEncontrado } from './VincularNaoEncontrado';

type Integracao = Esquemas['Integracao'];
type Previa = Esquemas['PreviaImportacao'];
type Resultado = Esquemas['ResultadoImportacao'];
type NaoEncontrado = Esquemas['NaoEncontrado'];

/** Invalida o que uma importação muda: a Lista, as estatísticas e os contadores das Mídias. */
function invalidarDepoisDeImportar(queryClient: ReturnType<typeof useQueryClient>) {
  for (const queryKey of [chaves.integracoes, chaves.lista.toda, ['usuario'], chaves.midias.todas]) {
    void queryClient.invalidateQueries({ queryKey });
  }
}

/** "Sincronizar agora" da Steam (Q113): grava direto, sem prévia; o que não coube fica pendente. */
function SincronizarSteam() {
  const api = useApi();
  const queryClient = useQueryClient();
  const sincronizar = useMutation({
    mutationFn: () => exigir(api.POST('/api/integracoes/steam/sincronizar')),
    onSuccess: () => invalidarDepoisDeImportar(queryClient),
  });
  const pendentes = sincronizar.data ? textoDePendentes(sincronizar.data.pendentes) : null;

  return (
    <div className="flex flex-col gap-2">
      <Botao carregando={sincronizar.isPending} onClick={() => sincronizar.mutate()} className="self-start">
        Sincronizar agora
      </Botao>
      {sincronizar.data ? (
        <div role="status" className="flex flex-col gap-1 text-[14px]">
          <p className="text-texto-forte">Sincronizado: {resumoDaImportacao(sincronizar.data)}</p>
          {pendentes ? <p className="text-texto-suave">{pendentes}; o resto entra na sincronização diária.</p> : null}
        </div>
      ) : null}
      {sincronizar.isError ? <Alerta erro={sincronizar.error} /> : null}
    </div>
  );
}

/**
 * Atividade Steam autorizada (spec perfil-social, ticket 06): desligada por padrão. Só muda o que os outros veem
 * na Atividade; o vínculo, as horas e as conquistas da Lista ficam como estão.
 */
function AtividadeSteam() {
  const api = useApi();
  const queryClient = useQueryClient();
  const id = useId();
  const consulta = useQuery({
    queryKey: chaves.social.atividadeSteam,
    queryFn: () => exigir(api.GET('/api/social/atividade-steam')),
    select: (r) => r.ativa,
  });
  const mudar = useMutation({
    mutationFn: (ativa: boolean) => exigir(api.PUT('/api/social/atividade-steam', { body: { ativa } })),
    onSuccess: (r) => {
      queryClient.setQueryData(chaves.social.atividadeSteam, r);
      void queryClient.invalidateQueries({ queryKey: chaves.atividade.todas });
    },
  });
  const ativa = mudar.isPending ? mudar.variables : consulta.data;

  return (
    <div className="flex flex-col gap-2 border-t border-borda pt-3">
      <label className="flex min-h-10 items-center gap-3">
        <input
          type="checkbox"
          role="switch"
          checked={ativa === true}
          disabled={consulta.data === undefined || mudar.isPending}
          onChange={(e) => mudar.mutate(e.target.checked)}
          aria-describedby={id}
          className="h-5 w-5"
        />
        <span className="font-semibold text-texto-forte">{TEXTOS_DA_ATIVIDADE_STEAM.rotulo}</span>
      </label>
      <div id={id} className="flex flex-col gap-1 text-[13px] text-texto-suave">
        <p>{TEXTOS_DA_ATIVIDADE_STEAM.explicacao}</p>
        <p>{TEXTOS_DA_ATIVIDADE_STEAM.desligar}</p>
      </div>
      {consulta.isError ? <Alerta erro={consulta.error} /> : null}
      {mudar.isError ? <Alerta erro={mudar.error} /> : null}
    </div>
  );
}

/** Conteúdo a mais por plataforma, abaixo dos botões (os tickets do MAL e da Steam somam aqui). */
const EXTRAS: Partial<Record<NomePlataforma, (i: Integracao, socialAtivo: boolean) => ReactNode>> = {
  steam: (_i, socialAtivo) => (
    <>
      <SincronizarSteam />
      {socialAtivo ? <AtividadeSteam /> : null}
    </>
  ),
};

function Alerta({ erro }: { erro: unknown }) {
  return (
    <p role="alert" className="text-[13px] text-erro">
      {mensagemDeErro(erro)}
    </p>
  );
}

/**
 * Os Não encontrados, cada um com Vincular (abre a busca do Catálogo no Tipo do item). O vinculado
 * fica marcado aqui; o último resultado da API já volta sem ele.
 */
function NaoEncontrados({ resultado, plataforma }: { resultado: Resultado; plataforma: NomePlataforma }) {
  const [vinculando, setVinculando] = useState<NaoEncontrado | null>(null);
  const [vinculados, setVinculados] = useState<ReadonlySet<string>>(new Set());
  if (!resultado.total_nao_encontrados) return null;
  const fora = naoEncontradosForaDaAmostra(resultado);
  return (
    <details className="text-[14px]">
      <summary className="cursor-pointer text-texto-suave">Não encontrados: vincule ao Catálogo</summary>
      <ul aria-label="Não encontrados" className="mt-2 flex flex-col gap-1">
        {resultado.nao_encontrados.map((n, i) => (
          <li key={`${n.titulo}-${i}`} className="flex flex-wrap items-center gap-x-3 gap-y-1">
            {n.link ? (
              <a href={n.link} target="_blank" rel="noopener noreferrer" className="text-marca-texto underline">
                {n.titulo}
              </a>
            ) : (
              <span>{n.titulo}</span>
            )}
            {!vinculavel(n) ? null : vinculados.has(chaveDoNaoEncontrado(n)) ? (
              <span className="text-[13px] font-semibold text-texto-suave">Vinculado</span>
            ) : (
              <button
                type="button"
                aria-label={`Vincular ${n.titulo}`}
                onClick={() => setVinculando(n)}
                className="min-h-8 text-[13px] font-semibold text-marca-texto hover:underline"
              >
                Vincular
              </button>
            )}
          </li>
        ))}
      </ul>
      {fora ? <p className="mt-1 text-texto-suave">e mais {fora}</p> : null}
      {vinculando && vinculavel(vinculando) ? (
        <VincularNaoEncontrado
          plataforma={plataforma}
          item={vinculando}
          fechar={() => setVinculando(null)}
          aoVincular={() => {
            setVinculados((v) => new Set(v).add(chaveDoNaoEncontrado(vinculando)));
            setVinculando(null);
          }}
        />
      ) : null}
    </details>
  );
}

/** Confirmar a prévia (de qualquer plataforma ou do XML): a Lista, as estatísticas e os contadores mudam. */
function useConfirmarPrevia(aoConfirmar: (r: Resultado) => void) {
  const api = useApi();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (id: string) =>
      exigir(api.POST('/api/integracoes/previas/{id_previa}/confirmar', { params: { path: { id_previa: id } } })),
    onSuccess: (r) => {
      aoConfirmar(r);
      invalidarDepoisDeImportar(queryClient);
    },
  });
}

function CaixaDaPrevia({
  plataforma,
  previa,
  confirmar,
  fechar,
}: {
  plataforma: NomePlataforma;
  previa: Previa;
  confirmar: ReturnType<typeof useConfirmarPrevia>;
  fechar: () => void;
}) {
  const avisoPendentes = textoDePendentesArquivo(previa.pendentes);
  return (
    <div role="group" aria-label="Prévia da importação" className="flex flex-col gap-3 rounded-lg bg-superficie-alta p-4">
      <p className="font-bold text-texto-forte">{resumoDaImportacao(previa)}</p>
      {avisoPendentes ? <p className="text-[13px] font-semibold text-texto-forte">{avisoPendentes}</p> : null}
      <p className="text-[13px] text-texto-suave">
        Nada é apagado: o Progresso fica com o maior valor e suas notas, comentários e Avaliações ficam como estão.
      </p>
      <NaoEncontrados resultado={previa} plataforma={plataforma} />
      <div className="flex flex-wrap gap-2">
        {temOQueConfirmar(previa) ? (
          <Botao carregando={confirmar.isPending} onClick={() => confirmar.mutate(previa.id_previa)}>
            Confirmar
          </Botao>
        ) : null}
        <Botao variante="secundario" onClick={fechar} disabled={confirmar.isPending}>
          {temOQueConfirmar(previa) ? 'Cancelar' : 'Fechar'}
        </Botao>
      </div>
    </div>
  );
}

function Conectar({ integracao }: { integracao: Integracao }) {
  const api = useApi();
  const queryClient = useQueryClient();
  const [identificador, setIdentificador] = useState('');
  const pedido = PEDIDO_DE_CONTA[integracao.plataforma];
  const conectar = useMutation({
    mutationFn: () =>
      exigir(
        api.PUT('/api/integracoes/{plataforma}', {
          params: { path: { plataforma: integracao.plataforma } },
          body: { identificador: identificador.trim() },
        }),
      ),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: chaves.integracoes }),
  });

  function enviar(evento: FormEvent) {
    evento.preventDefault();
    if (identificador.trim()) conectar.mutate();
  }

  return (
    <form onSubmit={enviar} className="flex flex-col gap-3" noValidate>
      <Campo
        rotulo={pedido.rotulo}
        dica={pedido.exemplo}
        value={identificador}
        onChange={(e) => setIdentificador(e.target.value)}
        autoComplete="off"
      />
      {conectar.isError ? <Alerta erro={conectar.error} /> : null}
      <Botao type="submit" carregando={conectar.isPending} disabled={!identificador.trim()}>
        Conectar
      </Botao>
    </form>
  );
}

function Conectada({ integracao, socialAtivo }: { integracao: Integracao; socialAtivo: boolean }) {
  const api = useApi();
  const queryClient = useQueryClient();
  const [previa, setPrevia] = useState<Previa | null>(null);
  const [importado, setImportado] = useState<Resultado | null>(null);
  const caminho = { params: { path: { plataforma: integracao.plataforma } } };

  const gerar = useMutation({
    mutationFn: () => exigir(api.POST('/api/integracoes/{plataforma}/previa', caminho)),
    onSuccess: (p) => {
      setImportado(null);
      setPrevia(p);
    },
  });
  const confirmar = useConfirmarPrevia((r) => {
    setPrevia(null);
    setImportado(r);
  });
  const desconectar = useMutation({
    mutationFn: () => exigir(api.DELETE('/api/integracoes/{plataforma}', caminho)),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: chaves.integracoes }),
  });

  const ultima = formatarData(integracao.ultima_sincronizacao);
  const semPrevia = SINCRONIZA_SEM_PREVIA.has(integracao.plataforma);
  const erro = gerar.error ?? confirmar.error ?? desconectar.error;

  return (
    <div className="flex flex-col gap-3">
      <p className="text-[14px] text-texto-suave">
        Conectado como <strong className="text-texto-forte">{integracao.nome_exibicao ?? integracao.identificador}</strong>
        {ultima ? ` · última ${semPrevia ? 'sincronização' : 'importação'} em ${ultima}` : ''}
      </p>

      {previa ? (
        <CaixaDaPrevia
          plataforma={integracao.plataforma}
          previa={previa}
          confirmar={confirmar}
          fechar={() => setPrevia(null)}
        />
      ) : (
        <div className="flex flex-wrap gap-2">
          {semPrevia ? null : (
            <Botao carregando={gerar.isPending} onClick={() => gerar.mutate()}>
              Importar
            </Botao>
          )}
          <Botao variante="fantasma" carregando={desconectar.isPending} onClick={() => desconectar.mutate()}>
            Desconectar
          </Botao>
        </div>
      )}

      {importado ? (
        <div role="status" className="flex flex-col gap-2 text-[14px]">
          <p className="text-texto-forte">Importado: {resumoDaImportacao(importado)}</p>
          <NaoEncontrados resultado={importado} plataforma={integracao.plataforma} />
        </div>
      ) : !previa && integracao.ultimo_resultado ? (
        <NaoEncontrados resultado={integracao.ultimo_resultado} plataforma={integracao.plataforma} />
      ) : null}
      {erro ? <Alerta erro={erro} /> : null}
      {EXTRAS[integracao.plataforma]?.(integracao, socialAtivo)}
    </div>
  );
}

type ConfigArquivo = {
  plataforma: 'mal' | 'letterboxd';
  rota: '/api/integracoes/mal/xml' | '/api/integracoes/letterboxd/arquivo';
  ariaLabel: string;
  rotuloCampo: string;
  accept: string;
  instrucao: string;
  botao: string;
  comDivisor?: boolean;
};

const ARQUIVO_MAL: ConfigArquivo = {
  plataforma: 'mal',
  rota: '/api/integracoes/mal/xml',
  ariaLabel: 'Arquivo XML do MyAnimeList',
  rotuloCampo: 'Arquivo XML exportado',
  accept: '.xml,.gz,application/xml,text/xml,application/gzip',
  instrucao:
    'No MyAnimeList, em Export, baixe a lista (.xml ou .xml.gz, até 5 MB). O AniList e o Kitsu exportam o mesmo formato.',
  botao: 'Enviar XML',
  comDivisor: true,
};

const ARQUIVO_LETTERBOXD: ConfigArquivo = {
  plataforma: 'letterboxd',
  rota: '/api/integracoes/letterboxd/arquivo',
  ariaLabel: 'Arquivo ZIP do Letterboxd',
  rotuloCampo: 'Arquivo .zip exportado do Letterboxd',
  accept: '.zip,application/zip,application/x-zip-compressed',
  instrucao:
    'No Letterboxd, acesse Settings → Data → Export Your Data e envie o arquivo .zip baixado (até 10 MB). Importa assistidos, watchlist, notas e diário.',
  botao: 'Enviar arquivo .zip',
  comDivisor: false,
};

const CONFIG_SOMENTE_ARQUIVO: Partial<Record<NomePlataforma, ConfigArquivo>> = {
  letterboxd: ARQUIVO_LETTERBOXD,
};

/** Upload de arquivo exportado com prévia, confirmação e Não encontrados (MAL XML e Letterboxd ZIP). */
function EnvioDeArquivo({ config, ultimoResultado }: { config: ConfigArquivo; ultimoResultado?: Resultado | null }) {
  const api = useApi();
  const [arquivo, setArquivo] = useState<File | null>(null);
  const [previa, setPrevia] = useState<Previa | null>(null);
  const [importado, setImportado] = useState<Resultado | null>(null);
  const enviar = useMutation({
    mutationFn: (escolhido: File) =>
      exigir(
        api.POST(config.rota, {
          body: { arquivo: escolhido.name },
          bodySerializer: () => {
            const corpo = new FormData();
            corpo.append('arquivo', escolhido, escolhido.name);
            return corpo;
          },
        }),
      ),
    onSuccess: (p) => {
      setImportado(null);
      setPrevia(p);
    },
  });
  const confirmar = useConfirmarPrevia((r) => {
    setPrevia(null);
    setImportado(r);
  });

  function aoEnviar(evento: FormEvent) {
    evento.preventDefault();
    if (arquivo) enviar.mutate(arquivo);
  }

  const erro = enviar.error ?? confirmar.error;
  return (
    <div className={`flex flex-col gap-3 ${config.comDivisor ? 'border-t border-borda pt-3' : ''}`}>
      {previa ? (
        <CaixaDaPrevia plataforma={config.plataforma} previa={previa} confirmar={confirmar} fechar={() => setPrevia(null)} />
      ) : (
        <form onSubmit={aoEnviar} className="flex flex-col gap-2" aria-label={config.ariaLabel}>
          <label className="flex flex-col gap-1.5 text-[13px] font-semibold text-texto-suave">
            {config.rotuloCampo}
            <input
              type="file"
              accept={config.accept}
              onChange={(e) => setArquivo(e.target.files?.[0] ?? null)}
              className="text-[14px] font-normal text-texto-forte"
            />
          </label>
          <p className="text-[13px] text-texto-suave">{config.instrucao}</p>
          <div>
            <Botao type="submit" variante="secundario" carregando={enviar.isPending} disabled={!arquivo}>
              {config.botao}
            </Botao>
          </div>
        </form>
      )}
      {importado ? (
        <div role="status" className="flex flex-col gap-2 text-[14px]">
          <p className="text-texto-forte">Importado: {resumoDaImportacao(importado)}</p>
          <NaoEncontrados resultado={importado} plataforma={config.plataforma} />
        </div>
      ) : !previa && ultimoResultado ? (
        <NaoEncontrados resultado={ultimoResultado} plataforma={config.plataforma} />
      ) : null}
      {erro ? <Alerta erro={erro} /> : null}
    </div>
  );
}

function Plataforma({ integracao, socialAtivo }: { integracao: Integracao; socialAtivo: boolean }) {
  const configArquivo = CONFIG_SOMENTE_ARQUIVO[integracao.plataforma];
  return (
    <li aria-label={integracao.rotulo} className="flex flex-col gap-3 rounded-lg border border-borda p-4">
      <h3 className="font-bold text-texto-forte">{integracao.rotulo}</h3>
      {configArquivo ? (
        <EnvioDeArquivo config={configArquivo} ultimoResultado={integracao.ultimo_resultado} />
      ) : !integracao.disponivel ? (
        <p className="text-[14px] text-texto-suave">Indisponível no momento.</p>
      ) : integracao.conectada ? (
        <Conectada integracao={integracao} socialAtivo={socialAtivo} />
      ) : (
        <Conectar integracao={integracao} />
      )}
      {integracao.plataforma === 'mal' ? <EnvioDeArquivo config={ARQUIVO_MAL} /> : null}
    </li>
  );
}

/** `socialAtivo`: o `social_ativo` do Perfil; com ele, a Steam conectada mostra o interruptor da Atividade Steam. */
export function IntegracoesPerfil({ socialAtivo = false }: { socialAtivo?: boolean }) {
  const api = useApi();
  const consulta = useQuery({
    queryKey: chaves.integracoes,
    queryFn: () => exigir(api.GET('/api/integracoes')),
    select: (r) => r.integracoes,
  });

  if (!consulta.data) {
    return consulta.isError ? (
      <ErroTela erro={consulta.error} tentarDeNovo={() => void consulta.refetch()} />
    ) : (
      <Carregando rotulo="Carregando integrações" />
    );
  }
  return (
    <div className="flex flex-col gap-3">
      <p className="text-[14px] text-texto-suave">
        Traga sua lista de outras plataformas pelo perfil público, sem senha.
      </p>
      <ul className="flex flex-col gap-3">
        {consulta.data.map((i) => (
          <Plataforma key={i.plataforma} integracao={i} socialAtivo={socialAtivo} />
        ))}
      </ul>
    </div>
  );
}
