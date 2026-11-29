# B1f scratch: raw outputs (no secrets)

## NodePhases table (computed with DJANGO_SETTINGS_MODULE=config.settings, no database)

```
other: ['assess_from_source', 'await_retry', 'entry_router', 'fail_attempt', 'generate_questions', 'generate_sheet',
        'intent_router', 'level_gate', 'load_bank', 'mark_failed', 'plan_batches', 'plan_prerequisites', 'plan_sheets',
        'questions_join', 'sheets_join', 'validate_prerequisites']
dupes: {'publish_calibration': ['graph.nodes.quiz', 'graph.nodes.quiz'], 'persist_attempt': ['graph.nodes.bank', 'graph.nodes.quiz']}
persist_attempt -> quiz
```

## ruff (project config, backend/pyproject.toml)

`cd backend && .venv/bin/ruff check console ../tests/console` -> All checks passed!
`cd backend && .venv/bin/ruff format --check console ../tests/console` -> 73 files already formatted

## ruff C901 (McCabe), threshold 5, over backend/console

```
console/services/prices.py:59:9: C901 `warnings` is too complex (6 > 5)   (slice b)
Found 1 error.
```

## ruff extended (isolated: BLE, ARG, PLC0415, ANN001, ANN201) over slice non-view modules

ANN001/ANN201 by file: access 3, audit 5, outcomes 1, serializers 28, attention 1, learner_verification 7, overview 1,
probing 2, registry 1, routing 1, runs 6, signups 4, usage 5 (65 total).
BLE001: services/health.py:27. PLC0415: services/learner_verification.py:167, services/runs.py:93.
ARG002: framework hook signatures only (views, admin), plus services/attention.py:147 (`context` unused by MissingKeyRule).

## Django StreamingHttpResponse under ASGI (backend/.venv/lib/python3.12/site-packages/django/http/response.py:531-545)

```
    async def __aiter__(self):
        try:
            async for part in self.streaming_content:
                yield part
        except TypeError:
            warnings.warn("StreamingHttpResponse must consume synchronous iterators in order to serve them asynchronously. ...")
            # sync iterator. Consume via sync_to_async and yield via async generator.
            for part in await sync_to_async(list)(self.streaming_content):
                yield part
```
