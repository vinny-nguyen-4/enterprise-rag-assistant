import pytest

from backend.app.agent import Agent
from backend.app.config import Settings


@pytest.fixture(scope="session")
def agent() -> Agent:
    a = Agent(Settings())
    a.index()
    return a
