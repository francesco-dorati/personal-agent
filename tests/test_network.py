"""Opportunities and Direction: the invented bundles, read the way the pages do."""
import datetime as dt
import unittest

from personal_agent_app import direction_data as dd, network_data as nd, page_text, sample

TODAY = dt.date(2026, 12, 27)


class Opportunities(unittest.TestCase):
    def setUp(self):
        self.b = sample.network_bundle(TODAY)
        self.opps = nd.opportunities(self.b, TODAY)
        self.one = {o["name"]: o for o in self.opps}

    def test_your_day_comes_before_the_deadline(self):
        o = self.one["MPhil Design Engineering - Northbridge"]
        self.assertEqual((o["date"], o["yours"], o["left"], o["tasks"]), ("2027-01-12", True, 2, 3))
        self.assertFalse(self.one["PhD Soft Robotics - Lakeside"]["yours"])

    def test_next_30_days(self):
        top = nd.ahead(self.b, TODAY)
        self.assertEqual([x["title"] for x in top["items"]], ["Thank Mia for the introduction", "Ask the referees", "Write the statement",
                                                              "Send MPhil Design Engineering - Northbridge"])
        self.assertTrue(top["items"][0]["late"])
        self.assertEqual([o["name"] for o in top["missed"]], ["Graduate programme - Fernway"])
        self.assertEqual([o["name"] for o in top["undated"]], ["PhD Soft Robotics - Lakeside"])

    def test_a_task_for_something_closed_stays_out(self):
        self.b["rows"]["Commitments"] = [{"title": "Reply", "properties": {"Status": "OPEN", "Opportunities": ["Internship 1"]}}]
        self.assertEqual([x["kind"] for x in nd.ahead(self.b, TODAY)["items"]], ["send"])

    def test_a_task_without_a_date_waits_until_its_application_is_near(self):
        for opp, shown in (("PhD Soft Robotics - Lakeside", False), ("MPhil Design Engineering - Northbridge", True)):
            self.b["rows"]["Commitments"] = [{"title": "Get the CV ready", "properties": {"Status": "OPEN", "Opportunities": [opp]}}]
            self.assertEqual("Get the CV ready" in [x["title"] for x in nd.ahead(self.b, TODAY)["items"]], shown)

    def test_stages_and_what_came_back(self):
        self.assertEqual([g["key"] for g in nd.groups(self.opps)], ["interview", "to-apply", "watching"])
        past = nd.past(self.opps)
        self.assertEqual((past["sent"], past["answers"], past["offers"]), (6, 2, 0))
        self.assertEqual(past["ways"][0]["label"], "Website")

    def test_people_and_organizations(self):
        groups = {g["key"]: [p["name"] for p in g["people"]] for g in nd.people(self.b, TODAY)}
        self.assertEqual(groups, {"write": ["Mia Novak"], "help": ["Sam Lee"], "others": ["Prof. Leoni"]})
        self.assertEqual(nd.organizations(self.b, TODAY)[0]["key"], "open")

    def test_changes(self):
        self.assertEqual(nd.move("x", "applied", "", TODAY)["properties"], {"Status": "APPLIED", "Applied On": "2026-12-27"})
        self.assertEqual(nd.move("x", "REJECTED", "", TODAY)["properties"], {"Status": "REJECTED"})
        o = self.one["PhD Soft Robotics - Lakeside"]
        self.assertEqual(len(nd.checklist(o, ["Ask the referees by Friday"])), 3)
        new = nd.add({"name": " A ", "org": "New place", "deadline": ""}, ["Fernway"])
        self.assertEqual([c["database"] for c in new], ["Organizations", "Opportunities"])
        self.assertNotIn("Deadline", new[1]["properties"])
        self.assertEqual(len(nd.add({"name": "A", "org": "fernway"}, ["Fernway"])), 1)

    def test_a_half_typed_date_is_not_saved(self):
        self.assertEqual([nd.typed(*x) for x in (("0002-01-05", False), ("2027-01-05", False), ("", False), ("", True))],
                         [False, True, False, True])

    def test_nothing_there(self):
        for b in (None, {}, {"rows": {}}):
            self.assertEqual((nd.opportunities(b, TODAY), nd.people(b, TODAY), nd.ahead(b, TODAY)["items"]), ([], [], []))
            self.assertEqual(dd.decisions(b, [], TODAY), {"open": [], "decided": [], "loops": []})
            dd.paths(b, [], TODAY)


class Pages(unittest.TestCase):
    def test_what_a_page_says(self):
        page = page_text.read(sample.network_texts()["sample-opp-1"]["text"])
        self.assertEqual([f["label"] for f in page["facts"]], ["Topic", "Tuition Fees"])
        self.assertEqual((page["done"], page["total"]), (2, 5))
        self.assertEqual([c["title"] for c in page["checks"]], ["Requirements", "Documents"])
        self.assertEqual(page["sections"][0]["title"], "Why")

    def test_text_that_was_only_pasted(self):
        long = "A sentence about how the committee reads what you send. " * 9
        page = page_text.read(f"Materials (PDF):\na. Transcripts\nb. A letter\n\nSelection Stage\n{long}\nGroups\nA. Theory of things\n{long}")
        self.assertEqual([s["title"] for s in page["sections"]], ["Materials (PDF)", "Selection Stage", "A. Theory of things"])
        self.assertTrue(page["sections"][1]["long"])
        self.assertIn("a. Transcripts\n\nb. A letter", page["sections"][0]["text"])
        self.assertEqual(page_text.read("")["sections"], [])
        self.assertEqual(page_text.read("S$2, then S$3 at A*B")["sections"][0]["text"], "S\\$2, then S\\$3 at A\\*B")

    def test_links(self):
        page = page_text.read(sample.network_texts()["sample-opp-1"]["text"])
        self.assertEqual([x["label"] for x in page["links"]], ["Requirements", "Research plan", "who they are"])
        plan = page["checks"][1]["items"][1]
        self.assertEqual((plan["text"], plan["url"], plan["exact"]), ("Research plan", "https://example.org/tips", "Research plan tips"))
        self.assertIn("[who they are](https://example.org/people)", page["sections"][0]["text"])
        self.assertNotIn("https", page["sections"][0]["start"])
        page = page_text.read("IELTS [[tips](https://b.org/t)]\n\nSee https://d.org/x.\n[link: https://e.org/y]")
        self.assertEqual([(x["label"], x["url"]) for x in page["links"]],
                         [("IELTS", "https://b.org/t"), ("See", "https://d.org/x"), ("e.org", "https://e.org/y")])

    def test_modify_only_what_changed(self):
        o = next(x for x in nd.opportunities(sample.network_bundle(TODAY), TODAY) if x["name"].startswith("MPhil Design"))
        known = {"org": ["Northbridge University"], "place": ["Norway", "Italy"], "people": ["Sam Lee"]}
        same = nd.form(o)
        self.assertEqual(nd.edit(o, same, known), ([], ""))
        changes, wrong = nd.edit(o, {**same, "place": "italy", "people": "sam lee", "fit": "", "link": "x.org",
                                     "org": "Northbridge University, New Lab"}, known)
        self.assertEqual(wrong, "")
        self.assertEqual(changes[0]["properties"]["Name"], "New Lab")
        self.assertEqual(changes[1]["properties"], {"Country": ["Italy"], "People": ["Sam Lee"], "Fit": None, "Link": "https://x.org",
                                                    "Organizations": ["Northbridge University", "$1"]})
        for bad in ({"name": " "}, {"place": "Atlantis"}, {"people": "Nobody"}, {"deadline": "0002-01-01"}):
            self.assertTrue(nd.edit(o, {**same, **bad}, known)[1], bad)

    def test_the_card(self):
        o = nd.opportunities(sample.network_bundle(TODAY), TODAY, sample.network_texts())
        o = next(x for x in o if x["name"].startswith("MPhil Design"))
        self.assertEqual((o["short"], o["ready"], o["needed"]), ("MPhil Design Engineering", 2, 5))
        self.assertEqual(o["missing_items"], ["English certificate", "Research plan", "Two referees"])

    def test_the_name_without_its_place(self):
        self.assertEqual(nd.split_name("HKX - MPhil AI", ["HKX (Some University)"]), "MPhil AI")
        self.assertEqual(nd.split_name("PhD - School of Things, HKX", ["HKX"]), "PhD")
        self.assertEqual(nd.split_name("Summer programme", ["HKX"]), "Summer programme")


class Direction(unittest.TestCase):
    def setUp(self):
        self.b = sample.direction_bundle(TODAY)
        self.opps = nd.opportunities(sample.network_bundle(TODAY), TODAY)

    def test_decisions(self):
        q = dd.decisions(self.b, self.opps, TODAY)
        self.assertEqual([x["name"] for x in q["open"]], ["Study more or start working", "Which city to live in"])
        self.assertEqual(q["open"][0]["options"], ["An MPhil abroad", "A job", "A year off"])
        self.assertEqual(q["open"][0]["opps"], ["MPhil Design Engineering - Northbridge"])
        self.assertEqual(q["loops"], [["Study more or start working", "Which city to live in"]])
        self.assertEqual(q["decided"][0]["answer"], "Soft grippers")

    def test_only_real_loops(self):
        self.assertEqual(dd.loops({"a": ["b"], "b": ["c"], "c": []}), [])
        self.assertEqual(dd.loops({"a": ["b"], "b": ["c"], "c": ["a"], "d": ["a"]}), [["a", "b", "c"]])

    def test_goals_that_need_a_look(self):
        g = dd.goals(self.b, TODAY)
        self.assertEqual([[x["name"] for x in g[k]] for k in ("attention", "fine", "later")],
                         [["Finish the thesis"], ["Spanish B2"], ["Sailing licence"]])
        self.assertTrue(g["attention"][0]["late"])

    def test_the_line_of_time(self):
        p = dd.paths(self.b, self.opps, TODAY)
        self.assertEqual([x["title"] for x in p["now"]], ["Internship", "Master's degree"])
        self.assertEqual(p["next"][0]["title"], "MPhil")
        self.assertEqual(p["next"][-1]["width"], "0%")
        for x in p["now"] + p["next"]:
            self.assertLessEqual(float(x["left"][:-1]) + float(x["width"][:-1]), 100.01)


if __name__ == "__main__":
    unittest.main()
