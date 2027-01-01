import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from aros_mvp.mig_simulation import run_mig_simulation


class MIGHandler(BaseHTTPRequestHandler):
    events = []
    def log_message(self, *_args):
        pass
    def do_POST(self):
        size = int(self.headers.get("Content-Length", "0"))
        body = json.loads(self.rfile.read(size) or b"{}")
        if self.path == "/mig/v0.1/hello":
            result = {"selected_version": "0.1", "selected_binding": "http",
                      "server_id": "test-mig"}
        elif self.path == "/mig/v0.1/discover":
            result = {"capabilities": [{"id": "observatory.models.infer",
                         "modes": ["unary"]}]}
        elif self.path == "/mig/v0.1/invoke/observatory.models.infer":
            result = {"capability": "observatory.models.infer",
                      "header": {"message_id": body["header"]["message_id"]},
                      "payload": {"echo": body["payload"]}}
        elif self.path == "/mig/v0.1/publish/aros.simulation.action.completed":
            self.__class__.events.append(body["payload"])
            result = {"accepted": True, "event_id": "evt-1", "sequence": 1}
        elif self.path == "/mig/v0.1/heartbeat":
            result = {"suggested_interval_ms": 15000, "load_factor": 0.0}
        else:
            self.send_error(404)
            return
        encoded = json.dumps(result).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(encoded)))
        self.end_headers()
        self.wfile.write(encoded)


def test_mig_mediated_simulation_recovers_and_emits_event():
    MIGHandler.events = []
    server = ThreadingHTTPServer(("127.0.0.1", 0), MIGHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        result = run_mig_simulation(f"http://127.0.0.1:{server.server_port}")
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)
    assert result["audit"]["integrity_pass"] is True
    assert result["audit"]["recovery_independently_confirmed"] is True
    assert len(result["mig_receipts"]) == 1
    assert len(MIGHandler.events) == 1
    assert MIGHandler.events[0]["action_receipt"]["executor"] == "simulator"
    assert result["evidence_boundary"]["production_actuation"] is False
