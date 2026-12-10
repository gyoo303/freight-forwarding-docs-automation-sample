"""명령행 진입점. 현재는 `manifest check`(온톨로지·규칙 카탈로그·법령 스냅샷·지식 카드 점검)만 제공한다."""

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


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="manifest")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("check", help="온톨로지 YAML과 규칙 카탈로그를 점검")
    args = parser.parse_args(argv)
    if args.cmd == "check":
        return _check()
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
