"""Live-check CLI scoring stored SQLite samples and fault labels against 0012 criteria."""

from __future__ import annotations

import argparse
import csv
import re
from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path

from mendro.collector.labels import FaultLabelSchema, load_fault_label
from mendro.config.loader import DEFAULT_POLICY_PATH, load_policy
from mendro.config.settings import DetectorSettings
from mendro.detector.criteria import (
    CARVE_OUT_FAULTS,
    EPISODE_MIN_DETECTED,
    EPISODE_TARGET_VALID,
    SOAK_MAX_READY_18H,
)
from mendro.detector.limits import FixedLimits
from mendro.detector.replay import (
    EpisodeInput,
    EpisodeResult,
    ReplaySample,
    SoakResult,
    replay_stream,
    score_episode,
    score_soak,
)
from mendro.main import thresholds_from_policy
from mendro.storage.sample_repository import SqliteSampleRepository, StorageError

_HEARTBEAT_RE = re.compile(
    r"ts=(?P<ts>\S+)\s+samples=(?P<samples>\d+)\s+mode=(?P<mode>cold_start|model)\s+"
    r"incident=(?P<incident>none|open|confirmed)\s+collect_failures=(?P<collect_failures>\d+)\s+"
    r"retrain_ok=(?P<retrain_ok>\d+)\s+retrain_insufficient=(?P<retrain_insufficient>\d+)\s+"
    r"retrain_starved=(?P<retrain_starved>\d+)\s+last_trained=(?P<last_trained>\S+)"
)
_ALL_FAULTS: tuple[str, ...] = (
    "disk_temp_files",
    "disk_logs",
    "memory_leak",
    "service_down",
    "config_error",
)


@dataclass(frozen=True)
class HeartbeatSummary:
    """Parsed summary of heartbeat lines for Stability evaluation."""

    lines_parsed: int
    max_collect_failures: int
    retrain_ok: int
    retrain_starved_after_first: int
    stability_ok: bool


@dataclass(frozen=True)
class ScoredEpisodeRow:
    """EpisodeResult combined with 0012 abort scoring."""

    result: EpisodeResult
    aborted: bool
    detected: bool


def parse_heartbeat_log(lines: Iterable[str]) -> HeartbeatSummary:
    """Parse 9-field heartbeat lines per docs/heartbeat_format.md."""
    parsed = 0
    max_cf = 0
    last_retrain_ok = 0
    starved_at_first_retrain: int | None = None
    last_starved = 0

    for raw in lines:
        m = _HEARTBEAT_RE.search(raw)
        if not m:
            continue
        parsed += 1
        cf = int(m.group("collect_failures"))
        r_ok = int(m.group("retrain_ok"))
        r_starved = int(m.group("retrain_starved"))
        if cf > max_cf:
            max_cf = cf
        last_retrain_ok = r_ok
        last_starved = r_starved
        if r_ok >= 1 and starved_at_first_retrain is None:
            starved_at_first_retrain = r_starved

    starved_after_first = (
        max(0, last_starved - starved_at_first_retrain)
        if starved_at_first_retrain is not None
        else 0
    )
    stability_ok = parsed > 0 and max_cf == 0 and starved_after_first == 0
    return HeartbeatSummary(
        lines_parsed=parsed,
        max_collect_failures=max_cf,
        retrain_ok=last_retrain_ok,
        retrain_starved_after_first=starved_after_first,
        stability_ok=stability_ok,
    )


def _apply_abort_rule(ep_res: EpisodeResult, label: FaultLabelSchema) -> ScoredEpisodeRow:
    abort_ts = label.params.get("abort_ts")
    if abort_ts is None or not ep_res.valid:
        return ScoredEpisodeRow(result=ep_res, aborted=False, detected=ep_res.detected)
    first_ready_ts = (
        ep_res.onset_ts + ep_res.time_to_ready_s if ep_res.time_to_ready_s is not None else None
    )
    detected = first_ready_ts is not None and float(abort_ts) >= first_ready_ts
    return ScoredEpisodeRow(result=ep_res, aborted=True, detected=detected)


def _load_labels(labels_dir: Path) -> list[FaultLabelSchema]:
    labels = [load_fault_label(p) for p in sorted(labels_dir.glob("*.json"))]
    labels.sort(key=lambda lbl: lbl.onset_ts)
    return labels


def _write_csv(out_csv: Path, rows: Sequence[ScoredEpisodeRow]) -> None:
    out_csv.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = [
        "fault_type",
        "run_id",
        "onset_ts",
        "end_ts",
        "valid",
        "invalid_reason",
        "mode_at_onset",
        "aborted",
        "detected",
        "time_to_open_s",
        "time_to_ready_s",
        "ready_source",
        "cleared",
        "cleared_ts",
        "model_share",
    ]
    with out_csv.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        for item in rows:
            r = item.result
            writer.writerow(
                {
                    "fault_type": r.fault_type,
                    "run_id": r.run_id,
                    "onset_ts": r.onset_ts,
                    "end_ts": "" if r.end_ts is None else r.end_ts,
                    "valid": r.valid,
                    "invalid_reason": r.invalid_reason or "",
                    "mode_at_onset": r.mode_at_onset.value,
                    "aborted": item.aborted,
                    "detected": item.detected,
                    "time_to_open_s": "" if r.time_to_open_s is None else f"{r.time_to_open_s:.1f}",
                    "time_to_ready_s": (
                        "" if r.time_to_ready_s is None else f"{r.time_to_ready_s:.1f}"
                    ),
                    "ready_source": r.ready_source.value if r.ready_source else "",
                    "cleared": r.cleared,
                    "cleared_ts": "" if r.cleared_ts is None else r.cleared_ts,
                    "model_share": "" if r.model_share is None else f"{r.model_share:.3f}",
                }
            )


def _print_report(
    policy_path: Path,
    limits: FixedLimits,
    rows: Sequence[ScoredEpisodeRow],
    soak: SoakResult,
    hb_summary: HeartbeatSummary | None,
) -> None:
    print(f"Policy: {policy_path}")
    print(
        f"Thresholds: cpu_pct={limits.cpu_pct} ram_pct={limits.ram_pct} "
        f"disk_pct={limits.disk_pct} disk_growth_pct_per_min={limits.disk_growth_pct_per_min}"
    )
    print("\n=== Episodes ===")
    for item in rows:
        r = item.result
        status = "VALID" if r.valid else f"REJECTED({r.invalid_reason})"
        src = r.ready_source.value.upper() if r.ready_source else "-"
        t_open = f"{r.time_to_open_s:.1f}s" if r.time_to_open_s is not None else "-"
        t_ready = f"{r.time_to_ready_s:.1f}s" if r.time_to_ready_s is not None else "-"
        t_clr = (
            f"{(r.cleared_ts - (r.end_ts if r.end_ts is not None else r.onset_ts)):.1f}s"
            if r.cleared and r.cleared_ts is not None
            else "-"
        )
        print(
            f"{r.fault_type:16s} {r.run_id:36s} {status:24s} "
            f"open={t_open:7s} ready={t_ready:7s} src={src:5s} "
            f"detected={item.detected} cleared={r.cleared}({t_clr}) aborted={item.aborted}"
        )

    rejected_counts: Counter[str] = Counter()
    valid_counts: Counter[str] = Counter()
    detected_counts: Counter[str] = Counter()
    for item in rows:
        ft = item.result.fault_type
        if not item.result.valid:
            rejected_counts[ft] += 1
            continue
        valid_counts[ft] += 1
        if item.detected:
            detected_counts[ft] += 1

    if rejected_counts:
        print("\n=== Rejected Episodes (Rerun Commands) ===")
        for item in rows:
            if not item.result.valid:
                print(f"  {item.result.run_id}: {item.result.invalid_reason}")
        for ft, cnt in sorted(rejected_counts.items()):
            print(f"  python -m testbed.episodes --only {ft}:{cnt}")

    print("\n=== Per-Fault Summary ===")
    for ft in _ALL_FAULTS:
        print(
            f"{ft:16s} valid={valid_counts[ft]}/{EPISODE_TARGET_VALID} "
            f"detected={detected_counts[ft]}"
        )

    print("\n=== Soak Summary ===")
    print(
        f"hours={soak.hours:.2f} ready_per_h={soak.readys_per_hour:.4f} ({soak.readys}) "
        f"opens_per_h={soak.opens_per_hour:.4f} ({soak.opens}) gaps={soak.gap_count}"
    )
    if hb_summary is None:
        print("retrains: not available from DB")
        print(
            "Run on VM to inspect heartbeats: "
            'journalctl -u mendro-agent.service -o cat --no-pager | grep " ts="'
        )
    else:
        print(
            f"retrains: retrain_ok={hb_summary.retrain_ok} "
            f"retrain_starved_after_first={hb_summary.retrain_starved_after_first} "
            f"max_collect_failures={hb_summary.max_collect_failures}"
        )

    print("\n=== 0012 Criteria ===")
    print("Linux metrics: MANUAL (verified in V2-2)")
    if hb_summary is None:
        print("Stability: MANUAL (pass --heartbeat-log to evaluate)")
    else:
        stab = "PASS" if hb_summary.stability_ok else "FAIL"
        print(f"Stability: {stab}")
    soak_verdict = "PASS" if soak.readys <= SOAK_MAX_READY_18H else "FAIL"
    print(f"Soak false alarms: {soak_verdict} ({soak.readys} <= {SOAK_MAX_READY_18H})")
    for ft in _ALL_FAULTS:
        if detected_counts[ft] >= EPISODE_MIN_DETECTED:
            verdict = "PASS"
        elif ft in CARVE_OUT_FAULTS:
            verdict = "FINDING"
        else:
            verdict = "FAIL"
        print(f"Detection ({ft}): {verdict} ({detected_counts[ft]}/{valid_counts[ft]})")
    detected_items = [i for i in rows if i.result.valid and i.detected]
    clr_ok = all(i.result.cleared for i in detected_items)
    print(f"Clearing: {'PASS' if clr_ok else 'FAIL'}")
    print("Offline: MANUAL")


def _parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="python -m mendro.livecheck",
        description="Score stored live Mendro DB samples and fault labels against 0012 criteria.",
    )
    parser.add_argument("--db", required=True, type=Path)
    parser.add_argument("--labels", required=True, type=Path)
    parser.add_argument("--soak-start", required=True, type=float)
    parser.add_argument("--out-csv", required=True, type=Path)
    parser.add_argument("--policy", default=str(DEFAULT_POLICY_PATH), type=Path)
    parser.add_argument("--heartbeat-log", default=None, type=Path)
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entrypoint for `python -m mendro.livecheck`."""
    args = _parse_args(argv)
    if not args.labels.exists() or not args.labels.is_dir():
        print(f"Error: labels folder does not exist: {args.labels}")
        return 1

    try:
        repo = SqliteSampleRepository(args.db, read_only=True)
    except StorageError as exc:
        print(f"Error: {exc}")
        return 1

    try:
        scored = repo.range_scored(0.0, 1e12)
    finally:
        repo.close()

    policy = load_policy(args.policy)
    limits = FixedLimits.from_thresholds(thresholds_from_policy(policy))
    settings = DetectorSettings()
    replay_inputs = [
        ReplaySample(
            sample=r.sample,
            anomaly_score=r.anomaly_score,
            detection_level=r.detection_level,
        )
        for r in scored
    ]
    replayed = replay_stream(replay_inputs, settings=settings, limits=limits)
    labels = _load_labels(args.labels)

    episode_rows: list[ScoredEpisodeRow] = []
    for idx, lbl in enumerate(labels):
        next_onset = labels[idx + 1].onset_ts if idx + 1 < len(labels) else None
        ep_res = score_episode(
            replayed,
            EpisodeInput(
                run_id=lbl.run_id,
                fault_type=lbl.fault_type,
                onset_ts=lbl.onset_ts,
                end_ts=lbl.end_ts,
            ),
            max_gap_s=settings.max_gap_s,
            next_onset_ts=next_onset,
        )
        episode_rows.append(_apply_abort_rule(ep_res, lbl))

    soak = score_soak(replayed, soak_start_ts=args.soak_start, max_gap_s=settings.max_gap_s)
    hb_summary: HeartbeatSummary | None = None
    if args.heartbeat_log is not None:
        hb_lines = args.heartbeat_log.read_text(encoding="utf-8").splitlines()
        hb_summary = parse_heartbeat_log(hb_lines)

    _write_csv(args.out_csv, episode_rows)
    _print_report(args.policy, limits, episode_rows, soak, hb_summary)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
