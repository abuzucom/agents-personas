"""Test that the failure comment states the neutral check conclusion.

A review that fails before a verdict concludes its check neutral and blocks
no merge. The comment that engine/review_output.py renders states the same
conclusion as the published check run.
"""

import unittest

from tests import test_review_output_failure as fixture

RUN_URL = fixture.RUN_URL


class FailureCommentConclusionTest(unittest.TestCase):
    """The failure comment names the neutral conclusion and no failed check."""

    def test_comment_states_neutral_conclusion(self):
        body = fixture.review_output.failure_comment_body(fixture._failure(), RUN_URL)
        self.assertIn("The check concludes neutral and blocks no merge.", body)
        self.assertNotIn("The check stays failed.", body)


if __name__ == "__main__":
    unittest.main()
