// Recorte de catálogo (CONTEXT.md): estado de interface, não de domínio. Na tela aparece só
// o valor ("Anime & Mangá", "Jogos") e o leitor de tela diz "Catálogo"; nunca "sessão".
import { createContext, type ReactNode, useCallback, useContext, useMemo, useState } from 'react';

import type { TipoMidia } from '@dominio/estadoConsumo';
import { type Recorte, RECORTES, TIPOS_DO_RECORTE } from '@dominio/recorte';

const CHAVE = 'medialist.catalogo';
/** O web antigo guardava o Recorte com o nome "sessão"; a chave é descartada. */
const CHAVE_ANTIGA = 'medialist_sessao';

function lerRecorte(): Recorte {
  try {
    localStorage.removeItem(CHAVE_ANTIGA);
    const salvo = localStorage.getItem(CHAVE);
    return salvo && RECORTES.includes(salvo as Recorte) ? (salvo as Recorte) : 'animanga';
  } catch {
    return 'animanga';
  }
}

type ValorCatalogo = { recorte: Recorte; trocar(recorte: Recorte): void; tipos: readonly TipoMidia[] };

const CatalogoContext = createContext<ValorCatalogo | null>(null);

export function CatalogoProvider({ children }: { children: ReactNode }) {
  const [recorte, setRecorte] = useState(lerRecorte);
  const trocar = useCallback((novo: Recorte) => {
    setRecorte(novo);
    try {
      localStorage.setItem(CHAVE, novo);
    } catch {
      // Sem armazenamento, vale até recarregar.
    }
  }, []);
  const valor = useMemo(() => ({ recorte, trocar, tipos: TIPOS_DO_RECORTE[recorte] }), [recorte, trocar]);
  return <CatalogoContext.Provider value={valor}>{children}</CatalogoContext.Provider>;
}

export function useCatalogo(): ValorCatalogo {
  const valor = useContext(CatalogoContext);
  if (!valor) throw new Error('useCatalogo fora do CatalogoProvider');
  return valor;
}
