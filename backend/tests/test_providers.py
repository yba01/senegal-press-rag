import pytest

from app import providers
from app.providers import GuardClient, _parse_guard_result, chat_completions_url


@pytest.mark.parametrize(
    ("base_url", "expected"),
    [
        ("https://provider.example", "https://provider.example/v1/chat/completions"),
        ("https://provider.example/v1/", "https://provider.example/v1/chat/completions"),
        (
            "https://generativelanguage.googleapis.com/v1beta/openai/",
            "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
        ),
        (
            "https://provider.example/api/chat/completions",
            "https://provider.example/api/chat/completions",
        ),
    ],
)
def test_chat_completions_url_handles_base_and_full_endpoint(base_url, expected):
    assert chat_completions_url(base_url) == expected


@pytest.mark.parametrize(
    ("content", "expected"),
    [
        ('{"User Safety": "safe"}', True),
        ('{"User Safety": "unsafe", "Safety Categories": "Violence"}', False),
        ("safe", True),
        ("unsafe", False),
    ],
)
def test_guard_parses_user_safety_verdict(content, expected):
    assert _parse_guard_result(content, response_expected=False) is expected


@pytest.mark.parametrize(
    ("content", "expected"),
    [
        (
            '{"User Safety": "safe", "Response Safety": "safe"}',
            True,
        ),
        (
            '{"User Safety": "safe", "Response Safety": "unsafe", '
            '"Safety Categories": "Violence"}',
            False,
        ),
        ('{"User Safety": "safe"}', None),
        ("safe", None),
    ],
)
def test_guard_checks_both_user_and_assistant_verdicts(content, expected):
    if expected is None:
        with pytest.raises(ValueError):
            _parse_guard_result(content, response_expected=True)
    else:
        assert _parse_guard_result(content, response_expected=True) is expected


@pytest.mark.anyio
async def test_guard_request_uses_groq_chat_completion_schema(monkeypatch):
    request_data = {}

    class FakeAsyncClient:
        def __init__(self, timeout):
            request_data["timeout"] = timeout

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return None

        async def post(self, url, headers, json):
            request_data.update(url=url, headers=headers, payload=json)
            return providers.httpx.Response(
                200,
                request=providers.httpx.Request("POST", url),
                json={
                    "choices": [
                        {"message": {"content": '{"User Safety": "safe"}'}}
                    ]
                },
            )

    monkeypatch.setattr(providers.httpx, "AsyncClient", FakeAsyncClient)
    guard = GuardClient(
        "https://api.groq.com/openai/v1",
        "test-key",
        "openai/gpt-oss-safeguard-20b",
        20,
    )

    assert await guard.is_safe("Question testée") is True
    assert request_data["url"] == (
        "https://api.groq.com/openai/v1/chat/completions"
    )
    assert request_data["payload"]["temperature"] == 0
    assert request_data["payload"]["stream"] is False
    assert request_data["payload"]["response_format"] == {"type": "json_object"}
    assert "max_tokens" not in request_data["payload"]
    assert "Question testée" in request_data["payload"]["messages"][1]["content"]
