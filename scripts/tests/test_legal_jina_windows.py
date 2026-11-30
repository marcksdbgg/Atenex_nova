"""Actual serialized-token bounds must preserve the entire candidate pool."""

import unittest

from run_legal_jina_diagnostic import windows


def format_prompt(query, documents, *, special_tokens):
    return query + ":" + "|".join(documents)


def tokenize(text):
    return {"input_ids": list(text)}


class WindowTests(unittest.TestCase):
    def test_boundaries_preserve_documents_without_truncation(self):
        documents = ["123", "45", "6789", "x", "ab"]
        blocks = windows("q", documents, tokenize, format_prompt, {}, 8, 2)
        self.assertEqual([doc for block in blocks for doc in block], documents)
        for block in blocks:
            self.assertLessEqual(len(block), 2)
            self.assertLessEqual(len(format_prompt("q", block, special_tokens={})), 8)

    def test_one_overlong_candidate_fails_instead_of_disappearing(self):
        with self.assertRaisesRegex(ValueError, "complete passage"):
            windows("q", ["1234567"], tokenize, format_prompt, {}, 8, 2)


if __name__ == "__main__":
    unittest.main()
