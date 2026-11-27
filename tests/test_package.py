"""Foundation tests: the package is importable and has no heavy dependencies."""

import subprocess
import sys

import openvideolab


def test_version_is_defined() -> None:
    assert isinstance(openvideolab.__version__, str)
    assert openvideolab.__version__


def test_public_api_is_minimal() -> None:
    assert openvideolab.__all__ == ["__version__"]


def test_import_does_not_pull_heavy_dependencies() -> None:
    """Importing the package and its diagnostics must never import heavy/provider modules.

    Runs in a fresh interpreter so other tests cannot affect ``sys.modules``.
    """
    code = (
        "import sys, openvideolab, openvideolab.hardware, openvideolab.providers, "
        "openvideolab.diagnostics, openvideolab.runtime, openvideolab.execution, "
        "openvideolab.dependencies; "
        "heavy = {'torch', 'comfy', 'diffusers', 'transformers', 'kaggle', 'kaggle_secrets', "
        "'psutil', 'numpy'}; "
        "print(sorted(heavy.intersection(sys.modules)))"
    )
    result = subprocess.run(  # noqa: S603
        [sys.executable, "-c", code], capture_output=True, text=True, check=True
    )
    assert result.stdout.strip() == "[]"
