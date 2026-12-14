.PHONY: dev test test-backend test-frontend test-e2e

dev:
	@echo "Starting LeadFlow backend (127.0.0.1:8000) and frontend (127.0.0.1:3000)..."
	@trap 'kill 0' EXIT; \
	(cd backend && .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000) & \
	(cd frontend && npm run dev -- -p 3000 -H 127.0.0.1) & \
	wait

test: test-backend test-frontend

test-backend:
	cd backend && .venv/bin/pytest -v

test-frontend:
	cd frontend && npx tsc --noEmit && npm run lint

test-e2e:
	cd frontend && npx playwright test --reporter=list
