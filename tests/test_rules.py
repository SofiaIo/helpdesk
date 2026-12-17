from datetime import datetime, timedelta, timezone

from app import rules
from app.rules import CommentInfo, TicketState

CREATED = datetime(2026, 3, 2, 9, 0, tzinfo=timezone.utc)
AUTHOR = 10
STAFF = 20


def at(minutes: int) -> datetime:
    return CREATED + timedelta(minutes=minutes)


def test_reaction_time_is_counted_to_first_staff_answer():
    comments = [
        CommentInfo(AUTHOR, False, at(10)),
        CommentInfo(STAFF, True, at(45)),
        CommentInfo(STAFF, True, at(90)),
    ]
    assert rules.reaction_time(CREATED, AUTHOR, comments) == timedelta(minutes=45)


def test_reaction_time_is_none_without_staff_answer():
    comments = [CommentInfo(AUTHOR, False, at(10))]
    assert rules.reaction_time(CREATED, AUTHOR, comments) is None


def test_staff_comment_on_own_ticket_is_not_an_answer():
    comments = [CommentInfo(STAFF, True, at(5)), CommentInfo(30, True, at(70))]
    assert rules.reaction_time(CREATED, STAFF, comments) == timedelta(minutes=70)


def test_answer_within_norm_does_not_violate_it():
    assert rules.is_norm_violated(CREATED, timedelta(minutes=60), 60, at(1000)) is False


def test_answer_after_norm_violates_it():
    assert rules.is_norm_violated(CREATED, timedelta(minutes=61), 60, at(1000)) is True


def test_unanswered_ticket_violates_norm_only_after_it_expires():
    assert rules.is_norm_violated(CREATED, None, 120, at(119)) is False
    assert rules.is_norm_violated(CREATED, None, 120, at(121)) is True


def test_status_goes_new_in_progress_closed():
    assert rules.can_change_status(rules.NEW, rules.IN_PROGRESS)
    assert rules.can_change_status(rules.IN_PROGRESS, rules.CLOSED)
    assert rules.can_change_status(rules.CLOSED, rules.IN_PROGRESS)


def test_status_cannot_skip_or_go_back_to_new():
    assert not rules.can_change_status(rules.NEW, rules.CLOSED)
    assert not rules.can_change_status(rules.IN_PROGRESS, rules.NEW)
    assert not rules.can_change_status(rules.CLOSED, rules.NEW)


def test_first_staff_comment_moves_new_ticket_to_work():
    assert rules.status_after_comment(rules.NEW, by_staff=True) == rules.IN_PROGRESS
    assert rules.status_after_comment(rules.NEW, by_staff=False) == rules.NEW


def test_closed_ticket_cannot_be_commented():
    assert rules.can_comment(rules.CLOSED) is False
    assert rules.can_comment(rules.IN_PROGRESS) is True


def test_summary_counts_open_tickets_and_violation_share_by_category():
    states = [
        TicketState(1, rules.NEW, True),
        TicketState(1, rules.CLOSED, False),
        TicketState(1, rules.IN_PROGRESS, False),
        TicketState(1, rules.CLOSED, True),
        TicketState(2, rules.CLOSED, False),
    ]
    result = rules.summarize(states)
    assert result[1] == {"open": 2, "total": 4, "violated": 2, "violated_share": 0.5}
    assert result[2] == {"open": 0, "total": 1, "violated": 0, "violated_share": 0.0}
