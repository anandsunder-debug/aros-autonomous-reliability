from aros_mvp.v05 import build_topology, build_scenarios, observe
from aros_mvp.neural_schema import encode_snapshot, decode_snapshot, compression_report

def sample():
    nodes, edges = build_topology(30)
    scenario = next(s for s in build_scenarios(9203,100,30) if s.roots)
    obs = observe(nodes,edges,scenario,set())
    return nodes,edges,obs

def test_schema_round_trip_preserves_graph_and_quantized_telemetry():
    nodes,edges,obs=sample()
    schema=encode_snapshot(nodes,edges,obs,
        forecast={"pressure":.72,"threshold":.70,"horizon_ticks":2},
        decision={"target":nodes[3].node_id,"action":"scale_worker","score":.843},
        evidence={"action_receipt":True,"recovery_confirmed":False,"integrity_pass":True})
    decoded=decode_snapshot(schema)
    assert len(decoded["nodes"])==30
    assert decoded["edges"]==[list(x) for x in edges]
    assert decoded["forecast"]["threshold"]==.7
    assert decoded["decision"]["target"]==nodes[3].node_id
    assert decoded["decision"]["action"]=="scale_worker"
    assert decoded["evidence"]["integrity_pass"] is True
    for node in decoded["nodes"]:
        original=obs[node["id"]]
        assert abs(node["latency_ms"]-original.latency_ms)<=.5
        assert abs(node["pressure"]-original.pressure)<=.0005

def test_schema_is_compact_relative_to_expanded_payload():
    nodes,edges,obs=sample()
    report=compression_report(nodes,edges,obs,
        forecast={"pressure":.72,"threshold":.70,"horizon_ticks":2},
        decision={"target":nodes[3].node_id,"action":"scale_worker","score":.843})
    assert report["compressed_bytes"] < report["expanded_bytes"]
    assert report["reduction_percent"] > 0

def test_invalid_node_reference_is_rejected():
    nodes,edges,obs=sample()
    try:
        encode_snapshot(nodes,edges+[("missing",nodes[0].node_id)],obs)
    except ValueError as exc:
        assert "unknown node" in str(exc)
    else:
        raise AssertionError("unknown edge endpoint was accepted")

def test_invalid_decision_action_is_rejected():
    nodes,edges,obs=sample()
    try:
        encode_snapshot(nodes,edges,obs,decision={"target":nodes[0].node_id,"action":"delete_cluster"})
    except ValueError as exc:
        assert "unsupported action" in str(exc)
    else:
        raise AssertionError("unallowlisted action was accepted")
