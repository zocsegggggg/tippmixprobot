import json
from threading import Event

import httpx

from fiai.assistant import Ollama, knowledge_context


def test_ollama_stream_and_context_boundaries():
    def handler(request):
        assert request.url.host == "127.0.0.1"
        if request.url.path == "/api/tags":
            return httpx.Response(
                200,
                json={
                    "models": [
                        {"name": "qwen2.5:1.5b"},
                        {"name": "some-model-cloud"},
                        {"name": "redirected", "remote_host": "example.com"},
                    ]
                },
            )
        payload = json.loads(request.content)
        assert payload["messages"][0]["role"] == "system"
        assert payload["messages"][-1]["role"] == "user"
        assert (
            json.loads(payload["messages"][-1]["content"])["forrasadatok"] == "context"
        )
        assert payload["format"] == "json" and "tools" not in payload
        return httpx.Response(
            200, text='{"message":{"content":"Szia!"}}\n{"done":true}\n'
        )

    model = Ollama(httpx.MockTransport(handler))
    assert model.models() == ["qwen2.5:1.5b"]
    assert (
        "".join(
            model.chat(
                "qwen2.5:1.5b", "Poisson?", "context", [], Event(), structured=True
            )
        )
        == "Szia!"
    )
    stopped = Event()
    stopped.set()
    assert not list(
        model.chat("qwen2.5:1.5b", "Poisson?", "context", [], stopped, structured=True)
    )
    assert knowledge_context("Poisson és góleloszlás").startswith("Poisson")
