import argparse
import contextlib
import io
import json
import pathlib
import tempfile
import unittest

import yaml

import artifact_bump_report as report

WORKFLOW = pathlib.Path(__file__).parent.parent / ".github/workflows/bump-all-artifacts.yml"


def read_template():
    steps = yaml.safe_load(WORKFLOW.read_text())["jobs"]["bump"]["steps"]
    return next(step["env"]["PR_TEMPLATE"] for step in steps if "PR_TEMPLATE" in step.get("env", {}))


ENV = {
    "COMPONENTS": "host containers",
    "GITHUB_REF_NAME": "stackhpc/2026.1",
    "GITHUB_REPOSITORY": "stackhpc/stackhpc-kayobe-config",
    "GITHUB_RUN_ID": "2",
    "GITHUB_SERVER_URL": "https://github.com",
    "JOB_STATUS": "success",
    "PR_TEMPLATE": read_template(),
    "RELEASE_BRANCH": "stackhpc/2026.1",
    "SNAPSHOT_DEPENDENTS": "host containers ofed",
    "TARGET_BRANCH": "artifact-bump/test",
}
COMMITS = "- Bump Kolla image tags (abc123)"


def result(status="success", detail="", bump_run="2"):
    return {"status": status, "detail": detail, "url": "", "bump_run": bump_run}


def describe(results, commits=COMMITS, pr_exists=True):
    return report.pr_description(results, ENV, commits, "hash", pr_exists)


class TestDescription(unittest.TestCase):

    def test_success(self):
        text = describe({"package": result(bump_run="1"), "host": result()})
        self.assertIn("| `package` | success |  | [earlier run]"
                      "(https://github.com/stackhpc/stackhpc-kayobe-config/actions/runs/1) |  |", text)
        self.assertIn("| `host` | success |  | latest run |  |", text)
        self.assertIn(COMMITS, text)
        self.assertNotIn("### Retrying", text)
        self.assertNotIn("**Warning:**", text)

    def test_results_can_be_read_back(self):
        results = {"package": result(), "host": result("failure", "run finished with: failure")}
        text = describe(results)
        self.assertEqual(results, report.parse_results(report.read_comment(text, "artifact-bump-state")))
        self.assertEqual("hash", report.read_comment(text, "artifact-bump-snapshots"))

    def test_retry_failed_components(self):
        text = describe({"package": result(), "host": result(), "containers": result("failure")})
        self.assertIn("  -f artifact_branch=artifact-bump/test \\\n"
                      "  -f all_components=false -f containers=true\n```", text)

    def test_retry_without_saved_package_result(self):
        text = describe({"containers": result("failure")})
        self.assertIn("-f all_components=false -f containers=true -f package=true\n", text)
        # IPA images do not depend on the package snapshots.
        text = describe({"ipa": result("failure")})
        self.assertIn("-f all_components=false -f ipa=true\n", text)

    def test_retry_without_commits(self):
        text = describe({"ipa": result("failure")}, commits="", pr_exists=False)
        self.assertNotIn("-f artifact_branch", text)
        # The branch must be reused if a build could still update it.
        text = describe({"ipa": result("timed out", "the run may still be in progress")}, commits="", pr_exists=False)
        self.assertIn("-f artifact_branch", text)

    def test_package_failure(self):
        self.assertIn("**Warning:**", describe({"package": result("failure")}))


class TestResults(unittest.TestCase):

    def combine(self, previous_outdated=False, current_outdated=False):
        results = report.combine_results(
            {"ipa": result(), "host": result(), "containers": result("failure")}, {"ofed": result()},
            ["host", "containers", "ofed"], previous_outdated, current_outdated)
        return {component: value["status"] for component, value in results.items()}

    def test_combine(self):
        self.assertEqual({"ipa": "success", "host": "success", "containers": "failure", "ofed": "success"},
                         self.combine())

    def test_snapshots_changed_since_previous_run(self):
        self.assertEqual({"ipa": "success", "host": "outdated", "containers": "failure", "ofed": "success"},
                         self.combine(previous_outdated=True))

    def test_snapshots_changed_during_builds(self):
        self.assertEqual({"ipa": "success", "host": "outdated", "containers": "failure", "ofed": "outdated"},
                         self.combine(current_outdated=True))

    def test_invalid_results(self):
        for text in ("", "{", "[]", '{"host": 1}', '{"host": {"status": "success"}}'):
            with self.subTest(text), self.assertRaises(ValueError):
                report.parse_results(text)


class TestDescriptionCommand(unittest.TestCase):

    def run_command(self, dispatched_snapshots):
        """Run the command twice, and return the results saved for the last step of the workflow."""
        files = {
            # The package and OFED results are from an earlier run.
            "previous.json": json.dumps({"package": result(bump_run="1"), "ofed": result(bump_run="1")}),
            "snapshots.hash": "old\n",
            "dispatched.hash": dispatched_snapshots + "\n",
            "host.status": "success\n",
            "host.detail": "\n",
            "containers.status": "failure\n",
            "containers.detail": "run finished with: failure\n",
        }
        args = argparse.Namespace(commits=COMMITS, snapshots="new", pr_number="1")
        with tempfile.TemporaryDirectory() as directory:
            state_dir = pathlib.Path(directory)
            for name, text in files.items():
                (state_dir / name).write_text(text)
            descriptions = []
            for _ in range(2):
                with contextlib.redirect_stdout(io.StringIO()) as output:
                    report.pr_description_command(args, ENV, state_dir)
                descriptions.append(output.getvalue())
            self.assertEqual(descriptions[0], descriptions[1])
            self.assertIn("| `ofed` | outdated |", descriptions[0])
            return {path.name: path.read_text() for path in state_dir.iterdir()
                    if path.suffix in (".status", ".detail")}

    def test_outdated_build_is_saved(self):
        self.assertEqual({
            "host.status": "outdated\n",
            "host.detail": "built before the latest package snapshots\n",
            "containers.status": "failure\n",
            "containers.detail": "run finished with: failure\n",
        }, self.run_command(dispatched_snapshots="old"))

    def test_outdated_build_of_earlier_run_is_not_saved(self):
        self.assertEqual({
            "host.status": "success\n",
            "host.detail": "\n",
            "containers.status": "failure\n",
            "containers.detail": "run finished with: failure\n",
        }, self.run_command(dispatched_snapshots="new"))


class TestReleaseNote(unittest.TestCase):

    def test_no_changes(self):
        self.assertEqual("", report.release_note(lambda filename: ""))

    def test_items(self):
        diffs = {
            "pulp-repo-versions.yml": (
                "+++ b/etc/kayobe/pulp-repo-versions.yml\n"
                "-stackhpc_pulp_repo_a_version: 20270101T000000\n"
                "+stackhpc_pulp_repo_a_version: 20261230T140830\n"
                "+stackhpc_pulp_repo_b_version: 20261223T205231\n"
                "+stackhpc_pulp_repo_doca_rhel10_3_modules_version: 20261231T211618\n"),
            "stackhpc.yml": '+stackhpc_amphora_image_version: "2026.1-20261230T184424"\n',
        }
        self.assertEqual("""---
features:
  - |
    The package repository snapshots have been updated. The newest is from 2026-12-30.
  - |
    The Octavia Amphora image was rebuilt on 2026-12-30.
  - |
    The OFED kernel modules were rebuilt on 2026-12-31.
""", report.release_note(lambda filename: diffs.get(filename, "")))

    def test_version_without_date(self):
        diffs = {"stackhpc.yml": '+stackhpc_amphora_image_version: "custom"\n'}
        self.assertIn("    The Octavia Amphora image was rebuilt.\n",
                      report.release_note(lambda filename: diffs.get(filename, "")))


if __name__ == "__main__":
    unittest.main()
