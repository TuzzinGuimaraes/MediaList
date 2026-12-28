import { AUTORIA, URL_PORTFOLIO } from '@dominio/autoria';

import { Icone } from './Icone';

/** Cartão compacto de autoria e link do portfólio para as telas sem sessão (Entrar, Criar conta). */
export function BannerPortfolio() {
  return (
    <aside
      aria-label="Sobre o autor"
      className="mt-2 rounded-xl border border-borda bg-superficie px-4 py-3.5 shadow-sm"
    >
      <div className="flex flex-col gap-2.5">
        <span className="inline-flex items-center gap-1.5 text-[14px] font-semibold text-texto-forte">
          <span aria-hidden className="h-2 w-2 rounded-full bg-marca-texto" />
          {AUTORIA.convite}
        </span>
        <p className="text-[12px] leading-relaxed text-texto-suave">{AUTORIA.descricao}</p>
        <a
          href={URL_PORTFOLIO}
          target="_blank"
          rel="noopener noreferrer"
          className="inline-flex w-fit items-center gap-1.5 rounded-md bg-marca px-3 py-1.5 text-[13px] font-semibold text-sobre-marca transition-colors hover:bg-marca-forte focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-marca-texto focus-visible:ring-offset-2 focus-visible:ring-offset-superficie"
        >
          <span>{AUTORIA.cta}</span>
          <Icone nome="linkExterno" tamanho={14} />
        </a>
      </div>
    </aside>
  );
}
