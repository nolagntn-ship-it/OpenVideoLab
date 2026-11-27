import pytest

from openvideolab.dependencies.requirements import (
    UnsupportedRequirementsError,
    normalize_name,
    parse_requirement_names,
)

COMFY_LIKE = """\
comfyui-frontend-package==1.59.6
torch
torchsde
torchvision
numpy>=1.25.0
Pillow>=10.1.0
pydantic~=2.0
PyOpenGL>=3.1.8

#non essential dependencies:
kornia>=0.7.1  # trailing comment
"""


def test_parse_names_in_order() -> None:
    assert parse_requirement_names(COMFY_LIKE) == [
        "comfyui-frontend-package",
        "torch",
        "torchsde",
        "torchvision",
        "numpy",
        "pillow",
        "pydantic",
        "pyopengl",
        "kornia",
    ]


@pytest.mark.parametrize(
    ("raw", "norm"),
    [("Pillow", "pillow"), ("typing_extensions", "typing-extensions"), ("a.b__c", "a-b-c")],
)
def test_normalize(raw: str, norm: str) -> None:
    assert normalize_name(raw) == norm


@pytest.mark.parametrize(
    "line", ["--extra-index-url https://evil.example/simple", "-r other.txt", "-e ."]
)
def test_pip_options_are_rejected(line: str) -> None:
    with pytest.raises(UnsupportedRequirementsError):
        parse_requirement_names(f"torch\n{line}\n")


def test_unparsable_line_is_rejected() -> None:
    with pytest.raises(UnsupportedRequirementsError):
        parse_requirement_names("@@@\n")
