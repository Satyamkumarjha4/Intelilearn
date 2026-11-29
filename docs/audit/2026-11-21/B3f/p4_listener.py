"""A throwaway listener INSIDE the audit backend container (127.0.0.1:9999): logs what a client sends and answers 500
with a text body, to show what an internal service's reply looks like when it is reached through the console's model test."""
import http.server, json

class H(http.server.BaseHTTPRequestHandler):
    def _go(self):
        n = int(self.headers.get("content-length") or 0)
        self.rfile.read(n)
        with open("/tmp/p4_listener.log", "a") as f:
            f.write(json.dumps({"path": self.path, "authorization": self.headers.get("authorization"), "host": self.headers.get("host")}) + "\n")
        body = b'{"error": {"message": "INTERNAL-SERVICE-BODY secret-config-value=hunter2-demo", "type": "x"}}'
        self.send_response(500); self.send_header("content-type", "application/json"); self.send_header("content-length", str(len(body))); self.end_headers(); self.wfile.write(body)
    do_POST = do_GET = _go
    def log_message(self, *a): pass

http.server.HTTPServer(("127.0.0.1", 9999), H).serve_forever()
