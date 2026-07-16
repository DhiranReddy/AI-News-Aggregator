.PHONY: install dev test lint format run api frontend app seed-demo docker-up docker-build clean

# Install production dependencies
install:
	pip install -e .

# Install development dependencies
dev: install
	pip install -e ".[dev]"
	pre-commit install

# Run tests
test:
	python -m pytest tests/ -v --cov=src --cov-report=term-missing

# Run linting
lint:
	ruff check src/ tests/
	ruff format --check src/ tests/

# Auto-format code
format:
	ruff check --fix src/ tests/
	ruff format src/ tests/

# Type check
typecheck:
	mypy src/

# Run all checks
check: lint typecheck test

# Run the pipeline once
run:
	python main.py

# Run the API server
api:
	python -m uvicorn src.api.server:app --host 0.0.0.0 --port 8000

# Run the frontend dev server
frontend:
	cd frontend && npm run dev -- --host 0.0.0.0 --port 5174

# Run backend and frontend together for local development
app:
	python scripts/dev_app.py

# Seed realistic local data for UI testing
seed-demo:
	python scripts/seed_demo.py

# Run pipeline once (fetch only)
dry-run:
	python main.py --dry-run

# Run pipeline preview
preview:
	python main.py --preview

# Initialize database
init-db:
	python main.py --init-db

# List configured sources
list-sources:
	python main.py --list-sources

# Docker commands
docker-build:
	docker compose build

docker-up:
	docker compose up -d

docker-down:
	docker compose down

docker-logs:
	docker compose logs -f

# Clean up cache and build artifacts
clean:
	find . -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null || true
	find . -type f -name "*.pyc" -delete
	find . -type d -name ".pytest_cache" -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name "*.egg-info" -exec rm -rf {} + 2>/dev/null || true
	rm -rf .coverage htmlcov/
