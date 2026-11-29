"""B4-004 proof: Django's ASGI handler runs every sync view through sync_to_async(thread_sensitive=True); in a
process with no outer sync caller, asgiref gives all of them ONE thread (single_thread_executor, max_workers=1).
Three 1-second sync views 'at once' therefore take about 3 seconds in one uvicorn process.
Run: backend/.venv/bin/python -I p1_sync_views_serialised.py   (no network, no Django settings, no secrets)."""
import asyncio
import time

from asgiref.sync import sync_to_async


def sync_view():  # stands for any DRF view (a 4 s regex stall, a 6 s health check, a slow query)
    time.sleep(1)


async def main():
    wrapped = sync_to_async(sync_view, thread_sensitive=True)  # what Django's handler does for a sync view
    started = time.perf_counter()
    await asyncio.gather(wrapped(), wrapped(), wrapped())
    print(f"3 sync views, 1 s each, concurrent requests: {time.perf_counter() - started:.1f} s")


asyncio.run(main())
