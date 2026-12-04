"""Serve review artifacts and the explicit local studio document adapter."""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import argparse

PUBLIC = Path(__file__).resolve().parent / "public"


class Preview(SimpleHTTPRequestHandler):
    def do_GET(self):
        if self.path.startswith('/studio-api/'):
            from studio_proxy import proxy
            return proxy(self)
        return super().do_GET()

    def do_PUT(self):
        if self.path.startswith('/studio-api/'):
            from studio_proxy import proxy
            return proxy(self)
        self.send_error(404)

    def list_directory(self, path):
        self.send_error(404)

    def end_headers(self):
        self.send_header("Cache-Control", "no-cache")
        self.send_header("X-Content-Type-Options", "nosniff")
        super().end_headers()

    def send_head(self):
        bookmark = self.path.partition('?')[0].rstrip('/')
        if bookmark == '/studio/nisse' or bookmark.startswith('/studio/nisse/'):
            page = bookmark.rsplit('/', 1)[-1]
            views = {'index.html', 'voices.html', 'scenes.html', 'pages.html', 'read.html', 'story.html'}
            destination = 'index.html' if bookmark == '/studio/nisse' else page if page in views else ''
            local = self.headers.get('Host', '').partition(':')[0] in ('localhost', '127.0.0.1')
            origin = 'http://127.0.0.1:4890' if local else 'https://v.local:4891'
            self.send_response(301)
            self.send_header('Location', origin + '/' + destination)
            self.end_headers()
            return
        # No hidden files or symlink escapes if additional artifacts are staged later.
        path = Path(self.translate_path(self.path))
        if not path.resolve().is_relative_to(PUBLIC.resolve()) or any(p.startswith(".") for p in path.relative_to(PUBLIC).parts):
            self.send_error(404)
            return
        return super().send_head()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=4876)
    parser.add_argument("--document-port", type=int, default=4890,
                        help="Overprint Studio loopback port")
    args = parser.parse_args()
    if args.document_port is not None and not 1 <= args.document_port <= 65535:
        parser.error("--document-port must be between 1 and 65535")
    server = ThreadingHTTPServer(("0.0.0.0", args.port), partial(Preview, directory=str(PUBLIC)))
    server.document_port = args.document_port
    print(f"PhotoCraft review: http://localhost:{args.port} — serving {PUBLIC}", flush=True)
    server.serve_forever()
