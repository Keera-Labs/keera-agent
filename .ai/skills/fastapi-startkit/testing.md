# Testing

## Style
- Write every new or modified test as a `unittest.TestCase` or `unittest.IsolatedAsyncioTestCase` subclass. Do not use bare `def test_*` functions, `@pytest.fixture`, `@pytest.mark.parametrize`, `@pytest.mark.asyncio`, or bare `assert`.
- Use `TestCase` for synchronous tests and `IsolatedAsyncioTestCase` for anything async or mixed. Do not add `@pytest.mark.asyncio`.
- Name files `test_<subject>.py`, classes `Test<Subject>`, and methods `test_<behavior>`.
- Do not convert untouched existing test files unless asked.
- Do not add comments or docstrings; test names carry the intent.

## Base Classes
| Class / Mixin | Module | Purpose |
| --- | --- | --- |
| `TestCase` | `fastapi_startkit.testing` | Async test case with `get_application()` |
| `HttpTestCase` | `fastapi_startkit.fastapi.testing` | `httpx.AsyncClient` plus `self.get/post/put/patch/delete` returning `TestResponse` |
| `DatabaseTransaction`, `RefreshDatabase` | `fastapi_startkit.masoniteorm.testing.transaction` | Roll back per test or migrate once; list them before the test case base |

- Do not prefix shared base classes with `Test`, and keep contract mixins that define `test_*` as plain classes so pytest does not collect them directly.
- When overriding `setUp` / `asyncSetUp`, call `super()` first; when overriding `tearDown` / `asyncTearDown`, call `super()` last.

## Fixtures and Isolation
Put setup in `setUp` / `asyncSetUp` or a reusable base class, and clean up with `self.enterContext(...)`, `await self.enterAsyncContext(...)`, `self.addCleanup(...)`, and `self.addAsyncCleanup(...)`.

| Instead of pytest | Use |
| --- | --- |
| `monkeypatch.setenv` | `self.enterContext(mock.patch.dict(os.environ))` |
| `monkeypatch.setattr` | `self.enterContext(mock.patch.object(obj, "attr", val))` |
| `tmp_path` | `Path(self.enterContext(tempfile.TemporaryDirectory()))` |
| `caplog` | `with self.assertLogs(logger, level=...) as cm:` |
| `pytest.raises` | `with self.assertRaises(Exc) as ctx:` |

## Running
```bash
uv run pytest tests/ -v
uv run pytest --cov --cov-report=term-missing
```
Coverage must stay at or above the project threshold (`fail_under`).
