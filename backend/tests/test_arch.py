import importlib
import sys


def test_models_have_no_dependencies_on_other_mendro_layers() -> None:
    # Ensure mendro.models imports only standard library or pydantic/external
    modules_before = set(sys.modules.keys())
    importlib.import_module("mendro.models")

    forbidden_prefixes = [
        "mendro.config",
        "mendro.evidence",
        "mendro.verifier",
        "mendro.planners",
        "mendro.matcher",
        "mendro.explain",
        "mendro.executor",
        "mendro.detector",
        "mendro.collector",
        "mendro.notify",
        "mendro.storage",
        "mendro.api",
    ]

    loaded_forbidden = [
        mod
        for mod in sys.modules
        if any(mod == p or mod.startswith(p + ".") for p in forbidden_prefixes)
        and mod not in modules_before
    ]
    assert not loaded_forbidden, f"mendro.models loaded forbidden modules: {loaded_forbidden}"


def test_collector_has_no_dependencies_on_forbidden_mendro_layers() -> None:
    modules_before = set(sys.modules.keys())
    importlib.import_module("mendro.collector.ports")
    importlib.import_module("mendro.collector.fakes")

    forbidden_prefixes = [
        "mendro.verifier",
        "mendro.planners",
        "mendro.matcher",
        "mendro.explain",
        "mendro.api",
        "mendro.notify",
        "mendro.executor",
        "mendro.storage",
        "mendro.evidence",
    ]

    loaded_forbidden = [
        mod
        for mod in sys.modules
        if any(mod == p or mod.startswith(p + ".") for p in forbidden_prefixes)
        and mod not in modules_before
    ]
    assert not loaded_forbidden, f"mendro.collector loaded forbidden modules: {loaded_forbidden}"


def test_storage_has_no_dependencies_on_forbidden_mendro_layers() -> None:
    modules_before = set(sys.modules.keys())
    importlib.import_module("mendro.storage")

    forbidden_prefixes = [
        "mendro.collector",
        "mendro.verifier",
        "mendro.planners",
        "mendro.matcher",
        "mendro.explain",
        "mendro.api",
        "mendro.notify",
        "mendro.executor",
        "mendro.evidence",
        "mendro.config",
    ]

    loaded_forbidden = [
        mod
        for mod in sys.modules
        if any(mod == p or mod.startswith(p + ".") for p in forbidden_prefixes)
        and mod not in modules_before
    ]
    assert not loaded_forbidden, f"mendro.storage loaded forbidden modules: {loaded_forbidden}"


def test_detector_has_no_dependencies_on_forbidden_mendro_layers() -> None:
    modules_before = set(sys.modules.keys())
    importlib.import_module("mendro.detector")
    importlib.import_module("mendro.detector.types")
    importlib.import_module("mendro.detector.ports")
    importlib.import_module("mendro.detector.features")
    importlib.import_module("mendro.detector.limits")
    importlib.import_module("mendro.detector.fakes")
    importlib.import_module("mendro.detector.synthetic")
    importlib.import_module("mendro.detector.thresholds")
    importlib.import_module("mendro.detector.model")

    forbidden_prefixes = [
        "mendro.collector",
        "mendro.storage",
        "mendro.verifier",
        "mendro.planners",
        "mendro.matcher",
        "mendro.explain",
        "mendro.api",
        "mendro.notify",
        "mendro.executor",
        "mendro.evidence",
    ]

    loaded_forbidden = [
        mod
        for mod in sys.modules
        if any(mod == p or mod.startswith(p + ".") for p in forbidden_prefixes)
        and mod not in modules_before
    ]
    assert not loaded_forbidden, f"mendro.detector loaded forbidden modules: {loaded_forbidden}"


def test_sklearn_only_imported_by_detector_model() -> None:
    # Verify importing detector.thresholds does not pull in sklearn
    modules_before = set(sys.modules.keys())
    importlib.import_module("mendro.detector.thresholds")
    loaded_sklearn = [mod for mod in sys.modules if mod == "sklearn" or mod.startswith("sklearn.")]
    # If sklearn was not imported before, it should not be imported by thresholds
    if "sklearn" not in modules_before:
        assert not loaded_sklearn, f"thresholds loaded sklearn: {loaded_sklearn}"


def test_matplotlib_only_imported_by_report_figures() -> None:
    # Verify importing detector.report does not pull in matplotlib
    modules_before = set(sys.modules.keys())
    importlib.import_module("mendro.detector.report")
    loaded_matplotlib = [
        mod for mod in sys.modules if mod == "matplotlib" or mod.startswith("matplotlib.")
    ]
    if "matplotlib" not in modules_before:
        assert not loaded_matplotlib, f"report loaded matplotlib: {loaded_matplotlib}"


def test_support_has_no_dependencies_on_other_mendro_layers() -> None:
    # Ensure mendro.support imports only standard library
    modules_before = set(sys.modules.keys())
    importlib.import_module("mendro.support")
    importlib.import_module("mendro.support.guard")

    forbidden_prefixes = [
        "mendro.config",
        "mendro.evidence",
        "mendro.verifier",
        "mendro.planners",
        "mendro.matcher",
        "mendro.explain",
        "mendro.executor",
        "mendro.detector",
        "mendro.collector",
        "mendro.notify",
        "mendro.storage",
        "mendro.api",
        "mendro.models",
    ]

    loaded_forbidden = [
        mod
        for mod in sys.modules
        if any(mod == p or mod.startswith(p + ".") for p in forbidden_prefixes)
        and mod not in modules_before
    ]
    assert not loaded_forbidden, f"mendro.support loaded forbidden modules: {loaded_forbidden}"
