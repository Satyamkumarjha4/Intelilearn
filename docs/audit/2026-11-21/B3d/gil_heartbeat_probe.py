"""B3d-002: does the regex stall other threads of the same process? A heartbeat thread ticks every 10 ms while another
thread runs one 10,000-character numerical match. In-process only, no server, no network.  Run with `python3 -I`."""

import re
import threading
import time

NUMBER = re.compile(r"^\s*([-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?)\s*([^\d\s.+-].*)?$")  # graph/questions/types.py:108
gaps, stop = [], threading.Event()


def heartbeat():
    last = time.perf_counter()
    while not stop.is_set():
        time.sleep(0.01)
        now = time.perf_counter()
        gaps.append(now - last)
        last = now


beat = threading.Thread(target=heartbeat)
beat.start()
time.sleep(0.2)
started = time.perf_counter()
NUMBER.match("1" * 9_999 + "-")
elapsed = time.perf_counter() - started
stop.set()
beat.join()
print(f"regex ran {elapsed:.1f} s; the longest gap between two 10 ms heartbeats was {max(gaps):.1f} s")
