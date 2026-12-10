"""1단계: Action 상태 전이도와 사람 전용 Action(설계 2-4, 3-3)."""

from __future__ import annotations


def _edges(ont):
    out = []
    for a in ont.actions.values():
        if a.from_states is None:
            continue
        for f in a.from_states or ("<start>",):
            for t in a.to_states:
                out.append((f, t, a.name))
    return out


def test_every_state_reachable_and_no_dead_end(ont):
    states = {m.value for m in ont.enums["ShipmentStatus"]}
    sm = ont.state_machine
    edges = _edges(ont)
    reach, frontier = {sm["initial"]}, [sm["initial"]]
    while frontier:
        cur = frontier.pop()
        for f, t, _ in edges:
            if f == cur and t not in reach:
                reach.add(t)
                frontier.append(t)
    assert reach == states
    for st in states - set(sm["terminal"]):
        assert any(f == st and t != st for f, t, _ in edges), f"{st}에서 나가는 전이가 없음"
    for st in sm["terminal"]:
        assert not any(f == st for f, _, _ in edges)


def test_entry_action_starts_at_initial(ont):
    assert ("<start>", ont.state_machine["initial"], "IngestDocuments") in _edges(ont)


def test_human_only_actions(ont):
    human_only = {"ConfirmField", "OverrideFinding", "ApproveManifest", "ActivateDomainKnowledge", "RetireDomainKnowledge"}
    for name in human_only:
        assert ont.actions[name].actors == ("HUMAN",), name
    # 에이전트는 승인·지식 활성화를 할 수 없다
    assert "AGENT" not in ont.actions["ApproveManifest"].actors
    assert ont.actions["ExportManifest"].from_states == ("APPROVED",)
