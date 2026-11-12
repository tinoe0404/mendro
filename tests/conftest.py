# pyrefly: ignore[missing-import]
import pytest

# pyrefly: ignore[missing-import]
from mendro.evidence.fake import FakeEvidence
# pyrefly: ignore[missing-import]
from mendro.models.clock import FakeClock


@pytest.fixture
def fake_clock() -> FakeClock:
    return FakeClock(start_time=1700000000.0)


@pytest.fixture
def empty_fake_evidence() -> FakeEvidence:
    return FakeEvidence({})

