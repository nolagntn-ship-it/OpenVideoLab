import json
from dataclasses import asdict
from pathlib import Path

from openvideolab.providers import (
    DetectionContext,
    KaggleProvider,
    LocalProvider,
    detect_provider,
)

KAGGLE_PATHS = {"/kaggle/input", "/kaggle/working"}
SENSITIVE_VALUE = "https://example.invalid/?token=abc123"  # must never be recorded


def ctx(env: dict[str, str], paths: set[str] = frozenset(), modules: set[str] = frozenset()):
    return DetectionContext(
        env=env,
        path_exists=lambda p: p.as_posix() in paths,
        module_exists=lambda m: m in modules,
    )


def test_full_kaggle_signals_detected_with_high_confidence() -> None:
    context = ctx(
        {"KAGGLE_KERNEL_RUN_TYPE": "Interactive", "KAGGLE_URL_BASE": SENSITIVE_VALUE},
        KAGGLE_PATHS,
        {"kaggle_secrets"},
    )
    provider, info = detect_provider(context)
    assert isinstance(provider, KaggleProvider)
    assert info.name == "kaggle"
    assert info.confidence == "high"
    assert "env:KAGGLE_KERNEL_RUN_TYPE" in info.signals
    assert "path:/kaggle/working" in info.signals
    assert "module:kaggle_secrets" in info.signals
    assert info.details == {"run_type": "Interactive"}


def test_single_env_signal_plus_path_is_medium() -> None:
    _, info = detect_provider(ctx({"KAGGLE_KERNEL_RUN_TYPE": "Batch"}, {"/kaggle/working"}))
    assert info.name == "kaggle"
    assert info.confidence == "medium"


def test_env_variable_alone_is_not_enough() -> None:
    provider, info = detect_provider(ctx({"KAGGLE_KERNEL_RUN_TYPE": "Interactive"}))
    assert isinstance(provider, LocalProvider)
    assert info.name == "local"
    assert any("partial Kaggle signals" in n for n in info.notes)


def test_paths_alone_are_not_enough() -> None:
    _, info = detect_provider(ctx({}, KAGGLE_PATHS))
    assert info.name == "local"


def test_plain_machine_is_local_fallback() -> None:
    provider, info = detect_provider(ctx({"HOME": "/home/someone"}))
    assert isinstance(provider, LocalProvider)
    assert info.confidence == "fallback"
    assert info.notes == ()
    assert set(provider.storage_paths()) == {"cwd", "temp"}


def test_env_values_are_never_recorded() -> None:
    context = ctx(
        {
            "KAGGLE_KERNEL_RUN_TYPE": "Interactive; rm -rf /",  # not a plain word
            "KAGGLE_URL_BASE": SENSITIVE_VALUE,
            "KAGGLE_DATA_PROXY_URL": SENSITIVE_VALUE,
        },
        KAGGLE_PATHS,
    )
    _, info = detect_provider(context)
    dumped = json.dumps(asdict(info))
    assert info.details == {}
    assert "abc123" not in dumped
    assert "example.invalid" not in dumped


def test_kaggle_storage_paths() -> None:
    paths = KaggleProvider().storage_paths()
    assert paths["working"] == "/kaggle/working"
    assert paths["input"] == "/kaggle/input"
    assert "temp" in paths


def test_default_context_reads_process_environment() -> None:
    context = DetectionContext.from_environment()
    assert context.path_exists(Path.cwd())


def test_runtime_roots_are_outside_published_output() -> None:
    kaggle_root = KaggleProvider().runtime_root()
    assert not kaggle_root.startswith("/kaggle/working")
    assert kaggle_root.endswith("openvideolab")
    assert LocalProvider().runtime_root().endswith("openvideolab")
