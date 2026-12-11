import json, os, sys, unittest
ROOT = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, ROOT)
import protouch as p

HISTORY = p.load_history(os.environ.get("GAMES_CSV"))
WEEK = json.load(open(os.path.join(ROOT, "examples", "week898.json")))


def game(fav, by, **extra):
    return {"home": "H", "away": "A", "lines": [{"fav": fav, "by": by}] * 2, **extra}


class Model(unittest.TestCase):
    def test_matches_logged_probabilities(self):
        probs, n = p.probabilities(HISTORY, 9.5)
        self.assertEqual((n, *[round(probs[k] * 100) for k in "LDV"]), (895, 57, 34, 9))


class Rules(unittest.TestCase):
    def row(self, fav, by, **extra):
        return p.evaluate(game(fav, by, **extra), HISTORY)

    def test_pick_is_the_most_likely_result(self):
        for fav, by in (("H", 3), ("H", 5.5), ("A", 5.5), ("A", 9.5)):
            r = self.row(fav, by)
            top = sorted(r["probs"], key=r["probs"].get, reverse=True)
            self.assertEqual(r["pair"], (top[0], top[1]), (fav, by))
        self.assertEqual(self.row("H", 3)["pick"], "D")
        self.assertEqual(self.row("A", 9.5)["pick"], "V")

    def test_pickem(self):
        r = self.row(None, 0)
        self.assertEqual((r["pick"], r["inicial"]), ("D", "LOCAL 1°"))

    def test_weather_keeps_d_in_the_pair(self):
        g = {"fav": "H", "by": 14, "total": 40}
        r = p.evaluate({"home": "H", "away": "A", "lines": [g, g], "weather": {"wind_mph": 20}}, HISTORY)
        self.assertEqual(r["pair"], ("L", "D"))

    def test_override_needs_reason(self):
        with self.assertRaises(SystemExit):
            self.row("H", 3, override={"pick": "L"})

    def test_stale_pages_use_freshest(self):
        g = {"home": "H", "away": "A", "lines": [
            {"fav": "H", "by": 6, "qualifies": False, "stamp": "2026-12-01T10:00"},
            {"fav": "H", "by": 4.5, "qualifies": True, "stamp": "2026-12-04T10:00"}]}
        self.assertEqual(p.line_value(g)[0], 4.5)


class Week898(unittest.TestCase):
    def flyer(self, **extra):
        week = dict(WEEK, flyer={"games": WEEK["games"]}, **extra)
        return p.ticket_rows(week, p.build(week, HISTORY))

    def test_ranks_follow_second_over_first(self):
        rows = sorted(p.build(WEEK, HISTORY), key=lambda r: r["rank"])
        self.assertEqual([r["gain"] for r in rows], sorted((r["gain"] for r in rows), reverse=True))

    def test_four_doubles_for_160(self):
        out, n, singles = self.flyer(doubles=4)
        self.assertEqual((n, sum(r["doubled"] for r in out), singles), (4, 4, []))

    def test_two_extra_singles_are_outside_the_ticket(self):
        out, _, singles = self.flyer(doubles=3, singles=2)
        self.assertEqual(len(singles), 2)
        for line in singles:
            self.assertFalse(all(k == r["pick"] or (r["doubled"] and k in r["pair"]) for k, r in zip(line, out)))
        fourth = next(r for r in out if r["rank"] == 4)
        changed = [r["home"] for k, r in zip(singles[0], out) if k != r["pick"]]
        self.assertEqual(changed, [fourth["home"]])


if __name__ == "__main__":
    unittest.main()
