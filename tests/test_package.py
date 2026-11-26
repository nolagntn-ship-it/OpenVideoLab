"""Foundation tests: the package is importable and has no heavy dependencies."""

import sys

import openvideolab


def test_version_is_defined() -> None:
    assert isinstance(openvideolab.__version__, str)
    assert openvideolab.__version__


def test_public_api_is_minimal() -> None:
    assert openvideolab.__all__ == ["__version__"]


def test_import_does_not_pull_heavy_dependencies() -> None:
    """Importing the core package must never import GPU/ML frameworks."""
    heavy_modules = {"torch", "comfy", "diffusers", "transformers", "kaggle"}
    imported = heavy_modules.intersection(sys.modules)
    assert not imported, f"core import pulled heavy modules: {sorted(imported)}"
