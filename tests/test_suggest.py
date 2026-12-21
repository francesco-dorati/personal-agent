"""Offline tests for movie_suggestions: taste from Movies, candidates from a fake TMDB."""
from __future__ import annotations

import json
import tempfile
import unittest

import test_letterboxd as tl  # noqa: F401  (adds Movies to the fake workspace)
import test_proposals as tp
from personal_agent import suggest

MOVIES = tl.MOVIES

FILMS = {   # tmdb id → details
    1: {"title": "In the Mood for Love", "release_date": "2000-09-29", "genres": ["Drama", "Romance"],
        "country": "Hong Kong", "director": "Wong Kar-wai", "runtime": 98, "vote": 8.1},
    2: {"title": "Chungking Express", "release_date": "1994-07-14", "genres": ["Drama", "Romance"],
        "country": "Hong Kong", "director": "Wong Kar-wai", "runtime": 102, "vote": 7.9},
    3: {"title": "Space Thing", "release_date": "2019-01-01", "genres": ["Science Fiction"],
        "country": "United States", "director": "Someone", "runtime": 140, "vote": 6.1},
    10: {"title": "2046", "release_date": "2004-10-20", "genres": ["Drama", "Romance"],
         "country": "Hong Kong", "director": "Wong Kar-wai", "runtime": 129, "vote": 7.3},
    11: {"title": "Laugh Riot", "release_date": "2015-01-01", "genres": ["Comedy"],
         "country": "United States", "director": "Other", "runtime": 90, "vote": 6.5},
    20: {"title": "Happy Together", "release_date": "1997-05-30", "genres": ["Drama", "Romance"],
         "country": "Hong Kong", "director": "Wong Kar-wai", "runtime": 96, "vote": 7.7},
    12: {"title": "War Hours", "release_date": "1985-01-01", "genres": ["War", "Drama"],
         "country": "Soviet Union", "director": "Elem Klimov", "runtime": 142, "vote": 8.2},
}
GENRES = {"Drama": 18, "Romance": 10749, "Science Fiction": 878, "Comedy": 35, "War": 10752}


def tmdb(path, params=None):
    params = params or {}
    if path == "/search/movie":
        hit = [i for i, f in FILMS.items() if f["title"].lower() == params["query"].lower()]
        return {"results": [{"id": i} for i in hit]}
    if path == "/search/person":
        return {"results": [{"id": 500}]} if params["query"] == "Wong Kar-wai" else {"results": []}
    if path == "/person/500/movie_credits":
        return {"crew": [{"id": 10, "job": "Director", "vote_count": 900, "genre_ids": [18, 10749],
                          "release_date": "2004-10-20", "vote_average": 7.3, "title": "2046"},
                         {"id": 1, "job": "Director", "vote_count": 900, "title": "In the Mood for Love"}]}
    if path == "/genre/movie/list":
        return {"genres": [{"id": v, "name": k} for k, v in GENRES.items()]}
    if path.endswith("/recommendations"):
        return {"results": [{"id": i, "title": FILMS[i]["title"], "release_date": FILMS[i]["release_date"],
                             "vote_average": FILMS[i]["vote"], "genre_ids": [GENRES[g] for g in FILMS[i]["genres"]]}
                            for i in (10, 11, 12)]}
    ident = int(path.split("/")[2])
    f = FILMS[ident]
    return {"id": ident, "title": f["title"], "release_date": f["release_date"], "runtime": f["runtime"],
            "vote_average": f["vote"], "genres": [{"name": g} for g in f["genres"]],
            "production_countries": [{"name": f["country"]}], "original_language": "cn",
            "spoken_languages": [], "overview": "…", "poster_path": f"/{ident}.jpg",
            "credits": {"crew": [{"job": "Director", "name": f["director"]}]}}


class SuggestTests(unittest.TestCase):
    def setUp(self):
        self.ws = tp.FakeWS()
        self.ws.settings.state_dir = tempfile.mkdtemp()
        for name, rating, genres, country, director in [
                ("Happy Together", 5, ["Drama", "Romance"], "Hong Kong", "Wong Kar-wai"),
                ("Fallen Angels", 4.5, ["Drama", "Romance"], "Hong Kong", "Wong Kar-wai"),
                ("Arrival", 3, ["Science Fiction", "Drama"], "United States", "Denis Villeneuve"),
                ("Interstellar", 3, ["Science Fiction"], "United States", "Christopher Nolan"),
                ("Come and See", 4, ["War", "Drama"], "Soviet Union", "Elem Klimov")]:
            self.ws.seed(MOVIES, Name=name, Rating=rating, Genres=[{"name": g} for g in genres],
                         Country=[{"name": country}], Director=[{"name": director}])
        suggest.save_watchlist(self.ws, "Date,Name,Year,Letterboxd URI\n"
                                        "2026-01-01,In the Mood for Love,2000,https://boxd.it/w1\n"
                                        "2026-01-02,Space Thing,2019,https://boxd.it/w2\n"
                                        "2026-01-03,Happy Together,1997,https://boxd.it/w3\n")

    def test_watchlist_ranked_by_taste_with_reasons(self):
        out = suggest.suggestions(self.ws, tmdb=tmdb)
        titles = [f["title"] for f in out["watchlist"]]
        self.assertEqual(titles, ["In the Mood for Love", "Space Thing"])        # seen films left out
        mood = out["watchlist"][0]
        self.assertTrue(any("Wong Kar-wai" in w for w in mood["why"]))
        self.assertGreater(mood["score"], out["watchlist"][1]["score"])
        self.assertEqual(mood["link"], "https://boxd.it/w1")

    def test_new_films_from_recommendations_and_directors(self):
        out = suggest.suggestions(self.ws, tmdb=tmdb)
        titles = [f["title"] for f in out["new"]]
        self.assertEqual(titles[0], "2046")                                    # Wong Kar-wai, drama/romance
        self.assertNotIn("In the Mood for Love", titles)                       # on the watchlist already
        self.assertIn("War Hours", titles)

    def test_mood_and_runtime(self):
        intense = suggest.suggestions(self.ws, mood="intense", tmdb=tmdb)
        self.assertEqual(intense["new"][0]["title"], "War Hours")
        short = suggest.suggestions(self.ws, max_runtime=100, tmdb=tmdb)
        self.assertTrue(all((f["runtime"] or 0) <= 100 for f in short["new"] + short["watchlist"]))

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


if __name__ == "__main__":
    unittest.main()
