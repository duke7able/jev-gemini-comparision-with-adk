.PHONY: setup basic router web test
setup:
	uv sync
	@test -f .env || cp .env.example .env
basic:
	uv run python demo1_basic.py
router:
	uv run python run_router.py
web:
	uv run adk web .
test:
	python3 -m unittest discover -s tests -v
