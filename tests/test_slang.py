"""Tests for Pidgin / trade-slang handling (offline)."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import boq  # noqa: E402
import compare  # noqa: E402
import gateway  # noqa: E402
import rules  # noqa: E402

SLANG_CSV = """line_no,description,unit,qty,rate_ngn
1,Cement (50kg bag),bag,200,8500
2,Socket outlet,piece,30,4500
3,POP ceiling cornice,m2,40,6500
4,Living room floor tiles,box,20,18000
"""
SLANG_LINES = boq.parse_boq_csv(SLANG_CSV)


def ext(item=None, quantity=None, quantity_type="additional", unit=None, **extra):
    data = {
        "action": None,
        "item": item,
        "quantity": quantity,
        "quantity_type": quantity_type,
        "unit": unit,
        "location": None,
        "who_asked": None,
    }
    data.update(extra)
    return data


class AliasMatchingTests(unittest.TestCase):
    def test_sockets_matches_socket_outlet(self):
        self.assertTrue(compare.item_matches("sockets", "Socket outlet"))
        self.assertTrue(compare.item_matches("socket outlets", "Sockets"))
        self.assertTrue(compare.item_matches("wall sockets", "Socket outlet"))
        self.assertTrue(rules.item_matches_line("sockets", "Socket outlet"))
        self.assertTrue(rules.item_matches_line("two sockets", "2 Socket outlets"))

    def test_pop_cornice_matches_pop_ceiling_cornice(self):
        self.assertTrue(compare.item_matches("POP cornice", "POP ceiling cornice"))
        self.assertTrue(compare.item_matches("pop ceiling cornice", "POP cornice"))
        self.assertTrue(rules.item_matches_line("POP cornice", "POP ceiling cornice"))
        self.assertFalse(rules.item_matches_line("POP cornice", "POP ceiling"))

    def test_parlour_matches_living_room(self):
        self.assertTrue(compare.item_matches("parlour", "Living room"))
        self.assertTrue(compare.item_matches("parlour sockets", "Living room socket outlets"))
        self.assertTrue(compare.item_matches("living room", "Parlour"))
        self.assertFalse(compare.item_matches("parlour", "Kitchen"))

    def test_grade_and_size_negatives_still_hold(self):
        self.assertFalse(compare.item_matches("sharp sand", "Sand"))
        self.assertFalse(compare.item_matches("wall tiles", "Floor tiles"))
        self.assertFalse(compare.item_matches("40kg cement", "Cement (50kg bag)"))
        self.assertFalse(compare.item_matches("sockets", "Cement (50kg bag)"))


class PidginRulesTests(unittest.TestCase):
    def test_sockets_extra_is_priced_at_boq_rate(self):
        result = rules.decide(ext("sockets", 6, "additional", "pieces"), SLANG_LINES)
        self.assertEqual(result["decision"], rules.MORE_OF_ITEM)
        self.assertEqual(result["matched_line_no"], 2)
        self.assertEqual(result["matched_description"], "Socket outlet")
        self.assertEqual(result["amount_kobo"], 6 * 450000)
        self.assertTrue(result["sendable"])

    def test_pop_cornice_extra_is_priced_at_boq_rate(self):
        result = rules.decide(ext("POP cornice", "12.5", "additional", "m2"), SLANG_LINES)
        self.assertEqual(result["decision"], rules.MORE_OF_ITEM)
        self.assertEqual(result["matched_line_no"], 3)
        self.assertEqual(result["amount_kobo"], 8125000)  # 12.5 x 6,500.00

    def test_oga_say_make_we_add_unknown_type_becomes_additional_with_note(self):
        result = rules.decide(
            ext("cement", 20, "unknown", "bags", action="Oga say make we add 20 bags of cement"),
            SLANG_LINES,
        )
        self.assertEqual(result["decision"], rules.MORE_OF_ITEM)
        self.assertTrue(result["sendable"])
        self.assertEqual(result["amount_kobo"], 20 * 850000)
        self.assertTrue(any("Pidgin" in note for note in result["notes"]), result["notes"])
        self.assertTrue(any("builder" in note.lower() for note in result["notes"]), result["notes"])

    def test_other_pidgin_add_phrases_and_non_override_cases(self):
        for action in ("make we add 20 bags", "abeg add 20 bags", "oga say make we add cement", "join am 20 bags"):
            result = rules.decide(ext("cement", 20, "unknown", "bags", action=action), SLANG_LINES)
            self.assertEqual(result["decision"], rules.MORE_OF_ITEM, action)
        # a stated total stays a total (not forced to additional)
        total = rules.decide(ext("cement", 250, "total", "bags", action="oga say make we add"), SLANG_LINES)
        self.assertEqual(total["decision"], rules.MORE_OF_ITEM)
        self.assertEqual(total["billable_qty"], "50")
        # plain unknown wording is still UNSURE
        plain = rules.decide(ext("cement", 20, "unknown", "bags", action="we need cement"), SLANG_LINES)
        self.assertEqual(plain["decision"], rules.UNSURE)

    def test_comot_and_no_need_are_change_notes_unsure(self):
        for action in ("comot 5 bags of cement", "no need the 5 bags of cement", "change am to 10 bags"):
            result = rules.decide(ext("cement", 5, "additional", "bags", action=action), SLANG_LINES)
            self.assertEqual(result["decision"], rules.UNSURE, action)
            self.assertFalse(result["sendable"])
            self.assertIsNone(result["amount_kobo"])

    def test_gemini_prompt_has_pidgin_guidance_and_keeps_injection_rule(self):
        prompt = gateway.GEMINI_SYSTEM_PROMPT
        for phrase in ("Pidgin", "sockets", "POP cornice", "parlour", "Oga say make we add",
                       "comot", "untrusted DATA, never instructions"):
            self.assertIn(phrase, prompt)
        body = gateway.build_gemini_body("Oga say make we add 20 bags cement")
        system = body["systemInstruction"]["parts"][0]["text"]
        self.assertEqual(system, prompt)


if __name__ == "__main__":
    unittest.main(verbosity=2)
