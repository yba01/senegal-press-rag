import pytest

from app.providers import chat_completions_url


@pytest.mark.parametrize(
    ("base_url", "expected"),
    [
        ("https://provider.example", "https://provider.example/v1/chat/completions"),
        ("https://provider.example/v1/", "https://provider.example/v1/chat/completions"),
        (
            "https://provider.example/api/chat/completions",
            "https://provider.example/api/chat/completions",
        ),
    ],
)
def test_chat_completions_url_handles_base_and_full_endpoint(base_url, expected):
    assert chat_completions_url(base_url) == expected
