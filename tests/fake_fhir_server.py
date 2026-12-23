"""A tiny FHIR server for the tests, so they work without the internet."""
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse


class FakeFhirServer:
    """Keeps patients in memory. Set next_answer to simulate a problem."""

    def __init__(self):
        self.patients = {}
        self.version = "4.0.1"
        self.next_answer = None  # (status, text) to send instead of a real answer
        self.requests = []       # (method, path, body) of every request
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                fake.answer(self, None)

            def do_POST(self):
                length = int(self.headers["Content-Length"])
                fake.answer(self, json.loads(self.rfile.read(length)))

            def log_message(self, *_):
                pass  # keep the test output quiet

        self.http = ThreadingHTTPServer(("127.0.0.1", 0), Handler)  # 0 = any free port
        self.address = f"http://127.0.0.1:{self.http.server_port}"
        # Look for the stop signal every 0.01 s. The default, 0.5 s, slows every test.
        threading.Thread(target=self.http.serve_forever, args=(0.01,), daemon=True).start()

    def close(self):
        self.http.shutdown()
        self.http.server_close()

    def answer(self, handler, body):
        self.requests.append((handler.command, handler.path, body))
        if self.next_answer:
            status, text = self.next_answer
        else:
            status, resource = self.find(handler.command, urlparse(handler.path), body)
            text = json.dumps(resource)
        data = text.encode()
        handler.send_response(status)
        handler.send_header("Content-Type", "application/fhir+json")
        handler.send_header("Content-Length", str(len(data)))
        handler.end_headers()
        handler.wfile.write(data)

    def find(self, method, url, body):
        if url.path == "/metadata":
            return 200, {"resourceType": "CapabilityStatement", "fhirVersion": self.version}
        if method == "POST":
            new_id = f"new-{len(self.patients) + 1}"
            self.patients[new_id] = {**body, "id": new_id}
            return 201, self.patients[new_id]
        if url.path == "/Patient":
            wanted = parse_qs(url.query)["name"][0].lower()
            found = [p for p in self.patients.values()
                     if wanted in json.dumps(p.get("name", "")).lower()]
            return 200, {"resourceType": "Bundle", "type": "searchset", "link": [],
                         "entry": [{"resource": p} for p in found]}
        patient = self.patients.get(url.path.rsplit("/", 1)[-1])
        return (200, patient) if patient else (404, {"resourceType": "OperationOutcome"})
