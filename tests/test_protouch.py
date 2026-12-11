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

    def test_thresholds(self):
        cases = [(("H", 5.5), "D", 2, ("D", "L")), (("H", 6), "L", 1, ("L", "D")),
                 (("A", 9.25), "V", 1, ("V", "D")), (("A", 9.5), "V", 4, None),
                 (("A", 2.5), "D", 2, ("D", "V"))]
        for (fav, by), pick, tier, pair in cases:
            r = self.row(fav, by)
            self.assertEqual((r["pick"], r["tier"], r["pair"]), (pick, tier, pair), (fav, by))

    def test_pickem(self):
        r = self.row(None, 0)
        self.assertEqual((r["pick"], r["tier"], r["inicial"]), ("D", 3, "LOCAL 1°"))

    def test_override_needs_reason(self):
        with self.assertRaises(SystemExit):
            self.row("H", 3, override={"pick": "L"})

    def test_stale_pages_use_freshest(self):
        g = {"home": "H", "away": "A", "lines": [
            {"fav": "H", "by": 6, "qualifies": False, "stamp": "2026-12-01T10:00"},
            {"fav": "H", "by": 4.5, "qualifies": True, "stamp": "2026-12-04T10:00"}]}
        self.assertEqual(p.line_value(g)[0], 4.5)


class Week898(unittest.TestCase):
    def test_double_ranks_match_the_log(self):
        rows = p.build(WEEK, HISTORY)
        order = [r["home"] for r in sorted(rows, key=lambda r: r["rank"])]
        logged = ["TB", "ATL", "NYG", "SEA", "MIN", "CLE", "NE", "NO", "ARI", "TEN", "CHI", "PIT", "DEN"]
        # SEA and MIN are an exact tie in the Playbook; the Log split it by a live number.
        self.assertEqual(order[:3] + order[5:], logged[:3] + logged[5:])
        self.assertEqual(set(order[3:5]), {"SEA", "MIN"})

    def test_ticket(self):
        week = dict(WEEK, flyer={"games": WEEK["games"], "doubles": 3})
        out, n = p.ticket_rows(week, p.build(week, HISTORY))
        self.assertEqual((n, sorted(r["home"] for r in out if r["doubled"])), (3, ["ATL", "NYG", "TB"]))

    def test_four_doubles_for_160(self):
        week = dict(WEEK, doubles=4, flyer={"games": WEEK["games"]})
        out, n = p.ticket_rows(week, p.build(week, HISTORY))
        self.assertEqual((n, sum(r["doubled"] for r in out)), (4, 4))


if __name__ == "__main__":
    unittest.main()
