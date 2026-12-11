"""manifest intake(3-1-7): 거래처식 파일 이름 → 내용으로 종류 판별 → 규칙 이름의 케이스 폴더."""

from __future__ import annotations

import json
import shutil
from datetime import date
from pathlib import Path

import pytest
import yaml

from manifest_builder.actions.workflow import run_case
from manifest_builder.extract.pipeline import extract_case
from manifest_builder.intake import IntakeError, intake, title_type

ROOT = Path(__file__).resolve().parent.parent
C01 = ROOT / "samples" / "C01_SEA-FCL_CNSHA-KRPUS"
C03 = ROOT / "samples" / "C03_AIR-CONSOL_FRA-ICN"
C02_SCAN = ROOT / "tests" / "fixtures" / "scanned" / "C02_SEA-LCL_DEHAM-KRPUS_SCAN"
AS_OF = date(2026, 12, 11)


def _one(d: Path, kind: str) -> Path:
    return next(d.glob(f"*_{kind}_*.pdf"))


@pytest.fixture()
def mail(tmp_path: Path) -> Path:
    """Pre-alert 메일 첨부처럼 규칙 없는 이름 + PDF 아닌 파일."""
    m = tmp_path / "mail"
    m.mkdir()
    shutil.copy(_one(C01, "HBL"), m / "BL draft MHSHA26120418.pdf")
    shutil.copy(_one(C01, "CI"), m / "Invoice final (1).pdf")
    shutil.copy(_one(C01, "PL"), m / "packing.pdf")
    (m / "notes.txt").write_text("memo", encoding="utf-8")
    return m


@pytest.fixture()
def scans(tmp_path: Path) -> Path:
    s = tmp_path / "scan"
    s.mkdir()
    for i, k in enumerate(("HBL", "CI", "PL"), start=1):
        shutil.copy(_one(C02_SCAN, k), s / f"scan000{i}.pdf")
    return s


def test_text_pdfs_classified_by_form_and_renamed(mail: Path, tmp_path: Path) -> None:
    r = intake([str(mail)], "C06", label="SEA-FCL_CNSHA-KRPUS", eta="2026-12-11", eta_source="PRE_ALERT", by="t", inbox=tmp_path / "inbox")
    assert r.written and not r.needs_type
    got = {Path(d.original).name: (d.doc_type, d.method, d.new_name) for d in r.docs}
    assert got == {
        "BL draft MHSHA26120418.pdf": ("HBL", "FORM", "C06_HBL_BL-DRAFT-MHSHA26120418.pdf"),
        "Invoice final (1).pdf": ("CI", "FORM", "C06_CI_INVOICE-FINAL-1.pdf"),
        "packing.pdf": ("PL", "FORM", "C06_PL_PACKING.pdf"),
    }
    cd = r.case_dir
    assert cd.name == "C06_SEA-FCL_CNSHA-KRPUS"
    assert sorted(p.name for p in (cd / "_originals").iterdir()) == sorted(["BL draft MHSHA26120418.pdf", "Invoice final (1).pdf", "packing.pdf"])
    assert (cd / "C06_HBL_BL-DRAFT-MHSHA26120418.pdf").read_bytes() == _one(C01, "HBL").read_bytes()
    ship = yaml.safe_load((cd / "shipment.yaml").read_text(encoding="utf-8"))
    assert ship["eta"] == date(2026, 12, 11) and ship["eta_source"] == "PRE_ALERT"
    log = json.loads((cd / "intake.json").read_text(encoding="utf-8"))
    assert log["skipped"] == ["notes.txt"] and len(log["documents"]) == 3
    assert any("notes.txt" in w for w in r.warnings)


def test_intake_case_gives_same_findings_as_sample(mail: Path, tmp_path: Path) -> None:
    r = intake([str(mail)], "C06", eta="2026-12-11", inbox=tmp_path / "inbox")
    a = run_case(r.case_dir, AS_OF, tmp_path / "runs")
    b = run_case(C01, AS_OF, tmp_path / "runs0")
    key = lambda res: sorted((f.source, f.outcome, f.severity) for f in res.findings)
    assert key(a.result) == key(b.result)


def test_scans_stop_for_agent_type_then_reuse_readings(scans: Path, tmp_path: Path) -> None:
    inbox = tmp_path / "inbox"
    r = intake([str(scans)], "C07", inbox=inbox)
    assert not r.written and len(r.needs_type) == 3 and not r.case_dir.exists()
    assert all(Path(p).exists() for p in r.task_images.values())
    r2 = intake([str(scans)], "C07", types=["scan0001.pdf=HBL", "scan0002.pdf=CI", "scan0003.pdf=PL"], by="agent", inbox=inbox)
    assert r2.written and {d.method for d in r2.docs} == {"AGENT"}
    ext = extract_case(r2.case_dir)                  # 파일 해시가 같아 저장된 판독을 그대로 씀
    assert not ext.needs_reading and not ext.errors and sorted(ext.read_docs) == ["C07_CI_SCAN0002.pdf", "C07_HBL_SCAN0001.pdf", "C07_PL_SCAN0003.pdf"]
    ship = yaml.safe_load((r2.case_dir / "shipment.yaml").read_text(encoding="utf-8"))
    assert ship["eta"] is None and any("ETA 없음" in w for w in r2.warnings)


def test_rerun_same_input_is_noop_and_conflict_rejected(mail: Path, tmp_path: Path) -> None:
    inbox = tmp_path / "inbox"
    intake([str(mail)], "C06", inbox=inbox)
    again = intake([str(mail)], "C06", inbox=inbox)
    assert again.already and not again.written
    with pytest.raises(IntakeError, match="내용이 다름"):
        intake([str(_one(C01, "HBL"))], "C06", inbox=inbox)
    with pytest.raises(IntakeError, match="다른 폴더"):
        intake([str(mail)], "C06", label="X", inbox=inbox)


@pytest.mark.parametrize(
    ("files", "types", "msg"),
    [
        (["packing.pdf", "BL draft MHSHA26120418.pdf"], ["packing.pdf=CI"], "내용 판별"),     # 에이전트 지정이 양식과 다름
        (["Invoice final (1).pdf", "packing.pdf"], [], "운송서류"),                         # 운송서류 없음
        (["BL draft MHSHA26120418.pdf", "dup_ci.pdf", "Invoice final (1).pdf"], [], "같은 종류"),
        (["packing.pdf"], ["nothere.pdf=CI"], "입력에 없음"),
        (["packing.pdf"], ["packing.pdf=XX"], "종류는"),
    ],
)
def test_rejects(mail: Path, tmp_path: Path, files: list[str], types: list[str], msg: str) -> None:
    shutil.copy(_one(ROOT / "samples" / "C04_SEA-FCL_CNNGB-KRINC", "CI"), mail / "dup_ci.pdf")
    with pytest.raises(IntakeError, match=msg):
        intake([str(mail / f) for f in files], "C08", types=types, inbox=tmp_path / "inbox")
    assert not (tmp_path / "inbox" / "C08").exists()


def test_bad_case_and_label(mail: Path, tmp_path: Path) -> None:
    with pytest.raises(IntakeError, match="3자리"):
        intake([str(mail)], "C6", inbox=tmp_path)
    with pytest.raises(IntakeError, match="label"):
        intake([str(mail)], "C06", label="a b/c", inbox=tmp_path)


def test_same_file_twice_kept_once(mail: Path, tmp_path: Path) -> None:
    shutil.copy(mail / "packing.pdf", mail / "packing copy.pdf")
    r = intake([str(mail)], "C06", inbox=tmp_path / "inbox")
    assert len(r.docs) == 3 and any("같은 파일" in w for w in r.warnings)


def test_air_case(tmp_path: Path) -> None:
    r = intake([str(p) for p in sorted(C03.glob("*.pdf"))], "A01", eta="2026-12-11", inbox=tmp_path / "inbox")
    assert sorted(d.doc_type for d in r.docs) == ["CI", "HAWB", "PL"]


@pytest.mark.parametrize(
    ("text", "want"),
    [
        ("ACME LOGISTICS\nBILL OF LADING\nShipper", "HBL"),
        ("NON-NEGOTIABLE SEA WAYBILL\n", "HBL"),
        ("HOUSE AIR WAYBILL\nShipper's Name", "HAWB"),
        ("COMMERCIAL INVOICE\nB/L No. ABC123", "CI"),          # 'B/L No.' 칸은 B/L 제목으로 보지 않음
        ("PACKING LIST\nInvoice No. 1", "PL"),
        ("COMMERCIAL INVOICE AND PACKING LIST", None),          # 합쳐진 서류 → 에이전트 확인
        ("PROFORMA\nTERMS", None),
    ],
)
def test_title_type(text: str, want: str | None) -> None:
    assert title_type(text)[0] == want
