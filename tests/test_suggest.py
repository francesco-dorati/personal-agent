"""Offline tests for movie_suggestions: a taste model from Movies, candidates from a fake TMDB."""
from __future__ import annotations

import json
import tempfile
import unittest

import test_letterboxd as tl  # noqa: F401  (adds Movies to the fake workspace)
import test_proposals as tp
from personal_agent import suggest

MOVIES = tl.MOVIES

# tmdb id → (title, year, genres, country, director, keywords, cast, runtime, vote, votes)
FILMS = {
    20: ("Happy Together", 1997, ["Drama", "Romance"], "Hong Kong", "Wong Kar-wai", ["loneliness", "lovers"],
         ["Tony Leung"], 96, 7.7, 900),
    21: ("Fallen Angels", 1995, ["Drama", "Romance"], "Hong Kong", "Wong Kar-wai", ["night", "loneliness"],
         ["Takeshi Kaneshiro"], 99, 7.6, 800),
    22: ("Arrival", 2016, ["Science Fiction", "Drama"], "United States", "Denis Villeneuve", ["aliens", "language"],
         ["Amy Adams"], 116, 7.6, 18000),
    23: ("Interstellar", 2014, ["Science Fiction", "Adventure"], "United States", "Christopher Nolan",
         ["space", "time"], ["Matthew McConaughey"], 169, 8.4, 36000),
    24: ("Come and See", 1985, ["War", "Drama"], "Soviet Union", "Elem Klimov", ["war", "childhood"],
         ["Aleksei Kravchenko"], 142, 8.2, 1600),
    25: ("Gravity Lite", 2013, ["Science Fiction"], "United States", "Someone", ["space"], ["Star"], 91, 7.2, 15000),
    1: ("In the Mood for Love", 2000, ["Drama", "Romance"], "Hong Kong", "Wong Kar-wai", ["loneliness", "affair"],
        ["Tony Leung"], 98, 8.1, 3000),
    3: ("Space Thing", 2019, ["Science Fiction"], "United States", "Someone", ["space", "aliens"], ["Star"],
        140, 6.1, 4000),
    10: ("2046", 2004, ["Drama", "Romance"], "Hong Kong", "Wong Kar-wai", ["loneliness", "future"], ["Tony Leung"],
         129, 7.3, 1200),
    11: ("Laugh Riot", 2015, ["Comedy"], "United States", "Other", ["party"], ["Funny Guy"], 90, 6.5, 3000),
    12: ("War Hours", 1985, ["War", "Drama"], "Soviet Union", "Elem Klimov", ["war", "survival"], ["Someone Else"],
         142, 8.2, 900),
    13: ("Old Love", 1960, ["Romance", "Drama"], "France", "Old Master", ["loneliness"], ["Actress"], 100, 7.8, 700),
}
RATINGS = {"Happy Together": 5, "Fallen Angels": 4.5, "Arrival": 3, "Interstellar": 3, "Come and See": 4,
           "Gravity Lite": 2.5}


def tmdb(path, params=None):
    params = params or {}
    if path == "/search/movie":
        return {"results": [{"id": i} for i, f in FILMS.items() if f[0].lower() == params["query"].lower()]}
    if path == "/search/person":
        return {"results": [{"id": 500}]} if params["query"] == "Wong Kar-wai" else {"results": []}
    if path == "/person/500/movie_credits":
        return {"crew": [{"id": i, "job": "Director", "vote_count": 900} for i in (10, 1, 20, 21)]}
    if path == "/movie/top_rated":
        page = {1: [24, 13, 1, 12, 20], 2: [11]}.get(params["page"], [])
        return {"results": [{"id": i, "vote_count": 0 if i == 11 else 5000} for i in page]}
    if path.endswith("/recommendations"):
        return {"results": [{"id": i} for i in (10, 11, 12, 13, 3)]}
    ident = int(path.split("/")[2])
    t, y, g, c, d, k, cast, rt, vote, votes = FILMS[ident]
    return {"id": ident, "title": t, "release_date": f"{y}-01-01", "runtime": rt, "vote_average": vote,
            "vote_count": votes, "genres": [{"name": x} for x in g], "production_countries": [{"name": c}],
            "original_language": "xx", "spoken_languages": [], "overview": "…", "poster_path": f"/{ident}.jpg",
            "credits": {"crew": [{"job": "Director", "name": d}], "cast": [{"name": a, "order": 0} for a in cast]},
            "keywords": {"keywords": [{"name": x} for x in k]}}


class SuggestTests(unittest.TestCase):
    def setUp(self):
        self.ws = tp.FakeWS()
        self.ws.settings.state_dir = tempfile.mkdtemp()
        for name, rating in RATINGS.items():
            year = next(f[1] for f in FILMS.values() if f[0] == name)
            self.ws.seed(MOVIES, Name=name, Rating=rating, Year=year)
        suggest.save_watchlist(self.ws, "Date,Name,Year,Letterboxd URI\n"
                                        "2026-01-01,In the Mood for Love,2000,https://boxd.it/w1\n"
                                        "2026-01-02,Space Thing,2019,https://boxd.it/w2\n"
                                        "2026-01-03,Happy Together,1997,https://boxd.it/w3\n")

    def rows(self, **kw):
        out = suggest.suggestions(self.ws, tmdb=tmdb, **kw)
        return out, {r["title"]: [f["title"] for f in r["films"]] for r in out["rows"]}

    def test_watchlist_ranked_by_the_model_with_reasons(self):
        out, rows = self.rows()
        self.assertEqual(rows["From your watchlist"], ["In the Mood for Love", "Space Thing"])  # seen left out
        mood = out["rows"][0]["films"][0]
        self.assertTrue(mood["why"][0].startswith("Like Happy Together (5★)"))
        self.assertIn("Wong Kar-wai", mood["why"][0])
        self.assertGreater(mood["score"], out["rows"][0]["films"][1]["score"] + 0.5)
        self.assertEqual(mood["link"], "https://boxd.it/w1")

    def test_three_rows(self):
        out, rows = self.rows()
        self.assertEqual(list(rows), ["From your watchlist", "Best matches for you",
                                      "All-time greats you haven't seen"])
        # seen (Come and See, Happy Together), on the watchlist (In the Mood) or too few votes: left out
        self.assertEqual(sorted(rows["All-time greats you haven't seen"]), ["Old Love", "War Hours"])
        self.assertFalse(set(rows["Best matches for you"]) & set(rows["All-time greats you haven't seen"]))
        self.assertEqual(rows["Best matches for you"][0], "2046")
        model = out["model"]
        self.assertEqual(model["films"], 6)
        self.assertIn(model["leans_on"], suggest.PRESETS)
        self.assertLessEqual(model["error"], model["baseline_error"] + 0.5)

    def test_mood_and_runtime(self):
        _, rows = self.rows(mood="intense")
        self.assertEqual(rows["All-time greats you haven't seen"][0], "War Hours")
        out, _ = self.rows(max_runtime=100)
        self.assertTrue(all((f["runtime"] or 0) <= 100 for r in out["rows"] for f in r["films"]))

    def test_not_for_me_leaves_and_teaches(self):
        before, _ = self.rows()
        old = next(f["score"] for r in before["rows"] for f in r["films"] if f["title"] == "Old Love")
        suggest.feedback(self.ws, 10, "not-for-me", "2046")
        after, rows = self.rows()
        self.assertNotIn("2046", [t for r in rows.values() for t in r])
        new = next(f["score"] for r in after["rows"] for f in r["films"] if f["title"] == "Old Love")
        self.assertLess(new, old)                       # like the film you turned down: drops a little
        suggest.feedback(self.ws, 10, "clear")
        _, rows = self.rows()
        self.assertIn("2046", rows["Best matches for you"])

    def test_track_record_once_a_suggestion_is_rated(self):
        self.rows()
        self.ws.seed(MOVIES, Name="2046", Rating=4.5, Year=2004)
        out, _ = self.rows()
        self.assertEqual(out["model"]["track"]["rated"], 1)
        self.assertIsNotNone(out["model"]["track"]["error"])

    def test_tmdb_answers_are_cached(self):
        calls = []

        def counting(path, params=None):
            calls.append(path)
            return tmdb(path, params)
        suggest.suggestions(self.ws, tmdb=counting)
        first = len(calls)
        suggest.suggestions(self.ws, tmdb=counting)
        self.assertEqual(len(calls), first)
        self.assertTrue(json.loads((suggest._folder(self.ws) / "tmdb-cache.json").read_text()))

    def test_solver(self):
        x = suggest._solve([[2.0, 1.0], [1.0, 3.0]], [[3.0], [5.0]])
        self.assertAlmostEqual(x[0][0], 0.8)
        self.assertAlmostEqual(x[1][0], 1.4)


if __name__ == "__main__":
    unittest.main()
