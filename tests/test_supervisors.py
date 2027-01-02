"""Possible supervisors: who they are, for which applications, and when they become one of your People."""
import datetime as dt
import unittest

from personal_agent_app import network_data as nd, sample, supervisors_data as sd

TODAY = dt.date(2027, 1, 10)


class Supervisors(unittest.TestCase):
    def setUp(self):
        self.b = sample.network_bundle(TODAY)
        self.opps = nd.opportunities(self.b, TODAY)

    def found(self):
        return sd.build(self.b, self.opps, TODAY)

    def one(self, name):
        return next(s for s in self.found() if s["name"] == name)

    def test_order_and_waiting(self):
        self.assertEqual([s["name"] for s in self.found()], ["Prof. Ada Moss", "Tom Reed", "Ines Vidal"])
        ada = self.one("Prof. Ada Moss")
        self.assertEqual((ada["quiet"], ada["wrote"], ada["org_short"], [o["kind"] for o in ada["opps"]]), (True, "11 Dec, 30 days ago", "Northbridge University", ["MPhil"]))
        self.assertEqual((self.one("Ines Vidal")["could_know"], ada["could_know"]), (True, False))

    def test_what_you_said_of_them(self):
        ada, ines = self.one("Prof. Ada Moss"), self.one("Ines Vidal")
        self.assertIn("transcript", ada["notes"])
        self.assertEqual(ada["place"], "Northbridge University · Design")
        self.assertEqual((ada["lab"], ada["match_label"], ada["hard_label"], ada["effort"], ada["mphils"], ada["rank"]), ("Touch Lab", "High", "Hard", 3, "YES", "First"))
        self.assertEqual((ines["match"], ines["effort"], ines["mphils"], ines["rank"]), ("", 0, "", ""))
        next(r for r in self.b["rows"]["Supervisors"] if r["title"] == "Prof. Ada Moss")["properties"]["Status"] = "NO-REPLY"
        self.assertEqual(self.found()[-1]["name"], "Prof. Ada Moss")

    def test_rank(self):
        """Priority, then match, then the easiest. Without a priority: before the backups."""
        def row(name, **p):
            return {"page_id": name, "title": name, "properties": {"Status": "FOUND", **{k.replace("_", " "): v for k, v in p.items()}}}
        self.b["rows"]["Supervisors"] = [
            row("none"), row("easy", Difficulty="EASY"), row("low", Match="LOW", Difficulty="EASY"), row("high hard", Match="HIGH", Difficulty="HARD"),
            row("high easy", Match="HIGH", Difficulty="EASY"), row("backup", Priority="BACKUP", Match="HIGH", Difficulty="EASY"), row("first low", Priority="FIRST", Match="LOW", Difficulty="HARD"),
            row("second", Priority="SECOND"), row("said no", Priority="FIRST", Match="HIGH") | {"properties": {"Status": "DECLINED", "Priority": "FIRST"}}]
        rank = ["first low", "second", "high easy", "high hard", "low", "easy", "none", "backup", "said no"]
        self.assertEqual([s["name"] for s in self.found()], rank)
        self.assertEqual([(g["title"], [s["name"] for s in g["found"]]) for g in sd.groups(self.found(), by_org=False)], [("", rank)])

    def test_groups(self):
        def shown(**kw):
            return [(g["title"], [s["name"] for s in g["found"]]) for g in sd.groups(self.found(), **kw)]
        self.assertEqual(shown(), [("Northbridge University", ["Prof. Ada Moss"]), ("Lakeside Institute", ["Tom Reed", "Ines Vidal"])])
        self.assertEqual(shown(kind="PHD", state="REPLIED"), [("Lakeside Institute", ["Ines Vidal"])])
        self.assertEqual(sd.counts(self.found()), {"": 3, "FOUND": 1, "TO-CONTACT": 0, "CONTACTED": 1, "NO-REPLY": 0, "REPLIED": 1, "DECLINED": 0})
        self.assertEqual([s["name"] for s in sd.of(self.found(), next(o["id"] for o in self.opps if o["name"].startswith("PhD Soft")))], ["Tom Reed", "Ines Vidal"])

    def test_first_email_says_when(self):
        self.assertEqual(sd.set_state(self.one("Tom Reed"), "CONTACTED", TODAY)["properties"], {"Status": "CONTACTED", "Last Contact": "2027-01-10"})
        self.assertEqual(sd.set_state(self.one("Prof. Ada Moss"), "REPLIED", TODAY)["properties"], {"Status": "REPLIED"})

    def test_into_people(self):
        made, link = sd.into_people(self.one("Ines Vidal"), nd.rows(self.b, "People"))
        self.assertEqual((made["database"], made["properties"]["Name"], link["properties"]), ("People", "Ines Vidal", {"Person": ["$1"]}))
        known = {**self.one("Ines Vidal"), "name": "sam lee"}
        self.assertEqual([c["database"] for c in sd.into_people(known, nd.rows(self.b, "People"))], ["Supervisors"])       # never twice

    def test_change(self):
        tom = self.one("Tom Reed")
        form = {**{k: tom[k] for k in [*sd.FIELDS, "org"]}, "opps": [o["id"] for o in tom["opps"]]}
        orgs = {"Lakeside Institute": "org-2"}
        self.assertEqual(sd.change(form, tom, orgs), ([], ""))
        made, _ = sd.change({**form, "why": "His robots", "org": "New Place"}, tom, orgs)
        self.assertEqual((made[0]["database"], made[1]["properties"]), ("Organizations", {"Why": "His robots", "Organization": ["$1"]}))
        self.assertEqual(sd.change({**form, "why": ""}, {**tom, "why": "x"}, orgs)[0][0]["properties"], {"Why": None})
        self.assertEqual(sd.change({**form, "name": " "}, None, orgs)[1], "Write a name")
        new, _ = sd.change({**form, "link": "example.org"}, None, orgs)
        self.assertEqual((new[0]["operation"], new[0]["properties"]["Website"], new[0]["properties"]["Organization"]), ("CREATE", "https://example.org", ["org-2"]))

    def test_same_name_in_the_page(self):
        found = self.found()
        for line, same in (("Ada Moss: soft grippers", True), ("Dr. Tom Reed (emailed in May)", True), ("Admissions: pg@example.org", False), ("Tom", False)):
            self.assertEqual(sd.named_in(line, found), same, line)

    def test_by_university(self):
        from personal_agent_app import papers_data
        b = sample.network_bundle(dt.date(2027, 1, 10))
        found = sd.build(b, nd.opportunities(b, dt.date(2027, 1, 10)), dt.date(2027, 1, 10))
        self.assertEqual([(u["title"], u["count"]) for u in sd.universities(found)], [("Lakeside Institute", 2), ("Northbridge University", 1)])
        self.assertEqual([(u["title"], u["count"]) for u in sd.universities(found, papers_data.build(b))], [("Northbridge University", 2), ("Lakeside Institute", 1)])
        self.assertEqual([s["name"] for s in sd.at(found, "Northbridge University")], ["Prof. Ada Moss"])
        found[0]["org"] = found[0]["org_short"] = ""
        self.assertEqual(sd.universities(found)[-1]["title"], "No university")
        self.assertEqual(len(sd.at(found, sd.NOWHERE)), 1)

    def test_students(self):
        """Only with their professor: never among the professors."""
        today = dt.date(2027, 1, 10)
        b = sample.network_bundle(today)
        self.assertNotIn("Ben Okoro", [s["name"] for s in sd.build(b, nd.opportunities(b, today), today)])
        found = sd.students(b, "Prof. Ada Moss", today)
        self.assertEqual([(s["name"], s["state"], s["quiet"]) for s in found], [("Ben Okoro", "REPLIED", False), ("Noor Lind", "CONTACTED", True)])
        self.assertEqual(sd.students(b, "Tom Reed", today), [])
        self.assertEqual(sd.so_far(found), "2 written to, 1 replied")
        ben, noor = found
        self.assertEqual(sd.wrote_today(ben, today)["properties"], {"Last Contact": "2027-01-10"})
        self.assertEqual(sd.wrote_today({**noor, "state": "FOUND"}, today)["properties"], {"Last Contact": "2027-01-10", "Status": "CONTACTED"})
        form = {k: noor[k] for k in sd.STUDENT}
        self.assertEqual(sd.change_student(form, noor, "p"), ([], ""))
        self.assertEqual(sd.change_student({**form, "notes": ""}, noor, "p")[0][0]["properties"], {"Notes": None})
        new = sd.change_student({**dict.fromkeys(form, ""), "name": "Mo", "state": "FOUND"}, None, "p")[0][0]
        self.assertEqual(new["properties"], {"Name": "Mo", "Status": "FOUND", "Student Of": ["p"]})
        self.assertEqual(sd.change_student({**form, "name": ""}, None, "p")[1], "Write a name")


if __name__ == "__main__":
    unittest.main()
