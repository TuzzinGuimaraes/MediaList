// Atividade no Início, abaixo de Continuar (spec perfil-social, ticket 05): as 5 mais recentes de Todos.
// Falha ou vazio ficam aqui dentro: o resto do Início e o +1 seguem.
import { useQuery } from '@tanstack/react-query';
import { Link } from '@tanstack/react-router';

import { ENTRADAS_NO_INICIO, TEXTOS_DA_ATIVIDADE } from '@dominio/historico';

import { chaves } from '../../api/chaves';
import { exigir } from '../../api/cliente';
import { Botao } from '../../componentes/Botao';
import { TituloSecao } from '../../componentes/Fileira';
import { useApi } from '../../sessao/SessaoContext';
import { useAtividadeAutorizada } from '../social/atividade';
import { LinhaDaAtividade } from '../social/ListaDeAtividade';

export function AtividadeDoInicio() {
  const api = useApi();
  const ligado = useQuery({ queryKey: chaves.ping, queryFn: () => exigir(api.GET('/api/ping')), select: (r) => r.social_ativo });
  const atividade = useAtividadeAutorizada(undefined, ligado.data === true);
  if (ligado.data !== true) return null;

  let conteudo;
  if (atividade.isError) {
    conteudo = (
      <div role="alert" className="flex flex-wrap items-center gap-3 text-[14px] text-erro">
        {TEXTOS_DA_ATIVIDADE.falhaNoInicio}
        <Botao variante="secundario" onClick={() => void atividade.refetch()}>
          Tentar de novo
        </Botao>
      </div>
    );
  } else if (!atividade.data) {
    conteudo = <p className="text-[14px] text-texto-suave">Carregando atividade</p>;
  } else if (!atividade.data.length) {
    conteudo = <p className="text-[14px] text-texto-suave">{TEXTOS_DA_ATIVIDADE.vazioTodos}</p>;
  } else {
    conteudo = (
      <ul className="flex flex-col gap-2">
        {atividade.data.slice(0, ENTRADAS_NO_INICIO).map((e) => (
          <LinhaDaAtividade key={e.id_atividade} entrada={e} />
        ))}
      </ul>
    );
  }

  return (
    <section aria-label={TEXTOS_DA_ATIVIDADE.titulo} className="px-6 lg:px-12">
      <TituloSecao
        direita={
          <Link to="/perfil/atividade" search={{ escopo: 'todos' }} className="text-[14px] font-bold text-marca hover:underline">
            {TEXTOS_DA_ATIVIDADE.verTudo}
          </Link>
        }
      >
        {TEXTOS_DA_ATIVIDADE.titulo}
      </TituloSecao>
      {conteudo}
    </section>
  );
}
