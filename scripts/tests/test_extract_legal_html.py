"""Exact raw HTML anchors, entity decoding and non-execution regressions."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from extract_legal_html import TextNodes, assemble_blocks


class HTMLAnchorTests(unittest.TestCase):
    def parse(self, raw):
        parser = TextNodes(raw)
        parser.feed(raw)
        parser.close()
        for block in parser.blocks:
            self.assertEqual(raw[block["source_char_start"]:block["source_char_end"]], block["raw"])
        return parser.blocks

    def test_unicode_and_entities_preserve_raw_offsets(self):
        blocks = self.parse('<html>\n<body><p id="art1">Artículo &amp; plazo &#51;0.</p></body></html>')
        self.assertEqual("".join(b["text"] for b in blocks), "Artículo & plazo 30.")
        self.assertTrue(all(b["element_id"] == "art1" for b in blocks))

    def test_scripts_styles_and_head_are_excluded(self):
        blocks = self.parse('<head><title>secret</title></head><body><script>fetch("url")</script>'
                            '<style>hidden</style><p>No procede.</p></body>')
        self.assertEqual([b["text"] for b in blocks], ["No procede."])

    def test_nested_inline_elements_preserve_source_context(self):
        blocks = self.parse('<p id="article">No <strong>procede</strong> sin condición.<br>Fin.</p>')
        self.assertEqual("".join(b["text"] for b in blocks), "No procede sin condición.Fin.")
        self.assertTrue(all(b["element_id"] == "article" for b in blocks))

    def test_entities_do_not_split_words_and_blocks_remain_separate(self):
        raw = '<p>Art&iacute;culo <b>30</b> <i>días</i>.</p><p>No procede.</p>'
        blocks = self.parse(raw)
        text = assemble_blocks(raw, blocks)
        self.assertEqual(text, 'Artículo 30 días.\nNo procede.')
        for block in blocks:
            self.assertEqual(text[block["char_start"]:block["char_end"]], block["text"])


if __name__ == "__main__":
    unittest.main()
