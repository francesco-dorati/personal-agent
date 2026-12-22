"""Offline tests for movie_lists: the watchlist and the top list, from a fake TMDB."""
from __future__ import annotations

import json
import tempfile
import unittest

import test_letterboxd as tl  # noqa: F401  (adds Movies to the fake workspace)
import test_proposals as tp
from personal_agent import films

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
    if path == "/genre/movie/list":
        return {"genres": [{"id": 1, "name": "Drama"}, {"id": 2, "name": "War"}]}
    if path == "/movie/top_rated":
        page = {1: [24, 13, 1, 12, 20], 2: [11, 24]}.get(params["page"], [])
        return {"results": [{"id": i, "title": FILMS[i][0], "release_date": f"{FILMS[i][1]}-01-01",
                             "genre_ids": [1, 99], "vote_average": 8.0, "poster_path": f"/{i}.jpg",
                             "vote_count": 5 if i == 11 else 5000} for i in page]}
    ident = int(path.split("/")[2])
    t, y, g, c, d, k, cast, rt, vote, votes = FILMS[ident]
    return {"id": ident, "title": t, "release_date": f"{y}-01-01", "runtime": rt, "vote_average": vote,
            "vote_count": votes, "genres": [{"name": x} for x in g], "production_countries": [{"name": c}],
            "original_language": "xx", "spoken_languages": [], "overview": "…", "poster_path": f"/{ident}.jpg",
            "credits": {"crew": [{"job": "Director", "name": d}], "cast": [{"name": a, "order": 0} for a in cast]},
            "keywords": {"keywords": [{"name": x} for x in k]}}


class FilmLists(unittest.TestCase):
    def setUp(self):
        self.ws = tp.FakeWS()
        self.ws.settings.state_dir = tempfile.mkdtemp()
        for name, rating in RATINGS.items():
            year = next(f[1] for f in FILMS.values() if f[0] == name)
            self.ws.seed(MOVIES, Name=name, Rating=rating, Year=year)
        films.save_watchlist(self.ws, "Date,Name,Year,Letterboxd URI\n"
                                      "2026-01-01,In the Mood for Love,2000,https://boxd.it/w1\n"
                                      "2026-01-02,Space Thing,2019,https://boxd.it/w2\n"
                                      "2026-01-03,Happy Together,1997,https://boxd.it/w3\n"
                                      "2026-01-04,Unknown To Tmdb,1999,https://boxd.it/w4\n")

    def test_watchlist_latest_first_without_the_seen(self):
        out = films.lists(self.ws, tmdb=tmdb)
        self.assertEqual([f["title"] for f in out["watchlist"]],
                         ["Unknown To Tmdb", "Space Thing", "In the Mood for Love"])      # Happy Together: seen
        love = out["watchlist"][2]
        self.assertEqual((love["directors"], love["runtime"], love["link"], love["added"]),
                         (["Wong Kar-wai"], 98, "https://boxd.it/w1", "2026-01-01"))

    def test_top_list_by_rank_with_what_was_seen(self):
        top = films.lists(self.ws, tmdb=tmdb)["top"]
        self.assertEqual((top["size"], top["seen"]), (5, 2))          # Come and See, Happy Together; Laugh Riot: few votes
        self.assertEqual([(f["rank"], f["title"]) for f in top["films"]],
                         [(2, "Old Love"), (3, "In the Mood for Love"), (4, "War Hours")])
        self.assertEqual(top["films"][0]["genres"], ["Drama"])

    def test_limit_and_no_scores(self):
        out = films.lists(self.ws, limit=1, tmdb=tmdb)
        self.assertEqual((len(out["watchlist"]), out["watchlist_size"], len(out["top"]["films"])), (1, 3, 1))
        self.assertNotIn("score", json.dumps(out))

    def test_tmdb_answers_are_cached(self):
        calls = []

        def counting(path, params=None):
            calls.append(path)
            return tmdb(path, params)
        films.lists(self.ws, tmdb=counting)
        first = len(calls)
        films.lists(self.ws, tmdb=counting)
        self.assertEqual(len(calls), first)


if __name__ == "__main__":
    unittest.main()
