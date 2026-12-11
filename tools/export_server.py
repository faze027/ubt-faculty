"""Local helper for the Blender pipeline: serves out/ like the preview server, and accepts
PUT /upload/<name> from viewer.html?export, saving the glTF + camera file to out/blender/<name>.
Listens on 127.0.0.1 only. Run: python tools/export_server.py [port]"""
import http.server
import os
import re
import sys

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "out")
DEST = os.path.join(ROOT, "blender")
ALLOWED = re.compile(r"^[A-Za-z0-9_.-]+\.(glb|json)$")


class H(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *a, **k):
        super().__init__(*a, directory=ROOT, **k)

    def do_PUT(self):
        name = self.path.rsplit("/", 1)[-1]
        if not self.path.startswith("/upload/") or not ALLOWED.match(name):
            self.send_error(400, "bad name")
            return
        n = int(self.headers.get("Content-Length", 0))
        os.makedirs(DEST, exist_ok=True)
        with open(os.path.join(DEST, name), "wb") as f:
            left = n
            while left > 0:
                chunk = self.rfile.read(min(left, 1 << 20))
                if not chunk:
                    break
                f.write(chunk)
                left -= len(chunk)
        print(f"saved {name} ({n / 1e6:.1f} MB)", flush=True)
        self.send_response(204)
        self.end_headers()


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8766
    http.server.ThreadingHTTPServer(("127.0.0.1", port), H).serve_forever()
