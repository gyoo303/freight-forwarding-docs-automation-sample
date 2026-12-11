"""입력 받기(IntakeDocuments, 설계 3-1-7): 받은 서류 파일을 케이스 폴더 규칙에 맞게 정리한다.

거래처가 보낸 파일 이름(`Invoice final.pdf`, `scan0001.pdf`)은 규칙이 없으므로, 서류 종류를 **파일 내용**으로 정한다.

판별 순서(서류마다)
1. 텍스트 PDF + 등록된 양식 → 양식 감지(`detect_form`)          method = FORM
2. 텍스트 PDF + 처음 보는 양식 → 첫 페이지 위쪽 제목 문구       method = TITLE
3. 스캔본, 또는 제목으로 하나로 정하지 못함 → 멈추고 페이지 이미지를 만든다.
   에이전트가 이미지를 보고 `--type 파일=종류`로 알려 주면 진행                 method = AGENT
   `--type`이 1·2의 결과와 다르면 거부(사람·에이전트 착오 방지)

결과(같은 입력이면 같은 폴더·파일)
inbox/<CID>[_<label>]/
  <CID>_<종류>_<원래 이름 정리>.pdf   원본과 바이트가 같은 사본(파일 해시가 같아 저장된 판독을 그대로 씀)
  _originals/<원래 이름>               받은 그대로 보관
  shipment.yaml                         ETA(3-1-1). 없으면 eta: null(기한 판정 불가 경고)
  intake.json                           원래 이름 ↔ 새 이름, 해시, 종류, 판별 방법·근거, 실행자
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
from dataclasses import asdict, dataclass, field
from datetime import UTC, date, datetime
from pathlib import Path

from .extract.forms import FORMS, UnknownForm, detect_form
from .extract.layout import load_pdf
from .extract.pipeline import DOC_TYPES

ROOT = Path(__file__).resolve().parents[2]
INBOX_DIR = Path(os.environ.get("MANIFEST_INBOX", ROOT / "inbox"))
TRANSPORT = ("HBL", "HAWB")
ETA_SOURCES = ("PRE_ALERT", "CARRIER_TRACKING", "TERMINAL_SCHEDULE", "MANUAL")
FORM_TYPE = {k: ("HBL" if k.startswith("HBL") else k.split("_")[0]) for k in FORMS}   # HBL_A → HBL, CI_KITA → CI
# 제목 문구(첫 페이지 위쪽 줄). 하나의 종류만 걸려야 인정. "INVOICE" 단독은 P/L 머리에도 나와 쓰지 않는다
TITLE_PATTERNS: dict[str, tuple[str, ...]] = {
    "HAWB": (r"\bAIR\s*WAY\s*BILL\b", r"\bHOUSE\s+AIR\s*WAYBILL\b"),
    "HBL": (r"\bBILL\s+OF\s+LADING\b", r"\bSEA\s*WAY\s*BILL\b"),     # "B/L" 단독은 CI·P/L의 "B/L NO." 칸에도 나와 쓰지 않는다
    "CI": (r"\bCOMMERCIAL\s+INVOICE\b",),
    "PL": (r"\bPACKING\s+LIST\b",),
}
TITLE_LINES = 12
CASE_RX = re.compile(r"^[A-Z0-9]{3}$")
LABEL_RX = re.compile(r"^[A-Z0-9][A-Z0-9_-]{0,40}$")


class IntakeError(ValueError):
    """정리할 수 없는 입력(사람이 읽는 사유)."""


@dataclass
class IntakeDoc:
    original: str                 # 받은 파일 경로
    sha256: str
    pages: int
    has_text_layer: bool
    doc_type: str | None = None
    method: str | None = None     # FORM | TITLE | AGENT
    basis: str = ""               # 판별 근거(양식 ID, 제목 문구, 에이전트 지정)
    new_name: str | None = None
    warnings: list[str] = field(default_factory=list)


@dataclass
class IntakeResult:
    case_dir: Path
    docs: list[IntakeDoc]
    needs_type: list[IntakeDoc]           # 에이전트가 종류를 알려 줘야 하는 서류
    task_images: dict[str, str]           # 원래 파일 이름 → 페이지 이미지
    skipped: list[str]                    # PDF가 아니어서 건너뜀
    warnings: list[str]
    written: bool
    already: bool = False                 # 같은 내용으로 이미 정리돼 있음


def _sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def title_type(text: str) -> tuple[str | None, str]:
    """첫 페이지 위쪽 줄의 제목 문구로 종류를 정한다. 하나만 걸리면 (종류, 문구), 아니면 (None, 사유)."""
    head = "\n".join([ln for ln in text.splitlines() if ln.strip()][:TITLE_LINES]).upper()
    hits: dict[str, str] = {}
    for t, pats in TITLE_PATTERNS.items():
        for rx in pats:
            if m := re.search(rx, head):
                hits.setdefault(t, m.group(0))
                break
    if len(hits) == 1:
        (t, w), = hits.items()
        return t, w
    return None, (f"제목 문구가 여러 종류에 걸림({', '.join(sorted(hits))})" if hits else "제목 문구 없음")


def _clean_stem(stem: str, cid: str) -> str:
    s = re.sub(rf"^(?:{re.escape(cid)}|[A-Z]\d{{2}})_(?:{'|'.join(DOC_TYPES)})_", "", stem.upper())   # 이미 규칙 이름이면 앞부분 제거
    s = re.sub(r"[^A-Z0-9-]+", "-", s).strip("-")
    return (s or "DOC")[:40].rstrip("-")


def _collect(inputs: list[str]) -> tuple[list[Path], list[str]]:
    files: list[Path] = []
    skipped: list[str] = []
    for raw in inputs:
        p = Path(raw).expanduser()
        if p.is_dir():
            cand = sorted(x for x in p.iterdir() if x.is_file() and not x.name.startswith("."))
        elif p.is_file():
            cand = [p]
        else:
            raise IntakeError(f"{raw}: 파일이나 폴더가 없음")
        for x in cand:
            if x.suffix.lower() == ".pdf":
                files.append(x)
            else:
                skipped.append(str(x))
    return files, skipped


def _parse_types(pairs: list[str]) -> dict[str, str]:
    out: dict[str, str] = {}
    for s in pairs:
        if "=" not in s:
            raise IntakeError(f"--type '{s}': '파일=종류' 형식이어야 함(예: scan0001.pdf=CI)")
        k, v = s.rsplit("=", 1)
        v = v.strip().upper()
        if v not in DOC_TYPES:
            raise IntakeError(f"--type '{s}': 종류는 {', '.join(DOC_TYPES)} 중 하나")
        out[Path(k.strip()).name] = v
    return out


def _classify(p: Path, given: str | None) -> IntakeDoc:
    pdf = load_pdf(p)
    d = IntakeDoc(str(p), pdf.sha256, len(pdf.pages), pdf.has_text_layer)
    if d.pages > 1:
        d.warnings.append(f"{d.pages}페이지: 판독은 첫 페이지만 함. 여러 서류가 한 파일에 묶였으면 나눠서 다시 받기")
    auto: tuple[str, str, str] | None = None        # (종류, 방법, 근거)
    if pdf.has_text_layer:
        try:
            fid = detect_form(pdf)
            auto = (FORM_TYPE[fid], "FORM", f"등록 양식 {fid}")
        except UnknownForm:
            first = pdf.pages[0].text if pdf.pages else ""
            t, why = title_type(first)
            auto = (t, "TITLE", f"제목 문구 '{why}'") if t else None
            if not t:
                d.basis = why
    else:
        d.basis = "스캔본(텍스트 없음)"
    if given and auto and given != auto[0]:
        raise IntakeError(f"{p.name}: --type {given}이 내용 판별({auto[0]}, {auto[2]})과 다름. 서류를 다시 확인")
    if auto:
        d.doc_type, d.method, d.basis = auto
    elif given:
        d.doc_type, d.method, d.basis = given, "AGENT", f"페이지 이미지 확인 후 지정({d.basis})"
    return d


def _check_set(docs: list[IntakeDoc]) -> list[str]:
    by: dict[str, list[str]] = {}
    for d in docs:
        by.setdefault(d.doc_type or "", []).append(Path(d.original).name)
    dup = {t: v for t, v in by.items() if len(v) > 1}
    if dup:
        raise IntakeError("같은 종류 서류가 2개 이상: " + "; ".join(f"{t}: {', '.join(v)}" for t, v in sorted(dup.items()))
                          + ". 한 건에는 종류별 1장(정정본이면 최종본만 넣기)")
    tr = [t for t in TRANSPORT if t in by]
    if len(tr) != 1:
        raise IntakeError("운송서류(HBL 또는 HAWB)가 정확히 1장 있어야 함" + (f"(지금 {', '.join(tr)})" if tr else "(없음)"))
    return [f"{t} 없음: 해당 서류와 대조하는 판단은 할 수 없음" for t in ("CI", "PL") if t not in by]


def _shipment_yaml(cid: str, eta: date | None, eta_source: str | None) -> str:
    lines = [f"# {cid} 운항 정보(설계 3-1-1). manifest intake가 작성",
             f"eta: {eta.isoformat() if eta else 'null'}" + ("" if eta else "            # 없음: 제출 기한 판정 불가. 확인되면 고쳐 쓰기"),
             f"eta_source: {eta_source if eta else 'null'}          # PRE_ALERT | CARRIER_TRACKING | TERMINAL_SCHEDULE | MANUAL",
             "eta_checked_at: null", ""]
    return "\n".join(lines)


def intake(inputs: list[str], case: str, *, label: str | None = None, types: list[str] | None = None,
           eta: str | None = None, eta_source: str | None = None, by: str | None = None,
           inbox: Path | None = None, dry_run: bool = False, task_dir: Path | None = None) -> IntakeResult:
    cid = case.strip().upper()
    if not CASE_RX.match(cid):
        raise IntakeError(f"--case '{case}': 영문 대문자·숫자 3자리(예: C06)")
    lab = label.strip().upper() if label else None
    if lab and not LABEL_RX.match(lab):
        raise IntakeError(f"--label '{label}': 영문 대문자·숫자·-·_만(예: SEA-FCL_CNSHA-KRPUS)")
    eta_d = date.fromisoformat(eta) if eta else None
    src = (eta_source or "MANUAL").upper()
    if eta_d and src not in ETA_SOURCES:
        raise IntakeError(f"--eta-source '{eta_source}': {', '.join(ETA_SOURCES)} 중 하나")
    inbox = inbox or INBOX_DIR
    case_dir = inbox / (f"{cid}_{lab}" if lab else cid)
    others = [p for p in inbox.glob(f"{cid}*") if p.is_dir() and p != case_dir and (p.name == cid or p.name.startswith(f"{cid}_"))]
    if others:
        raise IntakeError(f"케이스 번호 {cid}를 다른 폴더가 이미 씀: {others[0]}")

    files, skipped = _collect(inputs)
    if not files:
        raise IntakeError("PDF 파일이 없음" + (f"(건너뜀: {', '.join(Path(s).name for s in skipped)})" if skipped else ""))
    given = _parse_types(types or [])
    names = [p.name for p in files]
    unknown_keys = sorted(set(given) - set(names))
    if unknown_keys:
        raise IntakeError(f"--type에 적은 파일이 입력에 없음: {', '.join(unknown_keys)}")
    if len(set(names)) != len(names):
        raise IntakeError("입력에 이름이 같은 파일이 있음. 이름을 바꾸거나 따로 받기")

    seen: dict[str, str] = {}
    docs: list[IntakeDoc] = []
    warnings: list[str] = [f"PDF가 아니라 건너뜀: {Path(s).name}" for s in skipped]
    for p in files:
        d = _classify(p, given.get(p.name))
        if d.sha256 in seen:
            warnings.append(f"{p.name}: {seen[d.sha256]}와 같은 파일이라 한 번만 넣음")
            continue
        seen[d.sha256] = p.name
        docs.append(d)

    need = [d for d in docs if d.doc_type is None]
    images: dict[str, str] = {}
    if need:
        from .extract.pages import save_page_png
        td = task_dir or inbox / "_intake_tasks" / cid
        for d in need:
            images[Path(d.original).name] = str(save_page_png(Path(d.original), td / f"{Path(d.original).stem}.png"))
        return IntakeResult(case_dir, docs, need, images, skipped, warnings, written=False)

    warnings += _check_set(docs)
    for d in docs:
        d.new_name = f"{cid}_{d.doc_type}_{_clean_stem(Path(d.original).stem, cid)}.pdf"
        warnings += [f"{Path(d.original).name}: {w}" for w in d.warnings]
    if not eta_d:
        warnings.append("ETA 없음: shipment.yaml에 eta: null로 둠. 해상·항공 제출 기한을 판정할 수 없음")

    plan = {d.new_name: d.sha256 for d in docs}
    if case_dir.exists():
        have = {p.name: _sha(p) for p in case_dir.glob("*.pdf")}
        if have == plan:
            return IntakeResult(case_dir, docs, [], {}, skipped, warnings + ["이미 같은 내용으로 정리돼 있음(바꾸지 않음)"], written=False, already=True)
        raise IntakeError(f"{case_dir}: 이미 있고 내용이 다름. 다른 케이스 번호를 쓰거나 폴더를 옮긴 뒤 다시")
    if dry_run:
        return IntakeResult(case_dir, docs, [], {}, skipped, warnings, written=False)

    (case_dir / "_originals").mkdir(parents=True)
    for d in docs:
        o = Path(d.original)
        shutil.copyfile(o, case_dir / "_originals" / o.name)
        shutil.copyfile(o, case_dir / d.new_name)
        if _sha(case_dir / d.new_name) != d.sha256:
            raise IntakeError(f"{o.name}: 복사본 해시가 원본과 다름")
    (case_dir / "shipment.yaml").write_text(_shipment_yaml(cid, eta_d, src), encoding="utf-8")
    log = {"case_id": cid, "case_dir": str(case_dir), "by": by, "at": datetime.now(UTC).astimezone().isoformat(timespec="seconds"),
           "eta": eta_d.isoformat() if eta_d else None, "eta_source": src if eta_d else None,
           "documents": [asdict(d) | {"original": Path(d.original).name, "original_path": d.original} for d in docs],
           "skipped": [Path(s).name for s in skipped], "warnings": warnings}
    (case_dir / "intake.json").write_text(json.dumps(log, ensure_ascii=False, indent=2), encoding="utf-8")
    return IntakeResult(case_dir, docs, [], {}, skipped, warnings, written=True)


def cmd_intake(args) -> int:  # type: ignore[no-untyped-def]
    import sys

    try:
        r = intake(args.inputs, args.case, label=args.label, types=args.type, eta=args.eta, eta_source=args.eta_source,
                   by=args.by, inbox=Path(args.inbox) if args.inbox else None, dry_run=args.dry_run)
    except (IntakeError, ValueError) as exc:
        print(exc, file=sys.stderr)
        return 1
    for d in r.docs:
        name = Path(d.original).name
        if d.doc_type:
            print(f"  {name} → {d.new_name or '?'}  ({d.doc_type}, {d.method}: {d.basis})")
        else:
            print(f"  {name} → 종류 미정({d.basis}). 이미지 {r.task_images[name]}")
    for w in r.warnings:
        print(f"  주의: {w}")
    if r.needs_type:
        print(f"종류를 정하지 못한 서류 {len(r.needs_type)}개. 이미지를 보고 다음처럼 다시 실행(폴더는 아직 만들지 않음):")
        print("  manifest intake ... " + " ".join(f"--type '{Path(d.original).name}=<HBL|HAWB|CI|PL>'" for d in r.needs_type))
        return 3
    if r.already:
        print(f"{r.case_dir}: 이미 정리돼 있음")
    elif r.written:
        print(f"{r.case_dir}: 서류 {len(r.docs)}개 정리(원본은 _originals/, 기록은 intake.json)")
        print(f"다음: manifest run {r.case_dir} --as-of <기준일>")
    else:
        print(f"(미리 보기) {r.case_dir}: 서류 {len(r.docs)}개. --dry-run 없이 실행하면 만듦")
    return 0
