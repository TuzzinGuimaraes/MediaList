import { useState } from 'react';
import { RefreshControl, ScrollView } from 'react-native';

import { useCarrosseisPorGenero, useCarrossel } from '@/api/inicio';
import { useLista } from '@/api/lista';
import { useEmAlta, usePopulares } from '@/api/midias';
import { useSugestoes } from '@/api/sugestoes';
import type { ItemLista, Midia } from '@/api/tipos';
import { FaixaAssistirAgora } from '@/components/AssistirAgora';
import { AtalhoTemporada } from '@/components/AtalhoTemporada';
import { AtividadeDoInicio } from '@/components/AtividadeAutorizada';
import { CardInfo } from '@/components/CardMidia';
import { Carrossel, Fileira, Top10 } from '@/components/Carrossel';
import { Destaques } from '@/components/Destaques';
import { EditorItem } from '@/components/EditorItem';
import { Carregando, Falha, Vazio } from '@/components/EstadoTela';
import { FaixaSugestoes } from '@/components/Sugestoes';
import { useAtualizar } from '@/components/useAtualizar';
import { estadoDe, type TipoMidia } from '@dominio/estadoConsumo';
import { foraDe, generosQueVoceCurte, jaLancadas, rotuloMaisConcluidos } from '@dominio/inicio';
import { ConteudoRecorte, TIPOS_DO_RECORTE, useRecorte } from '@/recorte/RecorteContext';

const textos = {
  vazio: 'Nenhuma Mídia neste catálogo ainda.',
  continuar: 'Continuar',
  emAlta: 'Em alta',
  // Populares é acumulado (Usuários com a Mídia na Lista), não do dia.
  top10: 'Top 10',
  maioresNotas: 'Maiores notas',
  lancamentos: 'Lançamentos recentes',
  porGenero: (genero: string) => `Porque você curte ${genero}`,
  maisAdicionados: 'Mais adicionados',
};

const MAX_DESTAQUES = 5;
const LARGURA_CONTINUAR = 290;

export default function Inicio() {
  const { recorte } = useRecorte();
  const tipos: TipoMidia[] = TIPOS_DO_RECORTE[recorte];
  const sugestoes = useSugestoes(tipos);
  const emAlta = useEmAlta(recorte);
  const populares = usePopulares(recorte);
  const lista = useLista();
  // O editor aberto pelos destaques: a Mídia e o Item dela (null ao adicionar).
  const [editando, setEditando] = useState<{ midia: Midia; item: ItemLista | null } | null>(null);
  const maioresNotas = useCarrossel(recorte, 'nota_media');
  const lancamentos = useCarrossel(recorte, 'data_lancamento');
  const maisAdicionados = useCarrossel(recorte, 'mais_adicionados');
  const maisConcluidos = useCarrossel(recorte, 'mais_concluidos');

  // Sem a Lista (ainda carregando), os gêneros esperam: senão sairiam os das populares e trocariam.
  const itens: ItemLista[] | undefined = lista.data ?? (lista.isError ? [] : undefined);
  const itensDoRecorte = itens?.filter((i) => tipos.includes(i.tipo));
  const generos =
    itensDoRecorte && populares.data ? generosQueVoceCurte(itensDoRecorte, populares.data) : [];
  const porGenero = useCarrosseisPorGenero(recorte, generos);

  const atualizar = useAtualizar([
    emAlta,
    populares,
    lista,
    maioresNotas,
    lancamentos,
    maisAdicionados,
    maisConcluidos,
    sugestoes,
    ...porGenero,
  ]);

  let conteudo: React.ReactNode;
  if (emAlta.data && populares.data) {
    const top10 = populares.data.slice(0, 10);
    const continuar = (itensDoRecorte ?? []).filter((i) => estadoDe(i.status_consumo, i.tipo) === 'em_progresso');
    const carrosseis = {
      maioresNotas: foraDe(maioresNotas.data, emAlta.data),
      lancamentos: jaLancadas(lancamentos.data ?? []),
      porGenero: generos.map((genero, i) => ({ genero, midias: foraDe(porGenero[i]?.data, itens) })),
      maisAdicionados: foraDe(maisAdicionados.data, top10),
      maisConcluidos: maisConcluidos.data ?? [],
    };
    // O estado vazio da tela só quando todos os carrosséis (já respondidos) vierem vazios.
    const pendente =
      sugestoes.pendente ||
      [lista, maioresNotas, lancamentos, maisAdicionados, maisConcluidos, ...porGenero].some((c) => c.isPending);
    const vazio =
      !pendente &&
      [
        emAlta.data,
        top10,
        continuar,
        sugestoes.sugestoes ?? [],
        carrosseis.maioresNotas,
        carrosseis.lancamentos,
        carrosseis.maisAdicionados,
        carrosseis.maisConcluidos,
        ...carrosseis.porGenero.map((g) => g.midias),
      ].every((l) => !l.length);
    conteudo = vazio ? (
      <Vazio mensagem={textos.vazio} />
    ) : (
      <>
        {emAlta.data.length ? <Destaques
            midias={emAlta.data.slice(0, MAX_DESTAQUES)}
            itens={itens}
            aoEditar={(midia, item) => setEditando({ midia, item })}
          /> : null}
        {/* Só os animes do Recorte: no de Jogos, a faixa não tem o que mostrar e some. */}
        <FaixaAssistirAgora itens={itensDoRecorte ?? []} />
        <AtalhoTemporada className="px-4" />
        <Fileira
          titulo={textos.continuar}
          itens={continuar}
          chave={(i) => i.id_lista}
          renderizar={(i) => <CardInfo midia={i} largura={LARGURA_CONTINUAR} />}
        />
        <AtividadeDoInicio />
        <FaixaSugestoes sugestoes={sugestoes.sugestoes} />
        <Carrossel titulo={textos.emAlta} midias={emAlta.data} />
        <Top10 titulo={textos.top10} midias={top10} />
        <Carrossel titulo={textos.maioresNotas} midias={carrosseis.maioresNotas} />
        <Carrossel titulo={textos.lancamentos} midias={carrosseis.lancamentos} />
        {carrosseis.porGenero.map(({ genero, midias }) => (
          <Carrossel key={genero} titulo={textos.porGenero(genero)} midias={midias} />
        ))}
        <Carrossel titulo={textos.maisAdicionados} midias={carrosseis.maisAdicionados} />
        <Carrossel titulo={rotuloMaisConcluidos(tipos)} midias={carrosseis.maisConcluidos} />
      </>
    );
  } else if (emAlta.isError || populares.isError) {
    conteudo = <Falha erro={emAlta.error ?? populares.error} tentarDeNovo={atualizar.onRefresh} />;
  } else {
    conteudo = <Carregando />;
  }

  return (
    <ConteudoRecorte>
      <ScrollView
        testID="inicio"
        className="flex-1 bg-fundo"
        contentContainerClassName="flex-grow gap-7 pb-8"
        refreshControl={<RefreshControl {...atualizar} />}
      >
        {conteudo}
      </ScrollView>
      {editando ? (
        <EditorItem midia={editando.midia} item={editando.item} aoFechar={() => setEditando(null)} />
      ) : null}
    </ConteudoRecorte>
  );
}
