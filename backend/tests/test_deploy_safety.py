from pathlib import Path

from app.api.deps import get_conn
from app.main import app

REPO = Path(__file__).resolve().parents[2]


def _routes(routes):
    for route in routes:
        if hasattr(route, "original_router"):  # FastAPI wraps included routers
            yield from _routes(route.original_router.routes)
        else:
            yield route


def _dependants(dependant):
    for dep in dependant.dependencies:
        yield dep
        yield from _dependants(dep)


def test_db_transaction_commits_before_response_is_sent():
    """With the default 'request' scope FastAPI runs the commit after the response is sent."""
    found = 0
    for route in _routes(app.routes):
        dependant = getattr(route, "dependant", None)
        if dependant is None:
            continue
        for dep in _dependants(dependant):
            if dep.call is get_conn:
                found += 1
                assert dep.scope == "function", f"{route.path} uses get_conn with scope {dep.scope!r}"
    assert found > 0


def test_compose_does_not_default_to_trusting_dev_auth():
    compose = (REPO / "docker-compose.yml").read_text()
    assert "${APP_ENV:-dev}" not in compose
    assert "${APP_ENV:-prod}" in compose
    assert "change-me" not in compose


def test_prod_compose_exposes_only_the_proxy():
    compose = (REPO / "docker-compose.prod.yml").read_text()
    assert "${APP_ENV:-prod}" in compose and "${APP_ENV:-dev}" not in compose
    # Required secrets fail loudly instead of falling back to a default.
    for name in ("POSTGRES_PASSWORD", "CREDENTIAL_KEY", "DOMAIN"):
        assert f"${{{name}:?" in compose, name
    services = compose.split("\n  web:")[0]
    assert "ports:" not in services, "only the web proxy may publish ports"
    assert "5432:" not in compose and "8000:" not in compose


def test_proxy_forwards_api_and_ws_and_serves_spa():
    caddyfile = (REPO / "frontend" / "Caddyfile").read_text()
    assert "/api/*" in caddyfile and "/ws/*" in caddyfile
    assert "reverse_proxy backend:8000" in caddyfile
    # Rewriting Host would make the backend's origin check refuse every write.
    assert "header_up Host" not in caddyfile
    assert "try_files {path} /index.html" in caddyfile
    dockerfile = (REPO / "frontend" / "Dockerfile.prod").read_text()
    assert "npm run build" in dockerfile and "npm\", \"run\", \"dev" not in dockerfile


def test_server_secrets_stay_out_of_git():
    ignored = (REPO / ".gitignore").read_text().split()
    assert ".env" in ignored and ".env.prod" in ignored and "backups/" in ignored
