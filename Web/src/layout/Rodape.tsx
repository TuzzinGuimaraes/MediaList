import { Link } from '@tanstack/react-router';

import { AUTORIA, FONTES_DE_DADOS, URL_PORTFOLIO } from '@dominio/autoria';

import { Icone } from '../componentes/Icone';
import { Monograma } from '../componentes/Monograma';

const LINKS_RAPIDOS = [
  { para: '/', nome: 'Início' },
  { para: '/explorar', nome: 'Explorar' },
  { para: '/lista', nome: 'Minha Lista' },
  { para: '/noticias', nome: 'Notícias' },
] as const;

/** Rodapé padrão full-width da casca autenticada: sobre o produto, fontes dos dados, portfólio e TMDB. */
export function Rodape() {
  return (
    <footer className="w-full border-t border-borda bg-superficie text-texto-suave">
      <div className="w-full px-6 py-10 lg:px-12">
        <div className="grid grid-cols-1 gap-10 md:grid-cols-12 md:gap-8">
          <div className="flex flex-col gap-4 md:col-span-4">
            <Link
              to="/"
              className="flex w-fit items-center gap-2.5 rounded-md outline-none focus-visible:ring-2 focus-visible:ring-marca-texto"
            >
              <Monograma tamanho={30} rotulo={null} />
              <span className="text-[18px] font-bold text-texto-forte">MediaList</span>
            </Link>
            <p className="max-w-md text-[14px] leading-relaxed text-texto-suave">{AUTORIA.sobreProjeto}</p>
            <nav aria-label="Links do rodapé" className="flex flex-wrap gap-x-5 gap-y-2 pt-1 text-[13px] font-medium">
              {LINKS_RAPIDOS.map((item) => (
                <Link
                  key={item.para}
                  to={item.para}
                  className="rounded-sm text-texto-suave transition-colors hover:text-texto-forte focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-marca-texto"
                >
                  {item.nome}
                </Link>
              ))}
            </nav>
          </div>

          <div className="flex flex-col gap-3 md:col-span-4">
            <h2 className="text-[12px] font-semibold uppercase tracking-wider text-texto-forte">Fontes dos dados</h2>
            <ul className="grid grid-cols-1 gap-2 sm:grid-cols-2 md:grid-cols-1 lg:grid-cols-2">
              {FONTES_DE_DADOS.map((fonte) => (
                <li key={fonte.nome} className="text-[13px]">
                  <a
                    href={fonte.url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="inline-flex items-center gap-1 font-medium text-texto transition-colors hover:text-marca-texto focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-marca-texto"
                  >
                    <span>{fonte.nome}</span>
                    <Icone nome="linkExterno" tamanho={12} className="opacity-70" />
                  </a>
                  <span className="block text-[12px] text-texto-suave">{fonte.uso}</span>
                </li>
              ))}
            </ul>
          </div>

          <div className="flex flex-col justify-between gap-4 rounded-xl border border-borda bg-fundo/60 p-5 md:col-span-4">
            <div className="flex flex-col gap-1.5">
              <h2 className="text-[16px] font-semibold text-texto-forte">{AUTORIA.convite}</h2>
              <p className="text-[13px] leading-relaxed text-texto-suave">{AUTORIA.descricao}</p>
            </div>
            <a
              href={URL_PORTFOLIO}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex w-fit items-center justify-center gap-2 rounded-lg bg-marca px-4 py-2.5 text-[14px] font-semibold text-sobre-marca transition-colors hover:bg-marca-forte focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-marca-texto focus-visible:ring-offset-2 focus-visible:ring-offset-superficie"
            >
              <span>{AUTORIA.cta}</span>
              <Icone nome="linkExterno" tamanho={16} />
            </a>
          </div>
        </div>
      </div>

      <div className="w-full border-t border-borda/60 bg-nav/40 px-6 py-4 text-[12px] lg:px-12">
        <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <span className="inline-flex items-center gap-2">
            <svg aria-hidden width="44" height="16" viewBox="0 0 88 32" className="shrink-0">
              <rect width="88" height="32" rx="6" fill="#0d253f" />
              <text x="44" y="21" textAnchor="middle" fill="#01b4e4" fontSize="14" fontWeight="700" fontFamily="sans-serif">
                TMDB
              </text>
            </svg>
            <span>This website uses TMDB and the TMDB APIs but is not endorsed, certified, or otherwise approved by TMDB.</span>
          </span>
          <a
            href={URL_PORTFOLIO}
            target="_blank"
            rel="noopener noreferrer"
            className="w-fit text-[12px] text-texto-suave transition-colors hover:text-texto-forte focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-marca-texto"
          >
            Feito por {AUTORIA.autor}
          </a>
        </div>
      </div>
    </footer>
  );
}
