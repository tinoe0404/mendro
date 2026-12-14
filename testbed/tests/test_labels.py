"""Tests for fault label schema, FaultLabel model, LabelStore, and safety invariants."""

from __future__ import annotations

import ast
import json
import os
import re
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from testbed.faults.labels import FaultLabel, FaultMode, FaultType, LabelStore
from testbed.tests.conftest import FakeClock


def _valid_payload(**overrides: Any) -> dict[str, Any]:
    data: dict[str, Any] = {
        "schema_version": 1,
        "run_id": "run_001",
        "fault_type": "disk_temp_files",
        "mode": "accelerated",
        "onset_ts": 1000.0,
        "end_ts": 1300.0,
        "params": {"export_per_min": 12.0, "target_disk_pct": 90},
    }
    data.update(overrides)
    return data


class TestFaultLabelModel:
    """Validation and immutability tests for FaultLabel."""

    def test_valid_round_trip_json(self) -> None:
        label = FaultLabel(**_valid_payload())
        raw = label.model_dump_json()
        restored = FaultLabel.model_validate_json(raw)
        assert restored == label

    def test_model_is_frozen(self) -> None:
        label = FaultLabel(**_valid_payload())
        with pytest.raises(ValidationError):
            label.run_id = "other"  # type: ignore[misc]

    @pytest.mark.parametrize("bad_version", [0, 2, -1, "1"])
    def test_rejects_bad_schema_version(self, bad_version: Any) -> None:
        with pytest.raises(ValidationError):
            FaultLabel(**_valid_payload(schema_version=bad_version))

    def test_rejects_unknown_fault_type(self) -> None:
        with pytest.raises(ValidationError):
            FaultLabel(**_valid_payload(fault_type="cpu_burn"))

    def test_rejects_unknown_mode(self) -> None:
        with pytest.raises(ValidationError):
            FaultLabel(**_valid_payload(mode="turbo"))

    @pytest.mark.parametrize(
        "bad_run_id",
        [
            "",
            "../x",
            "a/b",
            "a.b",
            "a" * 65,
            "has space",
            "a\\b",
        ],
    )
    def test_rejects_bad_run_id(self, bad_run_id: str) -> None:
        with pytest.raises(ValidationError):
            FaultLabel(**_valid_payload(run_id=bad_run_id))

    @pytest.mark.parametrize(
        "bad_ts",
        [float("nan"), float("inf"), float("-inf")],
    )
    def test_rejects_non_finite_onset_and_end(self, bad_ts: float) -> None:
        with pytest.raises(ValidationError):
            FaultLabel(**_valid_payload(onset_ts=bad_ts, end_ts=None))
        with pytest.raises(ValidationError):
            FaultLabel(**_valid_payload(onset_ts=1000.0, end_ts=bad_ts))

    @pytest.mark.parametrize("end_ts", [1000.0, 999.0])
    def test_rejects_end_ts_not_greater_than_onset(self, end_ts: float) -> None:
        with pytest.raises(ValidationError):
            FaultLabel(**_valid_payload(onset_ts=1000.0, end_ts=end_ts))

    def test_accepts_none_end_ts(self) -> None:
        label = FaultLabel(**_valid_payload(end_ts=None))
        assert label.end_ts is None

    @pytest.mark.parametrize(
        "bad_params",
        [
            {"flag": True},
            {"flag": False},
            {"text": "abc"},
            {"nan_val": float("nan")},
            {"inf_val": float("inf")},
        ],
    )
    def test_rejects_invalid_params_values(self, bad_params: dict[str, Any]) -> None:
        with pytest.raises(ValidationError):
            FaultLabel(**_valid_payload(params=bad_params))

    def test_rejects_extra_fields(self) -> None:
        with pytest.raises(ValidationError):
            FaultLabel(**_valid_payload(extra_field="nope"))


class TestLabelStore:
    """Safety, lifecycle, and validation tests for LabelStore."""

    def test_start_writes_running_label(self, tmp_path: Path) -> None:
        clock = FakeClock(start=1000.0)
        store = LabelStore(tmp_path, clock=clock)

        label = store.start(
            run_id="run_1",
            fault_type=FaultType.DISK_TEMP_FILES,
            mode=FaultMode.ACCELERATED,
            params={"export_per_min": 12.0},
        )
        assert label.onset_ts == 1000.0
        assert label.end_ts is None

        file_path = tmp_path / "run_1.json"
        assert file_path.exists()
        raw = json.loads(file_path.read_text(encoding="utf-8"))
        assert raw["end_ts"] is None
        assert raw["fault_type"] == "disk_temp_files"

    def test_start_twice_same_run_id_refused_and_unchanged(
        self, tmp_path: Path
    ) -> None:
        clock = FakeClock(start=1000.0)
        store = LabelStore(tmp_path, clock=clock)

        store.start("run_1", FaultType.DISK_LOGS, FaultMode.REALISTIC, {"rate": 1})
        before = (tmp_path / "run_1.json").read_text(encoding="utf-8")

        clock.advance(10.0)
        with pytest.raises(FileExistsError):
            store.start("run_1", FaultType.MEMORY_LEAK, FaultMode.ACCELERATED, {})

        after = (tmp_path / "run_1.json").read_text(encoding="utf-8")
        assert after == before

    def test_complete_sets_end_ts_and_preserves_other_fields(
        self, tmp_path: Path
    ) -> None:
        clock = FakeClock(start=1000.0)
        store = LabelStore(tmp_path, clock=clock)

        started = store.start(
            "run_1", FaultType.MEMORY_LEAK, FaultMode.ACCELERATED, {"kb": 64}
        )
        clock.advance(120.0)
        completed = store.complete("run_1")

        assert completed.schema_version == started.schema_version
        assert completed.run_id == started.run_id
        assert completed.fault_type == started.fault_type
        assert completed.mode == started.mode
        assert completed.onset_ts == started.onset_ts
        assert completed.params == started.params
        assert completed.end_ts == 1120.0
        assert store.load("run_1") == completed

    def test_complete_twice_refused(self, tmp_path: Path) -> None:
        clock = FakeClock(start=1000.0)
        store = LabelStore(tmp_path, clock=clock)
        store.start("run_1", FaultType.SERVICE_DOWN, FaultMode.REALISTIC, {})
        clock.advance(60.0)
        store.complete("run_1")

        clock.advance(60.0)
        with pytest.raises(ValueError, match="already completed"):
            store.complete("run_1")

    def test_complete_unknown_run_refused(self, tmp_path: Path) -> None:
        store = LabelStore(tmp_path, clock=FakeClock(start=1000.0))
        with pytest.raises(FileNotFoundError):
            store.complete("missing_run")

    def test_complete_clock_not_later_than_onset_refused(self, tmp_path: Path) -> None:
        clock = FakeClock(start=1000.0)
        store = LabelStore(tmp_path, clock=clock)
        store.start("run_1", FaultType.CONFIG_ERROR, FaultMode.REALISTIC, {})

        with pytest.raises(ValueError, match="greater than onset_ts"):
            store.complete("run_1")

    def test_load_rejects_corrupted_file(self, tmp_path: Path) -> None:
        store = LabelStore(tmp_path, clock=FakeClock(start=1000.0))
        bad_file = tmp_path / "bad_run.json"
        bad_file.write_text(
            '{"schema_version": 99, "run_id": "bad_run"}', encoding="utf-8"
        )

        with pytest.raises(ValidationError):
            store.load("bad_run")

    def test_list_runs_sorted_and_ignores_non_labels(self, tmp_path: Path) -> None:
        clock = FakeClock(start=1000.0)
        store = LabelStore(tmp_path, clock=clock)
        store.start("run_b", FaultType.DISK_LOGS, FaultMode.REALISTIC, {})
        store.start("run_a", FaultType.DISK_TEMP_FILES, FaultMode.ACCELERATED, {})

        # Non-label and temp files
        (tmp_path / "notes.txt").write_text("ignore", encoding="utf-8")
        (tmp_path / ".tmp_partial.json.tmp").write_text("ignore", encoding="utf-8")
        (tmp_path / "subdir").mkdir()

        assert store.list_runs() == ["run_a", "run_b"]

    def test_missing_labels_dir_raises(self, tmp_path: Path) -> None:
        missing = tmp_path / "does_not_exist"
        with pytest.raises(FileNotFoundError, match="labels_dir"):
            LabelStore(missing, clock=FakeClock(start=1000.0))
        assert not missing.exists()

    def test_symlinked_labels_dir_refused(self, tmp_path: Path) -> None:
        real_dir = tmp_path / "real"
        real_dir.mkdir()
        link_dir = tmp_path / "link_labels"
        os.symlink(real_dir, link_dir)

        with pytest.raises(ValueError, match="symlink"):
            LabelStore(link_dir, clock=FakeClock(start=1000.0))

    def test_symlinked_label_file_refused(self, tmp_path: Path) -> None:
        outside = tmp_path / "outside.json"
        outside.write_text(
            json.dumps(_valid_payload(run_id="sym_run")), encoding="utf-8"
        )
        link_file = tmp_path / "sym_run.json"
        os.symlink(outside, link_file)

        store = LabelStore(tmp_path, clock=FakeClock(start=1000.0))
        with pytest.raises(ValueError, match="symlink"):
            store.load("sym_run")

    def test_traversal_run_id_never_touches_filesystem(self, tmp_path: Path) -> None:
        labels_dir = tmp_path / "labels"
        labels_dir.mkdir()
        store = LabelStore(labels_dir, clock=FakeClock(start=1000.0))

        with pytest.raises(ValidationError):
            store.start("../escape", FaultType.DISK_LOGS, FaultMode.REALISTIC, {})
        assert not (tmp_path / "escape.json").exists()

        with pytest.raises(ValueError):
            store.load("../escape")


class TestLabelStoreAtomicity:
    """Failed atomic writes leave no stray temp file."""

    def test_failed_os_replace_leaves_no_files(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        clock = FakeClock(start=1000.0)
        store = LabelStore(tmp_path, clock=clock)
        store.start("atomic_run", FaultType.DISK_TEMP_FILES, FaultMode.ACCELERATED, {})
        clock.advance(10.0)

        def failing_replace(src: Any, dst: Any) -> None:
            raise OSError("Simulated disk full")

        monkeypatch.setattr(os, "replace", failing_replace)

        with pytest.raises(OSError, match="Simulated disk full"):
            store.complete("atomic_run")

        assert [p.name for p in tmp_path.iterdir()] == ["atomic_run.json"]

    def test_start_exclusive_create_atomically_even_if_exists_returns_false(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """With Path.exists() monkeypatched to False while file exists, start() raises FileExistsError,

        the original file is byte-identical, and no temp file is left.
        """
        store = LabelStore(tmp_path, clock=FakeClock(start=1000.0))
        store.start("dup_run", FaultType.DISK_TEMP_FILES, FaultMode.REALISTIC, {"a": 1})
        target = tmp_path / "dup_run.json"
        original_bytes = target.read_bytes()

        monkeypatch.setattr(Path, "exists", lambda self: False)

        with pytest.raises(FileExistsError):
            store.start("dup_run", FaultType.MEMORY_LEAK, FaultMode.ACCELERATED, {})

        assert target.read_bytes() == original_bytes
        assert [p.name for p in tmp_path.iterdir()] == ["dup_run.json"]

    def test_complete_with_extra_params_preserves_existing_and_writes_atomically(
        self, tmp_path: Path
    ) -> None:
        clock = FakeClock(start=1000.0)
        store = LabelStore(tmp_path, clock=clock)
        store.start(
            "abort_run",
            FaultType.MEMORY_LEAK,
            FaultMode.ACCELERATED,
            {"target_ram_mb": 1500},
        )
        clock.advance(42.0)
        completed = store.complete("abort_run", extra_params={"abort_ts": 1042.0})
        assert completed.end_ts == 1042.0
        assert completed.params == {"target_ram_mb": 1500, "abort_ts": 1042.0}
        reloaded = store.load("abort_run")
        assert reloaded == completed
        assert [p.name for p in tmp_path.iterdir()] == ["abort_run.json"]


class TestNoDeletionInFaultsPackage:
    """AST test: testbed/faults contains no deletion calls."""

    def test_no_delete_calls_in_faults(self) -> None:
        faults_dir = Path(__file__).resolve().parent.parent / "faults"
        py_files = list(faults_dir.rglob("*.py"))
        assert py_files, "No python files found under testbed/faults/"

        forbidden_names = {"unlink", "rmtree", "remove", "rmdir", "truncate"}
        violations: list[str] = []

        for py_file in py_files:
            tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
            for node in ast.walk(tree):
                if isinstance(node, ast.Call):
                    func = node.func
                    if isinstance(func, ast.Attribute) and func.attr in forbidden_names:
                        violations.append(
                            f"{py_file.name}:{node.lineno}: .{func.attr}()"
                        )
                    elif isinstance(func, ast.Name) and func.id in forbidden_names:
                        violations.append(f"{py_file.name}:{node.lineno}: {func.id}()")

        assert not violations, (
            "Deletion calls are forbidden in testbed/faults:\n" + "\n".join(violations)
        )


class TestFaultLabelContract:
    """Contract test against docs/examples/fault_label_example.json and docs/fault_label_schema.md."""

    def test_example_validates_and_matches_schema_doc(self) -> None:
        repo_root = Path(__file__).resolve().parent.parent.parent
        example_path = repo_root / "docs" / "examples" / "fault_label_example.json"
        schema_path = repo_root / "docs" / "fault_label_schema.md"

        raw_json = example_path.read_text(encoding="utf-8")
        label = FaultLabel.model_validate_json(raw_json)
        assert label.schema_version == 1
        assert label.end_ts is not None
        assert label.end_ts > label.onset_ts

        schema_text = schema_path.read_text(encoding="utf-8")

        # Parse field names from section 3 table: | `field_name` | ...
        fields_section = schema_text.split("## 3. Fields")[1].split("## 4.")[0]
        doc_fields = set(
            re.findall(r"^\|\s*`([a-z_]+)`\s*\|", fields_section, re.MULTILINE)
        )
        model_fields = set(FaultLabel.model_fields.keys())
        assert doc_fields == model_fields, (
            f"Schema doc fields {doc_fields} != model fields {model_fields}"
        )

        # Parse fault_type values from section 4 table
        faults_section = schema_text.split("## 4. Allowed")[1].split("## 5.")[0]
        doc_faults = set(
            re.findall(r"^\|\s*`([a-z_]+)`\s*\|", faults_section, re.MULTILINE)
        )
        enum_faults = {ft.value for ft in FaultType}
        assert doc_faults == enum_faults, (
            f"Schema doc fault_types {doc_faults} != FaultType enum {enum_faults}"
        )


class TestFaultsBoundaryAndImportSafety:
    """testbed/faults imports nothing from mendro, testbed.shopapp, or testbed.load."""

    def test_faults_boundary_imports(self) -> None:
        faults_dir = Path(__file__).resolve().parent.parent / "faults"
        py_files = list(faults_dir.rglob("*.py"))
        assert py_files

        forbidden_prefixes = ("mendro", "testbed.shopapp", "testbed.load")
        violations: list[str] = []

        for py_file in py_files:
            tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        if any(
                            alias.name == p or alias.name.startswith(f"{p}.")
                            for p in forbidden_prefixes
                        ):
                            violations.append(
                                f"{py_file.name}:{node.lineno}: import {alias.name}"
                            )
                elif (
                    isinstance(node, ast.ImportFrom)
                    and node.module
                    and any(
                        node.module == p or node.module.startswith(f"{p}.")
                        for p in forbidden_prefixes
                    )
                ):
                    violations.append(
                        f"{py_file.name}:{node.lineno}: from {node.module}"
                    )

        assert not violations, "Forbidden imports in testbed/faults:\n" + "\n".join(
            violations
        )

    def test_import_faults_has_no_side_effects(self) -> None:
        import signal
        import sys
        import threading

        sigint_before = signal.getsignal(signal.SIGINT)
        sigterm_before = signal.getsignal(signal.SIGTERM)
        threads_before = set(threading.enumerate())

        mods = [k for k in sys.modules if k.startswith("testbed.faults")]
        saved = {k: sys.modules.pop(k) for k in mods}
        try:
            import testbed.faults
            import testbed.faults.labels  # noqa: F401

            assert signal.getsignal(signal.SIGINT) is sigint_before
            assert signal.getsignal(signal.SIGTERM) is sigterm_before
            assert set(threading.enumerate()) == threads_before
        finally:
            for k in list(sys.modules):
                if k.startswith("testbed.faults"):
                    sys.modules.pop(k, None)
            sys.modules.update(saved)
