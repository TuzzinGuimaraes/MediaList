// Perfil de visitante (`/u/<arroba>`, spec perfil-social, ticket 01): só leitura. Identidade mínima
// sempre; no público, a Lista visível que o servidor projetou. O @ próprio abre o Perfil próprio.
import { useQuery } from '@tanstack/react-query';
import { Link, Navigate, useParams } from '@tanstack/react-router';

import { inicialDoNome } from '@dominio/conta';
import { nomeDoTipo } from '@dominio/estadoConsumo';
import { resumoDoItemVisivel, rotuloDaVisibilidade, TEXTOS_SOCIAIS } from '@dominio/social';

import { chaves } from '../../api/chaves';
import { exigir } from '../../api/cliente';
import { ErroApi } from '../../api/erros';
import type { Esquemas } from '../../api/tipos';
import { Carregando, ErroTela, Vazio } from '../../componentes/Estados';
import { useApi } from '../../sessao/SessaoContext';

type ItemVisivel = Esquemas['ItemVisivel'];

export function PerfilVisitante() {
  const api = useApi();
  const { arroba } = useParams({ from: '/autenticado/u/$arroba' });
  const consulta = useQuery({
    queryKey: chaves.social.perfil(arroba),
    queryFn: () => exigir(api.GET('/api/social/perfis/{arroba}', { params: { path: { arroba } } })),
  });

  if (consulta.isError) {
    if (consulta.error instanceof ErroApi && consulta.error.status === 404) {
      return (
        <main className="mx-auto w-full max-w-3xl px-6 py-10">
          <h1 className="text-[28px] font-bold text-texto-forte">{TEXTOS_SOCIAIS.naoEncontrado}</h1>
          <p className="mt-2 text-texto-suave">{TEXTOS_SOCIAIS.naoEncontradoTexto}</p>
        </main>
      );
    }
    return <ErroTela erro={consulta.error} tentarDeNovo={() => void consulta.refetch()} />;
  }
  if (!consulta.data) return <Carregando />;

  const { perfil, lista } = consulta.data;
  if (perfil.proprio) return <Navigate to="/perfil" replace />;

  return (
    <main className="mx-auto flex w-full max-w-3xl flex-col gap-6 px-6 py-10">
      <header className="flex items-center gap-5">
        <span aria-hidden className="flex h-20 w-20 items-center justify-center rounded-xl bg-marca text-[32px] font-bold text-sobre-marca">
          {inicialDoNome(perfil.nome_exibicao)}
        </span>
        <div className="flex flex-col gap-1">
          <h1 className="text-[28px] font-bold text-texto-forte">{perfil.nome_exibicao}</h1>
          <p className="flex flex-wrap gap-x-3 text-texto-suave">
            <span>@{perfil.arroba}</span>
            <span>{rotuloDaVisibilidade(perfil.visibilidade)}</span>
          </p>
        </div>
      </header>

      {lista === null ? (
        <section aria-labelledby="perfil-privado" className="rounded-xl bg-superficie p-6">
          <h2 id="perfil-privado" className="text-[18px] font-bold text-texto-forte">
            {TEXTOS_SOCIAIS.privado}
          </h2>
          <p className="mt-2 text-texto-suave">{TEXTOS_SOCIAIS.privadoTexto}</p>
        </section>
      ) : (
        <section aria-labelledby="lista-visitante" className="flex flex-col gap-3 rounded-xl bg-superficie p-6">
          <h2 id="lista-visitante" className="text-[18px] font-bold text-texto-forte">
            {TEXTOS_SOCIAIS.lista}
          </h2>
          {lista.length ? (
            <ul className="flex flex-col gap-2">
              {lista.map((item) => (
                <LinhaVisivel key={item.id_midia} item={item} />
              ))}
            </ul>
          ) : (
            <Vazio texto={TEXTOS_SOCIAIS.listaVazia} />
          )}
        </section>
      )}
    </main>
  );
}

function LinhaVisivel({ item }: { item: ItemVisivel }) {
  return (
    <li className="flex items-center gap-3 rounded-lg bg-superficie-alta p-2">
      {item.capa ? (
        <img src={item.capa} alt="" className="h-16 w-11 shrink-0 rounded object-cover" loading="lazy" />
      ) : (
        <span aria-hidden className="h-16 w-11 shrink-0 rounded bg-borda" />
      )}
      <div className="flex min-w-0 flex-col">
        <Link to="/midia/$id" params={{ id: item.id_midia }} className="truncate font-semibold text-texto-forte hover:underline">
          {item.titulo}
        </Link>
        <span className="text-[13px] text-texto-suave">
          {nomeDoTipo(item.tipo)} · {resumoDoItemVisivel(item)}
          {item.favorito ? ` · ${TEXTOS_SOCIAIS.favorito}` : ''}
        </span>
      </div>
    </li>
  );
}
