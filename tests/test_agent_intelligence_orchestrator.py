"""Static intelligence cycle regression tests using synthetic archives only."""
import json

import pytest

from scripts import agent_intelligence_orchestrator as orch
from scripts.agent_memory import Journal
from scripts.agent_runtime import stop
from tests.test_agent_evidence_gateway import req
from tests.test_agent_model_training_experiment import make_experiment_evidence
from tests.test_agent_semantic_memory import NOW, archive, payload


@pytest.fixture
def journal(tmp_path):
    j = Journal(tmp_path / "memory.sqlite")
    j.initialize({"agent_id": "test"}, NOW-100)
    archive(j, "a", payload(NOW))
    return j


def assumption_data():
    return {"schema": 1, "candidates": [
        {"id": "long_case", "symbol": "BTCUSD", "strategy": "trend", "direction": 1,
         "scenarios": [{"id": "gain", "probability": .6, "gross_r": 2},
                       {"id": "loss", "probability": .4, "gross_r": -1}],
         "cost_r": .1, "uncertainty_r": .2, "tail_r": .1},
        {"id": "short_case", "symbol": "BTCUSD", "strategy": "reversal", "direction": -1,
         "scenarios": [{"id": "gain", "probability": .4, "gross_r": 1},
                       {"id": "loss", "probability": .6, "gross_r": -1}],
         "cost_r": .1, "uncertainty_r": .1, "tail_r": .1},
    ]}


def test_perception_only_never_calls_cognition(journal, monkeypatch):
    def forbidden(*args):
        pytest.fail("unexpected cognition invocation")
    monkeypatch.setattr(orch, "cognition", forbidden)
    r = orch.run(journal.path, req(journal))
    assert r["metadata_plan"]["prerequisite_order"] == ["perception"]
    assert [s["stage"] for s in r["stages"]] == ["perception"]
    assert r["strategy_selected"] is None
    assert all(r[key] is False for key in orch.AUTHORITY)


def test_cognition_supplied_assumptions_and_hash_trace(journal):
    raw = orch.encoded(assumption_data())
    request = req(journal)
    before = journal.history()
    r = orch.run(journal.path, request, raw)
    assert r == orch.run(journal.path, request, raw)
    assert journal.history() == before
    assert r["metadata_plan"]["prerequisite_order"] == ["perception", "cognition"]
    result = r["stages"][1]["result"]
    assert result["status"] == "SUPPLIED_ASSUMPTIONS_ONLY"
    group = result["groups"][0]
    assert group["selected_strategy"] is None
    assert group["ranked_assumptions"][0]["candidate_id"] == "long_case"
    assert group["ranked_assumptions"][0]["research_utility_r"] == pytest.approx(.4)
    assert group["ranked_assumptions"][1]["research_utility_r"] == pytest.approx(-.5)
    assert not r["calibration_verified"] and not r["profitability_verified"]
    for entry, stage in zip(r["trace"], r["stages"], strict=True):
        assert entry["result_sha256"] == orch.sha(orch.encoded(stage["result"]))
    assert r["input_hashes"]["assumptions"] == orch.sha(raw)
    assert r["source_fingerprints"]["evidence_gateway"]
    digest = r.pop("cycle_sha256")
    assert digest == orch.sha(orch.encoded(r))


@pytest.mark.parametrize("field,value", [
    ("symbol", "GOLD"), ("direction", True), ("cost_r", -1),
    ("uncertainty_r", 101), ("id", "../unsafe"),
    ("scenarios", [{"id": "a", "probability": .2, "gross_r": 2},
                   {"id": "b", "probability": .2, "gross_r": -1}]),
])
def test_bad_assumptions_rejected(journal, field, value):
    data = assumption_data()
    data["candidates"][0][field] = value
    with pytest.raises(ValueError):
        orch.run(journal.path, req(journal), orch.encoded(data))


def test_unknown_fields_and_duplicate_candidate_rejected(journal):
    data = assumption_data()
    data["candidates"][0]["callable"] = "os.system"
    with pytest.raises(ValueError, match="invalid candidate fields"):
        orch.run(journal.path, req(journal), orch.encoded(data))
    data = assumption_data()
    data["candidates"][1]["id"] = data["candidates"][0]["id"]
    with pytest.raises(ValueError, match="duplicate candidate"):
        orch.run(journal.path, req(journal), orch.encoded(data))


def test_registry_denial_prevents_gateway(journal, monkeypatch):
    original = orch.registry.report
    def blocked(*args):
        r = original(*args)
        r["plan"]["status"] = "PLAN_BLOCKED"
        return r
    monkeypatch.setattr(orch.registry, "report", blocked)
    monkeypatch.setattr(orch.gateway, "build", lambda *args: pytest.fail("unexpected gateway"))
    with pytest.raises(ValueError, match="not permitted"):
        orch.run(journal.path, req(journal))


def test_gateway_failure_prevents_downstream(journal, monkeypatch):
    stop(journal, "stop", NOW+1)
    monkeypatch.setattr(orch, "perception", lambda *args: pytest.fail("unexpected perception"))
    with pytest.raises(ValueError, match="not RESEARCH"):
        orch.run(journal.path, req(journal, decision=NOW+1))


def test_no_later_outcome_leakage(journal):
    request = req(journal)
    raw = orch.encoded(assumption_data())
    before = orch.run(journal.path, request, raw)
    archive(journal, "later", payload(NOW+1800))
    assert before == orch.run(journal.path, request, raw)


def test_exclusive_cli_report(journal, tmp_path, monkeypatch):
    request = tmp_path / "request.json"
    request.write_bytes(req(journal))
    output = tmp_path / "cycle.json"
    monkeypatch.setattr("sys.argv", ["orchestrator", "--db", str(journal.path),
                        "--request", str(request), "--output", str(output)])
    orch.main()
    before = output.read_bytes()
    assert json.loads(before)["status"] == "OFFLINE_RESEARCH_CYCLE_COMPLETE"
    with pytest.raises(SystemExit) as exc:
        orch.main()
    assert exc.value.code == 2
    assert output.read_bytes() == before


def event_data(kind, request=None, supplied=None):
    return {"schema": 1, "event_type": kind,
            "decision_at_utc": json.loads(request)["decision_at_utc"] if request else NOW,
            "request_sha256": orch.sha(request) if request else None,
            "assumptions_sha256": orch.sha(supplied) if supplied else None}


@pytest.mark.parametrize("kind", ["news_published", "volatility_changed", "signal_generated",
    "exposure_changed", "connection_failed", "session_closed", "order_reconciled"])
def test_deferred_events_never_dispatch(kind, monkeypatch):
    raw = orch.encoded(event_data(kind))
    route = orch.route_event(raw)
    assert route["status"] == "DEFERRED_ADAPTER_CONTRACT"
    assert all(route[key] is False for key in orch.AUTHORITY)
    monkeypatch.setattr(orch, "run", lambda *a, **kw: pytest.fail("deferred event dispatched"))
    with pytest.raises(ValueError, match="deferred"):
        orch.run_event(None, b"", raw)


def test_event_reuses_existing_cognition_cycle(journal):
    request = req(journal)
    supplied = orch.encoded(assumption_data())
    event = orch.encoded(event_data("research_assumptions", request, supplied))
    before = journal.history()
    result = orch.run_event(journal.path, request, event, supplied)
    assert result == orch.run_event(journal.path, request, event, supplied)
    assert result["cycle"] == orch.run(journal.path, request, supplied)
    assert result["route"]["candidate_skills"] == ["perception", "cognition"]
    assert journal.history() == before
    assert all(result[key] is False for key in orch.AUTHORITY)
    digest = result.pop("cycle_sha256")
    assert digest == orch.sha(orch.encoded(result))


def test_bar_event_selects_only_static_adapters(journal, monkeypatch):
    request = req(journal)
    event = orch.encoded(event_data("bar_closed", request))
    calls = []
    def fixed(db, raw, **kwargs):
        calls.append((raw, kwargs))
        return {"status": "OFFLINE_RESEARCH_CYCLE_COMPLETE",
                "decision_at_utc": json.loads(raw)["decision_at_utc"],
                "stages": [{"stage": s} for s in ["perception", "dynamic_world", "scenario_intelligence"]],
                **dict.fromkeys(orch.AUTHORITY, False)}
    monkeypatch.setattr(orch, "run", fixed)
    result = orch.run_event(journal.path, request, event)
    assert calls == [(request, {"scenarios": True})]
    assert result["route"]["functional_group"] == "market_intelligence"


@pytest.mark.parametrize("change", [
    {"schema": True}, {"event_type": "shell"}, {"event_type": []},
    {"decision_at_utc": True}, {"request_sha256": "bad"}, {"new_order_authorized": True},
])
def test_event_contract_rejects_invalid_fields(journal, change):
    data = event_data("bar_closed", req(journal))
    data.update(change)
    with pytest.raises(ValueError):
        orch.route_event(orch.encoded(data))


def test_event_rejects_mismatched_pins_and_cutoff_before_dispatch(journal, monkeypatch):
    request = req(journal)
    supplied = orch.encoded(assumption_data())
    data = event_data("research_assumptions", request, supplied)
    monkeypatch.setattr(orch, "run", lambda *a, **kw: pytest.fail("unbound event dispatched"))
    with pytest.raises(ValueError, match="request pin"):
        orch.run_event(journal.path, request+b" ", orch.encoded(data), supplied)
    with pytest.raises(ValueError, match="assumptions pin"):
        orch.run_event(journal.path, request, orch.encoded(data), supplied+b" ")
    data["decision_at_utc"] += 1
    with pytest.raises(ValueError, match="cutoff"):
        orch.run_event(journal.path, request, orch.encoded(data), supplied)


def test_event_route_only_cli(tmp_path, monkeypatch):
    event = tmp_path/"event.json"
    event.write_bytes(orch.encoded(event_data("news_published")))
    output = tmp_path/"route.json"
    monkeypatch.setattr("sys.argv", ["orchestrator", "--event", str(event),
                        "--route-only", "--output", str(output)])
    orch.main()
    before = output.read_bytes()
    assert json.loads(before)["status"] == "DEFERRED_ADAPTER_CONTRACT"
    with pytest.raises(SystemExit) as exc:
        orch.main()
    assert exc.value.code == 2
    assert output.read_bytes() == before


def batch_event(kind, at=NOW, pin="a"*64):
    return orch.encoded({"schema": 1, "event_type": kind, "decision_at_utc": at,
                         "request_sha256": pin if kind in ("bar_closed", "research_assumptions") else None,
                         "assumptions_sha256": "b"*64 if kind == "research_assumptions" else None})


def test_event_batch_deterministic_order_duplicate_and_no_dispatch(monkeypatch):
    bar = batch_event("bar_closed")
    news = batch_event("news_published")
    early = batch_event("research_assumptions", NOW-1)
    failure = batch_event("connection_failed")
    events = [bar, news, early, failure, bar]
    monkeypatch.setattr(orch, "run", lambda *a, **kw: pytest.fail("batch dispatched"))
    monkeypatch.setattr(orch, "run_event", lambda *a, **kw: pytest.fail("batch dispatched"))
    plan = orch.plan_events(events, max_cycles=2, max_stage_calls=5)
    assert plan == orch.plan_events(list(reversed(events)), max_cycles=2, max_stage_calls=5)
    assert [r["route"]["event_type"] for r in plan["events"]] == [
        "research_assumptions", "connection_failed", "news_published", "bar_closed"]
    assert plan["duplicate_envelopes"] == 1
    assert plan["events"][-1]["occurrences"] == 2
    assert plan["counts"] == {"PLANNED_OFFLINE": 2, "DEFERRED_ADAPTER_CONTRACT": 2, "DEFERRED_BUDGET": 0}
    assert plan["budget"]["planned_stage_calls"] == 5
    assert plan["adapter_calls_completed"] == 0
    assert all(plan[key] is False for key in orch.AUTHORITY)
    digest = plan.pop("plan_sha256")
    assert digest == orch.sha(orch.encoded(plan))


def test_event_batch_budget_does_not_skip_earlier_event():
    events = [batch_event("bar_closed", NOW-1), batch_event("research_assumptions")]
    plan = orch.plan_events(events, max_cycles=2, max_stage_calls=2)
    assert [r["status"] for r in plan["events"]] == ["DEFERRED_BUDGET", "DEFERRED_BUDGET"]
    assert plan["budget"]["planned_cycles"] == 0


def test_event_batch_exact_byte_dedup_not_claimed_event_identity():
    raw = batch_event("bar_closed")
    plan = orch.plan_events([raw, raw+b" "], max_cycles=2, max_stage_calls=6)
    assert plan["unique_envelopes"] == 2
    assert not plan["event_source_authenticated"]


@pytest.mark.parametrize("cycles,stages", [(True, 3), (0, 3), (33, 3), (1, False), (1, 0), (1, 97)])
def test_event_batch_invalid_budgets(cycles, stages):
    with pytest.raises(ValueError, match="budget"):
        orch.plan_events([batch_event("bar_closed")], max_cycles=cycles, max_stage_calls=stages)


@pytest.mark.parametrize("events", [[], [b"{}"]*33, [b"x"*4097], [b"{}"], ["not bytes"]])
def test_event_batch_invalid_members(events):
    with pytest.raises(ValueError):
        orch.plan_events(events, max_cycles=1, max_stage_calls=3)


def test_event_batch_cli_exclusive_metadata_report(tmp_path, monkeypatch):
    raw = batch_event("bar_closed")
    batch = tmp_path/"batch.json"
    batch.write_bytes(orch.encoded({"schema": 1, "events": [raw.decode()],
                                   "max_cycles": 1, "max_stage_calls": 3}))
    output = tmp_path/"batch-report.json"
    monkeypatch.setattr("sys.argv", ["orchestrator", "--event-batch", str(batch), "--output", str(output)])
    orch.main()
    before = output.read_bytes()
    assert json.loads(before)["status"] == "METADATA_BATCH_PLAN_ONLY"
    with pytest.raises(SystemExit) as exc:
        orch.main()
    assert exc.value.code == 2
    assert output.read_bytes() == before


def selection_batch():
    return orch.encoded({"schema": 1,
                         "events": [batch_event("bar_closed", NOW-1).decode(),
                                    batch_event("research_assumptions").decode(),
                                    batch_event("news_published").decode()],
                         "max_cycles": 2, "max_stage_calls": 5})


def install_selection_inventory(monkeypatch, unavailable=None, missing=False):
    calls = []
    def fake(root, catalog_raw, policy_raw, targets=()):
        calls.append(targets)
        caps = orch.contracts.registry(catalog_raw)
        return {"plan": {"status": "INVENTORY_ONLY"},
                "input_hashes": {"registry": orch.sha(catalog_raw), "permissions": orch.sha(policy_raw)},
                "inventory": {"uncatalogued_modules": [],
                              "missing_registered_modules": ["missing.py"] if missing else [],
                              "capabilities": {key: {"inventory_ready": key != unavailable,
                                  "modules": {p: {"status": "PRESENT", "sha256": "a"*64}
                                              for p in cap["modules"]}}
                                  for key, cap in caps.items()}},
                **dict.fromkeys(orch.AUTHORITY, False)}
    monkeypatch.setattr(orch.registry, "report", fake)
    monkeypatch.setattr(orch, "run_event", lambda *a, **kw: pytest.fail("selection dispatched"))
    monkeypatch.setattr(orch, "run", lambda *a, **kw: pytest.fail("selection dispatched"))
    return calls


def test_selection_one_inventory_and_only_necessary_skills(monkeypatch):
    calls = install_selection_inventory(monkeypatch)
    result = orch.screen_event_batch(selection_batch())
    assert calls == [()]
    assert result["selected_skill_calls"] == {"perception": 2, "dynamic_world": 1,
                                              "scenario_intelligence": 1, "cognition": 1}
    assert result["selected_stage_calls"] == 5
    assert result["adapter_calls_completed"] == 0
    assert all(result[key] is False for key in orch.AUTHORITY)
    assert not result["resource_limits_enforced"]
    assert len(result["source_fingerprints"]) == 6
    digest = result.pop("selection_sha256")
    assert digest == orch.sha(orch.encoded(result))


@pytest.mark.parametrize("unavailable,missing", [("dynamic_world", False),
    ("evidence_gateway", False), ("intelligence_orchestrator", False), (None, True)])
def test_selection_blocked_prefix_and_deferred_contract(monkeypatch, unavailable, missing):
    calls = install_selection_inventory(monkeypatch, unavailable, missing)
    result = orch.screen_event_batch(selection_batch())
    assert calls == [()]
    assert result["selected_stage_calls"] == 0
    assert result["events"][0]["status"] == "BLOCKED_PREFLIGHT"
    assert "EARLIER_EVENT_BLOCKED" in result["events"][2]["review_flags"]
    assert result["events"][1]["status"] == "DEFERRED_ADAPTER_CONTRACT"
    assert result["source_fingerprints"] == {}


def test_selection_policy_denial_blocks_before_dispatch(monkeypatch):
    install_selection_inventory(monkeypatch)
    original = orch.registry.read_config
    def denied(path):
        raw = original(path)
        if path.name == "permissions.json":
            policy = json.loads(raw)
            policy["allowed_planning"].remove("dynamic_world")
            return orch.encoded(policy)
        return raw
    monkeypatch.setattr(orch.registry, "read_config", denied)
    result = orch.screen_event_batch(selection_batch())
    assert "PLANNING_DENIED:dynamic_world" in result["events"][0]["review_flags"]
    assert result["selected_stage_calls"] == 0


def test_selection_cli_report(tmp_path, monkeypatch):
    install_selection_inventory(monkeypatch)
    batch = tmp_path/"batch.json"
    batch.write_bytes(selection_batch())
    output = tmp_path/"selection.json"
    monkeypatch.setattr("sys.argv", ["orchestrator", "--event-batch", str(batch),
                        "--screen-batch", "--output", str(output)])
    orch.main()
    assert json.loads(output.read_bytes())["status"] == "METADATA_SELECTION_ONLY"


def news_fixture(tmp_path, *, late=False):
    from tests.test_agent_official_publication_ledger import make_snapshot
    from scripts import agent_official_publication_ledger as ledger
    a = make_snapshot(tmp_path, "a", NOW, published=NOW-60)
    b = make_snapshot(tmp_path, "b", NOW+300, published=NOW-60)
    report = ledger.build_ledger([a, b], NOW+300)
    publication = next(row for row in report["publications"] if row["source_id"] == "FED_MONETARY")
    raw = batch_event("news_published", NOW if late else NOW+300)
    return raw, [a, b], publication["event_id"]


def test_news_review_reuses_pinned_originals_and_repeated_observations(tmp_path):
    raw, snapshots, identity = news_fixture(tmp_path)
    before = {p: p.read_bytes() for folder, _ in snapshots for p in folder.iterdir()}
    result = orch.review_news_event(raw, snapshots, identity)
    assert result == orch.review_news_event(raw, list(reversed(snapshots)), identity)
    assert result["status"] == "OFFLINE_PUBLICATION_REVIEW_ONLY"
    assert result["topic"] == "monetary_policy"
    assert result["repeat_observations"] == 1
    assert result["publication"]["first_available_at"] == NOW
    assert result["observation_age_seconds"] == 300
    assert result["market_impact"] is None and result["asset_relevance"] is None
    assert all(result[key] is False for key in orch.AUTHORITY)
    assert not result["network_requests_performed"] and not result["training_authorized"]
    assert {p: p.read_bytes() for p in before} == before
    digest = result.pop("review_sha256")
    assert digest == orch.sha(orch.encoded(result))


def test_news_review_rejects_later_snapshot(tmp_path):
    raw, snapshots, identity = news_fixture(tmp_path, late=True)
    with pytest.raises(ValueError, match="unavailable at cutoff"):
        orch.review_news_event(raw, snapshots, identity)


def test_news_review_rejects_tampered_rss(tmp_path):
    raw, snapshots, identity = news_fixture(tmp_path)
    rss = snapshots[0][0]/"FED_MONETARY.rss"
    rss.write_bytes(rss.read_bytes()+b" ")
    with pytest.raises(ValueError, match="bytes/hash"):
        orch.review_news_event(raw, snapshots, identity)


def test_news_review_requires_observed_identity(tmp_path):
    raw, snapshots, identity = news_fixture(tmp_path)
    with pytest.raises(ValueError, match="not uniquely observed"):
        orch.review_news_event(raw, snapshots, "rss-"+"0"*64)
    with pytest.raises(ValueError, match="publication identity"):
        orch.review_news_event(raw, snapshots, "unknown")
    with pytest.raises(ValueError, match="news_published"):
        orch.review_news_event(batch_event("bar_closed"), snapshots, identity)
    with pytest.raises(ValueError, match="snapshot count"):
        orch.review_news_event(raw, snapshots*3, identity)


def test_news_review_cli_exclusive_and_outside_evidence(tmp_path, monkeypatch):
    raw, snapshots, identity = news_fixture(tmp_path)
    event = tmp_path/"event.json"
    event.write_bytes(raw)
    args = ["orchestrator", "--event", str(event), "--publication-id", identity]
    for folder, pin in snapshots:
        args.extend(["--news-snapshot", str(folder), pin])
    output = tmp_path/"news.json"
    monkeypatch.setattr("sys.argv", args+["--output", str(output)])
    orch.main()
    before = output.read_bytes()
    assert json.loads(before)["status"] == "OFFLINE_PUBLICATION_REVIEW_ONLY"
    with pytest.raises(SystemExit) as exc:
        orch.main()
    assert exc.value.code == 2 and output.read_bytes() == before
    inside = snapshots[0][0]/"news.json"
    monkeypatch.setattr("sys.argv", args+["--output", str(inside)])
    with pytest.raises(SystemExit) as exc:
        orch.main()
    assert exc.value.code == 2 and not inside.exists()


def aligned_fixture(journal, tmp_path, *, news_at=NOW, decision=NOW):
    from tests.test_agent_official_publication_ledger import make_snapshot
    from scripts import agent_official_publication_ledger as ledger
    snapshot = make_snapshot(tmp_path, "context", news_at, published=NOW-60)
    report = ledger.build_ledger([snapshot], max(news_at, decision))
    identity = next(row["event_id"] for row in report["publications"]
                    if row["source_id"] == "FED_MONETARY")
    request = req(journal, decision=decision)
    market = orch.encoded(event_data("bar_closed", request))
    news = batch_event("news_published", decision)
    return request, market, news, [snapshot], identity


def test_aligned_context_recomputes_originals(journal, tmp_path):
    inputs = aligned_fixture(journal, tmp_path)
    before = journal.history()
    result = orch.review_market_context(journal.path, *inputs)
    assert result == orch.review_market_context(journal.path, *inputs)
    assert result["status"] == "OFFLINE_ALIGNED_CONTEXT_ONLY"
    assert result["symbols"] == ["BTCUSD"]
    assert result["shared_cutoff_verified"]
    assert result["publication_available_before_market_observation"]
    assert result["technical"] == orch.run_event(journal.path, inputs[0], inputs[1])
    assert result["fundamental"] == orch.review_news_event(*inputs[2:])
    assert result["market_impact"] is None and result["asset_relevance"] is None
    assert result["strategy_selected"] is None
    assert all(result[key] is False for key in orch.AUTHORITY)
    assert journal.history() == before
    digest = result.pop("context_sha256")
    assert digest == orch.sha(orch.encoded(result))


def test_aligned_context_rejects_future_news(journal, tmp_path, monkeypatch):
    inputs = aligned_fixture(journal, tmp_path, news_at=NOW+1)
    monkeypatch.setattr(orch, "run_event", lambda *a: pytest.fail("late news dispatched"))
    with pytest.raises(ValueError, match="unavailable at cutoff"):
        orch.review_market_context(journal.path, *inputs)


def test_aligned_context_rejects_mismatches_before_adapters(journal, tmp_path, monkeypatch):
    request, market, news, snapshots, identity = aligned_fixture(journal, tmp_path)
    monkeypatch.setattr(orch, "run_event", lambda *a: pytest.fail("mismatch dispatched"))
    monkeypatch.setattr(orch, "review_news_event", lambda *a: pytest.fail("mismatch dispatched"))
    with pytest.raises(ValueError, match="cutoff mismatch"):
        orch.review_market_context(journal.path, request, market,
            batch_event("news_published", NOW+1), snapshots, identity)
    with pytest.raises(ValueError, match="request pin"):
        orch.review_market_context(journal.path, request+b" ", market, news, snapshots, identity)


def test_aligned_context_news_after_market_observation_not_backdated(journal, tmp_path):
    inputs = aligned_fixture(journal, tmp_path, news_at=NOW+1, decision=NOW+1)
    result = orch.review_market_context(journal.path, *inputs)
    assert result["shared_cutoff_verified"]
    assert not result["publication_available_before_market_observation"]
    assert not result["causal_effect_verified"]


def test_aligned_context_cli(journal, tmp_path, monkeypatch):
    request, market, news, snapshots, identity = aligned_fixture(journal, tmp_path)
    files = [tmp_path/name for name in ("request.json", "market.json", "news.json")]
    for path, raw in zip(files, (request, market, news), strict=True):
        path.write_bytes(raw)
    output = tmp_path/"aligned.json"
    folder, pin = snapshots[0]
    monkeypatch.setattr("sys.argv", ["orchestrator", "--db", str(journal.path),
        "--request", str(files[0]), "--market-event", str(files[1]), "--event", str(files[2]),
        "--news-snapshot", str(folder), pin, "--publication-id", identity, "--output", str(output)])
    orch.main()
    before = output.read_bytes()
    assert json.loads(before)["status"] == "OFFLINE_ALIGNED_CONTEXT_ONLY"
    with pytest.raises(SystemExit) as exc:
        orch.main()
    assert exc.value.code == 2 and output.read_bytes() == before


def memory_query(journal, at, *, symbol="BTCUSD", limit=100):
    last = journal.history()[-1]
    return orch.encoded({"schema": 1, "checkpoint": {"seq": last["seq"], "event_hash": last["event_hash"]},
                         "decision_at_utc": at, "server": "TEST-DEMO", "symbol": symbol,
                         "offset_seconds": 0, "max_rows": limit})


def test_session_memory_pinned_prefix_and_no_future_outcomes(journal):
    raw = memory_query(journal, NOW)
    event = batch_event("session_closed", NOW)
    first = orch.review_session_memory(journal.path, event, raw)
    assert first["status_counts"] == {"PENDING": 1}
    assert first["descriptive_accuracy"] is None
    archive(journal, "later", payload(NOW+1800))
    before = journal.history()
    assert orch.review_session_memory(journal.path, event, raw) == first
    resolved = orch.review_session_memory(journal.path, batch_event("session_closed", NOW+1800),
                                          memory_query(journal, NOW+1800, limit=1))
    assert resolved["resolved_hits"] == 1 and resolved["resolved_misses"] == 0
    assert resolved["returned_observations"] == 1
    assert resolved["omitted_observations"] == 1
    assert resolved["actual_account_pnl"] is None
    assert all(resolved[key] is False for key in orch.AUTHORITY)
    assert not resolved["training_authorized"]
    assert journal.history() == before
    digest = resolved.pop("memory_sha256")
    assert digest == orch.sha(orch.encoded(resolved))


def test_session_memory_conflict_excluded_and_symbol_isolated(journal):
    archive(journal, "b", payload(NOW+1800))
    archive(journal, "c", payload(NOW+2700, change_target=True))
    event = batch_event("session_closed", NOW+2700)
    result = orch.review_session_memory(journal.path, event, memory_query(journal, NOW+2700))
    assert result["status_counts"]["CONFLICTING_OUTCOME"] == 1
    assert result["resolved_hits"] == 0
    assert result["resolved_misses"] == 0
    empty = orch.review_session_memory(journal.path, event, memory_query(journal, NOW+2700, symbol="XAUUSD"))
    assert empty["matching_observations"] == 0
    assert empty["descriptive_accuracy"] is None


def test_session_memory_rejects_future_or_wrong_checkpoint(journal):
    archive(journal, "later", payload(NOW+1800))
    event = batch_event("session_closed", NOW)
    query = json.loads(memory_query(journal, NOW))
    with pytest.raises(ValueError, match="unavailable at cutoff"):
        orch.review_session_memory(journal.path, event, orch.encoded(query))
    query["checkpoint"]["event_hash"] = "0"*64
    with pytest.raises(ValueError, match="checkpoint"):
        orch.review_session_memory(journal.path, event, orch.encoded(query))


@pytest.mark.parametrize("change", [{"max_rows": True}, {"max_rows": 101},
    {"offset_seconds": 1}, {"decision_at_utc": NOW+1}, {"symbol": "../bad"},
    {"training_authorized": True}])
def test_session_memory_invalid_query(journal, change):
    query = json.loads(memory_query(journal, NOW))
    query.update(change)
    with pytest.raises(ValueError):
        orch.review_session_memory(journal.path, batch_event("session_closed"), orch.encoded(query))


def test_session_memory_cli_exclusive(journal, tmp_path, monkeypatch):
    event, query, output = [tmp_path/name for name in ("memory-event.json", "query.json", "memory.json")]
    event.write_bytes(batch_event("session_closed"))
    query.write_bytes(memory_query(journal, NOW))
    monkeypatch.setattr("sys.argv", ["orchestrator", "--db", str(journal.path),
                        "--event", str(event), "--memory-review", str(query), "--output", str(output)])
    orch.main()
    before = output.read_bytes()
    assert json.loads(before)["status"] == "OFFLINE_MEMORY_REVIEW_ONLY"
    with pytest.raises(SystemExit) as exc:
        orch.main()
    assert exc.value.code == 2 and output.read_bytes() == before


# Reuse the original preserved-journal fixture from the model experiment.
@pytest.fixture
def drift_evidence(tmp_path):
    return make_experiment_evidence(tmp_path)


def test_orchestrated_drift_preserves_insufficient_evidence(drift_evidence, monkeypatch):
    from scripts import agent_predictive_model_drift as drift
    folder, pin, request = drift_evidence
    raw = orch.encoded(request)
    monkeypatch.setattr(drift.experiment.ml, "fit_candidates",
                        lambda *a, **kw: pytest.fail("insufficient sample fitted"))
    model = drift.experiment.report(folder, pin, raw, orch.sha(raw))
    before = {p.name: p.read_bytes() for p in folder.iterdir()}
    result = orch.review_model_drift(folder, raw, pin, orch.sha(raw), model["report_sha256"])
    assert result["review_disposition"] == "RETAIN_INSUFFICIENT_EVIDENCE"
    assert result["drift"] == drift.report(folder, pin, raw, orch.sha(raw), model["report_sha256"])
    assert all(result[key] is False for key in orch.AUTHORITY)
    assert not result["automatic_retraining_authorized"]
    assert not result["candidate_promoted"]
    assert before == {p.name: p.read_bytes() for p in folder.iterdir()}
    digest = result.pop("drift_review_sha256")
    assert digest == orch.sha(orch.encoded(result))


@pytest.mark.parametrize("change", [{"source": {}}, {"checkpoints": {}},
    {"automatic_retraining_authorized": True}, {"new_order_authorized": True},
    {"status": "PROMOTE"}])
def test_orchestrated_drift_rejects_rebound_invalid_report(drift_evidence, monkeypatch, change):
    from scripts import agent_predictive_model_drift as drift
    folder, pin, request = drift_evidence
    raw = orch.encoded(request)
    model = drift.experiment.report(folder, pin, raw, orch.sha(raw))
    original = drift.report(folder, pin, raw, orch.sha(raw), model["report_sha256"])
    altered = dict(original, **change)
    altered.pop("report_sha256")
    altered["report_sha256"] = orch.sha(orch.encoded(altered))
    monkeypatch.setattr(drift, "report", lambda *a: altered)
    with pytest.raises(ValueError):
        orch.review_model_drift(folder, raw, pin, orch.sha(raw), model["report_sha256"])


def test_orchestrated_drift_bad_request_pin_before_adapter(drift_evidence, monkeypatch):
    from scripts import agent_predictive_model_drift as drift
    folder, pin, request = drift_evidence
    monkeypatch.setattr(drift, "report", lambda *a: pytest.fail("bad pin dispatched"))
    with pytest.raises(ValueError, match="request mismatch"):
        orch.review_model_drift(folder, orch.encoded(request), pin, "0"*64, "a"*64)


def test_orchestrated_drift_cli_exclusive_and_outside_bundle(drift_evidence, tmp_path, monkeypatch):
    from scripts import agent_predictive_model_drift as drift
    folder, pin, request = drift_evidence
    raw = orch.encoded(request)
    model = drift.experiment.report(folder, pin, raw, orch.sha(raw))
    query = tmp_path/"drift-request.json"
    query.write_bytes(raw)
    args = ["orchestrator", "--drift-bundle", str(folder), "--request", str(query),
            "--expected-manifest-sha256", pin, "--expected-request-sha256", orch.sha(raw),
            "--expected-experiment-sha256", model["report_sha256"]]
    out = tmp_path/"drift-review.json"
    monkeypatch.setattr("sys.argv", args+["--output", str(out)])
    orch.main()
    saved = out.read_bytes()
    assert json.loads(saved)["status"] == "OFFLINE_MODEL_REVIEW_ONLY"
    with pytest.raises(SystemExit) as exc:
        orch.main()
    assert exc.value.code == 2 and out.read_bytes() == saved
    inside = folder/"review.json"
    monkeypatch.setattr("sys.argv", args+["--output", str(inside)])
    with pytest.raises(SystemExit) as exc:
        orch.main()
    assert exc.value.code == 2 and not inside.exists()
