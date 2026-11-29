# Probe: a search-result host that does not resolve (link rot). Loads graph/media/{downloader,errors,session}.py
# without importing Django (the package __init__ is bypassed). A stub resolver raises what socket.getaddrinfo raises.
import socket, sys, types, io
sys.path.insert(0, "/home/satyamkumarjha/WebDev/Lesson Crafter/backend")
pkg = types.ModuleType("graph.media"); pkg.__path__ = ["/home/satyamkumarjha/WebDev/Lesson Crafter/backend/graph/media"]
sys.modules["graph"] = types.ModuleType("graph"); sys.modules["graph"].__path__ = []
sys.modules["graph.media"] = pkg
import importlib
errors = importlib.import_module("graph.media.errors")
session = importlib.import_module("graph.media.session")
dl = importlib.import_module("graph.media.downloader")
import httpx

def dead(host, port, proto=None):
    raise socket.gaierror(-2, "Name or service not known")

url = "https://dead-host.example.org/a.png"
s = session.MediaSession({"cc0"}); s.seen[url] = {"file_url": url}
d = dl.MediaDownloader(httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(200))), dl.UrlGuard(resolve=dead))
try:
    d.download(s, url)
except errors.MediaError as e:
    print("MediaError (handled by the node):", e)
except Exception as e:
    print("NOT a MediaError ->", type(e).__mro__[0].__name__, "is MediaError:", isinstance(e, errors.MediaError), "| bases:", [b.__name__ for b in type(e).__mro__[:3]])
