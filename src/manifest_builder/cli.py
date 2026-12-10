"""명령행 진입점. 1단계에서는 `manifest check`(온톨로지·규칙 카탈로그 점검)만 제공한다."""

from __future__ import annotations

import argparse
import sys

from .model.loader import OntologyError, load_ontology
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
