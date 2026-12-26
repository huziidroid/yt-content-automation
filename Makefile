SHELL := /bin/bash
PY = .venv/bin/python
.PHONY: setup infra migrate models dev api web worker check test benchmark ui stop types backup studio-vision

setup:
	cd backend && uv sync --frozen
	cd clients/web && pnpm install --frozen-lockfile
	$(MAKE) models
infra:
	sh infra/setup.sh
migrate: infra
	cd backend && .venv/bin/alembic upgrade head
models:
	cd backend && $(PY) -m app.modules.runtime.install && $(PY) -m app.modules.runtime.local_models
	cd backend && uv run --no-project --python 3.12 --with torch==2.8.0 --with onnx==1.19.1 --with onnxruntime==1.32.0 python scripts/install_speaker.py
studio-vision:
	cd backend && $(PY) -c 'from app.modules.runtime.local_models import STUDIO_VISION; STUDIO_VISION.install()'
api:
	cd backend && .venv/bin/uvicorn app.entrypoints.api.main:app --host 127.0.0.1 --port 8310 --timeout-graceful-shutdown 2
worker:
	cd backend && $(PY) -m app.entrypoints.worker.main
web:
	cd clients/web && pnpm dev
dev: migrate
	$(MAKE) -j3 api worker web
stop:
	docker compose -f infra/compose.yaml --profile ui stop
ui:
	docker compose -f infra/compose.yaml --profile ui up -d console
types:
	cd backend && $(PY) -c 'from app.entrypoints.api.main import app;import json;open("openapi.json","w").write(json.dumps(app.openapi()))'
	cd clients/web && pnpm generate:types && pnpm exec prettier --write packages/types/src/openapi.ts
test:
	cd backend && PYTHONPATH=. .venv/bin/pytest -q tests ../tests/architecture
check: test
	cd backend && .venv/bin/ruff check app tests && .venv/bin/ruff format --check app tests
	cd clients/web && pnpm lint && pnpm build
benchmark:
	cd backend && PYTHONPATH=. $(PY) ../tests/benchmarks/database.py
	cd backend && PYTHONPATH=. $(PY) ../tests/benchmarks/workflows.py
backup:
	sh infra/backup.sh
