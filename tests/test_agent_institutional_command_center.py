"""Read-only institutional supervision regressions using synthetic fixtures."""
import copy

import pytest

from scripts import agent_institutional_command_center as center
from scripts import agent_scenario_intelligence as scenario
from scripts.agent_memory import Journal
from tests.test_agent_evidence_gateway import req
from tests.test_agent_execution_intelligence import request
from tests.test_agent_semantic_memory import NOW, archive, payload
from tests.test_agent_strategy_ensemble import dataset
from tests.test_agent_strategy_selection import pin, plan_for


def test_inventory_and_missing_inputs_not_zero():
    result = center.build()
    assert result["status"] == "OFFLINE_SUPERVISION_ONLY"
    assert all(s["status"] == "NOT_PROVIDED" and s["report"] is None
               for s in result["sections"].values())
    assert result["actual_account_equity"] is None
    assert result["actual_account_pnl"] is None
    assert all(result[k] is False for k in center.DENIED)
    assert result["inventory"]["inventory"]["registered_module_count"] >= 64
    assert "No se aportaron insumos" in center.render(result)
    assert result == center.build()


def test_market_and_execution_independent_scopes(tmp_path):
    j = Journal(tmp_path / "memory.sqlite")
    j.initialize({"agent_id": "test"}, NOW-100)
    archive(j, "a", payload(NOW))
    raw = req(j)
    before = j.history()
    result = center.build(j.path, market_raw=raw, execution_raw=scenario.encoded(request()))
    m = result["sections"]["market"]
    e = result["sections"]["execution"]
    assert m["scope"] == "PINNED_HISTORICAL_MARKET"
    assert m["report"]["checkpoint"] == pin(j)
    assert e["scope"] == "INDEPENDENT_SYNTHETIC_REHEARSAL"
    assert len(e["report"]["drills"]) == 5
    assert not result["shared_live_snapshot_verified"]
    assert j.history() == before
    html = center.render(result)
    assert "BTCUSD" in html and "Ensayos sintéticos" in html
    assert "<script" not in html


def test_economic_insufficiency_and_shared_reference(tmp_path, monkeypatch):
    j = Journal(tmp_path / "memory.sqlite")
    j.initialize({"agent_id": "test"}, NOW-100)
    archive(j, "a", payload(NOW, server="XM-DEMO"))
    archive(j, "b", payload(NOW+4500, server="XM-DEMO"))
    train = pin(j)
    archive(j, "c", payload(NOW+86400+9000, server="XM-DEMO"))
    plan = scenario.encoded(plan_for(j, train))
    obs, ticks, policy, provenance, *_ = dataset()
    archive(j, "d", payload(NOW+3*86400+9000, server="XM-DEMO"))
    calls = []
    orig = center.adv.report_with_selection
    def counted(*args):
        calls.append(1)
        return orig(*args)
    monkeypatch.setattr(center.adv, "report_with_selection", counted)
    result = center.build(j.path, replay_inputs=(plan, obs, ticks, policy, provenance),
                          monitor_pin=pin(j))
    assert calls == [1]
    s = result["sections"]
    assert s["probability"]["report"]["conditional"] is None
    assert s["strategy"]["report"]["holdout_metrics"] is None
    assert s["decision"]["report"]["decision"] == "RESEARCH_ONLY"
    assert s["learning"]["report"]["windows"]["challenger_comparison"] is None
    assert s["learning"]["report"]["selection_report_sha256"] == s["strategy"]["report"]["report_sha256"]
    assert s["learning"]["report"]["adversarial_report_sha256"] == s["adversarial"]["report"]["report_sha256"]
    assert "fuente sintética declarada" in center.render(result)


def test_invalid_requests_fail_closed():
    with pytest.raises(ValueError, match="journal copy"):
        center.build(market_raw=b"{}")
    with pytest.raises(ValueError, match="monitor requires"):
        center.build(monitor_pin={"seq": 1})
    with pytest.raises(ValueError, match="five original"):
        center.build("unused.sqlite", replay_inputs=(b"{}",))
    with pytest.raises(ValueError, match="synthetic rehearsal only"):
        bad = request()
        bad["source_type"] = "DEMO"
        center.build(execution_raw=scenario.encoded(bad))


def test_digest_and_authority_rejection():
    result = center.build()
    altered = copy.deepcopy(result)
    altered["status"] = "LIVE"
    with pytest.raises(ValueError, match="digest mismatch"):
        center.render(altered)
    altered = copy.deepcopy(result)
    altered["new_order_authorized"] = True
    altered.pop("report_sha256")
    altered["report_sha256"] = scenario.sha(altered)
    with pytest.raises(ValueError, match="authority"):
        center.render(altered)


def test_html_escapes_untrusted_text():
    result = center.build()
    result["review_flags"] = ['<script>alert("x")</script>']
    result.pop("report_sha256")
    result["report_sha256"] = scenario.sha(result)
    html = center.render(result)
    assert "&lt;script&gt;" in html and "<script>" not in html
    assert "Content-Security-Policy" in html


def test_cli_exclusive_html(tmp_path, monkeypatch):
    output = tmp_path / "dashboard.html"
    monkeypatch.setattr("sys.argv", ["center", "--output", str(output)])
    center.main()
    before = output.read_bytes()
    assert before.startswith(b"<!doctype html>")
    with pytest.raises(SystemExit) as err:
        center.main()
    assert err.value.code == 2
    assert output.read_bytes() == before
