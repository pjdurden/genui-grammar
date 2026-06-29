import importlib
import pytest

pytest.importorskip("fastapi")
pytest.importorskip("tiktoken")

from fastapi.testclient import TestClient
from demo.app import app

client = TestClient(app)


def test_index_serves_html_with_renderer_markers():
    r = client.get("/")
    assert r.status_code == 200
    assert "text/html" in r.headers["content-type"]
    body = r.text
    assert "streaming render" in body
    assert 'id="examples"' in body
    assert "/stream" in body  # the frontend posts to the stream endpoint


def test_version_is_0_3_0():
    import genui_grammar
    importlib.reload(genui_grammar)
    assert genui_grammar.__version__ == "0.3.0"
