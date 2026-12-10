"""적하목록 칸 줄여 쓰기(D-2026-12-10-42). 결정론: 같은 입력·같은 약어표면 같은 결과.

1. 마침표·쉼표를 빼고 공백 정리(대문자)
2. 약어표(alias 카드 target: name_abbreviation)를 긴 표기부터 하나씩 적용, 칸에 들어가면 멈춤
3. 그래도 넘으면 잘라내지 않고 ok=False(사람 확인)
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass


@dataclass(frozen=True)
class Shortened:
    value: str
    ok: bool
    steps: tuple[str, ...]        # 사람이 읽을 변경 내역
    cards: tuple[str, ...]        # 쓴 카드 ID


def _clean(s: str) -> str:
    s = unicodedata.normalize("NFKC", s).upper()
    s = re.sub(r"[.,]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def shorten(value: str, size: int, abbrev: dict[str, tuple[str, str]]) -> Shortened:
    """value가 size자를 넘으면 줄인다. abbrev: 정규화 표기 → (약어, 카드 ID)(KnowledgeBase.alias_map)."""
    if len(value) <= size:
        return Shortened(value, True, (), ())
    steps: list[str] = []
    cards: list[str] = []
    cur = _clean(value)
    if cur != value:
        steps.append(f"구두점·공백 정리: {len(value)}자 → {len(cur)}자")
    for variant in sorted(abbrev, key=lambda v: (-len(v), v)):
        if len(cur) <= size:
            break
        canon, dk = abbrev[variant]
        if variant == _clean(canon):
            continue
        new = re.sub(rf"(?<![A-Z0-9]){re.escape(variant)}(?![A-Z0-9])", canon, cur)
        if new != cur:
            steps.append(f"{variant} → {canon}({dk}): {len(cur)}자 → {len(new)}자")
            cards.append(dk)
            cur = new
    ok = len(cur) <= size
    if not ok:
        steps.append(f"약어표로 줄여도 {len(cur)}자로 {size}자 초과. 잘라내지 않음(사람 확인)")
    return Shortened(cur, ok, tuple(steps), tuple(dict.fromkeys(cards)))
