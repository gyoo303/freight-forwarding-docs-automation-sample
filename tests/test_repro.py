"""재현성(P3 "100번 돌려도 같은 결과"). 빠른 판은 기본 테스트, 100번 판은 `uv run pytest -m repro100`."""

from __future__ import annotations

from pathlib import Path

import pytest

from manifest_builder.repro import DEFAULT_CASES, cmd_repro, run_repro

ROOT = Path(__file__).resolve().parent.parent
QUICK = [ROOT / "samples/C01_SEA-FCL_CNSHA-KRPUS", ROOT / "samples/C03_AIR-CONSOL_FRA-ICN",
         ROOT / "tests/fixtures/scanned/C02_SEA-LCL_DEHAM-KRPUS_SCAN"]


def _assert_pass(res: dict) -> None:
    for name, r in res.items():
        assert not r["errors"], (name, r["errors"])
        assert not r["path_leaks"], (name, r["path_leaks"])
        bad = {k: v for k, v in r["distinct"].items() if v != 1}
        assert not bad, f"{name}: 실행마다 달라진 항목 {bad}"
        assert r["pass"], name


def test_repro_quick():
    """서로 다른 PYTHONHASHSEED 프로세스 2개 × 2회, 텍스트·항공·스캔 케이스: 모든 산출물 해시가 같다(xlsx 바이트 포함)."""
    res = run_repro([str(p) for p in QUICK], n=4, procs=2, as_of="2026-12-11")
    _assert_pass(res)
    assert all(r["n"] == 4 and r["seeds"] == ["1", "2"] for r in res.values())


def test_xlsx_bytes_independent_of_save_time(tmp_path):
    import time
    from datetime import date

    from manifest_builder.actions.workflow import run_case

    a = run_case(QUICK[0], date(2026, 12, 11), tmp_path / "a").run_dir / "manifest_draft.xlsx"
    time.sleep(2.1)       # zip·문서 속성의 저장 시각이 초 단위로 달라질 만큼 기다림
    b = run_case(QUICK[0], date(2026, 12, 11), tmp_path / "b").run_dir / "manifest_draft.xlsx"
    assert a.read_bytes() == b.read_bytes()


@pytest.mark.repro100
def test_repro_100_all_cases(tmp_path):
    out = tmp_path / "repro_100.json"
    assert cmd_repro(100, 10, "2026-12-11", DEFAULT_CASES, str(out), True) == 0
