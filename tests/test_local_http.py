import http.client
from http.server import ThreadingHTTPServer
from threading import Thread

import local_server


def test_local_assets_and_video_range():
    server = ThreadingHTTPServer(('127.0.0.1', 0), local_server.H)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    def request(method, path, headers=None):
        conn = http.client.HTTPConnection('127.0.0.1', server.server_port, timeout=5)
        try:
            conn.request(method, path, headers=headers or {})
            res = conn.getresponse()
            return res.status, dict(res.getheaders()), res.read()
        finally:
            conn.close()
    try:
        assert request('GET', '/config.js')[0] == 200
        assert request('GET', '/sky-poster.jpg')[0] == 200
        status, headers, body = request('GET', '/sky-background.mp4', {'Range': 'bytes=0-1023'})
        assert status == 206 and len(body) == 1024 and headers['Content-Type'] == 'video/mp4'
        assert request('HEAD', '/sky-background.mp4')[0] == 200
        assert request('GET', '/sky-background.mp4', {'Range': 'bytes=999999999-'})[0] == 416
    finally:
        server.shutdown()
        server.server_close()
        thread.join()
