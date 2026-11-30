"""The shared report template must wrap long unbroken strings inside its cards.

Visual QA of frozen captures (experiments/aj04-closure-v1/evidence/05) found review notes with
long unbroken strings overflowing their card. CSS cannot be executed here, so this test pins the
rules that fix it and the template anchors every reusing renderer rewrites; the browser
re-measurement of the regenerated captures is recorded with the closure evidence.
"""

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from render_legal_additional_report import PAGE

SCRIPTS = Path(__file__).resolve().parents[1]
STYLE = re.search(r"<style>(.*?)</style>", PAGE, re.DOTALL).group(1)


def rule(selector):
    """Declarations of the first rule whose selector list contains ``selector``."""
    for selectors, body in re.findall(r"([^{}]+)\{([^{}]*)\}", re.sub(r"/\*.*?\*/", "", STYLE, flags=re.DOTALL)):
        if selector in [part.strip() for part in selectors.split(",")]:
            return body
    raise AssertionError("No CSS rule for " + selector)


def test_text_wrapping_is_inherited_by_every_card_element():
    assert "overflow-wrap:anywhere" in rule("body")
    # The review note, claim text and status lines carry no rule that turns wrapping off again.
    assert "overflow-wrap:normal" not in STYLE and "word-break:keep-all" not in STYLE
    assert "white-space:nowrap" not in STYLE


def test_grid_children_and_nested_blocks_can_shrink_below_their_content():
    assert "minmax(0,1fr)" in rule(".cards")
    assert "min-width:0" in rule("article")
    for selector in (".cards>*", "article>*", ".review", ".review>*", ".claim", ".claim>*", "details", "details>*"):
        declarations = rule(selector)
        assert "min-width:0" in declarations and "max-width:100%" in declarations


def test_preformatted_and_code_blocks_keep_their_own_wrapping():
    assert "overflow-wrap:anywhere" in rule("pre") and "white-space:pre-wrap" in rule("pre")
    assert "overflow-wrap:anywhere" in rule("code")


def test_review_note_is_rendered_as_text_in_the_wrapping_container():
    assert "el('div',undefined,'review')" in PAGE and "b.append(el('p',r.review.reason))" in PAGE
    assert "innerHTML" not in PAGE  # notes stay text nodes; no markup can defeat wrapping


def test_reusing_renderers_still_find_the_template_anchors_they_rewrite():
    for name in ("render_legal_e0_report.py", "render_legal_e0_control_report.py", "render_legal_e0_baseline_report.py"):
        source = (SCRIPTS / name).read_text()
        assert "from render_legal_additional_report import PAGE" in source
        for anchor in re.findall(r"PAGE\.replace\('([^']+)'", source) + re.findall(r"page\.replace\(\"([^\"]+)\",", source):
            assert anchor in PAGE, (name, anchor)
