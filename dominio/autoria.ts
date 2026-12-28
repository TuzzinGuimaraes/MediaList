// Informações de autoria, fontes do catálogo e link do portfólio, compartilhados entre Web e Mobile.

export const URL_PORTFOLIO = 'https://artport-theta.vercel.app/';

export const AUTORIA = {
  autor: 'Artur Guimarães',
  convite: 'Está gostando do MediaList?',
  descricao: 'Desenvolvido por Artur Guimarães. Conheça outros projetos, minha trajetória e meu currículo completo.',
  sobreProjeto:
    'Catálogo e listas pessoais para acompanhar animes, mangás, jogos, filmes, séries e livros em um só lugar.',
  cta: 'Ver portfólio',
} as const;

export const FONTES_DE_DADOS = [
  { nome: 'AniList', url: 'https://anilist.co', uso: 'Animes e mangás' },
  { nome: 'RAWG', url: 'https://rawg.io', uso: 'Catálogo de jogos' },
  { nome: 'Steam', url: 'https://store.steampowered.com', uso: 'Jogos e conquistas' },
  { nome: 'TMDB', url: 'https://www.themoviedb.org', uso: 'Filmes e séries' },
  { nome: 'Open Library', url: 'https://openlibrary.org', uso: 'Livros' },
] as const;
