"""The dashboard is one entry script that imports about 56 others, each a new connection. A browser asks for several at once;
if the server refuses one, the page never starts. This is the judge that a burst of connections is never refused."""
import http.client
import threading

from iridium.config import Settings
from iridium.dashboard.server import create_app

BURST = 64


def test_a_burst_of_connections_is_never_refused(tmp_path):
    app = create_app(Settings(db_path=tmp_path / "iridium.sqlite", kalshi_logger_enabled=False))
    srv = app.serve("127.0.0.1", 0)
    port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    answers = []
    go = threading.Event()

    def fetch():
        go.wait()
        try:
            c = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
            c.request("GET", "/static/js/app.js")
            r = c.getresponse()
            r.read()
            answers.append(r.status)
            c.close()
        except OSError as e:                                # a refused or reset connection
            answers.append(type(e).__name__)

    try:
        threads = [threading.Thread(target=fetch) for _ in range(BURST)]
        for t in threads:
            t.start()
        go.set()
        for t in threads:
            t.join()
    finally:
        app.state["shutdown"] = True
        srv.shutdown()
        srv.server_close()
    assert answers == [200] * BURST
