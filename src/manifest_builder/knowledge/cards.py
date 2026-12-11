"""지식 카드 마크다운 파서. 카드 1장 = `## DK-… 제목` + yaml 블록 1개 + 자유 서술(설계 3-6-1)."""

from __future__ import annotations

import hashlib
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[3]
# MANIFEST_KNOWLEDGE: 지식 카드 폴더 바꿔치기(재현성 민감도 검사용, manifest repro). 기본은 저장소의 카드
KNOWLEDGE_DIR = Path(os.environ.get("MANIFEST_KNOWLEDGE") or ROOT / ".agents" / "skills" / "manifest-builder" / "domain-knowledge")

_HEADING = re.compile(r"^## (?P<id>\S+)\s+(?P<title>.+?)\s*$")


@dataclass
class RawCard:
    heading_id: str
    heading_title: str
    file: str                 # KNOWLEDGE_DIR 기준 상대 경로
    line: int                 # 제목 줄 번호(1부터)
    yaml_line: int | None     # yaml 블록 첫 줄 번호
    data: dict[str, Any] | None
    yaml_error: str | None
    prose: str
    section_sha256: str
    in_drafts: bool
    key_lines: dict[str, int] = field(default_factory=dict)  # 최상위 키 → 줄 번호

    def line_of(self, key: str) -> int:
        return self.key_lines.get(key, self.yaml_line or self.line)


def _parse_file(path: Path, base: Path) -> list[RawCard]:
    lines = path.read_text(encoding="utf-8").splitlines()
    starts = [i for i, ln in enumerate(lines) if _HEADING.match(ln) and ln[3:].startswith("DK-")]
    cards = []
    for n, s in enumerate(starts):
        e = starts[n + 1] if n + 1 < len(starts) else len(lines)
        # 다음 '## '(카드가 아닌 절)이 나오면 거기서 끊는다
        for j in range(s + 1, e):
            if lines[j].startswith("## "):
                e = j
                break
        section = lines[s:e]
        m = _HEADING.match(section[0])
        assert m
        y0 = next((i for i, ln in enumerate(section) if ln.strip() == "```yaml"), None)
        data, err, key_lines, prose_lines = None, None, {}, section[1:]
        if y0 is None:
            err = "yaml 블록이 없습니다"
        else:
            y1 = next((i for i in range(y0 + 1, len(section)) if section[i].strip() == "```"), None)
            if y1 is None:
                err = "yaml 블록이 닫히지 않았습니다"
            else:
                body = section[y0 + 1 : y1]
                try:
                    data = yaml.safe_load("\n".join(body))
                    if not isinstance(data, dict):
                        err, data = "yaml 블록이 키-값 형식이 아닙니다", None
                except yaml.YAMLError as exc:
                    err = f"yaml 문법 오류: {exc}"
                for k, ln in enumerate(body):
                    km = re.match(r"^([A-Za-z_]+):", ln)
                    if km:
                        key_lines[km.group(1)] = s + y0 + 2 + k
                prose_lines = section[y1 + 1 :]
        rel = path.relative_to(base).as_posix()
        cards.append(RawCard(
            heading_id=m.group("id"), heading_title=m.group("title"), file=rel, line=s + 1,
            yaml_line=None if y0 is None else s + y0 + 2, data=data, yaml_error=err,
            prose="\n".join(prose_lines).strip(),
            section_sha256=hashlib.sha256("\n".join(section).encode("utf-8")).hexdigest(),
            in_drafts=rel.startswith("_drafts/"), key_lines=key_lines,
        ))
    return cards


def read_cards(directory: Path = KNOWLEDGE_DIR) -> list[RawCard]:
    """`_`로 시작하는 파일은 제외. `_drafts/` 폴더의 카드는 읽되 in_drafts 표시. 순서는 파일 경로·줄 번호로 고정."""
    files = sorted(
        p for p in directory.rglob("*.md")
        if not p.name.startswith("_") and p.name not in {"INDEX.md", "README.md"}
    )
    out: list[RawCard] = []
    for p in files:
        out.extend(_parse_file(p, directory))
    return out
