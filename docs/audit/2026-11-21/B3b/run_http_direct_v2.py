"""Runs probe_retry_race_http_v2.py against the backend port (7210) directly: the frontend (Next proxy, :7200) is not started
on this stack, to save memory. Only FRONT is changed; the probe is otherwise unmodified."""
import runpy, sys
sys.path.insert(0, "B3a")
import probe_lib
probe_lib.FRONT = "http://127.0.0.1:7210"
probe_lib.Browser.__init__.__defaults__ = ("http://127.0.0.1:7210", None)  # `base` default was bound at definition
sys.argv = ["probe_retry_race_http_v2.py", *sys.argv[1:]]
runpy.run_path("B3b/probe_retry_race_http_v2.py", run_name="__main__")
