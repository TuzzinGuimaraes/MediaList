import { AUTORIA, URL_PORTFOLIO } from '@dominio/autoria';

import { Icone } from './Icone';

type Props = {
  variante?: 'rodape' | 'compacto';
};

/**
 * Destaque de autoria com link direto para o portfólio/currículo.
 * `rodape`: faixa horizontal com CTA em destaque no rodapé da casca autenticada.
 * `compacto`: cartão compacto para as telas sem sessão (Entrar, Criar conta).
 */
export function BannerPortfolio({ variante = 'rodape' }: Props) {
  if (variante === 'compacto') {
    return (
      <aside
        aria-label="Sobre o autor"
        className="mt-2 rounded-xl border border-borda bg-superficie px-4 py-3.5 shadow-sm"
      >
        <div className="flex flex-col gap-2.5">
          <div className="flex items-center justify-between gap-2">
            <span className="inline-flex items-center gap-1.5 text-[13px] font-semibold text-texto-forte">
              <span aria-hidden className="h-2 w-2 rounded-full bg-marca-texto" />
              {AUTORIA.titulo}
            </span>
            <span className="rounded-full bg-marca/15 px-2 py-0.5 text-[11px] font-semibold uppercase tracking-wide text-marca-texto">
              {AUTORIA.selo}
            </span>
          </div>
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

  return (
    <div className="relative overflow-hidden rounded-xl border border-borda bg-superficie px-5 py-4 shadow-sm">
      <div aria-hidden className="absolute inset-y-0 left-0 w-1 bg-marca" />
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div className="flex flex-col gap-1">
          <div className="flex flex-wrap items-center gap-2">
            <span className="rounded-full bg-marca/15 px-2.5 py-0.5 text-[11px] font-semibold uppercase tracking-wider text-marca-texto">
              {AUTORIA.selo}
            </span>
            <p className="text-[15px] font-semibold text-texto-forte">{AUTORIA.titulo}</p>
          </div>
          <p className="text-[13px] leading-relaxed text-texto-suave">{AUTORIA.descricao}</p>
        </div>
        <a
          href={URL_PORTFOLIO}
          target="_blank"
          rel="noopener noreferrer"
          className="inline-flex shrink-0 items-center justify-center gap-2 rounded-lg bg-marca px-4 py-2.5 text-[14px] font-semibold text-sobre-marca transition-colors hover:bg-marca-forte focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-marca-texto focus-visible:ring-offset-2 focus-visible:ring-offset-superficie"
        >
          <span>{AUTORIA.cta}</span>
          <Icone nome="linkExterno" tamanho={16} />
        </a>
      </div>
    </div>
  );
}
