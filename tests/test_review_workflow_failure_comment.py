"""Test the review.yml wiring that posts a comment for a review that fails before a verdict.

engine/run_review.py writes failure.json when a mode ends without a verdict.
The workflow renders it with engine/review_output.py --failure and posts
the body on the pull request. The check run concludes neutral.
"""

import unittest

from tests import test_review_workflow as fixture

REVIEW_JOBS = fixture.REVIEW_JOBS


def _job_steps(job: str) -> dict:
    return {step["name"]: step for name, step in fixture._steps(fixture._workflow()) if name == job}


class FailureCommentWiringTest(unittest.TestCase):
    """Each review job renders and posts failure.json when the run yields no verdict."""

    def test_render_step_reads_failure_record(self):
        for job in REVIEW_JOBS:
            with self.subTest(job=job):
                step = _job_steps(job)["Render failure output"]
                self.assertIn("steps.run.outcome != 'success'", step["if"])
                self.assertIn("!cancelled()", step["if"])
                self.assertIn("--failure", step["run"])
                self.assertIn("failure.json", step["run"])
                self.assertIn("RUN_URL", step["env"])

    def test_post_step_respects_comment_input(self):
        for job in REVIEW_JOBS:
            with self.subTest(job=job):
                step = _job_steps(job)["Post failure comment"]
                self.assertIn("inputs.pr_comment", step["if"])
                self.assertIn("steps.run.outcome != 'success'", step["if"])
                script = step["with"]["script"]
                self.assertIn("failure-rendered.json", script)
                self.assertIn("body: rendered.comment_body", script)

    def test_failure_record_uploaded(self):
        for job in REVIEW_JOBS:
            with self.subTest(job=job):
                step = _job_steps(job)["Upload failure record"]
                self.assertTrue(step["uses"].startswith("actions/upload-artifact@"))
                self.assertIn("failure.json", step["with"]["path"])
                self.assertEqual(step["with"]["if-no-files-found"], "ignore")

    def test_check_run_concludes_neutral(self):
        for job in REVIEW_JOBS:
            with self.subTest(job=job):
                script = _job_steps(job)["Publish check run"]["with"]["script"]
                self.assertIn('conclusion: "neutral"', script)
                self.assertIn("Review failed before a verdict", script)

    def test_failure_steps_follow_publish(self):
        for job in REVIEW_JOBS:
            with self.subTest(job=job):
                names = list(_job_steps(job))
                self.assertLess(names.index("Publish check run"), names.index("Render failure output"))
                self.assertLess(names.index("Render failure output"), names.index("Post failure comment"))


if __name__ == "__main__":
    unittest.main()
