"""Papers of the possible supervisors: your scores, the averages, and the order of the professors."""
import datetime as dt
import unittest

from personal_agent_app import network_data as nd, papers_data as pd, sample, supervisors_data as sd

TODAY = dt.date(2027, 1, 10)


class Papers(unittest.TestCase):
    def setUp(self):
        self.b = sample.network_bundle(TODAY)
        self.papers = pd.build(self.b)
        self.sups = sd.build(self.b, nd.opportunities(self.b, TODAY), TODAY)

    def test_build(self):
        self.assertEqual([(p["prof"], p["label"], p["cool"], p["would"]) for p in self.papers],
                         [("Prof. Ada Moss", "Robot learning", 5, 4), ("Prof. Ada Moss", "Understand", 2, 1), ("Tom Reed", "Robot learning", 0, 0)])
        self.assertEqual([pd.score(x) for x in (None, "", "4", 3.0, 9, -1)], [0, 0, 4, 3, 5, 0])
        self.assertEqual(pd.build({"rows": {}}), [])

    def test_averages(self):
        """Papers you haven't rated don't count, and filtering doesn't change an average."""
        def shown(**kw):
            return [(g["title"], g["would"], g["cool"], f"{g['rated']}/{g['total']}", len(g["papers"])) for g in pd.groups(self.papers, **kw)]
        self.assertEqual(shown(), [("Robot learning", "4", "5", "1/2", 2), ("Understand", "1", "2", "1/1", 1)])
        self.assertEqual(shown(by="professor"), [("Prof. Ada Moss", "2.5", "3.5", "2/2", 2), ("Tom Reed", "", "", "0/1", 1)])
        self.assertEqual(shown(to_rate=True), [("Robot learning", "4", "5", "1/2", 1)])

    def test_on_the_supervisor(self):
        ada, tom = (next(s for s in self.sups if s["name"] == n) for n in ("Prof. Ada Moss", "Tom Reed"))
        self.assertEqual([(s["papers"], s["would"]) for s in (ada, tom)], [(2, "2.5"), (1, "")])

    def test_sorting(self):
        def names(by):
            return [s["name"].split()[-1] for s in sd.ordered(self.sups, by)]
        self.assertEqual({k: names(k) for k, _, _ in sd.SORTS}, {
            "": ["Moss", "Reed", "Vidal"], "would": ["Moss", "Reed", "Vidal"], "match": ["Moss", "Reed", "Vidal"], "hard": ["Reed", "Moss", "Vidal"],
            "mphils": ["Moss", "Reed", "Vidal"], "contacted": ["Vidal", "Moss", "Reed"], "name": ["Moss", "Vidal", "Reed"]})
        for s in self.sups:
            s["state"] = "DECLINED" if s["name"] == "Tom Reed" else s["state"]
        self.assertEqual(names("hard"), ["Moss", "Vidal", "Reed"])                       # who said no stays last

    def test_change(self):
        old = self.papers[0]
        form = {k: old[k] for k in [*pd.FIELDS, "prof_id"]}
        self.assertEqual(pd.change(form, old), ([], ""))
        self.assertEqual(pd.change({**form, "work": "", "prof_id": ""}, old)[0][0]["properties"], {"Daily Work": None, "Supervisor": None})
        self.assertEqual(pd.change({**form, "name": ""}, None)[1], "Write its title")
        new = pd.change({**dict.fromkeys(form, ""), "name": "A", "link": "example.org", "prof_id": "x"}, None)[0][0]
        self.assertEqual((new["operation"], new["properties"]), ("CREATE", {"Name": "A", "Link": "https://example.org", "Supervisor": ["x"]}))


if __name__ == "__main__":
    unittest.main()
