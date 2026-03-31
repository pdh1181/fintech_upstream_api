.PHONY: help install dev lint test test-cov docker-build run

help:
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | awk 'BEGIN{FS=":.*?## "} {printf "  \033[36m%-18s\033[0m %s\n", $$1, $$2}'

install:         ## Install all dependencies
	pip install -r requirements.txt

dev:             ## Install dev dependencies and pre-commit hooks
	pip install -r requirements-dev.txt && pre-commit install

lint:            ## Lint with ruff
	ruff check src/ tests/

test:            ## Run unit tests
	pytest tests/unit/ -v

test-cov:        ## Run tests with coverage
	pytest tests/ --cov=src --cov-report=html --cov-report=term-missing

run:             ## Run API locally with hot-reload
	uvicorn src.api.main:app --reload --host 0.0.0.0 --port 8000

docker-build:    ## Build Docker image
	docker build -t fintech-upstream-api:latest .

docker-run:      ## Run API in Docker
	docker run --env-file .env -p 8000:8000 fintech-upstream-api:latest
