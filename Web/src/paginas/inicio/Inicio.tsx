// Início (Resolution do 29 e do 48): destaques de Em alta e, abaixo, nesta ordem: Para assistir
// agora (só com anime em exibição sendo assistido), Continuar, a Atividade (spec perfil-social, com o social
// ligado), Sugestões para você (spec
// `sugestoes`; só com anime ou mangá no catálogo), Em alta,
// Top 10, Maiores notas, Lançamentos recentes, até 2 "Porque você curte <gênero>", Mais
// adicionados e Mais concluídos. Fileira vazia some; tudo segue o catálogo escolhido.
import type { ReactNode } from 'react';

import { paraAssistirAgora } from '@dominio/assistirAgora';
import { estadoDe } from '@dominio/estadoConsumo';
import { foraDe, generosQueVoceCurte, jaLancadas, rotuloMaisConcluidos } from '@dominio/inicio';
import { TEXTOS_DAS_SUGESTOES } from '@dominio/sugestoes';

import { mensagemDeErro } from '../../api/erros';
import type { Esquemas } from '../../api/tipos';
import { useCatalogo } from '../../catalogo/CatalogoContext';
import { useEmAlta } from '../../catalogo/consultas';
import { Carregando, ErroTela, Vazio } from '../../componentes/Estados';
import { Fileira } from '../../componentes/Fileira';
import { ALTURA_NAV } from '../../layout/Casca';
import { useLista, useMudarProgresso } from '../lista/api';
import { useEditorItem } from '../lista/EditorItemContext';
import { LinkTemporada } from '../temporada/Temporada';
import { AtividadeDoInicio } from './AtividadeDoInicio';
import { CartaoAssistirAgora, CartaoCatalogo, CartaoContinuar, CartaoSugestao, CartaoTop } from './cartoes';
import { useCarrosseisPorGenero, useCarrossel, usePopulares, useSugestoes } from './consultas';
import { Destaques } from './Destaques';

/** Quantas Mídias de cada Tipo o Em alta traz (o Destaque usa as 5 primeiras). */
const LIMITE_EM_ALTA = 10;

type ItemLista = Esquemas['ItemLista'];
type MidiaDoCarrossel = Esquemas['Midia'] | Esquemas['MidiaPopular'];

const MAX_DESTAQUES = 5;

const textos = {
  vazio: 'Nenhuma Mídia neste catálogo ainda.',
  paraAssistirAgora: 'Para assistir agora',
  continuar: 'Continuar',
  emAlta: 'Em alta',
  // Populares é acumulado (Usuários com a Mídia na Lista), não do dia: sem o "de hoje".
  top10: 'Top 10',
  maioresNotas: 'Maiores notas',
  lancamentos: 'Lançamentos recentes',
  porGenero: (genero: string) => `Porque você curte ${genero}`,
  maisAdicionados: 'Mais adicionados',
};

/** Tela sob a nav (sem destaque): carregando, vazio e erro. */
function SobANav({ children }: { children: ReactNode }) {
  return <div style={{ paddingTop: ALTURA_NAV }}>{children}</div>;
}

export function Inicio() {
  const { recorte, tipos } = useCatalogo();
  const emAlta = useEmAlta(recorte, LIMITE_EM_ALTA);
  const populares = usePopulares(recorte);
  const lista = useLista();
  const maioresNotas = useCarrossel(recorte, 'nota_media');
  const lancamentos = useCarrossel(recorte, 'data_lancamento');
  const maisAdicionados = useCarrossel(recorte, 'mais_adicionados');
  const maisConcluidos = useCarrossel(recorte, 'mais_concluidos');
  const sugestoes = useSugestoes(tipos);
  const { abrirEditor } = useEditorItem();
  const progresso = useMudarProgresso();

  // Sem a Lista (ainda carregando), os gêneros esperam: senão sairiam os das populares e trocariam.
  const itens: ItemLista[] | undefined = lista.data ?? (lista.isError ? [] : undefined);
  const itensDoCatalogo = itens?.filter((i) => tipos.includes(i.tipo));
  const generos = itensDoCatalogo && populares.data ? generosQueVoceCurte(itensDoCatalogo, populares.data) : [];
  const porGenero = useCarrosseisPorGenero(recorte, generos);

  if (emAlta.isError || populares.isError) {
    const tentarDeNovo = () => {
      void emAlta.refetch();
      void populares.refetch();
    };
    return (
      <SobANav>
        <ErroTela erro={emAlta.error ?? populares.error} tentarDeNovo={tentarDeNovo} />
      </SobANav>
    );
  }
  if (!emAlta.data || !populares.data) {
    return (
      <SobANav>
        <Carregando />
      </SobANav>
    );
  }

  const top10 = populares.data.slice(0, 10);
  const posicaoTop = (id: string) => {
    const i = top10.findIndex((m) => m.id_midia === id);
    return i >= 0 ? i + 1 : null;
  };
  const itemDe = (id: string) => itens?.find((i) => i.id_midia === id);
  const faixa = paraAssistirAgora(itensDoCatalogo ?? [], new Date());
  const continuar = (itensDoCatalogo ?? []).filter((i) => estadoDe(i.status_consumo, i.tipo) === 'em_progresso');
  const carrosseis = [
    { titulo: textos.maioresNotas, midias: foraDe(maioresNotas.data, emAlta.data) },
    { titulo: textos.lancamentos, midias: jaLancadas(lancamentos.data ?? []) },
    ...generos.map((g, i) => ({ titulo: textos.porGenero(g), midias: foraDe(porGenero[i]?.data, itens) })),
    { titulo: textos.maisAdicionados, midias: foraDe(maisAdicionados.data, top10) },
    { titulo: rotuloMaisConcluidos(tipos), midias: maisConcluidos.data ?? [] },
  ];

  // O vazio da tela só quando todas as fileiras (já respondidas) vierem vazias.
  const pendente =
    sugestoes.pendente || [lista, maioresNotas, lancamentos, maisAdicionados, maisConcluidos, ...porGenero].some((c) => c.isPending);
  const vazio =
    !pendente &&
    [emAlta.data, top10, continuar, sugestoes.sugestoes ?? [], ...carrosseis.map((c) => c.midias)].every((l) => !l.length);
  if (vazio) {
    return (
      <SobANav>
        <Vazio texto={textos.vazio} />
      </SobANav>
    );
  }

  const linha = (titulo: string, midias: MidiaDoCarrossel[]) => (
    <Fileira key={titulo} titulo={titulo} vazia={!midias.length}>
      {midias.map((m) => (
        <CartaoCatalogo key={m.id_midia} midia={m} item={itemDe(m.id_midia)} posicaoTop={posicaoTop(m.id_midia)} />
      ))}
    </Fileira>
  );

  return (
    <div className="pb-24">
      <h1 className="sr-only">Início</h1>
      <Destaques midias={emAlta.data.slice(0, MAX_DESTAQUES)} itens={itens} posicaoTop={posicaoTop} abrirEditor={abrirEditor} />
      {/* Sobe um pouco sobre o destaque: a primeira fileira fica visível sem rolar num 1080p. */}
      <div className="relative z-10 -mt-4 flex flex-col gap-9">
        {tipos.includes('anime') ? (
          <div className="px-6 lg:px-12">
            <LinkTemporada />
          </div>
        ) : null}
        <Fileira titulo={textos.paraAssistirAgora} vazia={!faixa.length}>
          {faixa.map((c) => (
            <CartaoAssistirAgora
              key={c.item.id_lista}
              cartao={c}
              posicaoTop={posicaoTop(c.item.id_midia)}
              maisUm={(item) => progresso.mutate({ idLista: item.id_lista, idMidia: item.id_midia, passo: 1 })}
            />
          ))}
        </Fileira>
        {progresso.isError ? (
          <p role="alert" className="-mt-6 px-6 text-[14px] text-erro lg:px-12">
            {mensagemDeErro(progresso.error)}
          </p>
        ) : null}
        <Fileira titulo={textos.continuar} vazia={!continuar.length}>
          {continuar.map((i) => (
            <CartaoContinuar key={i.id_lista} item={i} posicaoTop={posicaoTop(i.id_midia)} />
          ))}
        </Fileira>
        <AtividadeDoInicio />
        <Fileira titulo={TEXTOS_DAS_SUGESTOES.faixa} vazia={!sugestoes.sugestoes?.length}>
          {sugestoes.sugestoes?.map((s) => (
            <CartaoSugestao key={s.id_midia} sugestao={s} item={itemDe(s.id_midia)} posicaoTop={posicaoTop(s.id_midia)} />
          ))}
        </Fileira>
        {linha(textos.emAlta, emAlta.data)}
        <Fileira titulo={textos.top10} vazia={!top10.length}>
          {top10.map((m, i) => (
            <CartaoTop key={m.id_midia} midia={m} posicao={i + 1} item={itemDe(m.id_midia)} posicaoTop={null} />
          ))}
        </Fileira>
        {carrosseis.map((c) => linha(c.titulo, c.midias))}
      </div>
    </div>
  );
}
