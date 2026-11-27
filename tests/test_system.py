from pathlib import Path

import pytest

from conftest import FakeRunner, fixture_text
from openvideolab.hardware import system
from openvideolab.hardware.system import (
    parse_cgroup_memory_limit,
    parse_cpuinfo,
    parse_meminfo,
    probe_cpu,
    probe_memory,
    probe_python,
    probe_storage,
)


def test_parse_meminfo() -> None:
    info = parse_meminfo(fixture_text("meminfo.txt"))
    assert info["MemTotal"] == 32873068 * 1024
    assert info["MemAvailable"] == 30500000 * 1024


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("max\n", None),
        ("17179869184\n", 17179869184),
        ("9223372036854771712\n", None),  # cgroup v1 "unlimited"
        ("", None),
        ("not-a-number", None),
    ],
)
def test_parse_cgroup_memory_limit(text: str, expected: int | None) -> None:
    assert parse_cgroup_memory_limit(text) == expected


def test_parse_cpuinfo_counts_physical_cores() -> None:
    physical, model = parse_cpuinfo(fixture_text("cpuinfo.txt"))
    assert physical == 2  # 4 logical processors, 2 (physical id, core id) pairs
    assert model == "Intel(R) Xeon(R) CPU @ 2.00GHz"


def test_parse_cpuinfo_without_topology_is_unknown() -> None:
    physical, model = parse_cpuinfo("processor : 0\nmodel name : Some CPU\n")
    assert physical is None
    assert model == "Some CPU"


def _linux_root(tmp_path: Path, *, cgroup: str | None = None) -> Path:
    (tmp_path / "proc").mkdir()
    (tmp_path / "proc/meminfo").write_text(fixture_text("meminfo.txt"))
    (tmp_path / "proc/cpuinfo").write_text(fixture_text("cpuinfo.txt"))
    if cgroup is not None:
        (tmp_path / "sys/fs/cgroup").mkdir(parents=True)
        (tmp_path / "sys/fs/cgroup/memory.max").write_text(cgroup)
    return tmp_path


def test_probe_memory_linux_with_cgroup_limit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(system.platform, "system", lambda: "Linux")
    memory, failures = probe_memory(_linux_root(tmp_path, cgroup="17179869184\n"))
    assert failures == []
    assert memory.total_bytes == 32873068 * 1024
    assert memory.cgroup_limit_bytes == 17179869184
    assert memory.source == "/proc/meminfo"


def test_probe_memory_unavailable(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(system.platform, "system", lambda: "Linux")
    monkeypatch.setattr(system, "_optional_psutil", lambda: None)
    memory, failures = probe_memory(tmp_path)  # no /proc/meminfo
    assert memory.total_bytes is None
    assert failures[0].kind == "unavailable"


def test_probe_cpu_linux(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(system.platform, "system", lambda: "Linux")
    cpu, failures = probe_cpu(FakeRunner(), _linux_root(tmp_path))
    assert failures == []
    assert cpu.physical_cores == 2
    assert cpu.logical_cores is not None


def test_probe_cpu_unknown_physical_cores(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(system.platform, "system", lambda: "Windows")
    monkeypatch.setattr(system, "_optional_psutil", lambda: None)
    cpu, failures = probe_cpu(FakeRunner())  # powershell "not found"
    assert cpu.physical_cores is None
    assert {f.kind for f in failures} == {"not_found", "unavailable"}


def test_probe_storage(tmp_path: Path) -> None:
    results, failures = probe_storage({"here": str(tmp_path), "gone": str(tmp_path / "nope")})
    assert failures == []
    here, gone = results
    assert here.exists
    assert here.total_bytes is not None
    assert here.free_bytes is not None
    assert not gone.exists
    assert gone.free_bytes is None


def test_probe_python_reads_metadata_without_importing() -> None:
    info = probe_python()
    assert info.version.count(".") == 2
    assert info.packages["openvideolab"] is not None
    assert "torch" in info.packages


def test_probe_storage_flags_shared_filesystem(tmp_path: Path) -> None:
    a = tmp_path / "a"
    b = tmp_path / "b"
    a.mkdir()
    b.mkdir()
    results, _ = probe_storage({"first": str(a), "second": str(b)})
    first, second = results
    assert first.same_filesystem_as is None
    assert second.same_filesystem_as == "first"
