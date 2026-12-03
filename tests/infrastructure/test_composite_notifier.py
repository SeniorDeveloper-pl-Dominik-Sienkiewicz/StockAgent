"""Testy CompositeNotifier — fan-out send_report do wielu kanałów."""

from __future__ import annotations

from unittest.mock import Mock

from src.application.ports import ReportNotifierPort
from src.application.report_delivery import DeliveryStatus
from src.infrastructure.adapters.composite_notifier import CompositeNotifier


class TestCompositeNotifier:
    def test_implements_port(self) -> None:
        assert issubclass(CompositeNotifier, ReportNotifierPort)

    def test_fans_out_to_all_children(self) -> None:
        a = Mock(spec=ReportNotifierPort)
        b = Mock(spec=ReportNotifierPort)
        composite = CompositeNotifier([a, b])

        composite.send_report("Subj", "<p>H</p>", "plain")

        a.send_report.assert_called_once_with("Subj", "<p>H</p>", "plain")
        b.send_report.assert_called_once_with("Subj", "<p>H</p>", "plain")

    def test_one_failing_child_does_not_stop_others(self) -> None:
        good_before = Mock(spec=ReportNotifierPort)
        bad = Mock(spec=ReportNotifierPort)
        bad.send_report.side_effect = RuntimeError("channel down")
        good_after = Mock(spec=ReportNotifierPort)
        composite = CompositeNotifier([good_before, bad, good_after])

        # Wyjątek jednego kanału nie może przerwać pozostałych ani propagować.
        composite.send_report("S", "H", "T")

        good_before.send_report.assert_called_once()
        bad.send_report.assert_called_once()
        good_after.send_report.assert_called_once()

    def test_empty_list_is_noop(self) -> None:
        composite = CompositeNotifier([])
        composite.send_report("S", "H", "T")  # nie rzuca


def test_silent_send_reaches_every_child_silently() -> None:
    # ALR-09: cisza nocna dotyczy każdego kanału push pod kompozytem.
    a = Mock(spec=ReportNotifierPort)
    b = Mock(spec=ReportNotifierPort)

    CompositeNotifier([a, b]).send_report("S", "H", "T", silent=True)

    a.send_report.assert_called_once_with("S", "H", "T", silent=True)
    b.send_report.assert_called_once_with("S", "H", "T", silent=True)


def _child(status: DeliveryStatus) -> Mock:
    child = Mock(spec=ReportNotifierPort)
    child.send_report.return_value = status
    return child


def test_http_error_returns_failed_delivery() -> None:
    # R9.1: kompozyt jest FAILED, gdy padło którekolwiek dziecko (zwrot albo wyjątek).
    raising = Mock(spec=ReportNotifierPort)
    raising.send_report.side_effect = RuntimeError("channel down")
    sent, failed = _child(DeliveryStatus.SENT), _child(DeliveryStatus.FAILED)

    assert CompositeNotifier([sent, failed]).send_report("S", "H", "T") is DeliveryStatus.FAILED
    assert CompositeNotifier([sent, raising]).send_report("S", "H", "T") is DeliveryStatus.FAILED
    assert (
        CompositeNotifier([sent, _child(DeliveryStatus.SKIPPED)]).send_report("S", "H", "T")
        is DeliveryStatus.SENT
    )
    assert CompositeNotifier([]).send_report("S", "H", "T") is DeliveryStatus.SKIPPED
