import os, random, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from assignment import AssignmentError, assign, reassign, validate


def people(n):
    return [f"p{i}" for i in range(n)]


class AssignTests(unittest.TestCase):
    def test_valid_for_many_sizes(self):
        for n in range(2, 25):
            for seed in range(20):
                ids = people(n)
                res = assign(ids, rng=random.Random(seed))
                validate(res, ids)  # bijection, no self-assignment, no duplicate recipients
                self.assertEqual(sorted(res.values()), sorted(ids))
                self.assertTrue(all(g != r for g, r in res.items()))

    def test_no_reciprocal_pairs_when_possible(self):
        for n in range(3, 15):
            for seed in range(30):
                res = assign(people(n), rng=random.Random(seed))
                self.assertFalse(any(res.get(r) == g for g, r in res.items()), f"n={n} seed={seed}")

    def test_two_people_reciprocal_unavoidable(self):
        self.assertEqual(assign(["a", "b"], rng=random.Random(1)), {"a": "b", "b": "a"})

    def test_restricted_pairs_respected_both_directions(self):
        ids = people(8)
        pairs = [("p0", "p1"), ("p2", "p3"), ("p4", "p5"), ("p0", "p7")]
        for seed in range(100):
            res = assign(ids, pairs, rng=random.Random(seed))
            for a, b in pairs:
                self.assertNotEqual(res[a], b)
                self.assertNotEqual(res[b], a)

    def test_impossible_restrictions_raise(self):
        with self.assertRaises(AssignmentError):
            assign(["a", "b", "c"], [("a", "b"), ("a", "c")])  # a can give to nobody

    def test_too_few_participants(self):
        with self.assertRaises(AssignmentError):
            assign(["a"])
        with self.assertRaises(AssignmentError):
            assign([])

    def test_duplicate_ids_collapsed(self):
        res = assign(["a", "b", "b", "c"], rng=random.Random(3))
        self.assertEqual(set(res), {"a", "b", "c"})

    def test_validate_catches_bad_draws(self):
        ids = ["a", "b", "c"]
        for bad in ({"a": "a", "b": "c", "c": "b"}, {"a": "b", "b": "b", "c": "a"}, {"a": "b", "b": "c"}):
            with self.assertRaises(AssignmentError):
                validate(bad, ids)
        with self.assertRaises(AssignmentError):
            validate({"a": "b", "b": "c", "c": "a"}, ids, [("a", "b")])


class ReassignTests(unittest.TestCase):
    def test_dropout_preserves_most_and_stays_valid(self):
        for seed in range(150):
            rng = random.Random(seed)
            ids = people(8)
            pairs = [("p0", "p1"), ("p2", "p3")]
            before = assign(ids, pairs, rng=rng)
            gone = rng.choice(ids)
            remaining = [i for i in ids if i != gone]
            after = reassign(before, remaining, [p for p in pairs if gone not in p], rng=rng)
            validate(after, remaining, pairs)
            self.assertNotIn(gone, after.values())
            unaffected = [g for g in remaining if before[g] != gone]
            changed = [g for g in unaffected if after[g] != before[g]]
            self.assertLessEqual(len(changed), 2, f"seed={seed}")  # minimal disturbance

    def test_simple_dropout_changes_only_the_giver_of_the_dropout(self):
        before = {"a": "b", "b": "c", "c": "d", "d": "a"}  # remove c: b->d is the only fix
        after = reassign(before, ["a", "b", "d"], rng=random.Random(0))
        self.assertEqual(after, {"a": "b", "b": "d", "d": "a"})

    def test_reassign_down_to_two(self):
        res = reassign({"a": "b", "b": "c", "c": "a"}, ["a", "b"], rng=random.Random(0))
        self.assertEqual(res, {"a": "b", "b": "a"})

    def test_reassign_impossible_raises(self):
        with self.assertRaises(AssignmentError):
            reassign({"a": "b", "b": "c", "c": "a"}, ["a", "b"], [("a", "b")])
        with self.assertRaises(AssignmentError):
            reassign({}, ["a"])


if __name__ == "__main__":
    unittest.main()
