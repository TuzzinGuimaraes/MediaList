.DEFAULT_GOAL := help

# Diretórios relativos: as receitas fazem `cd "$(DIR)"` e o caminho do projeto
# pode conter espaços.
ROOT_DIR := $(CURDIR)
BACKEND_DIR := ./Backend
WEB_DIR := ./Web
MOBILE_DIR := ./Mobile
DUMP_DIR := ./dumps

# Usa o venv do projeto quando existe. O caminho é relativo a Backend/, porque
# as receitas fazem `cd "$(BACKEND_DIR)"` antes.
# Sobrescreva quando precisar: make install PYTHON=/caminho/para/python
ifeq ($(origin PYTHON), undefined)
PYTHON := $(shell if [ -x "$(BACKEND_DIR)/.venv/bin/python" ]; then echo "./.venv/bin/python"; else echo "python3"; fi)
endif

PIP ?= $(PYTHON) -m pip
NPM ?= npm

DOCKER_COMPOSE ?= docker compose
# Versão fixa: a saída entra no git e o CI compara (contrato/api.d.ts).
# --default-non-nullable false: campo com default (query, `detalhes` do erro) fica opcional no TS.
OPENAPI_TYPESCRIPT ?= npx --yes openapi-typescript@7.13.0
IMPORT_WORKERS ?= 8
DUMP_NAME ?= medialist_$(shell date +%Y%m%d_%H%M%S).dump
DUMP_FILE ?= $(DUMP_DIR)/$(DUMP_NAME)

.PHONY: help install install-backend install-web install-mobile mobile-dev compose-build services-up \
	services-down services-logs db-migrate db-revision db-shell db-grants backend-dev web-dev smoke-postgres \
	smoke-permissions smoke test-backend test-pg test-web test-mobile test lint lint-backend lint-web \
	lint-mobile build-web build api-tipos api-tipos-docker clean-web \
	import-animes import-mangas import-jogos import-filmes import-series import-livros import-all seed-dev db-dump db-restore db-restore-cifrado redefinir-senha e2e e2e-smoke

help:
	@printf "\nMediaList - comandos principais\n\n"
	@printf "  make services-up       Builda e sobe o web (serviço frontend), o backend e o PostgreSQL via Docker\n"
	@printf "  make compose-build     Rebuilda as imagens Docker do backend e do web (serviço frontend)\n"
	@printf "  make db-migrate        Aplica as migrações pendentes (alembic upgrade head, serviço migrate)\n"
	@printf "  make db-revision MSG=\"...\" Cria uma revisão nova em Backend/migrations/versions\n"
	@printf "  make db-shell          Abre o psql (usuário dono) dentro do container\n"
	@printf "  make db-grants         Reaplica o usuário da aplicação e os grants num banco existente\n"
	@printf "  make db-dump           Gera um dump (pg_dump -Fc) em ./dumps\n"
	@printf "  make db-restore        Restaura um dump com DUMP_FILE=/caminho/arquivo.dump\n"
	@printf "  make db-restore-cifrado ARQ=... CHAVE=... Decifra (age) e restaura um backup do Actions\n"
	@printf "  make smoke-postgres    Executa o smoke test de PostgreSQL no container backend\n"
	@printf "  make smoke-permissions Executa o script de permissões no container backend\n"
	@printf "  make import-animes     Importa animes no container backend\n"
	@printf "  make import-mangas     Importa mangás no container backend\n"
	@printf "  make import-jogos      Importa jogos no container backend com concorrência limitada\n"
	@printf "  make import-filmes     Importa filmes (TMDB) no container backend\n"
	@printf "  make import-series     Importa séries (TMDB) no container backend\n"
	@printf "  make import-livros     Importa livros (Open Library) no container backend\n"
	@printf "  make import-all        Executa todos os importadores no container backend\n"
	@printf "  make seed-dev          Cria os dados de desenvolvimento (SEED_ARGS=--recriar refaz)\n"
	@printf "  make redefinir-senha EMAIL=... Gera uma Senha temporária (24 h) no banco do .env.producao\n"
	@printf "  make install           Instala dependências locais para desenvolvimento sem Docker\n"
	@printf "  make backend-dev       Inicia a API Flask no host em http://localhost:5000\n"
	@printf "  make web-dev           Inicia o web (Vite) em http://localhost:3006, /api -> :5000\n"
	@printf "  make mobile-dev        Sobe o Expo para o Expo Go; no WSL2, anuncia o IP do Windows na porta 8081\n"
	@printf "  make smoke             Executa os dois smoke tests no container backend\n"
	@printf "  make test              Executa os testes do backend, do web e do mobile no host\n"
	@printf "  make test-backend      Executa o pytest do backend no host\n"
	@printf "  make test-pg           Sobe PostgreSQL 18 descartável e roda toda a suíte pytest (com *_pg.py)\n"
	@printf "  make test-web          Executa os testes do web (Vitest)\n"
	@printf "  make test-mobile       Executa os testes do mobile no host\n"
	@printf "  make e2e               Fluxos E2E (Playwright) contra o stack local com seed-dev (E2E_BASE_URL)\n"
	@printf "  make e2e-smoke URL=... Smoke só leitura (Playwright) contra um web publicado, ex. a produção\n"
	@printf "  make lint              Roda ruff (backend), tsc e eslint (web) e o lint do mobile\n"
	@printf "  make lint-web          Roda tsc e eslint do web\n"
	@printf "  make api-tipos         Regera contrato/openapi.json e contrato/api.d.ts a partir do Backend\n"
	@printf "  make api-tipos-docker  Regera contrato/ com Python 3.14 via Docker (idêntico ao CI)\n"
	@printf "  make build-web         Gera a build do web no host (Web/dist)\n"
	@printf "  make services-logs     Mostra logs do Docker Compose\n"
	@printf "  make services-down     Derruba os containers do stack\n"
	@printf "\nVariáveis úteis no Docker: BACKEND_PORT, FRONTEND_PORT, POSTGRES_PORT, RAWG_API_KEY, IMPORT_WORKERS\n\n"

install: install-backend install-web install-mobile

install-backend:
	cd "$(BACKEND_DIR)" && $(PIP) install -r requirements-dev.txt

install-web:
	cd "$(WEB_DIR)" && $(NPM) install

install-mobile:
	cd "$(MOBILE_DIR)" && $(NPM) install

compose-build:
	$(DOCKER_COMPOSE) build backend frontend

services-up:
	$(DOCKER_COMPOSE) up -d --build postgres backend frontend

services-down:
	$(DOCKER_COMPOSE) down

services-logs:
	$(DOCKER_COMPOSE) logs -f

# One-shot: o serviço migrate roda `alembic upgrade head` com o usuário dono.
db-migrate:
	$(DOCKER_COMPOSE) up -d --wait postgres
	$(DOCKER_COMPOSE) run --rm --build migrate

# Gera o arquivo da revisão no host (Backend/migrations/versions); o SQL é
# escrito à mão em op.execute. Ex.: make db-revision MSG="cria tabela x"
db-revision:
	@test -n "$(MSG)" || (printf "Defina MSG=\"descricao da revisao\"\n" && exit 1)
	cd "$(BACKEND_DIR)" && $(PYTHON) -m alembic revision -m "$(MSG)"

db-shell:
	$(DOCKER_COMPOSE) up -d --wait postgres
	$(DOCKER_COMPOSE) exec postgres sh -c 'exec psql -U "$$POSTGRES_USER" -d "$$POSTGRES_DB"'

# Reaplica o docker/postgres-init (usuário da aplicação e grants) num volume que
# já existe: o init do container só roda com volume vazio. Idempotente; roda
# como o dono (POSTGRES_USER), com as variáveis do serviço postgres.
db-grants:
	$(DOCKER_COMPOSE) up -d --wait postgres
	$(DOCKER_COMPOSE) exec -T postgres sh /docker-entrypoint-initdb.d/01-app-user.sh

# Formato custom do pg_dump (-Fc): restaura com pg_restore, inclusive seletivo.
db-dump:
	mkdir -p "$(DUMP_DIR)"
	$(DOCKER_COMPOSE) up -d --wait postgres
	$(DOCKER_COMPOSE) exec -T postgres sh -c 'exec pg_dump -U "$$POSTGRES_USER" -d "$$POSTGRES_DB" -Fc' > "$(DUMP_FILE)"
	@printf "Dump criado em: %s\n" "$(DUMP_FILE)"

# $(call pg_restore,<flags extras>): pg_restore no container, lendo o dump do stdin.
# Substitui o conteúdo do banco pelo do dump (--clean --if-exists), mantendo os
# grants do usuário da aplicação, que vêm dos default privileges do dono.
pg_restore = $(DOCKER_COMPOSE) exec -T postgres sh -c 'exec pg_restore -U "$$POSTGRES_USER" -d "$$POSTGRES_DB" --clean --if-exists --no-owner --role="$$POSTGRES_USER" --exit-on-error $(1)'

db-restore:
	@test -n "$(DUMP_FILE)" || (printf "Defina DUMP_FILE=/caminho/arquivo.dump\n" && exit 1)
	@test -f "$(DUMP_FILE)" || (printf "Arquivo de dump não encontrado: %s\n" "$(DUMP_FILE)" && exit 1)
	$(DOCKER_COMPOSE) up -d --wait postgres
	$(call pg_restore) < "$(DUMP_FILE)"
	@printf "Dump restaurado a partir de: %s\n" "$(DUMP_FILE)"

# Backup do workflow backup (docs/backup-restauracao.md): decifra com a chave
# privada do age e restaura no Postgres local pelo pipe, sem dump em claro no disco.
# --no-acl: os grants da Neon podem citar papéis que não existem aqui (neon_superuser);
# os do usuário da aplicação vêm dos default privileges do dono.
db-restore-cifrado: SHELL := /bin/bash
db-restore-cifrado: .SHELLFLAGS := -o pipefail -c
db-restore-cifrado:
	@test -n "$(ARQ)" || (printf "Defina ARQ=/caminho/backup.dump.age\n" && exit 1)
	@test -f "$(ARQ)" || (printf "Backup não encontrado: %s\n" "$(ARQ)" && exit 1)
	@test -n "$(CHAVE)" || (printf "Defina CHAVE=/caminho/chave-age.txt\n" && exit 1)
	@test -f "$(CHAVE)" || (printf "Chave não encontrada: %s\n" "$(CHAVE)" && exit 1)
	$(DOCKER_COMPOSE) up -d --wait postgres
	age -d -i "$(CHAVE)" "$(ARQ)" | $(call pg_restore,--no-acl)
	@printf "Backup restaurado a partir de: %s\n" "$(ARQ)"

backend-dev:
	$(DOCKER_COMPOSE) up -d postgres
	cd "$(BACKEND_DIR)" && $(PYTHON) app.py

# Vite na 3006, com /api no proxy para :5000 (API_ALVO troca o destino).
web-dev:
	cd "$(WEB_DIR)" && $(NPM) run dev

# No WSL2 confere o portproxy do Windows e fixa a porta 8081 (Mobile/scripts/dev.sh).
# MOBILE_ARGS vai para o script: --dry-run só verifica; o resto vai para o expo start.
mobile-dev:
	cd "$(MOBILE_DIR)" && bash scripts/dev.sh $(MOBILE_ARGS)

smoke-postgres:
	$(DOCKER_COMPOSE) up -d --wait postgres
	$(DOCKER_COMPOSE) run --rm backend python smoke_postgres.py

smoke-permissions:
	$(DOCKER_COMPOSE) up -d postgres
	$(DOCKER_COMPOSE) run --rm backend python smoke_permissions.py

smoke: smoke-postgres smoke-permissions

test-backend:
	cd "$(BACKEND_DIR)" && $(PYTHON) -m pytest -q

# Sobe um Postgres 18 temporário, migra e roda toda a suíte (inclusive *_pg.py).
# Use PYTEST_ARGS="tests/test_x_pg.py" para filtrar durante depuração.
test-pg:
	bash scripts/test-pg.sh $(PYTEST_ARGS)

test-mobile:
	cd "$(MOBILE_DIR)" && $(NPM) test -- --ci

test-web:
	cd "$(WEB_DIR)" && $(NPM) test

test: test-backend test-web test-mobile

# Fluxos E2E (Web/e2e/fluxos) contra o web do compose, já com `make seed-dev`. Precisa do
# Chromium do Playwright (`cd Web && npx playwright install chromium`). A Senha temporária
# sai do container backend do projeto do compose (E2E_COMPOSE_PROJECT, se não for o padrão).
E2E_BASE_URL ?= http://localhost:$(or $(FRONTEND_PORT),3005)
e2e:
	cd "$(WEB_DIR)" && E2E_BASE_URL="$(E2E_BASE_URL)" $(NPM) run e2e

# Smoke só leitura (Web/e2e/smoke) contra um web publicado; o deploy roda o mesmo contra a
# produção. O login falho conta no rate limit do WAF (10/min): rode poucas vezes seguidas.
e2e-smoke:
	@test -n "$(URL)" || (printf "Defina URL=https://medialist-five.vercel.app\n" && exit 1)
	cd "$(WEB_DIR)" && E2E_BASE_URL="$(URL)" $(NPM) run e2e:smoke

lint-backend:
	cd "$(BACKEND_DIR)" && $(PYTHON) -m ruff check .

lint-mobile:
	cd "$(MOBILE_DIR)" && $(NPM) run lint

lint-web:
	cd "$(WEB_DIR)" && $(NPM) run typecheck && $(NPM) run lint

lint: lint-backend lint-web lint-mobile

# Contrato da API (ADR 0011): OpenAPI exportado sem subir o servidor, e os tipos
# TS gerados dele. Os dois arquivos entram no git; o CI falha se ficarem velhos.
api-tipos:
	cd "$(BACKEND_DIR)" && $(PYTHON) exportar_openapi.py
	$(OPENAPI_TYPESCRIPT) contrato/openapi.json --output contrato/api.d.ts --default-non-nullable false

# Mesmo resultado do CI quando o Python local não é 3.14 (constrói a imagem se necessário).
BACKEND_IMAGE ?= medialist-backend:latest
api-tipos-docker:
	docker image inspect "$(BACKEND_IMAGE)" >/dev/null 2>&1 || $(DOCKER_COMPOSE) build backend
	docker run --rm -u "$$(id -u):$$(id -g)" -v "$(ROOT_DIR):/repo" -w /repo/Backend --entrypoint python "$(BACKEND_IMAGE)" exportar_openapi.py
	$(OPENAPI_TYPESCRIPT) contrato/openapi.json --output contrato/api.d.ts --default-non-nullable false

build-web:
	cd "$(WEB_DIR)" && $(NPM) run build

build: build-web

import-animes:
	$(DOCKER_COMPOSE) up -d postgres
	$(DOCKER_COMPOSE) run --rm backend python -m importacao.run_import --tipo anime --paginas 100 --workers $(IMPORT_WORKERS)

import-mangas:
	$(DOCKER_COMPOSE) up -d postgres
	$(DOCKER_COMPOSE) run --rm backend python -m importacao.run_import --tipo manga --paginas 100 --workers $(IMPORT_WORKERS)

import-jogos:
	$(DOCKER_COMPOSE) up -d postgres
	$(DOCKER_COMPOSE) run --rm backend python -m importacao.run_import --tipo jogo --paginas 100 --workers $(IMPORT_WORKERS)

import-filmes:
	$(DOCKER_COMPOSE) up -d postgres
	$(DOCKER_COMPOSE) run --rm backend python -m importacao.run_import --tipo filme --paginas 20 --workers $(IMPORT_WORKERS)

import-series:
	$(DOCKER_COMPOSE) up -d postgres
	$(DOCKER_COMPOSE) run --rm backend python -m importacao.run_import --tipo serie --paginas 20 --workers $(IMPORT_WORKERS)

import-livros:
	$(DOCKER_COMPOSE) up -d postgres
	$(DOCKER_COMPOSE) run --rm backend python -m importacao.run_import --tipo livro --paginas 20 --workers 2

import-all:
	$(DOCKER_COMPOSE) up -d postgres
	$(DOCKER_COMPOSE) run --rm backend python -m importacao.run_import --tipo todos --paginas 100 --workers $(IMPORT_WORKERS)

# Dados de desenvolvimento (Backend/seed_dev.py); idempotente, recusa APP_ENV=production.
# SEED_ARGS=--recriar apaga e recria os Usuários do seed e o que é deles.
seed-dev:
	$(DOCKER_COMPOSE) up -d --wait postgres
	$(DOCKER_COMPOSE) run --rm --build backend python -m seed_dev $(SEED_ARGS)

# Senha temporária (spec producao): roda no host, com a DATABASE_URL do .env.producao
# da raiz (ou do ambiente). A senha sai só no stdout.
redefinir-senha:
	@test -n "$(EMAIL)" || (printf "Defina EMAIL=fulano@exemplo.com\n" && exit 1)
	@cd "$(BACKEND_DIR)" && $(PYTHON) redefinir_senha.py "$(EMAIL)"

clean-web:
	rm -rf "$(WEB_DIR)/dist"
