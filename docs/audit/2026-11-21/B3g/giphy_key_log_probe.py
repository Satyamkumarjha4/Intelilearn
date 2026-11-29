# B3g probe: does the GIPHY key reach the process log on an ordinary, SUCCESSFUL search? (offline: MockTransport, no network)
# Loads graph/media/{errors,licenses,session,sources}.py without importing Django (the package __init__ is bypassed).
# The key below is a made-up marker, not a real key.   run:  backend/.venv/bin/python -I <this file>
import importlib, io, logging, sys, types

ROOT = "/home/satyamkumarjha/WebDev/Lesson Crafter/backend"
sys.path.insert(0, ROOT)
sys.modules["graph"] = types.ModuleType("graph"); sys.modules["graph"].__path__ = []
pkg = types.ModuleType("graph.media"); pkg.__path__ = [ROOT + "/graph/media"]; sys.modules["graph.media"] = pkg
session = importlib.import_module("graph.media.session")
sources = importlib.import_module("graph.media.sources")
import httpx

MARKER = "MARKER-giphy-key-0123456789"
stream = io.StringIO()
logging.basicConfig(stream=stream, level=logging.INFO, format="%(name)s %(levelname)s %(message)s")  # = settings.LOGGING root INFO

def handler(request: httpx.Request) -> httpx.Response:
    return httpx.Response(200, json={"data": [{"images": {"downsized_medium": {"url": "https://media.giphy.com/x.gif", "width": 300, "height": 200}},
                                               "url": "https://giphy.com/x", "title": "cat", "username": "u"}]})

client = httpx.Client(transport=httpx.MockTransport(handler))
src = sources.GiphySource(client, "https://api.giphy.com/v1/gifs/search", MARKER)
results = src.search(session.MediaSession(allowed_licenses={"giphy"}), "cat")
print("results returned:", len(results))
logged = stream.getvalue()
print("key marker present in the log text:", MARKER in logged)
for line in logged.splitlines():
    if "HTTP Request" in line:
        print("LOG LINE:", line.replace(MARKER, "<<MARKER>>"))
