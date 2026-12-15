import os

# Must be set before app.db / app.config are first imported:
# - tests get their own database so a run can never wipe dev/demo data
# - tests never start the background scheduler (jobs are triggered directly
#   in test_scheduler.py instead)
os.environ.setdefault("DATABASE_URL", "sqlite+aiosqlite:///./paysplit_test.db")
os.environ.setdefault("SCHEDULER_ENABLED", "false")

import pytest

pytest_plugins = ("pytest_asyncio",)


def pytest_configure(config):
    config.addinivalue_line("markers", "asyncio: async test")
