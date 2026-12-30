"""
A case's SLA standing, and what it must never claim.

These exist because the compliance report was quoting a flattering number:
overall_sla_status fell back to ON_TRACK whenever a case had no stage running,
so every closed case and every case on hold was counted as compliant. The
report divided those by the total and reported 42% where the true figure for
cases actually against a deadline was 25%.
"""

from datetime import date
from decimal import Decimal

from django.test import TestCase

from .models import (
    NO_ACTIVE_STAGE,
    Case,
    CaseFamily,
    CaseStage,
    CaseStatus,
    Decision,
    DecisionOutcome,
    LitigationRecord,
    SLAStatus,
    StageStatus,
)
from .serializers import CaseListSerializer


class OverallSlaStatusTests(TestCase):
    def _case(self, status=CaseStatus.ACTIVE, **kw):
        return Case.objects.create(
            case_family=CaseFamily.EMPLOYEE_DISCIPLINARY,
            status=status,
            subject_name='Test Subject',
            date_received=date(2026, 1, 1),
            **kw,
        )

    def _stage(self, case, order, stage_status, sla_status):
        # due_date stays None so CaseStage.save() leaves sla_status as given
        # instead of recomputing it from the calendar.
        return CaseStage.objects.create(
            case=case,
            stage_name=f'Stage {order}',
            stage_order=order,
            status=stage_status,
            sla_status=sla_status,
        )

    # ── a stage is running ──────────────────────────────────────────────────

    def test_a_running_overdue_stage_makes_the_case_overdue(self):
        case = self._case()
        self._stage(case, 1, StageStatus.IN_PROGRESS, SLAStatus.OVERDUE)
        self.assertEqual(case.overall_sla_status, SLAStatus.OVERDUE)

    def test_a_running_at_risk_stage_makes_the_case_at_risk(self):
        case = self._case()
        self._stage(case, 1, StageStatus.IN_PROGRESS, SLAStatus.AT_RISK)
        self.assertEqual(case.overall_sla_status, SLAStatus.AT_RISK)

    def test_a_running_stage_within_time_is_on_track(self):
        case = self._case()
        self._stage(case, 1, StageStatus.IN_PROGRESS, SLAStatus.ON_TRACK)
        self.assertEqual(case.overall_sla_status, SLAStatus.ON_TRACK)

    def test_the_worst_running_stage_wins(self):
        case = self._case()
        self._stage(case, 1, StageStatus.IN_PROGRESS, SLAStatus.ON_TRACK)
        self._stage(case, 2, StageStatus.IN_PROGRESS, SLAStatus.AT_RISK)
        self._stage(case, 3, StageStatus.IN_PROGRESS, SLAStatus.OVERDUE)
        self.assertEqual(case.overall_sla_status, SLAStatus.OVERDUE)

    def test_stages_that_are_not_running_are_ignored(self):
        case = self._case()
        self._stage(case, 1, StageStatus.COMPLETED, SLAStatus.OVERDUE)
        self._stage(case, 2, StageStatus.IN_PROGRESS, SLAStatus.ON_TRACK)
        self._stage(case, 3, StageStatus.PENDING, SLAStatus.OVERDUE)
        self.assertEqual(case.overall_sla_status, SLAStatus.ON_TRACK)

    # ── no stage is running ─────────────────────────────────────────────────

    def test_a_closed_case_is_completed_not_on_track(self):
        case = self._case(status=CaseStatus.CLOSED)
        self._stage(case, 1, StageStatus.COMPLETED, SLAStatus.COMPLETED)
        self.assertEqual(case.overall_sla_status, SLAStatus.COMPLETED)

    def test_an_archived_case_is_completed(self):
        case = self._case(status=CaseStatus.ARCHIVED)
        self.assertEqual(case.overall_sla_status, SLAStatus.COMPLETED)

    def test_closing_a_case_settles_it_even_with_a_stage_left_overdue(self):
        """Closing ends the race; a stage nobody completed does not reopen it."""
        case = self._case(status=CaseStatus.CLOSED)
        self._stage(case, 1, StageStatus.IN_PROGRESS, SLAStatus.OVERDUE)
        self.assertEqual(case.overall_sla_status, SLAStatus.COMPLETED)

    def test_a_case_on_hold_has_no_active_stage(self):
        case = self._case(status=CaseStatus.ON_HOLD)
        self._stage(case, 1, StageStatus.PENDING, SLAStatus.ON_TRACK)
        self.assertEqual(case.overall_sla_status, NO_ACTIVE_STAGE)

    def test_an_active_case_that_has_not_started_has_no_active_stage(self):
        case = self._case()
        self._stage(case, 1, StageStatus.PENDING, SLAStatus.ON_TRACK)
        self._stage(case, 2, StageStatus.PENDING, SLAStatus.ON_TRACK)
        self.assertEqual(case.overall_sla_status, NO_ACTIVE_STAGE)

    def test_an_active_case_between_stages_has_no_active_stage(self):
        case = self._case()
        self._stage(case, 1, StageStatus.COMPLETED, SLAStatus.COMPLETED)
        self._stage(case, 2, StageStatus.PENDING, SLAStatus.ON_TRACK)
        self.assertEqual(case.overall_sla_status, NO_ACTIVE_STAGE)

    def test_a_case_with_no_stages_at_all_has_no_active_stage(self):
        self.assertEqual(self._case().overall_sla_status, NO_ACTIVE_STAGE)

    # ── the regression ──────────────────────────────────────────────────────

    def test_no_dormant_case_is_ever_reported_on_track(self):
        """
        The compliance report counts 'on_track' as compliant. Nothing without a
        stage running may answer 'on_track', or the rate overstates compliance.
        """
        dormant = [
            self._case(status=CaseStatus.CLOSED),
            self._case(status=CaseStatus.ARCHIVED),
            self._case(status=CaseStatus.ON_HOLD),
            self._case(),  # active, no stages started
        ]
        for case in dormant:
            with self.subTest(status=case.status):
                self.assertNotEqual(case.overall_sla_status, SLAStatus.ON_TRACK)


class LitigationSummaryTests(TestCase):
    """
    What the Litigation & Costs report reads. The page used to read
    `litigation_records`, which CaseListSerializer never sent, so "With
    Litigation" counted zero however many matters were on file.
    """

    def setUp(self):
        self.case = Case.objects.create(
            case_family=CaseFamily.GRIEVANCE,
            status=CaseStatus.CLOSED,
            subject_name='Test Subject',
            date_received=date(2026, 1, 1),
        )

    def _record(self, estimated=None, actual=None):
        return LitigationRecord.objects.create(
            case=self.case,
            description='Judicial review.',
            date_initiated=date(2026, 2, 1),
            estimated_cost=estimated,
            actual_cost=actual,
        )

    def _summary(self):
        return CaseListSerializer(self.case).data['litigation']

    def test_a_case_with_no_litigation_counts_none_and_costs_nothing(self):
        self.assertEqual(
            self._summary(),
            {'count': 0, 'estimated_cost': None, 'actual_cost': None},
        )

    def test_the_serializer_reports_the_recorded_costs(self):
        self._record(estimated=Decimal('450000.00'), actual=Decimal('612500.00'))
        summary = self._summary()
        self.assertEqual(summary['count'], 1)
        self.assertEqual(Decimal(summary['estimated_cost']), Decimal('450000.00'))
        self.assertEqual(Decimal(summary['actual_cost']), Decimal('612500.00'))

    def test_costs_are_summed_across_several_matters(self):
        self._record(estimated=Decimal('100000.00'), actual=Decimal('90000.00'))
        self._record(estimated=Decimal('50000.00'), actual=Decimal('75000.00'))
        summary = self._summary()
        self.assertEqual(summary['count'], 2)
        self.assertEqual(Decimal(summary['estimated_cost']), Decimal('150000.00'))
        self.assertEqual(Decimal(summary['actual_cost']), Decimal('165000.00'))

    def test_an_unrecorded_cost_stays_unknown_rather_than_becoming_zero(self):
        """A missing actual cost means nobody has entered it, not that it was free."""
        self._record(estimated=Decimal('180000.00'), actual=None)
        summary = self._summary()
        self.assertEqual(Decimal(summary['estimated_cost']), Decimal('180000.00'))
        self.assertIsNone(summary['actual_cost'])

    def test_a_recorded_cost_of_zero_is_not_mistaken_for_unknown(self):
        self._record(estimated=Decimal('0.00'), actual=Decimal('0.00'))
        summary = self._summary()
        self.assertEqual(Decimal(summary['estimated_cost']), Decimal('0.00'))
        self.assertEqual(Decimal(summary['actual_cost']), Decimal('0.00'))

    def test_matters_with_a_cost_are_summed_past_those_without(self):
        self._record(estimated=Decimal('200000.00'), actual=None)
        self._record(estimated=None, actual=Decimal('95000.00'))
        summary = self._summary()
        self.assertEqual(summary['count'], 2)
        self.assertEqual(Decimal(summary['estimated_cost']), Decimal('200000.00'))
        self.assertEqual(Decimal(summary['actual_cost']), Decimal('95000.00'))


class DecisionOutcomeTests(TestCase):
    """The report's Decision column read `decision_summary`, which exists on
    neither the model nor the serializer, so it was always a dash."""

    def setUp(self):
        self.case = Case.objects.create(
            case_family=CaseFamily.EMPLOYEE_DISCIPLINARY,
            status=CaseStatus.CLOSED,
            subject_name='Test Subject',
            date_received=date(2026, 1, 1),
        )

    def _decide(self, outcome, decided_at):
        return Decision.objects.create(
            case=self.case,
            decided_by_role='secretary_opsc',
            decided_by_name='Grace Moli',
            outcome=outcome,
            decided_at=decided_at,
            narrative='Determination recorded.',
        )

    def _serialized_outcome(self):
        return CaseListSerializer(self.case).data['decision_outcome']

    def test_a_case_with_no_decision_reports_none(self):
        self.assertIsNone(self._serialized_outcome())

    def test_the_outcome_is_the_human_label_not_the_code(self):
        self._decide(DecisionOutcome.TERMINATE, date(2026, 6, 1))
        self.assertEqual(self._serialized_outcome(), 'Terminated / Dismissed')

    def test_the_most_recent_decision_wins(self):
        self._decide(DecisionOutcome.WARN, date(2026, 3, 1))
        self._decide(DecisionOutcome.REINSTATE, date(2026, 9, 1))
        self.assertEqual(self._serialized_outcome(), 'Reinstated')
