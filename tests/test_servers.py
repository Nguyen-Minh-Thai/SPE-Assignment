import json
import time
import urllib.error
import urllib.request

import pytest

from conftest import start_server


def get(port, path="/work"):
    with urllib.request.urlopen(f"http://127.0.0.1:{port}{path}", timeout=5) as r:
        return r.status, json.loads(r.read())


@pytest.mark.parametrize("fixture", ["node_server", "bun_server"])
def test_status_200(fixture, request):
    assert get(request.getfixturevalue(fixture)[0])[0] == 200


@pytest.mark.parametrize("fixture", ["node_server", "bun_server"])
def test_json_fields(fixture, request):
    body = get(request.getfixturevalue(fixture)[0])[1]
    assert set(body) == {"h", "p"} and len(body["h"]) == 64



@pytest.mark.parametrize("fixture", ["node_server", "bun_server"])
def test_io_wait_respected(fixture, request):
    port = request.getfixturevalue(fixture)[0]
    t = time.perf_counter()
    get(port)
    assert time.perf_counter() - t >= 0.005


@pytest.mark.parametrize("fixture", ["node_server", "bun_server"])
def test_unknown_path_404(fixture, request):
    with pytest.raises(urllib.error.HTTPError) as e:
        get(request.getfixturevalue(fixture)[0], "/abc")
    assert e.value.code == 404


def test_node_and_bun_same_hash(node_server, bun_server):
    assert get(node_server[0])[1]["h"] == get(bun_server[0])[1]["h"]


def test_payload_env_respected():
    proc, port = start_server("node", "app_node.js", PAYLOAD=10, IO_MS=1)
    try:
        assert len(get(port)[1]["p"]) == 10
    finally:
        proc.terminate()
        proc.wait(10)
