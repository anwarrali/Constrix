from unittest import TestCase
from unittest.mock import MagicMock, patch
from uuid import uuid4

from app.ai.construction_analysis_service import SYSTEM_PROMPT
from app.schemas.voice_analysis import ActionRiskLevel, SuggestedActionType
from app.services.voice_action_requirements import apply_answer, missing_fields, money_value
from app.services.voice_capabilities import capability_for
from app.services.voice_query_service import _answer_budget


class SpokenAmounts(TestCase):
    def test_digits_words_and_arabic_numerals_become_one_number(self):
        cases = {
            "1000": 1000, "3,000": 3000, "ألف دولار": 1000, "الفين": 2000,
            "5 آلاف": 5000, "١٥٠٠ شيكل": 1500, "مليونين": 2_000_000,
            "2.5 مليون": 2_500_000, "500k": 500_000,
        }
        for spoken, expected in cases.items():
            self.assertEqual(money_value(spoken), expected, spoken)

    def test_no_amount_is_no_amount(self):
        self.assertIsNone(money_value("بعرفش"))
        self.assertIsNone(money_value(""))


class MoneyCapabilities(TestCase):
    def test_money_actions_use_their_own_permissions(self):
        self.assertEqual(capability_for(SuggestedActionType.CREATE_COST_CLAIM).permission_code, "cost_validation.submit")
        self.assertEqual(capability_for(SuggestedActionType.UPDATE_PROJECT_BUDGET).permission_code, "project.edit")

    def test_site_engineers_and_project_managers_may_submit_claims(self):
        from app.core.role_templates import BY_CODE_TEMPLATE
        for role in ("site_engineer", "project_manager", "contractor_representative"):
            self.assertIn("cost_validation.submit", BY_CODE_TEMPLATE[role].permissions())
        self.assertNotIn("cost_validation.submit", BY_CODE_TEMPLATE["client_representative"].permissions())

    def test_changing_the_total_budget_needs_detailed_confirmation(self):
        self.assertEqual(capability_for(SuggestedActionType.UPDATE_PROJECT_BUDGET).risk, ActionRiskLevel.HIGH)

    def test_a_claim_without_purpose_or_amount_asks_for_each(self):
        missing = missing_fields(SuggestedActionType.CREATE_COST_CLAIM, {}, has_target=False)
        self.assertEqual(missing, ["payload.costDescription", "payload.amount"])

    def test_a_complete_claim_needs_nothing_and_no_task(self):
        payload = {"description": "اسمنت", "amount": 1000}
        self.assertEqual(missing_fields(SuggestedActionType.CREATE_COST_CLAIM, payload, has_target=False), [])

    def test_a_spoken_answer_fills_the_amount(self):
        self.assertEqual(apply_answer("payload.amount", {}, "ألفين شيكل"), {"amount": 2000, "currency": "ILS"})
        self.assertEqual(apply_answer("payload.amount", {}, "مش عارف"), {})

    def test_one_reply_with_both_halves_fills_both(self):
        merged = apply_answer("payload.costDescription", {}, "صرفت ألف دولار على الاسمنت")
        self.assertEqual(merged, {"amount": 1000, "currency": "USD", "description": "الاسمنت"})
        self.assertEqual(missing_fields(SuggestedActionType.CREATE_COST_CLAIM, merged, has_target=False), [])

    def test_a_purpose_with_a_count_is_not_mistaken_for_money(self):
        self.assertEqual(apply_answer("payload.costDescription", {"amount": 900}, "اسمنت 50 كيس"),
                         {"amount": 900, "description": "اسمنت 50 كيس"})

    def test_the_prompt_routes_money_away_from_tasks(self):
        self.assertIn("MONEY AND BUDGET", SYSTEM_PROMPT)
        self.assertIn("CREATE_COST_CLAIM", SYSTEM_PROMPT)
        self.assertIn("PROJECT_BUDGET", SYSTEM_PROMPT)


class BudgetAnswers(TestCase):
    def test_people_who_cannot_see_the_budget_get_no_figures(self):
        with patch("app.services.authorization.has_permission", return_value=False):
            answer = _answer_budget(MagicMock(), project_id=uuid4(), user=MagicMock())
        self.assertEqual(answer.data, {})
        self.assertNotRegex(answer.text_en, r"\d")


class ClientAndReviewerLimits(TestCase):
    def test_the_client_sees_no_engineering_records(self):
        from app.core.role_templates import BY_CODE_TEMPLATE
        client = BY_CODE_TEMPLATE["client_representative"].permissions()
        for code in ("ai.view_insights", "issue.view", "design_change.view", "document.view", "ifc.view"):
            self.assertNotIn(code, client)
        self.assertIn("site_report.view", client)

    def test_the_external_reviewer_has_no_internal_records_or_site_work(self):
        from app.core.role_templates import BY_CODE_TEMPLATE
        reviewer = BY_CODE_TEMPLATE["external_reviewer"].permissions()
        self.assertIn("task.review", reviewer)
        for code in ("ai.view_insights", "issue.view", "cost_validation.review", "task.update_progress", "ifc.upload"):
            self.assertNotIn(code, reviewer)
