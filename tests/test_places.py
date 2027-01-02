"""remove_place: the user's own removal of a city or a country, to Notion's trash."""
import unittest

import test_proposals as tp
from personal_agent import places

CITIES = "c1" * 16


class RemovePlace(unittest.TestCase):
    def setUp(self):
        tp.TYPES[CITIES] = {"Name": "title"}
        self.db = tp.database("Cities", ["Collections"], CITIES, [tp.prop("Name", "title")])
        tp.REGISTRY.databases.append(self.db)
        self.addCleanup(tp.REGISTRY.databases.remove, self.db)
        self.ws = tp.FakeWS()
        self.ws.seed(CITIES, Name="Oslo")

    def test_to_the_trash_and_the_name_is_free_again(self):
        self.ws.names.items(self.db)
        self.assertIn("Moved to Notion's trash: Oslo", places.remove_place(self.ws, "Oslo"))
        self.assertEqual(self.ws.pages_of(CITIES), [])
        self.assertEqual(self.ws.names.items(self.db), {})

    def test_only_the_user_and_only_places(self):
        for kw in ({"source": "assistant"}, {"database": "Habits"}):
            with self.assertRaises(Exception):
                places.remove_place(self.ws, "Oslo", **kw)
        self.assertEqual(len(self.ws.pages_of(CITIES)), 1)

class RemoveItem(unittest.TestCase):
    def test_only_the_user_and_only_some_databases(self):
        ws = tp.FakeWS()
        ws.seed(tp.PEOPLE, Name="Mia Novak")
        for args in (("Mia Novak", "People", "assistant"), ("Mia Novak", "Habits"), ("Nobody", "People")):
            with self.assertRaises(Exception):
                places.remove_item(ws, *args)
        before = len(ws.pages_of(tp.PEOPLE))
        self.assertIn("Moved to Notion's trash: Mia Novak (People)", places.remove_item(ws, "Mia Novak", "People"))
        self.assertEqual(len([p for p in ws.pages_of(tp.PEOPLE) if not p.get("in_trash")]), before - 1)


class RemoveOpportunity(unittest.TestCase):
    def setUp(self):
        self.db = tp.database("Opportunities", ["Collections"], CITIES, [tp.prop("Name", "title")])
        tp.TYPES[CITIES] = {"Name": "title"}
        tp.REGISTRY.databases.append(self.db)
        self.addCleanup(tp.REGISTRY.databases.remove, self.db)
        self.ws = tp.FakeWS()
        for name in ("Course A", "Course B"):
            self.ws.seed(CITIES, Name=name)

    def test_only_that_one_goes_to_the_trash(self):
        self.assertIn("Moved to Notion's trash: Course A", places.remove_opportunity(self.ws, "Course A"))
        self.assertEqual(len(self.ws.pages_of(CITIES)), 1)

    def test_only_the_user(self):
        with self.assertRaises(Exception):
            places.remove_opportunity(self.ws, "Course A", source="assistant")
        self.assertEqual(len(self.ws.pages_of(CITIES)), 2)


if __name__ == "__main__":
    unittest.main()
