import json

import httpx
import pytest

from app import config, reader


@pytest.fixture
def key(monkeypatch):
    monkeypatch.setattr(config, "LLM_API_KEY", "test")
    monkeypatch.setattr(config, "LLM_MODEL", "test")


def client(content, code=200):
    return httpx.Client(transport=httpx.MockTransport(lambda _: httpx.Response(code, json={"choices": [{"message": {"content": content}}]})))


def test_uses_the_model(key):
    out = reader.read("kapda phata hai", client(json.dumps({"reason": "damaged", "wants": None, "english": "The cloth is torn."})))
    assert (out["by"], out["reason"], out["english"]) == ("llm", "damaged", "The cloth is torn.")


@pytest.mark.parametrize("content,code", [("not json", 200), ('{"reason": "pay_me_now"}', 200), ("{}", 500)])
def test_bad_model_answer_falls_back(key, content, code):
    out = reader.read("size galat hai", client(content, code))
    assert (out["by"], out["reason"]) == ("model", "wrong_size")
