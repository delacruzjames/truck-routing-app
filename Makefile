BACKEND_PORT ?= 8001
FRONTEND_PORT ?= 5173
export BACKEND_PORT FRONTEND_PORT

COMPOSE := docker compose
VENV := backend/.venv

.PHONY: help up down restart logs test shell build clean local local-install local-backend local-frontend

help:
	@echo "Docker (recommended):"
	@echo "  make up        Build and start backend + frontend at http://localhost:$(FRONTEND_PORT)"
	@echo "  make down      Stop and remove the containers"
	@echo "  make restart   Rebuild and restart everything"
	@echo "  make logs      Follow logs from both services"
	@echo "  make test      Run backend tests inside the backend container"
	@echo "  make shell     Open a shell in the backend container"
	@echo "  make build     Build the frontend for production"
	@echo "  make clean     Remove containers, volumes and images for this project"
	@echo "Without Docker:"
	@echo "  make local     Install dependencies and run both servers on this machine"

up:
	$(COMPOSE) up --build

down:
	$(COMPOSE) down

restart: down up

logs:
	$(COMPOSE) logs -f

test:
	$(COMPOSE) run --rm backend pytest

shell:
	$(COMPOSE) run --rm backend bash

build:
	$(COMPOSE) run --rm frontend npm run build

clean:
	$(COMPOSE) down --volumes --rmi local

local-install: $(VENV)/.installed frontend/node_modules/.installed

$(VENV)/.installed: backend/requirements.txt
	test -d $(VENV) || python3 -m venv $(VENV)
	$(VENV)/bin/pip install -q -r backend/requirements.txt
	touch $@

frontend/node_modules/.installed: frontend/package-lock.json
	cd frontend && npm install
	touch $@

local: local-install
	@$(MAKE) -j2 --no-print-directory local-backend local-frontend

local-backend:
	cd backend && .venv/bin/python manage.py runserver $(BACKEND_PORT)

local-frontend:
	cd frontend && API_PROXY_TARGET=http://127.0.0.1:$(BACKEND_PORT) npm run dev -- --port $(FRONTEND_PORT)
