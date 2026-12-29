"""Shared connections to our four local sample servers."""

import sys

import pytest

from wholeanswer.server import connect


@pytest.fixture(scope="session")
def anyio_backend():
    """Run async tests with Python's built-in asyncio event loop."""
    return "asyncio"


def sample(name):
    return connect([sys.executable, "-m", f"samples.{name}"])


@pytest.fixture(scope="session")
async def honest(anyio_backend):
    async with sample("honest") as client:
        yield client


@pytest.fixture(scope="session")
async def broken(anyio_backend):
    async with sample("broken") as client:
        yield client


@pytest.fixture(scope="session")
async def tricky(anyio_backend):
    async with sample("tricky") as client:
        yield client


@pytest.fixture(scope="session")
async def messy(anyio_backend):
    async with sample("messy") as client:
        yield client
