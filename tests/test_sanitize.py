from openvideolab.hardware.sanitize import REDACTED, Redactions, sanitize, sanitize_text

R = Redactions(home="/home/alice", username="alice", hostname="build-box-42")
R_WIN = Redactions(home="C:\\Users\\alice", username="alice", hostname=None)


def test_home_directory_is_replaced() -> None:
    assert sanitize_text("/home/alice/.venv/bin/python", R) == "~/.venv/bin/python"
    assert sanitize_text("C:\\Users\\alice\\venv\\python.exe", R_WIN) == "~\\venv\\python.exe"
    assert sanitize_text("c:/users/alice/x", R_WIN) == "~/x"


def test_username_and_hostname_are_replaced() -> None:
    text = "/opt/alice/logs on build-box-42"
    assert sanitize_text(text, R) == "/opt/<user>/logs on <host>"


def test_username_inside_other_words_is_kept() -> None:
    assert sanitize_text("malice", R) == "malice"


def test_generic_and_short_names_are_not_redacted() -> None:
    r = Redactions(home=None, username="root", hostname="ab")
    assert sanitize_text("root ab", r) == "root ab"


def test_sensitive_keys_are_redacted_recursively() -> None:
    data = {
        "gpus": [{"name": "Tesla T4"}],
        "nested": {"api_key": "sk-123", "HF_TOKEN": "hf_abc", "password": "x"},
        "Authorization": "Bearer abc",
        "path": "/home/alice/data",
        "count": 2,
    }
    out = sanitize(data, R)
    assert out["nested"] == {"api_key": REDACTED, "HF_TOKEN": REDACTED, "password": REDACTED}
    assert out["Authorization"] == REDACTED
    assert out["path"] == "~/data"
    assert out["count"] == 2
    assert out["gpus"] == [{"name": "Tesla T4"}]
