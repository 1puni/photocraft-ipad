import functools
import http.client
import tempfile
import threading
import unittest
from pathlib import Path
from http.server import ThreadingHTTPServer
import server


class PreviewBoundary(unittest.TestCase):
    def test_only_public_files_are_served_including_head_requests(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            public = root / "public"
            public.mkdir()
            (public / "index.html").write_text("PhotoCraft preview")
            (public / "module.wasm").write_bytes(b"\x00asm")
            (root / "private.txt").write_text("not an artifact")
            (public / "escape").symlink_to(root / "private.txt")
            (public / ".hidden").write_text("hidden")
            (public / "folder").mkdir()
            previous = server.PUBLIC
            server.PUBLIC = public
            httpd = ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(server.Preview, directory=str(public)))
            thread = threading.Thread(target=httpd.serve_forever, daemon=True)
            thread.start()
            try:
                for method in ("GET", "HEAD"):
                    for path in ("/escape", "/.hidden", "/folder/", "/../private.txt", "/%2e%2e/private.txt"):
                        conn = http.client.HTTPConnection("127.0.0.1", httpd.server_port)
                        conn.request(method, path)
                        response = conn.getresponse()
                        self.assertEqual(response.status, 404, (method, path))
                        response.read()
                        conn.close()
                conn = http.client.HTTPConnection("127.0.0.1", httpd.server_port)
                conn.request("GET", "/module.wasm")
                response = conn.getresponse()
                self.assertEqual(response.status, 200)
                self.assertEqual(response.getheader("Content-Type"), "application/wasm")
                self.assertEqual(response.getheader("Cache-Control"), "no-cache")
                response.read()
                conn.close()
            finally:
                httpd.shutdown()
                httpd.server_close()
                thread.join()
                server.PUBLIC = previous



class DocumentWriterRouting(unittest.TestCase):
    def test_only_the_package_writer_receives_the_validated_host_and_bound_path(self):
        from http.server import BaseHTTPRequestHandler
        from contextlib import ExitStack
        captured = []

        class Writer(BaseHTTPRequestHandler):
            def do_PUT(self):
                body = self.rfile.read(int(self.headers['Content-Length']))
                captured.append((self.path, self.headers['Host'], self.headers['Origin'],
                                 self.headers['If-Match'], body))
                self.send_response(200)
                self.send_header('ETag', 'new-version')
                self.end_headers()
                self.wfile.write(body)

        with ExitStack() as lifecycle:
            def listen(handler):
                server = ThreadingHTTPServer(('127.0.0.1', 0), handler)
                thread = threading.Thread(target=server.serve_forever, daemon=True)
                thread.start()
                lifecycle.callback(thread.join)
                lifecycle.callback(server.server_close)
                lifecycle.callback(server.shutdown)
                return server

            writer = listen(Writer)
            preview = listen(server.Preview)
            preview.document_port = writer.server_port
            host = 'v.local:4878'
            origin = 'http://' + host
            route = '/studio-api/documents/panel/current/psd'
            for mode in ('legacy', 'package'):
                preview.document_writer = mode
                conn = http.client.HTTPConnection('127.0.0.1', preview.server_port)
                conn.request('PUT', route, b'psd', {'Host':host, 'Origin':origin, 'If-Match':'version'})
                response = conn.getresponse()
                self.assertEqual((response.status, response.getheader('ETag'), response.read()), (200, 'new-version', b'psd'))
                conn.close()
            self.assertEqual(captured, [
                (route.removeprefix('/studio-api'), f'127.0.0.1:{writer.server_port}', origin, 'version', b'psd'),
                (route, host, origin, 'version', b'psd'),
            ])


if __name__ == "__main__":
    unittest.main()
