"""Offline campaign reconciliation using independently generated synthetic artifacts."""
import pytest

from scripts import agent_timeframe_registry as tf
from scripts import agent_native_mtf_campaign as campaign
from tests.test_agent_native_mtf_evidence import synthetic, pack


def setup():
    e = synthetic()
    r = e["capture"]
    now = r["as_of_utc"]
    # Move receipt/cutoff to :10 while retaining the same closed intervals.
    from scripts import agent_daily_session_calendar as cal
    pr, cr = e["profile_utf8"].encode(), e["calendar_utf8"].encode()
    start = now//60*60+10
    for clock in ("clock_check_before", "clock_check_after"):
        r[clock].update(raw_tick_time=start, corrected_tick_utc=start, host_utc=start)
    r["as_of_utc"] = start
    for row in r["frames"]:
        o = row["observation"]
        o.update(received_at_utc=start, as_of_utc=start)
        row["boundary"] = (cal.verify_daily_boundary(cr, pr, e["profile_sha256"], o)
                           if o["timeframe"] == "D1"
                           else tf.validate_closed_boundary(pr, e["profile_sha256"], o))
    p = {"schema": 1, "model": campaign.MODEL, "profile_sha256": e["profile_sha256"],
         "calendar_sha256": e["calendar_sha256"], "server_offset_seconds": 0,
         "declared_at_utc": start-1, "start_utc": start, "slot_count": 3,
         "cadence_seconds": 60}
    raw = tf.encoded(p)
    artifact, sha, _, _ = pack(e)
    return p, raw, tf.digest(raw), pr, cr, (1, artifact, sha)


def test_slot_reconciliation_distinguishes_observed_missing_open_and_future():
    p, raw, sha, pr, cr, entry = setup()
    start = p["start_utc"]
    r = campaign.reconcile(raw, sha, pr, cr, [entry], start+60)
    assert [s["status"] for s in r["slots"]] == ["COMPLETE_ARTIFACT", "OPEN_WINDOW", "NOT_DUE"]
    final = campaign.reconcile(raw, sha, pr, cr, [entry], start+180)
    assert final["counts"]["MISSING_EVIDENCE"] == 2 and final["all_slots_elapsed"]
    assert not final["training_authorized"] and not final["new_order_authorized"]
    assert final == campaign.reconcile(raw, sha, pr, cr, [entry], start+180)


def test_rejects_backdated_assignment_duplicate_and_future_evidence():
    p, raw, sha, pr, cr, entry = setup()
    start = p["start_utc"]
    for entries, cutoff in (([(2, *entry[1:])], start+120),
                            ([entry, entry], start+120), ([entry], start-1)):
        with pytest.raises(ValueError):
            campaign.reconcile(raw, sha, pr, cr, entries, cutoff)


@pytest.mark.parametrize("field,value", [("slot_count", 301), ("cadence_seconds", 15),
                                         ("server_offset_seconds", 1), ("start_utc", 1)])
def test_invalid_plan_rejected_even_if_repinned(field, value):
    p, _, _, pr, cr, _ = setup()
    p[field] = value
    raw = tf.encoded(p)
    with pytest.raises(ValueError):
        campaign.parse_plan(raw, tf.digest(raw), pr, cr)


def test_catalog_remains_operator_only():
    from pathlib import Path
    from scripts import agent_capability_contracts as contracts

    config = Path(campaign.__file__).resolve().parents[1]/"config"/"intelligence"
    caps = contracts.registry((config/"capabilities.json").read_bytes())
    allowed = contracts.permissions((config/"permissions.json").read_bytes(), caps)
    assert [k for k, v in caps.items() if "scripts/agent_native_mtf_campaign.py" in v["modules"]] == ["capture"]
    assert "capture" not in allowed

def prior_checkpoint(raw, sha, pr, cr, entries, cutoff):
    obj = campaign.checkpoint(raw, sha, pr, cr, entries, cutoff)
    data = tf.encoded(obj)
    return {"previous_raw": data, "previous_sha256": tf.digest(data)}


def test_checkpoint_recovery_and_exclusive_publication(tmp_path):
    import json

    p, raw, sha, pr, cr, entry = setup()
    start = p["start_utc"]
    first = tmp_path/"checkpoint-1.json"
    receipt = campaign.publish_checkpoint(first, raw, sha, pr, cr, [entry], start)
    retained = first.read_bytes()
    assert receipt["checkpoint_sha256"] == tf.digest(retained)
    assert json.loads(retained)["sequence"] == 1
    previous = {"previous_raw": retained, "previous_sha256": receipt["checkpoint_sha256"]}
    second = tmp_path/"checkpoint-2.json"
    next_receipt = campaign.publish_checkpoint(second, raw, sha, pr, cr, [entry],
                                                start+180, **previous)
    result = json.loads(second.read_bytes())
    assert next_receipt["sequence"] == 2
    assert result["previous_checkpoint_sha256"] == receipt["checkpoint_sha256"]
    assert result["reconciliation"]["counts"]["MISSING_EVIDENCE"] == 2
    assert result["reconciliation"]["counts"]["COMPLETE_ARTIFACT"] == 1
    assert not result["historical_availability_verified"] and not result["new_order_authorized"]
    assert result == campaign.checkpoint(raw, sha, pr, cr, [entry], start+180, **previous)
    with pytest.raises(FileExistsError):
        campaign.publish_checkpoint(second, raw, sha, pr, cr, [entry], start+180, **previous)
    assert first.read_bytes() == retained
    assert next_receipt["checkpoint_sha256"] == tf.digest(second.read_bytes())


def test_checkpoint_cannot_erase_previously_retained_artifact():
    p, raw, sha, pr, cr, entry = setup()
    start = p["start_utc"]
    previous = prior_checkpoint(raw, sha, pr, cr, [entry], start)
    with pytest.raises(ValueError, match="missing or replaced"):
        campaign.checkpoint(raw, sha, pr, cr, [], start+60, **previous)


def test_checkpoint_cannot_backfill_closed_missing_slot():
    p, raw, sha, pr, cr, entry = setup()
    start = p["start_utc"]
    previous = prior_checkpoint(raw, sha, pr, cr, [], start+60)
    with pytest.raises(ValueError, match="closed missing slot"):
        campaign.checkpoint(raw, sha, pr, cr, [entry], start+120, **previous)


def test_checkpoint_can_complete_previously_open_slot():
    p, raw, sha, pr, cr, entry = setup()
    start = p["start_utc"]
    previous = prior_checkpoint(raw, sha, pr, cr, [], start)
    result = campaign.checkpoint(raw, sha, pr, cr, [entry], start+60, **previous)
    assert result["reconciliation"]["slots"][0]["status"] == "COMPLETE_ARTIFACT"
    assert result["sequence"] == 2
    assert not result["historical_availability_verified"]


@pytest.mark.parametrize("change", ["pin", "report", "authority", "clock", "plan", "noncanonical"])
def test_checkpoint_rejects_invalid_predecessor(change):
    import json

    p, raw, sha, pr, cr, entry = setup()
    start = p["start_utc"]
    previous = prior_checkpoint(raw, sha, pr, cr, [entry], start)
    obj = json.loads(previous["previous_raw"])
    cutoff = start+60
    if change == "pin":
        previous["previous_sha256"] = "f"*64
    elif change == "clock":
        cutoff = start
    else:
        if change == "report":
            obj["reconciliation"]["counts"]["MISSING_EVIDENCE"] = 3
        elif change == "authority":
            obj["training_authorized"] = True
        elif change == "plan":
            obj["plan_sha256"] = "f"*64
        previous["previous_raw"] = tf.encoded(obj)+(b" " if change == "noncanonical" else b"")
        previous["previous_sha256"] = tf.digest(previous["previous_raw"])
    with pytest.raises(ValueError):
        campaign.checkpoint(raw, sha, pr, cr, [entry], cutoff, **previous)


def test_checkpoint_failed_publication_leaves_original_unchanged(tmp_path, monkeypatch):
    p, raw, sha, pr, cr, entry = setup()
    start = p["start_utc"]
    first = tmp_path/"first.json"
    campaign.publish_checkpoint(first, raw, sha, pr, cr, [entry], start)
    data = first.read_bytes()
    previous = {"previous_raw": data, "previous_sha256": tf.digest(data)}
    monkeypatch.setattr(campaign, "MAX_CHECKPOINT_BYTES", 1)
    with pytest.raises(ValueError, match="checkpoint"):
        campaign.publish_checkpoint(tmp_path/"second.json", raw, sha, pr, cr,
                                    [entry], start+60, **previous)
    assert first.read_bytes() == data
    assert sorted(x.name for x in tmp_path.iterdir()) == ["first.json"]


def prepare_fixture(**overrides):
    p, _, _, pr, cr, _ = setup()
    options = dict(expected_profile_sha256=tf.digest(pr),
                   expected_calendar_sha256=tf.digest(cr),
                   server_offset_seconds=0, declared_at_utc=p["start_utc"]-1,
                   start_utc=p["start_utc"], slot_count=60)
    options.update(overrides)
    return pr, cr, options


@pytest.mark.parametrize("slots", [60, 300])
def test_prepare_plan_roundtrip_and_no_authority(slots):
    pr, cr, options = prepare_fixture(slot_count=slots)
    raw, report = campaign.prepare_plan(pr, cr, **options)
    plan = campaign.parse_plan(raw, report["plan_sha256"], pr, cr)
    assert plan["slot_count"] == slots
    assert report["nominal_duration_seconds"] == slots*60
    assert report["maximum_frame_witnesses"] == slots*7
    assert report["frames"] == list(tf.FRAMES)
    assert not report["terminal_connected"]
    assert not report["acquisition_authorized"]
    assert not report["new_order_authorized"]
    assert (raw, report) == campaign.prepare_plan(pr, cr, **options)


@pytest.mark.parametrize("change", [
    {"expected_profile_sha256": "f"*64},
    {"expected_calendar_sha256": "f"*64},
    {"server_offset_seconds": 1},
    {"slot_count": 0},
    {"slot_count": 301},
    {"slot_count": True},
    {"start_utc": 1},
])
def test_prepare_plan_rejects_wrong_inputs(change):
    pr, cr, options = prepare_fixture(**change)
    with pytest.raises(ValueError):
        campaign.prepare_plan(pr, cr, **options)


def test_prepare_plan_rejects_expired_calendar():
    import json

    pr, cr, options = prepare_fixture()
    schedule = json.loads(cr)
    start = schedule["coverage_end_utc"]//60*60+10
    options.update(start_utc=start, declared_at_utc=start-1)
    with pytest.raises(ValueError, match="does not cover"):
        campaign.prepare_plan(pr, cr, **options)


def test_prepare_plan_rejects_future_calendar_declaration():
    from tests.test_agent_daily_session_calendar import fixture, inputs

    profile, schedule = fixture()
    _, _, options = prepare_fixture()
    schedule["declared_at_utc"] = options["start_utc"]
    cr, pr, pin = inputs(profile, schedule)
    options.update(expected_profile_sha256=pin, expected_calendar_sha256=tf.digest(cr))
    with pytest.raises(ValueError, match="not declared"):
        campaign.prepare_plan(pr, cr, **options)


def test_prepare_plan_requires_preceding_daily_close():
    from tests.test_agent_daily_session_calendar import START

    pr, cr, options = prepare_fixture(start_utc=START+10, declared_at_utc=START+9)
    with pytest.raises(ValueError, match="prior closed daily"):
        campaign.prepare_plan(pr, cr, **options)


def test_publish_plan_is_exclusive(tmp_path):
    pr, cr, options = prepare_fixture()
    out = tmp_path/"plan.json"
    report = campaign.publish_plan(out, pr, cr, **options)
    original = out.read_bytes()
    assert tf.digest(original) == report["plan_sha256"]
    with pytest.raises(FileExistsError):
        campaign.publish_plan(out, pr, cr, **options)
    assert out.read_bytes() == original


def test_prepare_plan_cli_only_publishes_plan(tmp_path, capsys):
    import json

    pr, cr, options = prepare_fixture()
    profile, calendar, out = [tmp_path/name for name in ("profile.json", "calendar.json", "plan.json")]
    profile.write_bytes(pr)
    calendar.write_bytes(cr)
    argv = ["--profile", str(profile), "--profile-sha256", tf.digest(pr),
            "--calendar", str(calendar), "--calendar-sha256", tf.digest(cr),
            "--server-offset-seconds", "0", "--start-utc", str(options["start_utc"]),
            "--slots", "60", "--output", str(out)]
    assert campaign.main(argv, clock=lambda: options["declared_at_utc"]) == 0
    receipt = json.loads(capsys.readouterr().out)
    assert tf.digest(out.read_bytes()) == receipt["plan_sha256"]
    assert sorted(x.name for x in tmp_path.iterdir()) == ["calendar.json", "plan.json", "profile.json"]
    assert profile.read_bytes() == pr and calendar.read_bytes() == cr
    with pytest.raises(SystemExit) as exc:
        campaign.main(argv, clock=lambda: options["declared_at_utc"])
    assert exc.value.code == 2

@pytest.mark.parametrize("gap_slots,late", [(0, False), (2, False), (0, True)])
def test_compare_plan_windows_reports_adjacency_gap_and_declaration(gap_slots, late):
    pr, cr, options = prepare_fixture(slot_count=3)
    first, a = campaign.prepare_plan(pr, cr, **options)
    successor = dict(options, start_utc=options["start_utc"]+(3+gap_slots)*60)
    if late:
        successor["declared_at_utc"] = options["start_utc"]
    second, b = campaign.prepare_plan(pr, cr, **successor)
    args = (first, a["plan_sha256"], second, b["plan_sha256"], pr, cr)
    report = campaign.compare_plan_windows(*args)
    assert report["gap_seconds"] == gap_slots*60
    assert report["gap_slots"] == gap_slots
    assert report["planned_windows_adjacent"] is (gap_slots == 0)
    assert report["both_declared_before_first_start"] is (not late)
    assert report["status"] == "PLAN_WINDOWS_REVIEW_REQUIRED"
    assert not any(report[k] for k in (
        "independent_preregistration_verified", "runtime_continuity_verified",
        "market_completeness_verified", "source_authentication_verified",
        "acquisition_authorized", "training_authorized", "new_order_authorized",
    ))
    assert report == campaign.compare_plan_windows(*args)
    pin = report.pop("report_sha256")
    assert pin == tf.digest(tf.encoded(report))


@pytest.mark.parametrize("change", ["duplicate", "overlap", "reverse", "offset", "pin", "coverage"])
def test_compare_plan_windows_rejects_incompatible_plans(change):
    pr, cr, options = prepare_fixture(slot_count=3)
    first, a = campaign.prepare_plan(pr, cr, **options)
    successor = dict(options, start_utc=options["start_utc"]+180)
    if change == "overlap":
        successor["start_utc"] -= 60
    elif change == "offset":
        successor["server_offset_seconds"] = 900
    second, b = campaign.prepare_plan(pr, cr, **successor)
    ap, bp = a["plan_sha256"], b["plan_sha256"]
    if change == "duplicate":
        second, bp = first, ap
    elif change == "reverse":
        first, second, ap, bp = second, first, bp, ap
    elif change == "pin":
        bp = "f"*64
    elif change == "coverage":
        import json

        p = campaign.parse_plan(second, bp, pr, cr)
        p["start_utc"] = json.loads(cr)["coverage_end_utc"]//60*60+10
        second = tf.encoded(p)
        bp = tf.digest(second)
    with pytest.raises(ValueError):
        campaign.compare_plan_windows(first, ap, second, bp, pr, cr)

def pair_fixture(tmp_path, gap=0, partial=False, conflict=False):
    from tests.test_agent_native_mtf_capture import setup as fake_setup, publish

    mt5, pr, pin, cr = fake_setup()
    start = mt5.now//60*60+10
    options = dict(expected_profile_sha256=pin, expected_calendar_sha256=tf.digest(cr),
                   server_offset_seconds=0, declared_at_utc=start-1,
                   start_utc=start, slot_count=1)
    a, ar = campaign.prepare_plan(pr, cr, **options)
    b, br = campaign.prepare_plan(pr, cr, **dict(options, start_utc=start+60+gap*60))
    mt5.now = start
    x = publish(tmp_path, mt5, pr, pin, cr, name="first.json")
    mt5.now = start+60+gap*60
    if partial:
        mt5.missing = "M1"
    if conflict:
        original = mt5.copy_rates_from_pos

        def revised(*args):
            rows = original(*args)
            if rows is not None:
                rows[0]["tick_volume"] += 1
            return rows

        mt5.copy_rates_from_pos = revised
    y = publish(tmp_path, mt5, pr, pin, cr, name="second.json")
    left = [(1, (tmp_path/"first.json").read_bytes(), x["artifact_sha256"])]
    right = [(1, (tmp_path/"second.json").read_bytes(), y["artifact_sha256"])]
    return [a, ar["plan_sha256"], b, br["plan_sha256"], pr, cr, left, right,
            start+60, start+120+gap*60]


def test_campaign_pair_keeps_reconciliations_and_deduplicates_origins(tmp_path):
    args = pair_fixture(tmp_path)
    report = campaign.compare_campaign_evidence(*args)
    assert report["windows"]["planned_windows_adjacent"]
    assert report["all_planned_slots_complete"]
    assert not report["conflict_detected"]
    assert report["first_reconciliation"]["counts"]["COMPLETE_ARTIFACT"] == 1
    assert report["second_reconciliation"]["counts"]["COMPLETE_ARTIFACT"] == 1
    assert report["frame_counts"]["M1"]["unique_origins"] == 2
    assert report["frame_counts"]["H4"]["unique_origins"] == 1
    assert report["frame_counts"]["H4"]["shared_origins"] == 1
    assert report["frame_counts"]["H4"]["witnesses"] == 2
    assert not any(report[k] for k in ("runtime_continuity_verified",
        "operator_process_exit_verified", "independent_acceptance_verified",
        "acquisition_authorized", "training_authorized", "new_order_authorized"))
    assert report == campaign.compare_campaign_evidence(*args)
    pin = report.pop("report_sha256")
    assert pin == tf.digest(tf.encoded(report))


def test_campaign_pair_exposes_gap_and_partial_evidence(tmp_path):
    args = pair_fixture(tmp_path, gap=2, partial=True)
    report = campaign.compare_campaign_evidence(*args)
    assert report["windows"]["gap_slots"] == 2
    assert report["second_reconciliation"]["counts"]["PARTIAL_ARTIFACT"] == 1
    assert not report["all_planned_slots_complete"]


def test_campaign_pair_quarantines_shared_conflict(tmp_path):
    args = pair_fixture(tmp_path, conflict=True)
    report = campaign.compare_campaign_evidence(*args)
    assert report["conflict_detected"]
    assert report["frame_counts"]["H4"]["shared_conflicted_origins"] == 1


@pytest.mark.parametrize("empty", ["first", "both"])
def test_campaign_pair_preserves_missing_evidence(tmp_path, empty):
    args = pair_fixture(tmp_path)
    args[6] = []
    if empty == "both":
        args[7] = []
    report = campaign.compare_campaign_evidence(*args)
    assert report["first_reconciliation"]["counts"]["MISSING_EVIDENCE"] == 1
    assert not report["all_planned_slots_complete"]
    if empty == "both":
        assert report["ledger_report_sha256"] is None
        assert all(v["witnesses"] == 0 for v in report["frame_counts"].values())


@pytest.mark.parametrize("change", ["duplicate", "swapped", "cutoff", "tamper", "budget"])
def test_campaign_pair_rejects_invalid_inputs(tmp_path, monkeypatch, change):
    args = pair_fixture(tmp_path)
    if change == "duplicate":
        args[7] = args[6]
    elif change == "swapped":
        args[6], args[7] = args[7], args[6]
    elif change == "cutoff":
        args[8] -= 1
    elif change == "tamper":
        slot, raw, sha = args[7][0]
        args[7] = [(slot, raw+b" ", sha)]
    else:
        from scripts import agent_native_mtf_ledger as ledger

        monkeypatch.setattr(ledger, "MAX_ARTIFACTS", 1)
    with pytest.raises(ValueError):
        campaign.compare_campaign_evidence(*args)
