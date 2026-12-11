"""재현성 검사(설계 원칙 P3: "100번 돌려도 같은 결과"). `manifest repro`.

방법
- 케이스마다 총 N번 = procs × (N/procs). proc 하나는 새 파이썬 프로세스이고 PYTHONHASHSEED가 모두 다르다(1..procs).
  (set/dict 순회 순서, 해시 시드 의존 코드를 잡기 위함). proc 안에서는 반복마다 새 임시 runs 폴더에 run_case를 돌린다.
- 반복마다 기록: result_hash, entry_hash, knowledge_hash, 입력 해시 키, 산출 파일 SHA-256.
- 통과 = 케이스별로 N개 기록이 비교 항목마다 전부 같음(항목별 서로 다른 값 개수 1).

비교에서 빼거나 바꾸는 것(이것이 전부)
- action_log.jsonl: 각 줄의 `at`(실행 시각, 실제 감사 기록이라 매번 다름)만 제거한 뒤 해시. 나머지 키(action_id, 해시 체인 등)는 그대로 비교.
- 임시 폴더 경로: 산출물(findings/trace/state/report/log/엑셀 압축 해제 본문)에 이번 반복의 임시 runs 폴더 경로가 들어 있으면
  "경로 누출"로 기록하고 실패 처리한다(치환하지 않음). run 폴더 이름(<CID>_<기준일>_<입력해시8>)은 입력에서 정해지므로 그대로 비교.
- 나머지 파일(findings.json, trace.json, report.md, report.html, manifest_draft.xlsx, state.json, evidence/*.png)은 바이트 그대로 해시.

민감도 검사(--sensitivity, 기본 켬): 입력을 바꾸면 해시가 실제로 바뀌는지(= 검사가 "항상 같음"만 보는 빈 검사가 아님) 확인.
(a) 기준일 변경, (b) 지식 카드 1장 변경(MANIFEST_KNOWLEDGE로 복사본 사용), (c) 판독 파일 1개 값 변경(MANIFEST_READINGS로 복사본 사용).
실제 파일은 건드리지 않는다.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CASES = [
    "samples/C01_SEA-FCL_CNSHA-KRPUS", "samples/C02_SEA-LCL_DEHAM-KRPUS", "samples/C03_AIR-CONSOL_FRA-ICN",
    "samples/C04_SEA-FCL_CNNGB-KRINC", "samples/C05_SEA-FCL_VNCLI-KRPUS",
    "tests/fixtures/scanned/C01_SEA-FCL_CNSHA-KRPUS_SCAN", "tests/fixtures/scanned/C02_SEA-LCL_DEHAM-KRPUS_SCAN",
    "tests/fixtures/scanned/C03_AIR-CONSOL_FRA-ICN_SCAN", "tests/fixtures/scanned/C04_SEA-FCL_CNNGB-KRINC_SCAN",
    "tests/fixtures/scanned/C05_SEA-FCL_VNCLI-KRPUS_DEGRADED",
]
SENSITIVITY_AS_OF = "2027-02-15"       # 기한(ETA 확인일 등) 판정이 달라지는지 보려는 먼 기준일
FILES = ["findings.json", "trace.json", "report.md", "report.html", "manifest_draft.xlsx", "state.json"]
ITEMS = ["run_dir", "result_hash", "entry_hash", "knowledge_hash", "input_key", *FILES, "evidence", "action_log"]


def _sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def _norm_log(raw: str) -> bytes:
    """action_log.jsonl에서 `at`(실행 시각)만 제거."""
    rows = []
    for ln in raw.splitlines():
        if ln.strip():
            d = json.loads(ln)
            d.pop("at", None)
            rows.append(json.dumps(d, ensure_ascii=False, sort_keys=True))
    return ("\n".join(rows) + "\n").encode()


def _leaks(d: Path, runs_dir: Path) -> list[str]:
    """산출물 본문에 임시 runs 폴더 경로가 남았는지(xlsx는 압축을 풀어 확인)."""
    needles = {str(runs_dir).encode(), str(runs_dir.resolve()).encode()}
    bad = []
    for p in sorted(d.rglob("*")):
        if not p.is_file() or p.suffix == ".png":
            continue
        blobs = [p.read_bytes()]
        if p.suffix == ".xlsx":
            with zipfile.ZipFile(p) as z:
                blobs = [z.read(n) for n in z.namelist()]
        if any(n in b for b in blobs for n in needles):
            bad.append(p.name)
    return bad


def digest_run(cr, runs_dir: Path) -> dict[str, Any]:  # type: ignore[no-untyped-def]
    from .actions.workflow import input_hashes

    d = cr.run_dir
    rec: dict[str, Any] = {
        "run_dir": d.name, "result_hash": cr.result.result_hash, "entry_hash": cr.entry.content_hash,
        "knowledge_hash": cr.kb.knowledge_hash,
        "input_key": _sha(json.dumps(input_hashes(Path(cr.state["case_dir"])), sort_keys=True).encode()),
    }
    for f in FILES:
        rec[f] = _sha((d / f).read_bytes())
    ev = sorted((d / "evidence").glob("*")) if (d / "evidence").exists() else []
    rec["evidence"] = _sha("\n".join(f"{p.name}:{_sha(p.read_bytes())}" for p in ev).encode())
    rec["evidence_files"] = len(ev)
    rec["action_log"] = _sha(_norm_log((d / "action_log.jsonl").read_text(encoding="utf-8")))
    rec["leaks"] = _leaks(d, runs_dir)
    return rec


def worker(spec: dict[str, Any]) -> list[dict[str, Any]]:
    """새 프로세스에서 실행: 반복 × 케이스. 반복마다 새 임시 runs 폴더."""
    from .actions.workflow import run_case

    out = []
    for it in range(spec["iters"]):
        for c in spec["cases"]:
            tmp = Path(tempfile.mkdtemp(prefix="repro_"))
            try:
                cr = run_case(Path(c), date.fromisoformat(spec["as_of"]), tmp)
                rec = digest_run(cr, tmp)
            except Exception as exc:  # noqa: BLE001 ReadingNeeded 포함 모두 실패로 기록
                rec = {"error": f"{type(exc).__name__}: {str(exc).splitlines()[0] if str(exc) else ''}"}
            finally:
                shutil.rmtree(tmp, ignore_errors=True)
            out.append({"case": c, "iter": it, "seed": os.environ.get("PYTHONHASHSEED"), **rec})
    return out


def _spawn(spec: dict[str, Any], seed: int, env_extra: dict[str, str] | None = None) -> list[dict[str, Any]]:
    env = os.environ | {"PYTHONHASHSEED": str(seed)} | (env_extra or {})
    p = subprocess.run([sys.executable, "-m", "manifest_builder.repro", "--worker", json.dumps(spec)],
                       capture_output=True, text=True, env=env, cwd=ROOT, check=False)
    if p.returncode != 0:
        raise RuntimeError(f"proc seed={seed} 실패(코드 {p.returncode}): {p.stderr.strip()[-500:]}")
    return json.loads(p.stdout.strip().splitlines()[-1])


def _resolve(cases: list[str]) -> list[str]:
    out = []
    for c in cases:
        p = Path(c)
        if not p.is_absolute():
            p = ROOT / c
        if not p.is_dir():
            raise SystemExit(f"케이스 폴더 없음: {c}")
        out.append(str(p))
    return out


def _label(c: str) -> str:
    return Path(c).name


def run_repro(cases: list[str], n: int, procs: int, as_of: str) -> dict[str, Any]:
    if n % procs:
        raise SystemExit(f"--n({n})은 --procs({procs})로 나누어 떨어져야 함")
    spec = {"cases": cases, "iters": n // procs, "as_of": as_of}
    with ThreadPoolExecutor(procs) as ex:
        chunks = list(ex.map(lambda s: _spawn(spec, s), range(1, procs + 1)))
    recs = [r for ch in chunks for r in ch]
    result: dict[str, Any] = {}
    for c in cases:
        rs = [r for r in recs if r["case"] == c]
        errs = sorted({r["error"] for r in rs if "error" in r})
        ok = [r for r in rs if "error" not in r]
        distinct = {k: len({r[k] for r in ok}) for k in ITEMS}
        values = {k: sorted({r[k] for r in ok}) for k in ITEMS}
        leaks = sorted({x for r in ok for x in r["leaks"]})
        passed = len(rs) == n and not errs and not leaks and bool(ok) and all(v == 1 for v in distinct.values())
        result[_label(c)] = {"n": len(rs), "ok_runs": len(ok), "seeds": sorted({r["seed"] for r in rs}), "distinct": distinct,
                             "values": values, "errors": errs, "path_leaks": leaks, "evidence_files": sorted({r["evidence_files"] for r in ok}),
                             "pass": passed}
    return result


def _first(rs: list[dict[str, Any]], c: str) -> dict[str, Any]:
    return next(r for r in rs if r["case"] == c)


def _diff(base: dict[str, Any], new: dict[str, Any]) -> list[str]:
    if "error" in new or "error" in base:
        return [f"오류: {new.get('error') or base.get('error')}"]
    return [k for k in ITEMS if base[k] != new[k]]


def run_sensitivity(cases: list[str], as_of: str, alt_as_of: str) -> dict[str, Any]:
    from .actions.workflow import input_hashes
    from .knowledge.cards import KNOWLEDGE_DIR

    base_spec = {"cases": cases, "iters": 1, "as_of": as_of}
    base = _spawn(base_spec, 1)
    out: dict[str, Any] = {}
    # (a) 기준일
    alt = _spawn(base_spec | {"as_of": alt_as_of}, 1)
    out["a_as_of"] = {"desc": f"기준일 {as_of} → {alt_as_of}",
                      "changed": {_label(c): _diff(_first(base, c), _first(alt, c)) for c in cases}}
    tmp = Path(tempfile.mkdtemp(prefix="repro_sens_"))
    try:
        # (b) 지식 카드 1장: 첫 카드 파일 맨 끝에 설명 문장 추가(규칙 값은 그대로, 카드 본문 해시만 바뀜)
        kdir = tmp / "knowledge"
        shutil.copytree(KNOWLEDGE_DIR, kdir)
        target = min(p for p in kdir.glob("*.md") if p.name not in ("INDEX.md", "_SCHEMA.md"))
        target.write_text(target.read_text(encoding="utf-8").rstrip("\n") + "\n\n(재현성 민감도 검사용 문장)\n", encoding="utf-8")
        kn = _spawn(base_spec, 1, {"MANIFEST_KNOWLEDGE": str(kdir)})
        out["b_knowledge"] = {"desc": f"지식 카드 파일 {target.name} 본문 1줄 추가",
                              "changed": {_label(c): _diff(_first(base, c), _first(kn, c)) for c in cases}}
        # (c) 판독 파일: 판독을 쓰는 첫 케이스의 판독 1개에서 숫자 값 하나를 바꿈
        rdir = tmp / "readings"
        src = Path(os.environ.get("MANIFEST_READINGS") or ROOT / "readings")
        shutil.copytree(src, rdir)
        picked = None
        for c in cases:       # 운송서류(HBL/HAWB) 판독의 총중량이 있으면 그걸 우선(판단에 쓰이는 값)
            for k in input_hashes(Path(c)):
                if k.startswith("readings/") and "gross_weight" in json.loads((rdir / k.split("/", 1)[1]).read_text(encoding="utf-8"))["reading"]["fields"]:
                    picked = (c, rdir / k.split("/", 1)[1])
                    break
            if picked:
                break
        if picked is None:
            out["c_reading"] = {"desc": "판독을 쓰는 케이스가 선택되지 않음", "changed": {}, "skipped": True}
        else:
            data = json.loads(picked[1].read_text(encoding="utf-8"))
            fields = data["reading"]["fields"]
            name = next((k for k in ("gross_weight", "total_gross_weight", "total_amount") if k in fields and re.search(r"\d", fields[k].get("text") or "")),
                        next(k for k, v in fields.items() if re.search(r"\d", v.get("text") or "")))
            old = fields[name]["text"]
            m = list(re.finditer(r"\d", old))[-1]
            fields[name]["text"] = old[:m.start()] + str((int(m.group()) + 1) % 10) + old[m.end():]
            picked[1].write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
            rd = _spawn(base_spec, 1, {"MANIFEST_READINGS": str(rdir)})
            out["c_reading"] = {"desc": f"{_label(picked[0])}의 판독 {picked[1].name} {name}: {old!r} → {fields[name]['text']!r}",
                                "target_case": _label(picked[0]),
                                "changed": {_label(c): _diff(_first(base, c), _first(rd, c)) for c in cases}}
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    t = out["a_as_of"]["changed"]
    out["a_as_of"]["pass"] = any(("result_hash" in v or "trace.json" in v) for v in t.values())
    out["b_knowledge"]["pass"] = all("knowledge_hash" in v for v in out["b_knowledge"]["changed"].values())
    if "target_case" in out["c_reading"]:
        c = out["c_reading"]
        ch = c["changed"]
        # 대상 케이스는 입력 키·trace가 바뀌고, 입력이 안 바뀐 케이스(대조군)는 아무 항목도 안 바뀌어야 함
        c["pass"] = "input_key" in ch[c["target_case"]] and "trace.json" in ch[c["target_case"]] and all(
            not v for k, v in ch.items() if "input_key" not in v)
    else:
        c = out["c_reading"]
        c["pass"] = False
    return out


def print_table(res: dict[str, Any]) -> None:
    cols = [("result", "result_hash"), ("entry", "entry_hash"), ("지식", "knowledge_hash"), ("입력", "input_key"), ("findings", "findings.json"),
            ("trace", "trace.json"), ("md", "report.md"), ("html", "report.html"), ("xlsx", "manifest_draft.xlsx"),
            ("state", "state.json"), ("증거", "evidence"), ("로그", "action_log")]
    print("항목별 서로 다른 값 개수(전부 1이어야 통과)")
    print("케이스".ljust(40) + "실행수 " + " ".join(h.rjust(8 if len(h) > 5 else 6) for h, _ in cols) + "  판정  result_hash")
    for name, r in res.items():
        rh = r["values"]["result_hash"][0][:12] if r["values"]["result_hash"] else "-"
        row = " ".join(str(r["distinct"][k]).rjust(8 if len(h) > 5 else 6) for h, k in cols)
        print(f"{name:<40}{r['n']:>5}  {row}  {'통과' if r['pass'] else '실패'}  {rh}")
        for e in r["errors"]:
            print(f"    오류: {e}")
        if r["path_leaks"]:
            print(f"    임시 경로 누출: {', '.join(r['path_leaks'])}")


def print_sensitivity(s: dict[str, Any]) -> None:
    print("\n민감도 검사(입력을 바꾸면 해시가 달라져야 함)")
    for key in ("a_as_of", "b_knowledge", "c_reading"):
        v = s[key]
        print(f"- {v['desc']}: {'확인됨' if v['pass'] else '실패'}")
        for case, ch in v["changed"].items():
            print(f"    {case}: 바뀐 항목 {', '.join(ch) if ch else '없음'}")


def cmd_repro(n: int, procs: int, as_of: str, cases: list[str] | None, out: str | None, sensitivity: bool) -> int:
    t0 = time.monotonic()
    cs = _resolve(cases or DEFAULT_CASES)
    print(f"재현성 검사: 케이스 {len(cs)}개 × {n}회 (프로세스 {procs}개, PYTHONHASHSEED 1..{procs}), 기준일 {as_of}")
    res = run_repro(cs, n, procs, as_of)
    print_table(res)
    ok = all(r["pass"] for r in res.values())
    summary: dict[str, Any] = {"n": n, "procs": procs, "as_of": as_of, "pass": ok, "cases": res}
    if sensitivity:
        s = run_sensitivity(cs, as_of, SENSITIVITY_AS_OF)
        print_sensitivity(s)
        summary["sensitivity"] = s
        ok = ok and all(v["pass"] for v in s.values())
        summary["pass"] = ok
    summary["wall_seconds"] = round(time.monotonic() - t0, 1)
    if out:
        Path(out).parent.mkdir(parents=True, exist_ok=True)
        Path(out).write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"\n요약 JSON: {out}")
    print(f"\n{'통과: 모든 케이스에서 ' + str(n) + '번 결과가 같음' if ok else '실패: 위 표에서 1이 아닌 항목 또는 오류를 확인'} (소요 {summary['wall_seconds']}초)")
    return 0 if ok else 1


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--worker":
        print(json.dumps(worker(json.loads(sys.argv[2]))))
    else:
        raise SystemExit("repro.py는 `manifest repro`로 실행")
