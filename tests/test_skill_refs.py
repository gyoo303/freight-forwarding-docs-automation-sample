"""스킬 참고 문서가 원본 YAML과 같은지(D-2026-12-10-74)."""

from manifest_builder.skill_refs import build, cite_text, stale


def test_references_up_to_date() -> None:
    assert stale() == [], "uv run python -m manifest_builder.skill_refs 로 다시 만들기"


def test_cite_text_uses_snapshot_article() -> None:
    assert cite_text("KCS-2026-53:art5.1") == "고시 제5조제1호"
    assert cite_text("KCS-2026-53:art13(1)4") == "고시 제13조제1항제4호"


def test_all_rules_listed() -> None:
    md = next(t for p, t in build().items() if p.name == "rule_catalog.md")
    assert "## 규칙 13개" in md and md.count("| `R-") == 13
