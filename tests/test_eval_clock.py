"""An eval run is pinned to one hotel time, so two runs can be compared."""

from datetime import datetime

from backend.core.service import ChatService
from run_evals import parser


def test_live_run_accepts_a_fixed_hotel_time():
    args = parser().parse_args(["live", "--now", "2026-12-12T19:30"])
    assert args.now == datetime(2026, 12, 12, 19, 30)


def test_service_uses_the_given_clock():
    fixed = datetime(2026, 12, 12, 19, 30)
    assert ChatService(assistant=object(), clock=lambda: fixed).clock() == fixed
