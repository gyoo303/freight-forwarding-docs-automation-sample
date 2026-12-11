"""7단계: 적하목록 값·줄여 쓰기·엑셀·리포트·Action 흐름(설계 3-3, 3-4)."""

from __future__ import annotations

import json
import shutil
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
import yaml
from openpyxl import load_workbook

from manifest_builder.actions import workflow as W
from manifest_builder.export.entry import build_entry
from manifest_builder.export.report import render_html, render_markdown
from manifest_builder.export.shorten import shorten
from manifest_builder.export.xlsx import MappingError, load_mapping, write_xlsx
from manifest_builder.extract.hydrate import build_graph
from manifest_builder.knowledge.compiler import KnowledgeError, compile_knowledge
from manifest_builder.rules import checks as C
from manifest_builder.rules.engine import run_validation

from .conftest import CASE_DIRS, build_case_graph

EXP = yaml.safe_load((Path(__file__).parent / "expected" / "manifest_entries.yaml").read_text(encoding="utf-8"))
AS_OF = date.fromisoformat(EXP["as_of"])
DIRS = {d.name[:3]: d for d in CASE_DIRS}
PDF_CASES = ["C01", "C02", "C03", "C04", "C05"]


@pytest.fixture(scope="module")
def kb(ont):
    return compile_knowledge(ontology=ont)


@pytest.fixture(scope="module")
def built(ont, kb, extractions):
    out = {}
    for c, d in DIRS.items():
        g = build_graph(d, extractions[c]) if c in PDF_CASES else build_case_graph(ont, d)
        res = run_validation(g, kb, AS_OF)
        ship = yaml.safe_load((d / "shipment.yaml").read_text(encoding="utf-8"))
        out[c] = (g, res, build_entry(g, res, kb, ship))
    return out


def _ak(case):
    return json.loads((DIRS[case] / "_answer_key.json").read_text(encoding="utf-8"))


# ── 칸 값 ───────────────────────────────────────────
@pytest.mark.parametrize("case", sorted(DIRS))
def test_cell_status_matches_expected(built, case):
    e = built[case][2]
    assert [c.key for c in e.by_status("INPUT")] == EXP["cases"][case]["INPUT"]
    assert [c.key for c in e.by_status("CHECK")] == EXP["cases"][case]["CHECK"]


@pytest.mark.parametrize("case", sorted(DIRS))
def test_filled_values_match_answer_key(built, case):
    """서류 값 칸은 정답지와 같다(형식만 서식대로: 날짜 YYMMDD, 중량·용적 소수 셋째 자리, 상호는 줄여 쓴 경우 그 값)."""
    e, td = built[case][2], _ak(case)["transport_doc"]
    v = {c.key: c.value for c in e.cells}
    assert v["house_no"] == td["house_no"]
    assert v["consignee_name"] == td["consignee"]
    assert v["shipper_name"] == EXP["shortened"].get(case, {}).get("shipper_name", td["shipper"])
    assert v["packages"] == str(td["packages"])
    assert Decimal(v["gross_kg"]) == Decimal(str(td["gross_weight_kg"])) and len(v["gross_kg"].split(".")[1]) == 3
    assert v["loaded_on"] == date.fromisoformat(td["on_board_date"]).strftime("%y%m%d")
    assert v["arrival_date"] == date.fromisoformat(td["eta"]).strftime("%y%m%d")
    if e.form == "FORM2":
        assert Decimal(v["measurement_cbm"]) == Decimal(str(td["measurement_cbm"]))
        assert v["container_no"] == " / ".join(c["no"] for c in td["containers"])
        assert v["seal_no"] == " / ".join(c["seal"] for c in td["containers"])
        assert v["notify_name"] == td["consignee"]          # SAME AS CONSIGNEE → 수하인(D-41)
    else:
        assert v["notify_name"] == "SAME AS ABOVE"          # 별지 제6호 작성요령
        assert v["carrier_code"] == "XS"


def test_values_are_document_values_even_when_wrong(built):
    """위반이 있어도 값은 서류 그대로(D-46): C01 중량 7260, C02 포장 12."""
    assert built["C01"][2].cell("gross_kg").value == "7260.000"
    assert built["C02"][2].cell("packages").value == "12"
    assert built["C01"][2].cell("gross_kg").refs == ("R-WT-01", "DK-WT-001")


@pytest.mark.parametrize("case", sorted(DIRS))
def test_no_ok_value_exceeds_spec(built, case):
    for c in built[case][2].cells:
        if c.value is not None and c.status in ("OK", "CONFIRMED", "ACCEPTED"):
            assert C.spec_length(c.value, c.type) <= c.size, (c.key, c.value)


def test_address_and_phone_read_from_party_cell(built):
    e = built["C01"][2]
    assert e.cell("shipper_address").value == "NO. 1288 JIANGCHANG ROAD, JINGAN DISTRICT SHANGHAI 200072, CHINA"
    assert e.cell("shipper_phone").value == "+86-21-5566-0000"
    assert "SHANGHAI 200072, CHINA" in e.cell("shipper_address").quote
    assert built["C02"][2].cell("shipper_phone").status == "EMPTY"    # 서류에 전화 없음, 조건부


def test_entry_is_deterministic(ont, kb, extractions):
    d = DIRS["C04"]
    ship = yaml.safe_load((d / "shipment.yaml").read_text(encoding="utf-8"))
    g = build_graph(d, extractions["C04"])
    res = run_validation(g, kb, AS_OF)
    first = build_entry(g, res, kb, ship).content_hash
    assert all(build_entry(g, res, kb, ship).content_hash == first for _ in range(100))


# ── 줄여 쓰기 ───────────────────────────────────────
def test_shorten_steps(kb):
    ab = kb.alias_map("name_abbreviation")
    s = shorten("NINGBO VOLTRIDE ENERGY TECHNOLOGY CO., LTD.", 35, ab)
    assert s.ok and s.value == "NINGBO VOLTRIDE ENERGY TECH CO LTD" and s.cards == ("DK-PTY-002",)
    assert shorten("SHORT NAME CO., LTD.", 35, ab).value == "SHORT NAME CO., LTD."     # 안 넘으면 그대로
    long = shorten("ZHEJIANG HUAXIN QIANCHENG NEW ENERGY TECHNOLOGY CO., LTD.", 35, ab)
    assert not long.ok and len(long.value) > 35 and "잘라내지 않음" in long.steps[-1]  # 자르지 않음


def test_abbreviation_must_be_shorter(ont, tmp_path):
    src = Path(__file__).resolve().parents[1] / ".agents/skills/manifest-builder/domain-knowledge"
    dst = tmp_path / "dk"
    shutil.copytree(src, dst)
    p = dst / "parties.md"
    p.write_text(p.read_text(encoding="utf-8").replace('"RD": ["ROAD"]', '"ROADWAY": ["ROAD"]'), encoding="utf-8")
    with pytest.raises(KnowledgeError, match="짧지 않음"):
        compile_knowledge(dst, ontology=ont)


# ── 엑셀 ───────────────────────────────────────────
def test_mapping_rejects_missing_required(tmp_path, monkeypatch):
    from manifest_builder.export import xlsx as X

    m = yaml.safe_load((X.MAPPING_DIR / "default.yaml").read_text(encoding="utf-8"))
    m["FORM2"]["columns"].remove("house_no")
    (tmp_path / "bad.yaml").write_text(yaml.safe_dump(m, allow_unicode=True), encoding="utf-8")
    monkeypatch.setattr(X, "MAPPING_DIR", tmp_path)
    X.load_mapping.cache_clear()
    with pytest.raises(MappingError, match="house_no"):
        X.load_mapping("bad")
    X.load_mapping.cache_clear()


def test_xlsx_layout(built, tmp_path):
    g, res, e = built["C04"]
    p = write_xlsx(e, res, tmp_path / "x.xlsx", final=False)
    wb = load_workbook(p)
    assert wb.sheetnames == ["별지2호", "근거", "확인 필요"]
    ws = wb["별지2호"]
    cols = load_mapping()["FORM2"]["columns"]
    assert "검토용 초안" in ws["A1"].value
    row = {k: ws.cell(row=4, column=j).value for j, k in enumerate(cols, start=1)}
    assert row["shipper_name"] == "NINGBO VOLTRIDE ENERGY TECH CO LTD" and row["hsn"] == "0001" and row["gross_kg"] == "3570.000"
    assert ws.cell(row=4, column=cols.index("special_goods_code") + 1).fill.fgColor.rgb.endswith("F8CBAD")   # 확인 필요(주황)
    checks = [r[1] for r in wb["확인 필요"].iter_rows(min_row=2, values_only=True)]
    assert "R-SGC-01" in checks and "DK-DG-002" in checks


# ── 리포트 ─────────────────────────────────────────
@pytest.mark.parametrize("case", sorted(DIRS))
def test_report_lists_every_issue_with_law(kb, built, case):
    g, res, e = built[case]
    md = render_markdown(g, res, kb, e, state="NEEDS_REVIEW", trace={})
    for f in res.findings:
        if f.is_issue:
            assert f.source in md
            for cite in f.cites if f.kind == "RULE" else ():
                assert f"`{cite}`" in md
    for c in e.by_status("INPUT", "CHECK"):
        assert c.name in md
    html = render_html(md, "t")
    assert html.startswith("<!doctype html>") and "<table>" in html and "lang=\"ko\"" in html


def test_report_is_deterministic(kb, built):
    g, res, e = built["C02"]
    first = render_markdown(g, res, kb, e, state="NEEDS_REVIEW", trace={})
    assert all(render_markdown(g, res, kb, e, state="NEEDS_REVIEW", trace={}) == first for _ in range(20))


def test_report_lists_cards_used(kb, built):
    g, res, e = built["C04"]
    md = render_markdown(g, res, kb, e, state="NEEDS_REVIEW", trace={})
    for dk in ("DK-DG-001", "DK-DG-002", "DK-DESC-002", "DK-PTY-002", "DK-PKG-001"):
        assert f"| {dk} |" in md


# ── Action 흐름 ────────────────────────────────────
@pytest.fixture
def c04_run(tmp_path):
    return W.run_case(DIRS["C04"], AS_OF, tmp_path / "runs")


def _log(cr):
    return [json.loads(x) for x in (cr.run_dir / "action_log.jsonl").read_text(encoding="utf-8").splitlines()]


def test_run_writes_outputs(c04_run):
    d = c04_run.run_dir
    for f in ("state.json", "action_log.jsonl", "trace.json", "findings.json", "manifest_draft.xlsx", "report.md", "report.html"):
        assert (d / f).exists(), f
    assert c04_run.state["status"] == "NEEDS_REVIEW"
    assert [x["action_type"] for x in _log(c04_run)] == ["IngestDocuments", "ProposeExtraction", "RunValidation"]
    tr = json.loads((d / "trace.json").read_text(encoding="utf-8"))
    assert tr["result_hash"] == c04_run.result.result_hash and "C04_HBL_MHNGB26120207.pdf" in " ".join(tr["inputs"])


def test_same_input_same_run_id(c04_run, tmp_path):
    again = W.run_case(DIRS["C04"], AS_OF, tmp_path / "runs")
    assert again.run_dir == c04_run.run_dir and again.entry.content_hash == c04_run.entry.content_hash


def test_full_flow_c04(c04_run):
    d = c04_run.run_dir
    with pytest.raises(W.ActionError, match="미해결 ERROR"):
        W.approve(d, "김담당", "IMPORT_STAFF")
    with pytest.raises(W.ActionError, match="이름"):
        W.confirm_field(d, "mrn", "26HDMUA0418", "")
    with pytest.raises(W.ActionError, match="사유코드"):
        W.override_finding(d, "R-SGC-01", "WHATEVER", "x", "김담당")
    with pytest.raises(W.ActionError, match="코멘트"):
        W.override_finding(d, "R-SGC-01", "CORRECTED_DOC", " ", "김담당")
    for k, v in (("mrn", "26HDMUA0418"), ("carrier_code", "YSLN"), ("msn", "0007"), ("hs6", "850760"),
                 ("description", "LITHIUM-ION BATTERY PACK AND BATTERY CHARGER FOR E-BIKE")):
        W.confirm_field(d, k, v, "김담당", "확인")
    for src in ("R-SGC-01", "DK-DG-001", "R-DESC-01", "DK-DESC-002"):
        cr = W.override_finding(d, src, "CORRECTED_DOC", "정정 B/L 수령", "김담당")
    assert cr.entry.ready and cr.entry.cell("special_goods_code").status == "ACCEPTED"
    with pytest.raises(W.ActionError, match="IMPORT_TEAM_LEAD"):          # 위험물 건: 팀장 승인(DK-DG-002)
        W.approve(d, "김담당", "IMPORT_STAFF")
    W.approve(d, "박팀장", "IMPORT_TEAM_LEAD")
    with pytest.raises(W.ActionError, match="승인·출력 후"):
        W.confirm_field(d, "mrn", "X", "김담당")
    out = W.export(d)
    wb = load_workbook(out)
    assert "제출용" in wb["별지2호"]["A1"].value
    with pytest.raises(W.ActionError, match="중복 출력"):
        W.export(d)
    log = _log(W.load_run(d))
    assert [x["action_id"] for x in log] == [f"{d.name}/A{i:03d}" for i in range(1, len(log) + 1)]
    assert log[-1]["action_type"] == "ExportManifest" and log[-2]["actor_name"] == "박팀장"
    assert all(a["after_hash"] == b["before_hash"] for a, b in zip(log, log[1:]))       # 이어지는 기록
    assert "승인됨" in (d / "report.md").read_text(encoding="utf-8")


def test_rerun_refused_after_human_action(c04_run, tmp_path):
    W.confirm_field(c04_run.run_dir, "mrn", "26HDMUA0418", "김담당")
    with pytest.raises(W.ActionError, match="진행 중"):
        W.run_case(DIRS["C04"], AS_OF, tmp_path / "runs")


def test_changed_input_blocks_actions(tmp_path):
    case = tmp_path / DIRS["C01"].name
    shutil.copytree(DIRS["C01"], case)
    cr = W.run_case(case, AS_OF, tmp_path / "runs")
    (case / "shipment.yaml").write_text((case / "shipment.yaml").read_text(encoding="utf-8") + "\nmrn: 26PORS0001i\n", encoding="utf-8")
    with pytest.raises(W.ActionError, match="shipment.yaml"):
        W.confirm_field(cr.run_dir, "msn", "0001", "김담당")


def test_shipment_yaml_values_fill_input_cells(tmp_path):
    case = tmp_path / DIRS["C01"].name
    shutil.copytree(DIRS["C01"], case)
    (case / "shipment.yaml").write_text((case / "shipment.yaml").read_text(encoding="utf-8")
                                        + "\nmrn: 26PORS0001i\nmsn: '0001'\ncarrier_code: PORS\n", encoding="utf-8")
    cr = W.run_case(case, AS_OF, tmp_path / "runs")
    assert not cr.entry.by_status("INPUT")
    assert cr.entry.cell("mrn").value == "26PORS0001i"


def test_scanned_case_runs_with_reading_marks(built, kb, tmp_path):
    """새 5단계: 스캔본 C05도 끝까지 돈다. 판독 값은 출처에 '(AI 판독)', 리포트·엑셀에 근거 이미지(승인 조건에는 넣지 않음)."""
    from openpyxl import load_workbook

    g, res, e = built["C05"]
    assert e.info["read_docs"] == "HBL, CI, PL" and e.info["readers"] == "claude-opus-5-5"
    assert e.cell("house_no").origin.startswith("HBL(AI 판독)") and e.cell("house_no").value == "MLLSGN2612-0314"
    assert [f for f in res.findings if f.severity in ("WARN", "ERROR")] == []
    md = render_markdown(g, res, kb, e, state="NEEDS_REVIEW", trace={})
    assert "AI 판독(claude-opus-5-5): HBL, CI, PL" in md
    run = W.run_case(DIRS["C05"], AS_OF, tmp_path / "runs")
    assert run.entry.cell("gross_kg").value == "4580.000"
    imgs = sorted((run.run_dir / "evidence").glob("*.png"))
    assert len(imgs) > 40 and (run.run_dir / "evidence" / "HBL_house_no.png").exists()
    report = (run.run_dir / "report.md").read_text(encoding="utf-8")
    assert "## 판독 근거" in report and "](evidence/HBL_house_no.png)" in report
    ws = load_workbook(run.run_dir / "manifest_draft.xlsx")["판독 근거"]
    assert ws.max_row == len(imgs) + 1 and len(ws._images) == len(imgs)
    assert sum(k.startswith("readings/") for k in run.trace["inputs"]) == 3


def test_text_case_has_no_reading_section(built, kb):
    g, res, e = built["C01"]
    assert "read_docs" not in e.info
    assert "## 판독 근거" not in render_markdown(g, res, kb, e, state="NEEDS_REVIEW", trace={})


def test_run_stops_when_reading_missing(tmp_path, monkeypatch):
    from manifest_builder.extract import reading as R

    monkeypatch.setattr(R, "READINGS_DIR", tmp_path / "empty")
    with pytest.raises(W.ReadingNeeded, match="판독이 필요한 서류 3개") as ei:
        W.run_case(DIRS["C05"], AS_OF, tmp_path / "runs")
    assert len(ei.value.tasks) == 3 and not (tmp_path / "runs").exists()
