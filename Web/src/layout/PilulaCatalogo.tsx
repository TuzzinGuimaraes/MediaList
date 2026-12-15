import { NOMES_RECORTE, type Recorte, RECORTES } from '@dominio/recorte';

import { useCatalogo } from '../catalogo/CatalogoContext';
import { Icone } from '../componentes/Icone';

/** Troca do catálogo na nav. O leitor de tela diz "Catálogo"; a palavra Recorte não aparece.
 * No desktop/tablet usa a pílula horizontal; em telas muito estreitas (< sm), um seletor compacto. */
export function PilulaCatalogo({ sobreImagem }: { sobreImagem: boolean }) {
  const { recorte, trocar } = useCatalogo();
  return (
    <>
      <div
        role="group"
        aria-label="Catálogo"
        className={`hidden rounded-full p-0.5 text-[13px] sm:flex ${sobreImagem ? 'bg-black/35 backdrop-blur' : 'bg-superficie-alta'}`}
      >
        {RECORTES.map((r) => (
          <button
            key={r}
            type="button"
            aria-pressed={r === recorte}
            onClick={() => trocar(r)}
            className={`min-h-9 whitespace-nowrap rounded-full px-3 font-semibold transition outline-none focus-visible:ring-2 focus-visible:ring-marca-texto ${
              r === recorte
                ? 'bg-marca text-sobre-marca'
                : sobreImagem
                  ? 'text-white/80 hover:text-white'
                  : 'text-texto-suave hover:text-texto-forte'
            }`}
          >
            {NOMES_RECORTE[r]}
          </button>
        ))}
      </div>
      <div
        className={`relative flex h-9 items-center rounded-full pl-3 pr-7 text-[13px] sm:hidden ${
          sobreImagem ? 'bg-black/35 text-white backdrop-blur' : 'bg-superficie-alta text-texto-forte'
        }`}
      >
        <select
          aria-label="Selecionar catálogo"
          value={recorte}
          onChange={(e) => trocar(e.target.value as Recorte)}
          className="appearance-none bg-transparent font-semibold outline-none"
        >
          {RECORTES.map((r) => (
            <option key={r} value={r} className="bg-superficie text-texto-forte">
              {NOMES_RECORTE[r]}
            </option>
          ))}
        </select>
        <Icone nome="baixo" tamanho={13} className="pointer-events-none absolute right-2.5 opacity-75" />
      </div>
    </>
  );
}
