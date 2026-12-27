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

    def test_a_task_for_many_applications_is_general(self):
        names = [o["name"] for o in self.opps if o["stage"]]
        self.b["rows"]["Commitments"] = [{"title": "Take the English test", "properties": {"Status": "OPEN", "Opportunities": names}}]
        task = next(x for x in nd.ahead(self.b, TODAY)["items"] if x["kind"] == "task")
        self.assertEqual(task["about"], f"{len(names)} applications")
        self.assertEqual(nd.new_task("x", opp=["a", "b"])["properties"]["Opportunities"], ["a", "b"])
        self.assertEqual(nd.new_task("x", opp="a")["properties"]["Opportunities"], ["a"])
        self.assertNotIn("Opportunities", nd.new_task("x", person="p")["properties"])

    def test_stages_and_what_came_back(self):
        self.assertEqual([g["key"] for g in nd.groups(self.opps)], ["interview", "to-apply-first", "to-apply-second", "watching"])
        plain = [{**o, "priority": ""} for o in self.opps]
        self.assertEqual([g["key"] for g in nd.groups(plain)], ["interview", "to-apply", "watching"])
        mixed = [{**o, "priority": "" if o["priority"] == "SECOND" else o["priority"]} for o in self.opps]
        self.assertEqual([g["title"] for g in nd.groups(mixed)][1:3], ["Apply first", "To apply, no priority yet"])
        past = nd.past(self.opps)
        self.assertEqual((past["sent"], past["answers"], past["offers"]), (6, 2, 0))
        self.assertEqual(past["ways"][0]["label"], "Website")

    def test_a_name_without_its_kind(self):
        for name, kind, left in (("MPhil CSE", "MPhil", "CSE"), ("PhD (Jan 2028 intake)", "PhD", ""), ("PhD Robotics (Jan 2028 intake)", "PhD", "Robotics"), ("PhD", "PhD", ""),
                                 ("PhD / research master", "PhD", "Research master"), ("Research assistant", "Research", "Research assistant"),
                                 ("Big PhD (Jan intake)", "PhD", "Big (Jan intake)")):
            self.assertEqual(nd.detail(name, kind), left)

    def test_the_intakes_a_page_names(self):
        text = "## Dates\n- Aug 2027 intake: 15 Jan 2027\n- Jan 2028 intake: about 1 Aug 2027 (not published yet)"
        self.assertEqual({k: v["date"] for k, v in page_text.intakes(text).items()}, {"2027-09": "2027-01-15", "2028-01": "2027-08-01"})
        text = "## Dates\n- Round 2: 12 Jan 2027\n- Start: 1 Sep 2027\n- Spring 2028: opens Jul 2027, closes Dec 2027"
        self.assertEqual({k: v["date"] for k, v in page_text.intakes(text).items()}, {"2027-09": "", "2028-01": ""})
        self.assertTrue(page_text.intakes("## Dates\n- Aug 2027 intake: closed on 15 Dec")["2027-09"]["closed"])

    def test_one_intake_at_a_time(self):
        def opp(name, start, text):
            row = {"id": name, "page_id": name, "title": name, "last_edited": "", "properties": {
                "Status": "TO-APPLY", "Category": "PHD", "Deadline": {"start": "2027-06-15", "end": None}, "Start Date": {"start": start, "end": None} if start else None}}
            return row, {"edited": "", "text": text}
        today = dt.date(2026, 12, 27)
        made = [opp("both", "2027-08-01", "## Dates\n- Aug 2027 intake: 15 Jan 2027\n- Jan 2028 intake: 1 Aug 2027"),
                opp("spring", "2028-01-01", "## Dates\n- Aug 2027 intake: closed on 15 Dec\n- Jan 2028 intake: 15 Jun 2027"),
                opp("undated spring", "2027-09-01", "## Dates\n- Deadline: 15 Jun 2027\n- Spring 2028: opens Jul 2027"), opp("PhD (Jan 2028 intake)", "", ""), opp("unknown", "", "")]
        opps = nd.opportunities({"rows": {"Opportunities": [r for r, _ in made]}}, today, {r["id"]: t for r, t in made})
        self.assertEqual([(x["label"], x["count"]) for x in nd.intakes(opps)], [("Sep 2027", 2), ("Jan 2028", 4), ("No intake yet", 1)])
        self.assertEqual([(o["name"], o["date"]) for o in nd.for_intake(opps, "2027-09", today)], [("both", "2027-01-15"), ("undated spring", "2027-06-15")])
        self.assertEqual([(o["name"], o["date"]) for o in nd.for_intake(opps, "2028-01", today)],
                         [("PhD (Jan 2028 intake)", "2027-06-15"), ("spring", "2027-06-15"), ("both", "2027-08-01"), ("undated spring", "")])
        self.assertEqual([o["name"] for o in nd.for_intake(opps, "none", today)], ["unknown"])
        self.assertEqual(len(nd.for_intake(opps, "", today)), 5)

    def test_the_window_of_a_task(self):
        new = {"title": "Ask for a letter", "due": "", "importance": "HIGH", "waiting": False, "opps": ["a", "b"], "people": []}
        made, wrong = nd.task_change(new, notes="By email")
        self.assertEqual((wrong, made["operation"], made["body"]), ("", "CREATE", "By email"))
        self.assertEqual(made["properties"], {"Name": "Ask for a letter", "Importance": "HIGH", "Status": "OPEN", "Opportunities": ["a", "b"], "Kind": "TASK"})
        for bad in ({"title": " "}, {"opps": []}, {"due": "0002-01-01"}):
            self.assertTrue(nd.task_change({**new, **bad})[1])
        row = next(r for r in self.b["rows"]["Commitments"] if r["title"] == "Ask the referees")
        old = nd.task_form(self.b, row["page_id"])
        self.assertEqual((old["title"], len(old["opps"]), old["importance"], old["waiting"]), ("Ask the referees", 1, "NORMAL", False))
        self.assertEqual(nd.task_change(old, old, "x"), (None, ""))
        self.assertEqual(nd.task_change({**old, "waiting": True, "due": ""}, old, "x")[0]["properties"], {"Due": None, "Status": "WAITING"})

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
    TEXT = sample.network_texts()["sample-opp-1"]["text"]

    def by(self, text):
        return {x["title"]: x for x in page_text.sections(text)}

    def test_a_page_in_order(self):
        text = page_text.organize(self.TEXT)
        self.assertFalse(page_text.tidy(self.TEXT))
        self.assertTrue(page_text.tidy(text) and page_text.tidy(""))
        self.assertEqual(page_text.organize(text), text)
        self.assertEqual(list(self.by(text)), ["What it is", "Why", "Dates", "Requirements", "Documents", "People to contact", "Money", "Links"])
        self.assertEqual([r["text"] for r in self.by(text)["Links"]["rows"]], ["Requirements", "Research plan: tips"])
        self.assertEqual((page_text.summary(text)["ready"], page_text.summary(text)["needed"]), (2, 5))       # people don't count

    def test_no_line_is_lost(self):
        long = "A sentence about how the committee reads what you send. " * 9
        for text in (f"Materials (PDF):\na. Transcripts\nb. A letter\n\nSelection Stage\n{long}\nGroups\nA. Theory of things\n{long}",
                     "Just a line\nhttps://a.org/x\n[link: https://e.org/y]", "- [ ] One (if the\nschool can)\n[image]\n## Odd\n- a\n  - b\n## Dates\nMay"):
            out = page_text.organize(text)
            self.assertTrue(page_text.tidy(out))
            for word in text.replace("[link: ", "").replace("]", "").split():
                if word not in ("-", "a.", "b.", "[", "##", "Materials", "Selection", "Stage") and not word.endswith(":"):
                    self.assertIn(word.strip("[]"), out, text)

    def test_prices_are_not_formulas(self):
        self.assertEqual(self.by("## Why\nS$2, then S$3 at A*B")["Why"]["show"], "S\\$2, then S\\$3 at A\\*B")

    def test_changes(self):
        text = page_text.organize(self.TEXT)
        at = {k: x["at"] for k, x in self.by(text).items()}
        def rows(t, title):
            return [r["raw"] for r in self.by(t)[title]["rows"]]
        self.assertEqual(rows(page_text.add_row(text, at["Documents"], "Portfolio"), "Documents")[-1], "Portfolio")
        self.assertEqual(rows(page_text.set_row(text, at["Documents"], 0, "Both transcripts"), "Documents")[0], "Both transcripts")
        self.assertTrue(self.by(page_text.set_row(text, at["Documents"], 0, "x"))["Documents"]["rows"][0]["done"])
        self.assertEqual(len(rows(page_text.set_row(text, at["Documents"], 0, " "), "Documents")), 2)
        self.assertEqual(page_text.summary(page_text.tick(text, at["Documents"], 1, True))["ready"], 3)
        links = page_text.set_row(text, at["Links"], 0, "What they want", "x.org/a b")
        self.assertIn("- [What they want](https://x.org/a%20b)", links)
        self.assertIn("- [The lab](https://lab.org)", page_text.add_row(text, at["Links"], "The lab https://lab.org"))
        self.assertIn("- [lab.org](https://lab.org)", page_text.add_row(text, at["Links"], "https://lab.org"))
        more = page_text.set_section(text, at["Why"], "Why", "New\n## My plan\n- [ ] a")
        self.assertEqual(self.by(more)["Why"]["body"], "New")
        self.assertEqual(self.by(more)["My plan"]["shape"], "todo")
        self.assertNotIn("Why", self.by(page_text.drop_section(text, at["Why"])))
        self.assertIn("Dates", self.by(page_text.add_section(text, "dates")))
        self.assertEqual(page_text.add_section(text, "why"), text)
        self.assertTrue(page_text.tidy(page_text.empty()))

    def test_rounds(self):
        text = """## Dates
- Round 2: 12 Jan 2027 (interview 18 Feb 2027)
- Round 1: 1 Sep 2026 – 6 Oct 2026
- Last round: 31 Mar 2027
- Interview: 1 May 2027
- Start: 1 Sep 2027
- Spring 2028 intake: opens Jul 2027"""
        self.assertEqual([(r["label"], r["date"]) for r in page_text.rounds(text)],
                         [("Round 1", "2026-10-06"), ("Round 2", "2027-01-12"), ("Last round", "2027-03-31")])
        bundle, today = sample.network_bundle(TODAY), TODAY
        near, far = today + dt.timedelta(days=9), today + dt.timedelta(days=70)
        texts = {"sample-opp-2": {"text": f"## Dates\n- Round 2: {near:%d %b %Y}\n- Round 3: {far:%d %b %Y}"}}
        o = next(x for x in nd.opportunities(bundle, today, texts) if x["id"] == "sample-opp-2")
        self.assertEqual((o["round"], o["date"]), ("Round 2", near.isoformat()))
        marks = [m["label"] for x in nd.road(nd.opportunities(bundle, today, texts), today) for m in x["marks"] if m["id"] == o["id"]]
        self.assertEqual(marks, ["Round 2", "Round 3"])
        self.assertIn("Round 2 closes", [x["about"] for x in nd.ahead(bundle, today, texts)["items"]])

    def test_people_in_the_text(self):
        known = [{"name": "Sam", "url": "https://www.notion.so/" + "a" * 32}, {"name": "Sam Lee", "url": "https://www.notion.so/" + "b" * 32}]
        text = page_text.link_names("Ask @sam lee and @Sam, not me@Sam", known)
        self.assertEqual(text, f"Ask [Sam Lee]({known[1]['url']}) and [Sam]({known[0]['url']}), not me@Sam")
        self.assertEqual(page_text.name_links(text, known), "Ask @Sam Lee and @Sam, not me@Sam")
        self.assertEqual(page_text.page_id("https://www.notion.so/me/Sam-Lee-" + "b" * 32 + "?pvs=4"), "b" * 32)
        self.assertEqual(page_text.page_id("https://example.org/" + "b" * 32), "")
        row = next(x for x in nd.sections(sample.network_bundle(TODAY), self.TEXT) if x["key"] == "people")["rows"][0]
        self.assertEqual((row["kind"], row["who"], row["sub"], row["url"], row["label"]),
                         ("person", "sample-per-1", "Researcher · Example Lab", "", "@Sam Lee: knows the group"))

    def test_modify_only_what_changed(self):
        o = next(x for x in nd.opportunities(sample.network_bundle(TODAY), TODAY) if x["name"].startswith("MPhil Design"))
        known = {"org": ["Northbridge University"], "place": ["Norway", "Italy"], "people": ["Sam Lee"]}
        same = nd.form(o)
        self.assertEqual(nd.edit(o, same, known), ([], ""))
        changes, wrong = nd.edit(o, {**same, "place": "italy", "people": "sam lee", "fit": "", "priority": "BACKUP", "link": "x.org",
                                     "org": "Northbridge University, New Lab"}, known)
        self.assertEqual(wrong, "")
        self.assertEqual(changes[0]["properties"]["Name"], "New Lab")
        self.assertEqual(changes[1]["properties"], {"Country": ["Italy"], "People": ["Sam Lee"], "Priority": "BACKUP", "Fit": None, "Link": "https://x.org",
                                                    "Organizations": ["Northbridge University", "$1"]})
        for bad in ({"name": " "}, {"place": "Atlantis"}, {"deadline": "0002-01-01"}):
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
