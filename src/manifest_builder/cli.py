"""명령행 진입점.

- `manifest check`  온톨로지·규칙 카탈로그·법령 스냅샷·지식 카드 점검
- `manifest extract <케이스 폴더>`  텍스트 PDF 양식 파서로 값 추출(근거 포함)
- `manifest eval-extract [samples]`  추출 결과를 정답지와 비교
- `manifest run <케이스 폴더> [--as-of YYYY-MM-DD]`  판단 + 적하목록 초안 엑셀·리포트(runs/<run_id>/)
- `manifest repro [--n 100 --procs 10]`  재현성 검사(같은 입력 N번 → 같은 해시, 입력을 바꾸면 해시가 바뀌는지도 확인)
- `manifest confirm|override|approve|export <실행 폴더> ...`  사람 확인·승인·제출용 출력(Action)
"""

from __future__ import annotations

import argparse
import sys

from .knowledge.compiler import KnowledgeError, compile_knowledge
from .model.loader import OntologyError, load_ontology
from .rules.legal import load_legal_records, load_snapshot_meta
from .rules.registry import CatalogError, load_registry


def _check() -> int:
    try:
        ont = load_ontology()
        reg = load_registry(ontology=ont)
    except (OntologyError, CatalogError) as exc:
        print(exc, file=sys.stderr)
        return 1
    print(f"온톨로지: 객체 {len(ont.objects)} / 링크 {len(ont.links)} / 열거형 {len(ont.enums)} / Action {len(ont.actions)}")
    print(f"법정 규칙: {len(reg.entries)}개 (미구현 {len(reg.unimplemented())})")
    print(f"근거 조항 위치 확인 필요(TO_VERIFY): {', '.join(reg.to_verify()) or '없음'}")
    print(f"국제 표준에만 근거(STANDARD_ONLY, 법정 의무 아님): {', '.join(reg.standard_only()) or '없음'}")
    records = load_legal_records()
    for meta in load_snapshot_meta():
        n = meta["notice"]
        print(f"법령 스냅샷: {n['number']} (시행 {n['effective_from']}) 조항 {len(meta['records'])}건")
    bad_hash = [sid for sid, r in records.items() if not r.hash_ok()]
    unresolved = reg.unresolved_cites(set(records))
    print(f"원문에서 찾지 못한 근거: {', '.join(f'{k}={v}' for k, v in unresolved.items()) or '없음'}")
    if bad_hash:
        print(f"스냅샷 해시 불일치: {', '.join(bad_hash)}")
    if unresolved or bad_hash:
        return 1
    try:
        kb = compile_knowledge(ontology=ont, registry=reg)
    except KnowledgeError as exc:
        print(exc, file=sys.stderr)
        return 1
    count = {s: len(kb.by_status(s)) for s in ("active", "experimental", "draft", "retired")}
    print("지식 카드: " + " / ".join(f"{k} {v}" for k, v in count.items()) + f" (hash {kb.knowledge_hash[:12]})")
    if kb.warnings:
        print(f"지식 카드 경고 {len(kb.warnings)}건:")
        for w in kb.warnings:
            print(f"  - {w}")
    empty = [cq for cq, owners in reg.cq_coverage().items() if not owners]
    print(f"담당 없는 역량 질문: {', '.join(empty) or '없음'}")
    return 0


def _jsonable(x):
    from dataclasses import asdict, is_dataclass
    from datetime import date
    from decimal import Decimal

    if is_dataclass(x):
        return _jsonable(asdict(x))
    if isinstance(x, dict):
        return {k: _jsonable(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_jsonable(v) for v in x]
    if isinstance(x, (Decimal, date)):
        return str(x)
    return x


def _extract(case_dir: str) -> int:
    import json
    from pathlib import Path

    from .extract.pipeline import extract_case

    ext = extract_case(Path(case_dir))
    data = _jsonable(ext)
    # 사람이 확인할 값: 있어야 하는데 못 정한 값(UNKNOWN). 장소는 후보·나라를 함께 보여 준다(D-2026-12-10-33)
    data["review"] = [
        {"doc": d.doc_type, "field": k, "quote": x.quote, "reason": x.note, "candidates": list(x.candidates), "country": x.country}
        for d in ext.docs.values() for k, x in sorted(d.fields.items()) if x.status == "UNKNOWN"
    ]
    print(json.dumps(data, ensure_ascii=False, indent=2))
    return 1 if ext.errors else 0


def _run(case_dir: str, as_of: str | None, as_json: bool, runs_dir: str | None) -> int:
    import json
    from datetime import date
    from pathlib import Path

    from .actions.workflow import RUNS_DIR, ActionError, run_case
    from .knowledge.compiler import KnowledgeError

    try:
        cr = run_case(Path(case_dir), date.fromisoformat(as_of) if as_of else date.today(), Path(runs_dir) if runs_dir else RUNS_DIR)
    except (ActionError, KnowledgeError) as exc:
        print(exc, file=sys.stderr)
        return 1
    if as_json:
        out = cr.result.to_dict()
        out["result_hash"] = cr.result.result_hash
        print(json.dumps(out, ensure_ascii=False, indent=2))
        return 0
    _print_run(cr)
    return 0


def _print_run(cr) -> None:  # type: ignore[no-untyped-def]
    from .actions.workflow import approval_blockers

    res, e = cr.result, cr.entry
    print(f"{cr.run_dir}")
    print(f"상태: {cr.state['status']}  종합 심각도: {res.overall_severity}  판단 결과 해시: {res.result_hash[:12]}  적하목록 값 해시: {e.content_hash[:12]}")
    for f in res.findings:
        if f.is_issue:
            ov = cr.state["overrides"].get(f.source)
            print(f"  [{f.outcome} {f.severity}] {f.source}: {f.message}" + (f"  → {ov['status']}({ov['by']})" if ov else ""))
    todo = e.by_status("INPUT", "CHECK")
    print(f"입력·확인 필요 칸 {len(todo)}개: " + ", ".join(f"{c.key}({c.status})" for c in todo))
    blockers = approval_blockers(cr, None)
    if blockers:
        print(f"승인 전 처리할 것 {len(blockers)}가지:")
        for b in blockers:
            print(f"  - {b}")
    else:
        print("승인 가능")
    print("결과물: report.md, report.html, manifest_draft.xlsx, findings.json, trace.json, action_log.jsonl")


def _action(args) -> int:  # type: ignore[no-untyped-def]
    from pathlib import Path

    from .actions import workflow as W
    from .knowledge.compiler import KnowledgeError

    d = Path(args.run_dir)
    try:
        if args.cmd == "confirm":
            cr = W.confirm_field(d, args.key, args.value, args.by, args.reason or "")
        elif args.cmd == "override":
            cr = W.override_finding(d, args.source, args.reason_code, args.comment, args.by, args.dismiss)
        elif args.cmd == "approve":
            cr = W.approve(d, args.by, args.role)
        else:
            path = W.export(d)
            print(f"제출용 출력: {path}")
            return 0
    except (W.ActionError, KnowledgeError) as exc:
        print(exc, file=sys.stderr)
        return 1
    _print_run(cr)
    return 0


def _reading_tasks(case_dir: str, out: str | None) -> int:
    import json
    from pathlib import Path

    from .actions.workflow import RUNS_DIR
    from .extract.pages import save_page_png
    from .extract.pipeline import extract_case
    from .extract.reading import INSTRUCTIONS, READING_VERSION

    cd = Path(case_dir)
    ext = extract_case(cd)
    if not ext.needs_reading:
        print(f"{cd.name}: 판독이 필요한 서류 없음(판독 {len(ext.read_docs)}개 저장됨)")
        return 0
    od = Path(out) if out else RUNS_DIR / "reading_tasks" / cd.name
    tasks = []
    for t in ext.needs_reading:
        img = save_page_png(cd / t.file, od / f"{Path(t.file).stem}.png")
        tasks.append({"file": str(cd / t.file), "doc_type": t.doc_type, "reason": t.reason, "sha256": t.sha256,
                      "page_image": str(img), "answer": str(od / f"{Path(t.file).stem}.reading.json")})
    (od / "tasks.json").write_text(json.dumps({"reading_version": READING_VERSION, "instructions": str(INSTRUCTIONS), "tasks": tasks},
                                              ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"{cd.name}: 판독할 서류 {len(tasks)}개 → {od}/tasks.json (지침 v{READING_VERSION}: {INSTRUCTIONS})")
    for t in tasks:
        print(f"  - {Path(t['file']).name} ({t['doc_type']}, {t['reason']}) 이미지 {t['page_image']}")
    print("서류 1장당 판독 1회(다른 서류를 보지 않음). 판독 JSON을 answer 경로에 쓰고 다음으로 제출:")
    print("  manifest submit-reading <pdf> <answer.json> --reader <모델 이름>")
    return 0


def _submit_reading(pdf: str, reading_json: str, reader: str) -> int:
    import hashlib
    import json
    from pathlib import Path

    from .extract.reading import ReadingError, save_reading

    p = Path(pdf)
    dtype = p.name.split("_")[1] if p.name.count("_") >= 2 else ""
    try:
        data = json.loads(Path(reading_json).read_text(encoding="utf-8"))
        out = save_reading(p, hashlib.sha256(p.read_bytes()).hexdigest(), dtype, data, reader)
    except json.JSONDecodeError as exc:
        print(f"{reading_json}: JSON이 아님({exc})", file=sys.stderr)
        return 1
    except ReadingError as exc:
        print(exc, file=sys.stderr)
        return 1
    print(f"저장: {out}")
    return 0


def _eval_extract(root: str) -> int:
    from pathlib import Path

    from .extract.evaluate import compare_case, summarize
    from .extract.pipeline import extract_case

    bad = 0
    for d in sorted(p for p in Path(root).iterdir() if (p / "_answer_key.json").exists()):
        ext = extract_case(d)
        if ext.needs_reading:
            print(f"{d.name}: 판독이 필요한 서류 {len(ext.needs_reading)}개(manifest reading-tasks로 준비)")
            for e in ext.errors:
                print(f"  - {e}")
            bad += 1
            continue
        checks = compare_case(d, ext)
        s = summarize(checks)
        total = s["MATCH"] + s["MISMATCH"] + s["MISSING"]
        rd = f", AI 판독 서류 {len(ext.read_docs)}개" if ext.read_docs else ""
        print(f"{d.name}: 일치 {s['MATCH']}/{total}, 틀림 {s['MISMATCH']}, 확인 불가 {s['MISSING']}, 서류에 없음 {s["NOT_ON_DOC"]}{rd}")
        for c in checks:
            if c.status in ("MISMATCH", "MISSING"):
                bad += 1
                print(f"  - {c.status} {c.path}: 정답 {c.expected!r} / 추출 {c.got!r} {c.note}")
    return 1 if bad else 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="manifest")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("check", help="온톨로지 YAML과 규칙 카탈로그를 점검")
    pe = sub.add_parser("extract", help="케이스 폴더의 텍스트 PDF에서 값을 추출(JSON)")
    pe.add_argument("case_dir")
    pv = sub.add_parser("eval-extract", help="추출 결과를 정답지와 비교")
    pv.add_argument("root", nargs="?", default="samples")
    pr = sub.add_parser("run", help="추출 → 판단 → 적하목록 초안 엑셀·리포트(runs/<run_id>/)")
    pr.add_argument("case_dir")
    pr.add_argument("--as-of", help="기준일 YYYY-MM-DD(기한 판정·카드 유효기간). 없으면 오늘")
    pr.add_argument("--json", action="store_true", help="판단 결과 JSON도 출력")
    pr.add_argument("--runs-dir", help="실행 폴더 위치(기본 runs/)")
    pp = sub.add_parser("repro", help="재현성 검사(P3): 케이스마다 N번 실행해 결과 해시·산출 파일이 모두 같은지 확인")
    pp.add_argument("--n", type=int, default=100, help="케이스당 총 실행 횟수(기본 100)")
    pp.add_argument("--procs", type=int, default=10, help="프로세스 수(각각 다른 PYTHONHASHSEED, n은 procs로 나누어 떨어져야 함)")
    pp.add_argument("--as-of", default="2026-12-11", help="기준일 YYYY-MM-DD")
    pp.add_argument("--cases", nargs="+", help="케이스 폴더(기본: samples 5개 + tests/fixtures/scanned 5개)")
    pp.add_argument("--out", help="요약 JSON 저장 경로")
    pp.add_argument("--no-sensitivity", action="store_true", help="민감도 검사(입력을 바꾸면 해시가 바뀌는지) 생략")
    pc = sub.add_parser("confirm", help="ConfirmField(사람): 적하목록 칸 값 입력·확정")
    pc.add_argument("run_dir")
    pc.add_argument("key")
    pc.add_argument("value")
    pc.add_argument("--by", required=True)
    pc.add_argument("--reason")
    po = sub.add_parser("override", help="OverrideFinding(사람): 판단 결과를 위험 감수·오탐 처리")
    po.add_argument("run_dir")
    po.add_argument("source", help="규칙·카드 ID(예: R-WT-01)")
    po.add_argument("--reason-code", required=True)
    po.add_argument("--comment", required=True)
    po.add_argument("--by", required=True)
    po.add_argument("--dismiss", action="store_true", help="오탐(DISMISSED). 없으면 위험 감수(ACCEPTED_RISK)")
    pa = sub.add_parser("approve", help="ApproveManifest(사람)")
    pa.add_argument("run_dir")
    pa.add_argument("--by", required=True)
    pa.add_argument("--role", required=True, help="IMPORT_STAFF | IMPORT_TEAM_LEAD")
    pt = sub.add_parser("reading-tasks", help="판독이 필요한 서류(스캔본·처음 보는 양식)의 페이지 이미지·작업 목록 만들기")
    pt.add_argument("case_dir")
    pt.add_argument("--out", help="작업 폴더(기본 runs/reading_tasks/<케이스>)")
    ps = sub.add_parser("submit-reading", help="에이전트 판독 JSON을 검사해 readings/에 저장")
    ps.add_argument("pdf")
    ps.add_argument("reading_json")
    ps.add_argument("--reader", required=True, help="판독한 모델 이름(예: claude-opus-5-5)")
    pin = sub.add_parser("intake", help="새 건 서류를 케이스 폴더로 정리(내용으로 서류 종류 판별, 이름 규칙, 원본 보관, shipment.yaml)")
    pin.add_argument("inputs", nargs="+", help="PDF 파일 또는 폴더(폴더는 바로 아래 파일만)")
    pin.add_argument("--case", required=True, help="케이스 번호 3자리(예: C06)")
    pin.add_argument("--label", help="폴더 이름 뒤 설명(예: SEA-FCL_CNSHA-KRPUS)")
    pin.add_argument("--type", action="append", default=[], metavar="파일=종류", help="스캔본 등 내용으로 못 정한 서류의 종류(HBL|HAWB|CI|PL). 여러 번 가능")
    pin.add_argument("--eta", help="입항 예정일 YYYY-MM-DD")
    pin.add_argument("--eta-source", help="PRE_ALERT | CARRIER_TRACKING | TERMINAL_SCHEDULE | MANUAL(기본)")
    pin.add_argument("--by", help="정리한 사람·에이전트 이름(intake.json에 기록)")
    pin.add_argument("--inbox", help="케이스 폴더를 만들 위치(기본 inbox/, MANIFEST_INBOX)")
    pin.add_argument("--dry-run", action="store_true", help="판별 결과만 보여 주고 만들지 않음")
    px = sub.add_parser("export", help="ExportManifest: 승인된 건을 제출용 엑셀로")
    px.add_argument("run_dir")
    args = parser.parse_args(argv)
    if args.cmd == "check":
        return _check()
    if args.cmd == "reading-tasks":
        return _reading_tasks(args.case_dir, args.out)
    if args.cmd == "submit-reading":
        return _submit_reading(args.pdf, args.reading_json, args.reader)
    if args.cmd == "intake":
        from .intake import cmd_intake

        return cmd_intake(args)
    if args.cmd == "repro":
        from .repro import cmd_repro

        return cmd_repro(args.n, args.procs, args.as_of, args.cases, args.out, not args.no_sensitivity)
    if args.cmd == "run":
        return _run(args.case_dir, args.as_of, args.json, args.runs_dir)
    if args.cmd in ("confirm", "override", "approve", "export"):
        return _action(args)
    if args.cmd == "extract":
        return _extract(args.case_dir)
    if args.cmd == "eval-extract":
        return _eval_extract(args.root)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
