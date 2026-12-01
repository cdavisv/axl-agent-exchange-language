from collections import Counter
from http.server import BaseHTTPRequestHandler, HTTPServer
from io import BytesIO
import json
from threading import Thread
from unittest import TestCase
from unittest.mock import MagicMock

from paired_handoff import (
    ARMS,
    BackendFailure,
    LocalBackend,
    MockBackend,
    Reply,
    gold,
    load,
    run,
)


class HarnessTests(TestCase):
    def test_smoke_and_equal_wire(self):
        report = run(MockBackend())
        rows = {(r["case"], r["arm"]): r for r in report["rows"]}
        self.assertEqual(len(rows), 108)
        for arm in ARMS:
            a = report["summary"]["arms"][arm]
            self.assertEqual(a["solved"], 30)
            self.assertEqual(a["statuses"], {"solved": 30, "wrong": 6})
            self.assertEqual(a["attempts"], 84)
            self.assertEqual(a["retry_attempts"], 12)
            self.assertEqual(a["invalid_attempts"], 12)
            self.assertIsNone(a["input_tokens"])
            self.assertIsNone(a["tokens_per_solved_including_failures"])
            self.assertGreater(a["test_bytes_only"]["input_test_bytes"], 0)
        for case in range(36):
            packed = rows[case, "guarded_json"]
            axl = rows[case, "axl_adapter"]
            self.assertEqual(packed["wire_sha256"], axl["wire_sha256"])
            self.assertEqual(
                [a["prompt_sha256"] for a in packed["attempts"]],
                [a["prompt_sha256"] for a in axl["attempts"]],
            )

    def test_fixed_oracle_fixture(self):
        rows = [
            {"bin": "003", "incoming": 50, "reserved": 40},
            {"bin": "001", "incoming": 51, "reserved": 54},
            {"bin": "002", "incoming": 30, "reserved": 25},
        ]
        highest = {"bin": "003", "quantity": 10}
        self.assertEqual(gold("threshold", rows), [highest])
        self.assertEqual(gold("highest", rows), [highest])
        self.assertEqual(gold("positive", rows), [{"bin": "002", "quantity": 5}, highest])
        self.assertEqual(gold("highest", rows[1:2]), [])

    def test_balanced_orders_per_task_family(self):
        report = run(MockBackend(), count=18)
        counts = Counter(((r["case"] // 6) % 3, tuple(r["order"])) for r in report["manifest"])
        self.assertEqual(len(counts), 18)
        self.assertEqual(set(counts.values()), {1})

    def test_attempts_invalid_or_wrong(self):
        result = run(MockBackend(), count=18, retries=0)["summary"]
        for arm in ARMS:
            a = result["arms"][arm]
            self.assertEqual(a["statuses"], {"receiver_invalid": 3, "sender_invalid": 3, "solved": 9, "wrong": 3})
            self.assertEqual(a["retry_attempts"], 0)
        self.assertEqual(result["paired_vs_axl"]["named_json"]["neither_solved"], 9)

    def test_actual_usage_includes_every_attempt_and_failed_case(self):
        class Metered(MockBackend):
            usage_source = "test_measured"

            def __call__(self, prompt, **tag):
                reply = super().__call__(prompt, **tag)
                return Reply(reply.text, 12, 3)

        for a in run(Metered(), count=18)["summary"]["arms"].values():
            self.assertEqual(a["attempts"], 42)
            self.assertEqual(a["input_tokens"], 504)
            self.assertEqual(a["output_tokens"], 126)
            self.assertEqual(a["tokens_per_solved_including_failures"], 42)
            self.assertEqual(a["missing_usage_attempts"], 0)

    def test_missing_usage_never_imputed_or_reported_as_zero(self):
        class Unmetered(MockBackend):
            usage_source = "test_measured"

            def __call__(self, prompt, **tag):
                reply = super().__call__(prompt, **tag)
                return Reply(reply.text, False if tag["case"] == 0 else 1, 2)

        for a in run(Unmetered(), count=18)["summary"]["arms"].values():
            self.assertIsNone(a["input_tokens"])
            self.assertIsNone(a["output_tokens"])
            self.assertIsNone(a["tokens_per_solved_including_failures"])
            self.assertEqual(a["missing_usage_attempts"], 3)

    def test_backend_error_stops_without_erasing_assigned_cases(self):
        class Failed(MockBackend):
            usage_source = "test_measured"

            def __call__(self, *_a, **_kw):
                raise BackendFailure()

        result = run(Failed(), count=18)
        self.assertEqual(len(result["rows"]), 54)
        statuses = Counter(r["status"] for r in result["rows"])
        self.assertEqual(statuses, {"backend_error": 1, "not_run": 53})
        for a in result["summary"]["arms"].values():
            self.assertIsNone(a["input_tokens"])
        for pair in result["summary"]["paired_vs_axl"].values():
            self.assertEqual(pair["unobserved"], 18)

    def test_local_backend_contract(self):
        backend = LocalBackend("http://127.0.0.1:1234", "test")
        endpoint = MagicMock()
        endpoint.open.return_value = BytesIO(
            b'{"choices":[{"message":{"content":"{}"}}],"usage":{"prompt_tokens":53,"completion_tokens":4}}'
        )
        backend.opener = endpoint
        self.assertEqual(backend("expected prompt"), Reply("{}", 53, 4))
        req = endpoint.open.call_args.args[0]
        self.assertEqual(req.full_url, "http://127.0.0.1:1234/v1/chat/completions")
        request = load(req.data.decode())
        self.assertEqual(request["model"], "test")
        self.assertEqual(request["messages"][1], {"role": "user", "content": "expected prompt"})
        self.assertEqual(request["max_tokens"], 1024)
        self.assertFalse(request["stream"])
        for invalid in ("http://example.com:1234", "http://127.0.0.1:1234/path", "https://u:p@127.0.0.1:1234"):
            with self.assertRaises(ValueError):
                LocalBackend(invalid, "test")

    def test_loopback_http_usage_roundtrip(self):
        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_args):
                pass

            def do_POST(self):
                raw = self.rfile.read(int(self.headers["Content-Length"]))
                request = json.loads(raw)
                prompt = request["messages"][1]["content"]
                obj = load(prompt)
                stage = "sender" if "evidence" in obj else "receiver"
                arm = "guarded_json" if obj.get("handoff", [None])[0] == 3 else "named_json"
                fake = MockBackend()(prompt, case=3, arm=arm, stage=stage, attempt=0)
                response = {
                    "choices": [{"message": {"content": fake.text}}],
                    "usage": {"prompt_tokens": 41, "completion_tokens": 7},
                }
                self.send_response(200)
                self.end_headers()
                self.wfile.write(json.dumps(response).encode())

        try:
            server = HTTPServer(("127.0.0.1", 0), Handler)
        except OSError:
            self.skipTest("loopback bind unavailable")
        with server:
            thread = Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                backend = LocalBackend(f"http://127.0.0.1:{server.server_port}", "fixture-meter")
                report = run(backend, count=18)
            finally:
                server.shutdown()
                thread.join()
        for arm in report["summary"]["arms"].values():
            self.assertEqual(arm["solved"], 18)
            self.assertEqual(arm["input_tokens"], 36 * 41)
            self.assertEqual(arm["output_tokens"], 36 * 7)
            self.assertEqual(arm["tokens_per_solved_including_failures"], 96)
