"""Reference letters: how many each application needs, who you chose, what's still to find."""
import unittest

from personal_agent_app import letters_data as ld, network_data as nd, sample


class Needed(unittest.TestCase):
    def test_what_pages_say(self):
        for text, n, academic, optional in (("- [ ] 2 referees", 2, 0, False), ("2 academic referees, at least 1 university staff", 2, 2, False),
                                            ("Reviewed as they arrive, 2-5 referees (at least 2 academic)", 2, 2, False), ("Two referees", 2, 0, False),
                                            ("Opens 7 Jan, closes 5 Feb. Up to 2 letters, optional", 2, 0, True), ("3 reference letters", 3, 0, False),
                                            ("- [ ] 2 referees (university email)", 2, 0, False), ("Rolling, IELTS 6.5", 0, 0, False)):
            got = ld.needed(text)
            self.assertEqual((got["n"], got["academic"], got["optional"]), (n, academic, optional), text)
        self.assertEqual((ld.needed("- [ ] 2 referees", "2 academic referees")["academic"], ld.needed("No referees")["known"], ld.needed("")["known"]), (2, True, False))


class Letters(unittest.TestCase):
    def setUp(self):
        self.b, self.texts = sample.network_bundle(), sample.network_texts()

    def build(self):
        return ld.build(self.b, nd.opportunities(self.b, texts=self.texts), self.texts)

    def person(self, name):
        return next(r for r in self.b["rows"]["People"] if r["title"] == name)

    def test_who_and_what(self):
        found = self.build()
        self.assertEqual([(p["name"], p["state"], p["chosen"]) for p in found["people"]], [("Prof. Leoni", "AGREED", 1), ("Sam Lee", "TO-ASK", 0)])
        one = next(o for o in found["needs"] if o["name"].startswith("MPhil Design"))
        self.assertEqual((one["n"], one["missing"], one["say"], one["letters"][0]["label"]), (2, 1, "1 to find", "requested"))
        self.assertNotIn("Graduate programme - Fernway", [o["name"] for o in found["needs"]])

    def test_who_to_ask_first(self):
        def shown():
            return [(p["name"], p["heading"]) for p in self.build()["people"]]
        self.assertEqual(shown(), [("Prof. Leoni", "Ask first"), ("Sam Lee", "As backup")])
        self.person("Mia Novak")["properties"]["Referee"] = "AGREED"
        self.assertEqual(shown()[-1], ("Mia Novak", "Not decided"))
        self.person("Prof. Leoni")["properties"]["Referee"] = "DECLINED"            # a no goes last, whatever the rank
        self.assertEqual(shown(), [("Sam Lee", "As backup"), ("Mia Novak", "Not decided"), ("Prof. Leoni", "Said no")])
        for name in ("Sam Lee", "Prof. Leoni"):
            self.person(name)["properties"].pop("Referee Rank")
        self.assertEqual(({h for _, h in shown()}, self.build()["can_rank"]), ({""}, False))

    def test_a_no_counts_for_nothing(self):
        self.person("Prof. Leoni")["properties"]["Referee"] = "DECLINED"
        one = next(o for o in self.build()["needs"] if o["name"].startswith("MPhil Design"))
        self.assertEqual((one["missing"], one["letters"][0]["label"]), (2, "said no"))

    def test_a_professor_is_a_professor(self):
        opp = next(r for r in self.b["rows"]["Opportunities"] if r["title"].startswith("MPhil Design"))
        opp["properties"]["Notes"] = "2 academic referees"
        found = self.build()
        one = next(o for o in found["needs"] if o["id"] == opp["page_id"])
        self.assertEqual((one["missing_academic"], one["say"]), (1, "1 academic to find"))
        sam = next(p for p in found["people"] if p["name"] == "Sam Lee")
        self.assertNotIn(one["id"], [o["id"] for o in ld.could_use(found, sam)])

    def test_optional_isnt_none(self):
        opp = next(r for r in self.b["rows"]["Opportunities"] if r["title"].startswith("PhD Soft"))
        for note, say in (("No referees", "None needed"), ("Referees optional but encouraged", "Optional")):
            opp["properties"]["Notes"], self.texts[opp["page_id"]] = note, {"edited": "", "text": "- No referees: write NA"}
            self.assertEqual(next(o for o in self.build()["needs"] if o["id"] == opp["page_id"])["say"], say)

    def test_choosing(self):
        found = self.build()
        sam = next(p for p in found["people"] if p["name"] == "Sam Lee")
        made = ld.choose(found, sam, ld.could_use(found, sam))
        self.assertEqual(made[0]["properties"]["Name"], "Sam Lee for MPhil Design Engineering - Northbridge")
        self.b["rows"]["Reference Letters"][0]["properties"]["Status"] = "DROPPED"       # taken off, then chosen again: the same row
        found = self.build()
        leoni = next(p for p in found["people"] if p["name"] == "Prof. Leoni")
        one = next(o for o in found["needs"] if o["name"].startswith("MPhil Design"))
        self.assertEqual(ld.choose(found, leoni, [one])[0]["operation"], "UPDATE")

    def test_someone_new(self):
        found = self.build()
        self.assertEqual(ld.new_referee(found, "mia novak", True)["operation"], "UPDATE")
        self.assertEqual(ld.new_referee(found, " Ada  Moss ", True)["properties"], {"Name": "Ada Moss", "Referee": "TO-ASK", "Relationship": "Academic"})
        self.assertIsNone(ld.new_referee(found, " ", True))


if __name__ == "__main__":
    unittest.main()
