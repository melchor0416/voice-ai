# Voice AI Platform — local dev automation
# Requires: Docker, Make, Supabase CLI (make install-cli)

.DEFAULT_GOAL := help
SHELL := /bin/bash
# install-cli puts the binary in ~/.local/bin; non-interactive make does not source .bashrc
export PATH := $(HOME)/.local/share/supabase:$(HOME)/.local/bin:$(PATH)

ROOT_DIR     := $(abspath $(dir $(lastword $(MAKEFILE_LIST))))
SUPABASE     := $(shell command -v supabase 2>/dev/null || echo $(HOME)/.local/bin/supabase)
BACKEND_DIR  := $(ROOT_DIR)/backend
DASHBOARD_DIR := $(ROOT_DIR)/dashboard
SUPABASE_DIR := $(ROOT_DIR)/supabase

# Populated after `supabase start` — see make env-sync
ENV_FILE     := $(BACKEND_DIR)/.env
ENV_EXAMPLE  := $(BACKEND_DIR)/.env.example

# Supabase local defaults (config.toml)
SUPABASE_DB_URL      := postgresql://postgres:postgres@127.0.0.1:54322/postgres
SUPABASE_API_URL     := http://127.0.0.1:54321
SUPABASE_STUDIO_URL  := http://127.0.0.1:54323

.PHONY: help install-cli setup infra-up infra-down infra-reset status \
        env-sync db-migrate db-migrate-prod db-reset db-seed db-studio sync-clinic \
        backend-install backend-dev backend-test \
        dashboard-install dashboard-dev dev dev-backend dev-dashboard \
        ngrok m1-check m1-kpis m1-watch m1-simulate clean

help: ## Show available targets
	@grep -E '^[a-zA-Z0-9_-]+:.*##' $(MAKEFILE_LIST) | \
		awk 'BEGIN {FS = ":.*## "}; {printf "  \033[36m%-18s\033[0m %s\n", $$1, $$2}'

# ── Bootstrap ────────────────────────────────────────────────────────────────

install-cli: ## Install Supabase CLI (Linux/macOS)
	@if [ -x "$(HOME)/.local/bin/supabase" ]; then \
		echo "Supabase CLI already installed: $$("$(HOME)/.local/bin/supabase" --version)"; \
	elif command -v supabase >/dev/null 2>&1; then \
		echo "Supabase CLI already installed: $$(supabase --version)"; \
	else \
		echo "Installing Supabase CLI..."; \
		curl -fsSL https://raw.githubusercontent.com/supabase/cli/main/install.sh | sh; \
		echo "Installed to $(HOME)/.local/bin/supabase — make targets will use it automatically"; \
	fi

setup: install-cli backend-install ## First-time setup: CLI + Python venv + env file
	@if [ ! -f "$(ENV_FILE)" ]; then \
		cp "$(ENV_EXAMPLE)" "$(ENV_FILE)"; \
		echo "Created $(ENV_FILE) — fill in Twilio / Deepgram / Anthropic / Cartesia keys"; \
	fi
	@echo "Run: make infra-up && make db-reset && make backend-dev"

# ── Infrastructure ─────────────────────────────────────────────────────────────

infra-up: ## Start local Supabase + Redis
	@echo "Starting Supabase local stack..."
	@cd "$(ROOT_DIR)" && "$(SUPABASE)" start
	@echo "Starting Redis..."
	@docker compose -f "$(ROOT_DIR)/docker-compose.dev.yml" up -d redis
	@$(MAKE) env-sync
	@echo ""
	@echo "Supabase Studio: $(SUPABASE_STUDIO_URL)"
	@echo "API:             $(SUPABASE_API_URL)"
	@echo "Postgres:        $(SUPABASE_DB_URL)"

infra-down: ## Stop Supabase + Redis
	@docker compose -f "$(ROOT_DIR)/docker-compose.dev.yml" down 2>/dev/null || true
	@cd "$(ROOT_DIR)" && "$(SUPABASE)" stop 2>/dev/null || true

infra-reset: infra-down infra-up db-reset ## Full infra restart + fresh DB

status: ## Show Supabase + Redis status
	@cd "$(ROOT_DIR)" && "$(SUPABASE)" status 2>/dev/null || echo "Supabase not running — run: make infra-up"
	@docker compose -f "$(ROOT_DIR)/docker-compose.dev.yml" ps 2>/dev/null || true

# ── Database (Supabase migrations) ───────────────────────────────────────────

env-sync: ## Write local Supabase keys into backend/.env
	@mkdir -p "$(BACKEND_DIR)"
	@if [ ! -f "$(ENV_FILE)" ]; then cp "$(ENV_EXAMPLE)" "$(ENV_FILE)"; fi
	@if [ -x "$(SUPABASE)" ] && cd "$(ROOT_DIR)" && "$(SUPABASE)" status >/dev/null 2>&1; then \
		API_URL=$$(cd "$(ROOT_DIR)" && "$(SUPABASE)" status -o env 2>/dev/null | grep '^API_URL=' | cut -d= -f2- | tr -d '"'); \
		ANON_KEY=$$(cd "$(ROOT_DIR)" && "$(SUPABASE)" status -o env 2>/dev/null | grep '^ANON_KEY=' | cut -d= -f2- | tr -d '"'); \
		SERVICE_KEY=$$(cd "$(ROOT_DIR)" && "$(SUPABASE)" status -o env 2>/dev/null | grep '^SERVICE_ROLE_KEY=' | cut -d= -f2- | tr -d '"'); \
		DB_URL=$$(cd "$(ROOT_DIR)" && "$(SUPABASE)" status -o env 2>/dev/null | grep '^DB_URL=' | cut -d= -f2- | tr -d '"'); \
		python3 "$(ROOT_DIR)/scripts/sync_env.py" \
			"$(ENV_FILE)" \
			"$$DB_URL" \
			"$$API_URL" \
			"$$ANON_KEY" \
			"$$SERVICE_KEY"; \
		echo "Synced Supabase credentials → $(ENV_FILE)"; \
	else \
		echo "Supabase not running — using defaults in .env.example"; \
	fi

db-migrate: ## Apply pending Supabase migrations (db push)
	@cd "$(ROOT_DIR)" && "$(SUPABASE)" db push

db-migrate-prod: ## Apply migrations + seed to backend/.env.production DATABASE_URL
	@cd "$(BACKEND_DIR)" && . .venv/bin/activate && \
		python3 "$(ROOT_DIR)/scripts/migrate_db.py" --env production --seed

db-reset: ## Reset DB: run all migrations + seed.sql
	@cd "$(ROOT_DIR)" && "$(SUPABASE)" db reset
	@echo "Database reset complete."

db-seed: ## Re-run seed.sql against running Supabase DB
	@DB_URL=$$(cd "$(ROOT_DIR)" && "$(SUPABASE)" status -o env | grep '^DB_URL=' | cut -d= -f2- | tr -d '"'); \
		psql "$$DB_URL" -f "$(SUPABASE_DIR)/seed.sql"

db-studio: ## Open Supabase Studio in browser
	@echo "$(SUPABASE_STUDIO_URL)"

sync-clinic: env-sync ## Set dev clinic twilio_number from backend/.env (no db-reset)
	@cd "$(BACKEND_DIR)" && . .venv/bin/activate && python3 "$(ROOT_DIR)/scripts/sync_clinic_from_env.py"

twilio-urls: env-sync ## Print Twilio webhook URLs to paste in console
	@BASE=$$(grep '^PUBLIC_BASE_URL=' "$(ENV_FILE)" | cut -d= -f2- | tr -d '"'); \
		echo ""; \
		echo "Twilio Console → Phone Number → Voice:"; \
		echo "  Method: POST  (NOT GET — GET causes 'unable to complete call')"; \
		echo "  URL:    $$BASE/webhooks/twilio/voice"; \
		echo "  Status: $$BASE/webhooks/twilio/status (required for live dashboard cleanup)"; \
		ws=$$(echo "$$BASE" | sed 's|^https://|wss://|; s|^http://|ws://|'); \
		echo "  Stream: $$ws/ws/twilio/media (auto when DEEPGRAM + CARTESIA keys set)"; \
		echo ""


# ── Backend ────────────────────────────────────────────────────────────────────

backend-install: ## Create Python venv + install deps (uv or python venv)
	@cd "$(BACKEND_DIR)" && \
		if command -v uv >/dev/null 2>&1; then \
			uv venv && . .venv/bin/activate && uv pip install -r requirements.txt; \
		elif python3 -m venv .venv; then \
			. .venv/bin/activate && pip install -q -U pip && pip install -q -r requirements.txt; \
		else \
			echo "Install uv (curl -LsSf https://astral.sh/uv/install.sh | sh) or python3-venv"; \
			exit 1; \
		fi
	@echo "Backend venv ready: $(BACKEND_DIR)/.venv"

backend-dev: env-sync ## Run FastAPI with hot reload
	@cd "$(BACKEND_DIR)" && . .venv/bin/activate && \
		uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

backend-test: ## Run backend tests
	@cd "$(BACKEND_DIR)" && . .venv/bin/activate && pytest -v

# ── Dashboard ─────────────────────────────────────────────────────────────────

dashboard-install: ## Install Next.js dashboard deps + .env.local
	@if [ ! -f "$(DASHBOARD_DIR)/.env.local" ]; then \
		cp "$(DASHBOARD_DIR)/.env.local.example" "$(DASHBOARD_DIR)/.env.local"; \
	fi
	@cd "$(DASHBOARD_DIR)" && npm install
	@echo "Dashboard ready — run: make dashboard-dev"

dashboard-dev: ## Run Next.js dashboard on :3000 (polls API every 5s)
	@if [ ! -d "$(DASHBOARD_DIR)/node_modules" ]; then $(MAKE) dashboard-install; fi
	@cd "$(DASHBOARD_DIR)" && npm run dev

# ── Combined dev ─────────────────────────────────────────────────────────────

dev: infra-up ## Start infra + backend (main M1 dev loop)
	@$(MAKE) backend-dev

dev-backend: backend-dev ## Alias

dev-dashboard: dashboard-dev ## Alias

ngrok: ## Start ngrok tunnel for Twilio webhooks (requires ngrok installed)
	@command -v ngrok >/dev/null 2>&1 || { echo "Install ngrok: https://ngrok.com"; exit 1; }
	@echo "Point Twilio voice webhook to: https://<your-ngrok>/webhooks/twilio/voice"
	ngrok http 8000

# ── M1 acceptance ────────────────────────────────────────────────────────────

m1-check: ## Verify M1 gates: DB reachable, API up, metrics endpoint
	@echo "=== M1 health check ==="
	@curl -sf http://localhost:8000/health | python3 -m json.tool && echo "✓ API health" || echo "✗ API not running (make backend-dev)"
	@curl -sf http://localhost:8000/metrics/latency | python3 -m json.tool && echo "✓ Metrics endpoint" || echo "✗ Metrics not available"
	@cd "$(ROOT_DIR)" && "$(SUPABASE)" status >/dev/null 2>&1 && echo "✓ Supabase running" || echo "✗ Supabase not running (make infra-up)"
	@docker compose -f "$(ROOT_DIR)/docker-compose.dev.yml" ps redis 2>/dev/null | grep -q running && echo "✓ Redis running" || echo "✗ Redis not running"

m1-kpis: ## Full M1 KPI gate report (requires backend running)
	@python3 "$(ROOT_DIR)/scripts/m1_kpi_report.py"

m1-watch: ## Live KPI board — polls every 5s while you test calls
	@chmod +x "$(ROOT_DIR)/scripts/m1_kpi_watch.py" 2>/dev/null || true
	@python3 "$(ROOT_DIR)/scripts/m1_kpi_watch.py"

m1-simulate: ## Run simulated booking call + print KPI gates (no phone needed)
	@python3 "$(ROOT_DIR)/scripts/ensure_m1_schema.py" 2>/dev/null || true
	@echo "=== Simulated inbound booking ==="
	@code=$$(curl -s -o /tmp/voice-ai-m1-sim.json -w "%{http_code}" \
		-X POST http://localhost:8000/api/test/simulate-turn \
		-H "Content-Type: application/json" \
		-d '{"text":"I want to book a cleaning next Tuesday","caller_phone":"+15555550123"}'); \
	if [ "$$code" != "200" ]; then \
		echo "✗ simulate-turn failed (HTTP $$code)"; \
		echo "  Backend running?  make backend-dev"; \
		echo "  DB migrated?      make db-reset  (or: python3 scripts/ensure_m1_schema.py)"; \
		cat /tmp/voice-ai-m1-sim.json 2>/dev/null; echo ""; \
		exit 1; \
	fi; \
	python3 -m json.tool /tmp/voice-ai-m1-sim.json
	@echo ""
	@python3 "$(ROOT_DIR)/scripts/m1_kpi_report.py" --soft

clean: ## Stop stale API on :8000 + remove Python cache and temp files
	@pids=$$(lsof -t -i:8000 2>/dev/null || true); \
	if [ -n "$$pids" ]; then \
		echo "Stopping process(es) on port 8000: $$pids"; \
		kill $$pids 2>/dev/null || true; \
		sleep 1; \
	fi
	@find "$(BACKEND_DIR)" -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
	@find "$(BACKEND_DIR)" -type d -name .pytest_cache -exec rm -rf {} + 2>/dev/null || true
	@rm -f /tmp/voice-ai-m1-sim.json 2>/dev/null || true
	@echo "Clean complete — run: make backend-dev"
