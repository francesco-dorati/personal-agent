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

    def test_groups(self):
        def shown(**kw):
            return [(g["title"], [s["name"] for s in g["found"]]) for g in sd.groups(self.found(), **kw)]
        self.assertEqual(shown(), [("Northbridge University", ["Prof. Ada Moss"]), ("Lakeside Institute", ["Tom Reed", "Ines Vidal"])])
        self.assertEqual(shown(kind="PHD", state="REPLIED"), [("Lakeside Institute", ["Ines Vidal"])])
        self.assertEqual(sd.counts(self.found()), {"": 3, "TO-CONTACT": 1, "CONTACTED": 1, "REPLIED": 1, "DECLINED": 0})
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


if __name__ == "__main__":
    unittest.main()
