"""Pure-logic tests for the checkpoint store. No network, no API."""

from __future__ import annotations

from dustcopilot.runstate import RunState


def test_roundtrip_persists(tmp_path):
    path = tmp_path / "state.json"
    st = RunState.load(path)
    assert st.docs == {}

    st.mark("ROADMAP", "ingested", True)
    st.mark("ROADMAP", "n_pages", 40)
    st.save()

    reloaded = RunState.load(path)
    assert reloaded.is_done("ROADMAP", "ingested") is True
    assert reloaded.get("ROADMAP", "n_pages") == 40
    assert reloaded.is_done("ROADMAP", "extracted") is False


def test_missing_file_starts_empty(tmp_path):
    st = RunState.load(tmp_path / "does_not_exist.json")
    assert st.docs == {}
    assert st.is_done("X", "y") is False


def test_save_is_atomic_leaves_no_tmp(tmp_path):
    path = tmp_path / "state.json"
    st = RunState.load(path)
    st.mark("A", "ingested")
    st.save()
    assert path.exists()
    assert not (tmp_path / "state.json.tmp").exists()
