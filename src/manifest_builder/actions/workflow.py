"""케이스 처리 흐름과 Action 검증(설계 2-4, 3-3, 3-4). 실행 결과는 runs/<run_id>/ 에 남는다.

runs/<run_id>/
  state.json          현재 상태(Shipment.status, 사람 확인 값, 위험 감수, 승인, 출력 이력)
  action_log.jsonl    Action 기록(추가만, 수정·삭제 없음)
  trace.json          입력 파일 해시, 규칙셋, 지식 해시, 기준일, 결과 해시
  findings.json       판단 결과 전체
  manifest_draft.xlsx 검토용 초안(승인 전)
  report.md / report.html  검증 리포트
  manifest_<case>_<hash8>.xlsx  제출용(승인 후 export)

판단은 매번 같은 입력에서 다시 계산한다(결정론). 사람 입력(confirm·override·approve)만 state.json에 쌓인다.
입력 파일이 run 때와 달라지면 모든 Action을 거부한다(다시 run).
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

import yaml

from ..export.evidence import evidence_rows, write_evidence_images
from ..export.entry import COMPANY_YAML, ManifestEntry, build_entry, load_company
from ..export.report import render_html, render_markdown
from ..export.xlsx import MAPPING_DIR, write_xlsx
from ..extract.hydrate import build_graph
from ..extract.pipeline import ReadingTask, extract_case
from ..extract.reading import reading_path
from ..knowledge.compiler import KnowledgeBase, compile_knowledge
from ..model.graph import OntologyGraph
from ..rules.engine import ValidationResult, run_validation

ROOT = Path(__file__).resolve().parents[3]
RUNS_DIR = ROOT / "runs"
REASON_CODES = {
    "PARTNER_CONFIRMED": "해외 파트너에 확인함(값이 맞음)",
    "CORRECTED_DOC": "정정 서류를 받아 반영함",
    "SPLIT_SHIPMENT": "분할선적 확인",
    "FALSE_ALARM": "판단 오류(오탐)",
    "OTHER": "기타(코멘트 필수)",
}
ROLES = {"IMPORT_STAFF": "수입팀 담당자", "IMPORT_TEAM_LEAD": "수입팀장"}


class ActionError(Exception):
    """Action 사전 조건 위반. 메시지는 사람이 읽는 사유."""


class ReadingNeeded(ActionError):
    """스캔본·처음 보는 양식이거나 양식 파서가 필수 값을 못 읽었는데(보충 판독, D-2026-12-10-77) 저장된 판독이 없음 → 에이전트 판독 후 다시 run(3-1-6)."""

    def __init__(self, case_dir: Path, tasks: list[ReadingTask]):
        self.case_dir, self.tasks = case_dir, tasks
        lines = [f"{case_dir.name}: 판독이 필요한 서류 {len(tasks)}개(스캔본·처음 보는 양식·보충 판독). 판단을 시작하지 않았습니다"]
        lines += [f"  - {t.file} ({t.doc_type}, {t.reason})" for t in tasks]
        lines.append(f"  → manifest reading-tasks {case_dir} 로 페이지 이미지를 만들고, 판독 후 manifest submit-reading 으로 제출")
        super().__init__("\n".join(lines))


@dataclass
class CaseRun:
    run_dir: Path
    state: dict[str, Any]
    graph: OntologyGraph
    result: ValidationResult
    kb: KnowledgeBase
    entry: ManifestEntry
    trace: dict[str, Any]


def _sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def input_hashes(case_dir: Path, mapping: str = "default") -> dict[str, str]:
    files = sorted(case_dir.glob("*.pdf")) + [case_dir / "shipment.yaml"]
    out = {p.name: _sha(p) for p in files if p.exists()}
    for p in files:            # 판독을 쓰는 서류는 판독 파일도 입력(판독이 바뀌면 다른 실행)
        if p.suffix == ".pdf" and (rp := reading_path(out[p.name])).exists():
            out[f"readings/{rp.name}"] = _sha(rp)
    if COMPANY_YAML.exists():
        out["config/company.yaml"] = _sha(COMPANY_YAML)
    out[f"mappings/{mapping}.yaml"] = _sha(MAPPING_DIR / f"{mapping}.yaml")
    return out


def _state_hash(state: dict[str, Any]) -> str:
    return hashlib.sha256(json.dumps(state, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def _now() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def _compute(case_dir: Path, as_of: date, state: dict[str, Any]) -> tuple[OntologyGraph, ValidationResult, KnowledgeBase, ManifestEntry]:
    kb = compile_knowledge()     # 컴파일 실패 시 KnowledgeError로 모든 Action 차단(3-3 지식 필수 로드)
    ext = extract_case(case_dir)
    if ext.needs_reading:
        raise ReadingNeeded(case_dir, ext.needs_reading)
    if ext.transport is None:
        raise ActionError(f"{case_dir.name}: 운송서류를 읽지 못함")
    g = build_graph(case_dir, ext)
    res = run_validation(g, kb, as_of)
    ship = yaml.safe_load((case_dir / "shipment.yaml").read_text(encoding="utf-8")) if (case_dir / "shipment.yaml").exists() else {}
    e = build_entry(g, res, kb, ship or {}, load_company(), state.get("confirmations", {}), state.get("overrides", {}))
    return g, res, kb, e


def _write_outputs(cr: CaseRun) -> None:
    d = cr.run_dir
    (d / "findings.json").write_text(json.dumps(cr.result.to_dict() | {"result_hash": cr.result.result_hash}, ensure_ascii=False, indent=2), encoding="utf-8")
    (d / "trace.json").write_text(json.dumps(cr.trace, ensure_ascii=False, indent=2, sort_keys=True), encoding="utf-8")
    ev = evidence_rows(cr.graph, Path(cr.state["case_dir"]))
    write_evidence_images(ev, d)
    md = render_markdown(cr.graph, cr.result, cr.kb, cr.entry, state=cr.state["status"], trace=cr.trace, overrides=cr.state["overrides"],
                         approval=cr.state.get("approval"), evidence=ev)
    (d / "report.md").write_text(md, encoding="utf-8")
    (d / "report.html").write_text(render_html(md, f"적하목록 검증 리포트 {cr.entry.case_id}"), encoding="utf-8")
    write_xlsx(cr.entry, cr.result, d / "manifest_draft.xlsx", final=False, evidence=ev, image_root=d)


def _trace(case_dir: Path, as_of: date, res: ValidationResult, kb: KnowledgeBase, e: ManifestEntry) -> dict[str, Any]:
    return {"case_id": e.case_id, "case_dir": str(case_dir), "as_of": as_of.isoformat(), "inputs": input_hashes(case_dir),
            "ruleset": res.ruleset, "knowledge_hash": kb.knowledge_hash, "result_hash": res.result_hash, "entry_hash": e.content_hash}


def _log(run_dir: Path, action: str, actor: str, name: str | None, params: dict[str, Any], before: str, after: str) -> None:
    rec = {"action_type": action, "actor": actor, "actor_name": name, "params": params, "before_hash": before, "after_hash": after, "at": _now()}
    path = run_dir / "action_log.jsonl"
    n = sum(1 for _ in path.open(encoding="utf-8")) if path.exists() else 0
    rec = {"action_id": f"{run_dir.name}/A{n + 1:03d}", **rec}
    with path.open("a", encoding="utf-8") as fh:      # append-only
        fh.write(json.dumps(rec, ensure_ascii=False, sort_keys=True) + "\n")


def _status_after_validation(res: ValidationResult, e: ManifestEntry, overrides: dict[str, Any]) -> str:
    open_err = [f for f in res.findings if f.outcome == "VIOLATION" and f.severity == "ERROR" and f.source not in overrides]
    return "NEEDS_REVIEW" if (open_err or not e.ready or any(a["enforce"] for a in res.approvals) or
                              any(f.is_issue and f.source not in overrides for f in res.findings)) else "VALIDATED"


def run_case(case_dir: Path, as_of: date, runs_dir: Path = RUNS_DIR) -> CaseRun:
    """IngestDocuments → ProposeExtraction → RunValidation. 같은 입력·기준일이면 같은 run_id."""
    hashes = input_hashes(case_dir)
    key = hashlib.sha256(json.dumps(hashes, sort_keys=True).encode()).hexdigest()[:8]
    cid = case_dir.name[:3]
    run_dir = runs_dir / f"{cid}_{as_of:%Y%m%d}_{key}"
    if (run_dir / "state.json").exists():
        old = json.loads((run_dir / "state.json").read_text(encoding="utf-8"))
        if old["confirmations"] or old["overrides"] or old["status"] in ("APPROVED", "EXPORTED"):
            raise ActionError(f"{run_dir.name}: 사람 확인이 진행 중인 실행입니다. confirm/override/approve/export를 쓰거나 폴더를 옮긴 뒤 다시 run")
    state = {"run_id": run_dir.name, "case_dir": str(case_dir), "as_of": as_of.isoformat(), "status": "RECEIVED",
             "confirmations": {}, "overrides": {}, "approval": None, "exports": []}
    g, res, kb, e = _compute(case_dir, as_of, state)
    run_dir.mkdir(parents=True, exist_ok=True)
    if (run_dir / "action_log.jsonl").exists():
        (run_dir / "action_log.jsonl").unlink()      # 사람 Action이 없는 재실행만 여기까지 옴(위 검사)
    h0 = _state_hash(state)
    _log(run_dir, "IngestDocuments", "AGENT", None, {"files": sorted(hashes)}, "", h0)
    state["status"] = "EXTRACTED"
    h1 = _state_hash(state)
    _log(run_dir, "ProposeExtraction", "AGENT", None,
         {"extractor": "text-pdf-form-parser", "agent_reading": sorted(k for k in hashes if k.startswith("readings/"))}, h0, h1)
    state["status"] = _status_after_validation(res, e, {})
    h2 = _state_hash(state)
    _log(run_dir, "RunValidation", "AGENT", None, {"as_of": as_of.isoformat(), "result_hash": res.result_hash, "entry_hash": e.content_hash}, h1, h2)
    cr = CaseRun(run_dir, state, g, res, kb, e, _trace(case_dir, as_of, res, kb, e))
    _save(cr)
    return cr


def _save(cr: CaseRun) -> None:
    (cr.run_dir / "state.json").write_text(json.dumps(cr.state, ensure_ascii=False, indent=2, sort_keys=True), encoding="utf-8")
    _write_outputs(cr)


def load_run(run_dir: Path) -> CaseRun:
    state = json.loads((run_dir / "state.json").read_text(encoding="utf-8"))
    trace = json.loads((run_dir / "trace.json").read_text(encoding="utf-8"))
    case_dir = Path(state["case_dir"])
    now = input_hashes(case_dir)
    if now != trace["inputs"]:
        changed = sorted(k for k in set(now) | set(trace["inputs"]) if now.get(k) != trace["inputs"].get(k))
        raise ActionError(f"입력 파일이 run 이후 바뀜({', '.join(changed)}). 다시 manifest run 필요")
    g, res, kb, e = _compute(case_dir, date.fromisoformat(state["as_of"]), state)
    if res.result_hash != trace["result_hash"] or kb.knowledge_hash != trace["knowledge_hash"]:
        raise ActionError("규칙·지식 카드가 run 이후 바뀌어 판단 결과가 다름. 다시 manifest run 필요")
    return CaseRun(run_dir, state, g, res, kb, e, trace)


def _human(name: str | None) -> str:
    if not name or not name.strip():
        raise ActionError("사람 Action은 실행자 이름(--by)이 필요")
    return name.strip()


def _editable(cr: CaseRun) -> None:
    if cr.state["status"] not in ("VALIDATED", "NEEDS_REVIEW"):
        raise ActionError(f"상태 {cr.state['status']}: 승인·출력 후에는 값을 바꿀 수 없음(다시 run)")


def _apply(cr: CaseRun, action: str, by: str, params: dict[str, Any], mutate) -> CaseRun:  # type: ignore[no-untyped-def]
    before = _state_hash(cr.state)
    mutate(cr.state)
    g, res, kb, e = _compute(Path(cr.state["case_dir"]), date.fromisoformat(cr.state["as_of"]), cr.state)
    if cr.state["status"] in ("VALIDATED", "NEEDS_REVIEW"):
        cr.state["status"] = _status_after_validation(res, e, cr.state["overrides"])
    cr = CaseRun(cr.run_dir, cr.state, g, res, kb, e, cr.trace | {"entry_hash": e.content_hash})
    _log(cr.run_dir, action, "HUMAN" if action != "ExportManifest" else "SYSTEM", by, params, before, _state_hash(cr.state))
    _save(cr)
    return cr


def confirm_field(run_dir: Path, key: str, value: str, by: str | None, reason: str = "") -> CaseRun:
    """ConfirmField(사람): 적하목록 칸 값을 입력·확정. 빈 문자열이면 빈칸으로 확정."""
    name = _human(by)
    cr = load_run(run_dir)
    _editable(cr)
    keys = {c.key: c for c in cr.entry.cells}
    if key not in keys:
        raise ActionError(f"없는 칸: {key}. 가능한 칸: {', '.join(keys)}")
    if keys[key].status not in ("INPUT", "CHECK", "CONFIRMED") and not reason:
        raise ActionError(f"{key}: 상태 {keys[key].status} 칸을 바꾸려면 사유(--reason) 필요")
    def m(s: dict[str, Any]) -> None:
        s["confirmations"][key] = {"value": value, "by": name, "reason": reason}
    return _apply(cr, "ConfirmField", name, {"key": key, "value": value, "reason": reason}, m)


def override_finding(run_dir: Path, source: str, reason_code: str, comment: str, by: str | None, dismiss: bool = False) -> CaseRun:
    """OverrideFinding(사람): 판단 결과를 위험 감수(ACCEPTED_RISK) 또는 오탐(DISMISSED)으로. 사유코드 + 코멘트 필수."""
    name = _human(by)
    cr = load_run(run_dir)
    _editable(cr)
    if reason_code not in REASON_CODES:
        raise ActionError(f"사유코드는 {', '.join(REASON_CODES)} 중 하나")
    if not comment or not comment.strip():
        raise ActionError("코멘트(--comment) 필수")
    if not any(f.source == source and f.is_issue for f in cr.result.findings):
        raise ActionError(f"{source}: 사람이 볼 판단 결과(위반·판단 불가)가 아님")
    def m(s: dict[str, Any]) -> None:
        s["overrides"][source] = {"by": name, "reason_code": reason_code, "comment": comment.strip(),
                                  "status": "DISMISSED" if dismiss else "ACCEPTED_RISK"}
    return _apply(cr, "OverrideFinding", name, {"source": source, "reason_code": reason_code, "comment": comment, "dismiss": dismiss}, m)


def approval_blockers(cr: CaseRun, role: str | None) -> list[str]:
    res, e, ov = cr.result, cr.entry, cr.state["overrides"]
    out = []
    if cr.state["status"] not in ("VALIDATED", "NEEDS_REVIEW"):
        out.append(f"상태 {cr.state['status']}에서는 승인 불가")
    errs = [f.source for f in res.findings if f.outcome == "VIOLATION" and f.severity == "ERROR" and f.source not in ov]
    if errs:
        out.append(f"미해결 ERROR: {', '.join(dict.fromkeys(errs))}(정정 후 다시 run 또는 override)")
    und = [f.source for f in res.findings if f.is_issue and f.severity != "ERROR" and f.source not in ov]
    if und:
        out.append(f"처리 안 된 경고·판단 불가: {', '.join(dict.fromkeys(und))}(override 또는 정정)")
    todo = [f"{c.item_no}.{c.name}({c.status})" for c in e.by_status("INPUT", "CHECK")]
    if todo:
        out.append(f"입력·확인 필요 칸: {', '.join(todo)}(confirm)")
    meta = [f for f in res.findings if f.source == "R-META-01"]
    if not meta or meta[0].outcome != "SATISFIED":
        out.append("법령 스냅샷 신선도 미확인(R-META-01)")
    for a in res.approvals:
        need = dict(a["detail"]).get("require_role")
        if a["enforce"] and need and role != need:
            out.append(f"{a['dk_id']}: 승인자 역할 {need}({ROLES.get(need, need)}) 필요, 현재 {role or '없음'}")
    if role and role not in ROLES:
        out.append(f"역할은 {', '.join(ROLES)} 중 하나")
    return out


def approve(run_dir: Path, by: str | None, role: str | None) -> CaseRun:
    """ApproveManifest(사람)."""
    name = _human(by)
    cr = load_run(run_dir)
    blockers = approval_blockers(cr, role)
    if blockers:
        raise ActionError("승인 불가:\n- " + "\n- ".join(blockers))
    def m(s: dict[str, Any]) -> None:
        s["approval"] = {"by": name, "role": role, "entry_hash": cr.entry.content_hash, "at": _now()}
        s["status"] = "APPROVED"
    before = _state_hash(cr.state)
    m(cr.state)
    _log(cr.run_dir, "ApproveManifest", "HUMAN", name, {"role": role, "entry_hash": cr.entry.content_hash}, before, _state_hash(cr.state))
    _save(cr)
    return cr


def export(run_dir: Path) -> Path:
    """ExportManifest(시스템): 승인된 값과 같은 내용일 때만, 같은 내용은 한 번만."""
    cr = load_run(run_dir)
    h = cr.entry.content_hash
    if h in cr.state["exports"]:
        raise ActionError(f"같은 내용({h[:8]})은 이미 출력함(중복 출력 차단)")
    if cr.state["status"] != "APPROVED":
        raise ActionError(f"상태 {cr.state['status']}: 승인(APPROVED) 후에만 제출용 출력 가능")
    if cr.state["approval"]["entry_hash"] != h:
        raise ActionError("승인 이후 적하목록 값이 바뀜. 다시 승인 필요")
    path = cr.run_dir / f"manifest_{cr.entry.case_id}_{h[:8]}.xlsx"
    ap = cr.state["approval"]
    write_xlsx(cr.entry, cr.result, path, final=True, evidence=evidence_rows(cr.graph, Path(cr.state["case_dir"])), image_root=cr.run_dir,
               stamp=f"(승인 {ap['by']}, {ap['role']}, 값 해시 {h[:8]})")
    before = _state_hash(cr.state)
    cr.state["exports"].append(h)
    cr.state["status"] = "EXPORTED"
    _log(cr.run_dir, "ExportManifest", "SYSTEM", None, {"file": path.name, "entry_hash": h}, before, _state_hash(cr.state))
    _save(cr)
    return path
