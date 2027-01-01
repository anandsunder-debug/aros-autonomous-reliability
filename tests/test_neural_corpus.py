import json

import numpy as np

from aros_mvp.neural.corpus import (
    FaultCorpusConfig, generate_fault_corpus, write_fault_corpus,
)


def test_corpus_is_deterministic_and_schema_separates_agent_view_from_labels(tmp_path):
    cfg = FaultCorpusConfig(episodes=12, nodes=6, steps=16, seed=77)
    first = generate_fault_corpus(cfg)
    second = generate_fault_corpus(cfg)
    assert first == second
    assert len(first) == 12
    for episode in first:
        assert set(episode) == {
            "schema_version", "episode_id", "evidence_class", "agent_view", "labels"
        }
        assert "fault_type" not in episode["agent_view"]
        assert "root_node_index" not in episode["agent_view"]
        assert "injection_step" not in episode["agent_view"]
        telemetry = np.asarray(episode["agent_view"]["telemetry"])
        mask = np.asarray(episode["agent_view"]["observed_mask"])
        adjacency = np.asarray(episode["agent_view"]["adjacency_source_target"])
        assert telemetry.shape == (16, 6, 6)
        assert mask.shape == telemetry.shape
        assert adjacency.shape == (6, 6)
        assert np.isfinite(telemetry).all()
        assert np.all(telemetry >= 0)
        assert np.all((mask == 0) | (mask == 1))
        assert episode["evidence_class"] == "synthetic_simulator_only"


def test_corpus_writer_round_trips_jsonl(tmp_path):
    records = generate_fault_corpus(FaultCorpusConfig(episodes=3, nodes=4, steps=12))
    path = write_fault_corpus(records, tmp_path / "corpus.jsonl")
    loaded = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    assert loaded == records


def test_reference_action_is_not_mislabeled_as_optimal():
    records = generate_fault_corpus(FaultCorpusConfig(episodes=20, nodes=5, steps=14, seed=9))
    fault_rows = [r for r in records if r["labels"]["fault_type"] != "healthy_control"]
    assert fault_rows
    assert all(r["labels"]["reference_action_source"] == "synthetic_rule_based_teacher_not_optimal"
               for r in fault_rows)


def test_dropout_is_explicitly_masked():
    records = generate_fault_corpus(FaultCorpusConfig(
        episodes=2, nodes=4, steps=12, seed=11, telemetry_dropout_probability=0.5
    ))
    for record in records:
        values = np.asarray(record["agent_view"]["telemetry"])
        mask = np.asarray(record["agent_view"]["observed_mask"], dtype=bool)
        assert np.all(values[~mask] == 0.0)
        assert np.any(~mask)
