#!/usr/bin/env python3

"""Write the pull request description and release note for artifact bumps.

This is used by .github/workflows/bump-all-artifacts.yml, which sets the
environment variables that are used here. The result of each component is a
dict of strings:

    status: "success", or a description of what went wrong
    detail: more information, or empty
    url: the workflow run that built the component, or empty
    bump_run: the ID of the bump-all-artifacts run that requested it

Results are saved in a comment in the pull request description, so that
retrying some components does not lose the results of the others.
"""

import argparse
import json
import os
import pathlib
import re
import subprocess
import sys

import jinja2

COMPONENTS = ["package", "ipa", "host", "containers", "amphora", "ofed"]

# File in etc/kayobe, pattern matching the versions in it, release note text,
# and the text that goes before the date of the newest version.
RELEASE_NOTE_ITEMS = [
    ("pulp-repo-versions.yml", r"(?!.*_modules_)stackhpc_",
     "The package repository snapshots have been updated", ". The newest is from "),
    ("pulp-ipa-image-versions.yml", r"stackhpc_",
     "The Ironic Python Agent (IPA) images were rebuilt", " on "),
    ("pulp-host-image-versions.yml", r"stackhpc_",
     "The overcloud host images were rebuilt", " on "),
    ("kolla-image-tags.yml", r"    [a-z0-9-]+: ",
     "The Kolla container images were rebuilt", " on "),
    ("stackhpc.yml", r"stackhpc_amphora_image_version:",
     "The Octavia Amphora image was rebuilt", " on "),
    ("pulp-repo-versions.yml", r".*_modules_",
     "The OFED kernel modules were rebuilt", " on "),
]


def read_comment(description, name):
    """Return the value saved in a comment in the description, or None."""
    values = re.findall(rf"^<!-- {name}: (.*) -->$", description, re.MULTILINE)
    return values[-1] if values else None


def parse_results(text):
    """Parse saved results, raising ValueError if they are not valid."""
    results = json.loads(text)
    if not isinstance(results, dict):
        raise ValueError("expected an object")
    for result in results.values():
        if not isinstance(result, dict) or not all(
                isinstance(result.get(key), str)
                for key in ("status", "detail", "url", "bump_run")):
            raise ValueError("invalid result")
    return results


def mark_outdated(results, dependents):
    """Mark successful builds as outdated if they used older snapshots."""
    for component in dependents:
        if results.get(component, {}).get("status") == "success":
            results[component]["status"] = "outdated"
            results[component]["detail"] = "built before the latest package snapshots"


def combine_results(results, current, dependents, previous_outdated, current_outdated):
    """Combine the results of this run with those of previous runs."""
    if previous_outdated:
        mark_outdated(results, dependents)
    results.update(current)
    if current_outdated:
        mark_outdated(results, dependents)
    return results


def failed_components(results):
    return [name for name, result in results.items() if result["status"] != "success"]


def components_to_retry(results, dependents, commits):
    retry = failed_components(results)
    # Results are only saved if there are commits to propose in a PR. Without a
    # saved package result, the next run refuses to build the components that
    # depend on it.
    package_saved = commits and "package" in results
    if not package_saved and "package" not in retry and set(retry) & set(dependents):
        retry.append("package")
    return retry


def pr_description(results, env, commits, snapshots, pr_exists):
    """Render PR_TEMPLATE, which is set in the workflow."""
    in_progress = any("still be in progress" in result["detail"] for result in results.values())
    # Start again on a new branch if nothing was committed to this one.
    keep_branch = pr_exists or commits or in_progress
    if keep_branch:
        retry = components_to_retry(results, env["SNAPSHOT_DEPENDENTS"].split(), commits)
    else:
        retry = failed_components(results)
    template = jinja2.Template(env["PR_TEMPLATE"], trim_blocks=True, lstrip_blocks=True,
                               keep_trailing_newline=True, undefined=jinja2.StrictUndefined)
    return template.render(
        env,
        all_components=COMPONENTS,
        commits=commits,
        failed=failed_components(results),
        keep_branch=keep_branch,
        results=results,
        retry_inputs=" ".join(f"-f {component}=true" for component in retry),
        runs_url=f"{env['GITHUB_SERVER_URL']}/{env['GITHUB_REPOSITORY']}/actions/runs",
        saved_results=json.dumps(results, separators=(",", ":"), ensure_ascii=False),
        snapshots=snapshots)


def release_note(read_diff):
    """Return a release note, or an empty string if no versions changed.

    read_diff returns the changes to a file in etc/kayobe.
    """
    items = []
    for filename, pattern, text, date_prefix in RELEASE_NOTE_ITEMS:
        versions = re.findall(rf"^\+{pattern}.*", read_diff(filename), re.MULTILINE)
        if not versions:
            continue
        # The newest date in the versions, e.g. 20261230T184640.
        dates = re.findall(r"(\d{4})(\d{2})(\d{2})T\d{6}", "\n".join(versions))
        date = date_prefix + "-".join(max(dates)) if dates else ""
        items.append(f"  - |\n    {text}{date}.\n")
    return "---\nfeatures:\n" + "".join(items) if items else ""


# Commands. These read and write files in STATE_DIR.


def load_command(args, env, state_dir):
    """Save the results of previous runs in previous.json."""
    previous = {}
    description = sys.stdin.read().replace("\r", "")
    saved = read_comment(description, "artifact-bump-state")
    snapshots = read_comment(description, "artifact-bump-snapshots")
    if saved:
        try:
            previous = parse_results(saved)
        except ValueError:
            sys.exit("::error::Unable to read the previous results. Fix or remove the artifact-bump-state comment "
                     f"in the description of pull request #{args.pr_number}, then retry.")
    elif args.pr_number:
        print(f"::warning::No previous results were found in the description of pull request #{args.pr_number}")
    if snapshots:
        (state_dir / "snapshots.hash").write_text(snapshots + "\n")
    # A newly generated branch starts from the release branch's package
    # snapshots when package refresh was not requested.
    package_requested = "package" in env["COMPONENTS"].split()
    if env["GENERATED"] == "true" and not package_requested:
        previous["package"] = {"status": "success", "detail": "unchanged from the release branch",
                               "url": "", "bump_run": env["GITHUB_RUN_ID"]}
    if not package_requested:
        # The workflow checks this before building from the snapshots.
        status = previous.get("package", {}).get("status", "missing")
        (state_dir / "package.status").write_text(status + "\n")
    text = json.dumps(previous, indent=2)
    (state_dir / "previous.json").write_text(text + "\n")
    print(text)


def pr_description_command(args, env, state_dir):
    """Print the pull request description, and save the final results of this run."""
    def read(name):
        path = state_dir / name
        return path.read_text().strip() if path.exists() else ""

    def current_result(component):
        return {"status": read(f"{component}.status"), "detail": read(f"{component}.detail"),
                "url": read(f"{component}.url"), "bump_run": env["GITHUB_RUN_ID"]}

    # The snapshots that the builds of previous runs, and of this run, used.
    previous_snapshots = read("snapshots.hash")
    dispatched_snapshots = read("dispatched.hash")
    results = combine_results(
        results=json.loads(read("previous.json")),
        current={component: current_result(component) for component in env["COMPONENTS"].split()},
        dependents=env["SNAPSHOT_DEPENDENTS"].split(),
        previous_outdated=previous_snapshots not in ("", args.snapshots),
        current_outdated=dispatched_snapshots not in ("", args.snapshots))
    # The last step of the workflow fails if any of these are not a success.
    for component in env["COMPONENTS"].split():
        (state_dir / f"{component}.status").write_text(results[component]["status"] + "\n")
        (state_dir / f"{component}.detail").write_text(results[component]["detail"] + "\n")
    print(pr_description(results, env, args.commits, args.snapshots, bool(args.pr_number)), end="")


def release_note_command(args, env, state_dir):
    """Print a release note, or nothing if no versions changed."""
    def read_diff(filename):
        return subprocess.check_output(
            ["git", "diff", "-U0", f"origin/{env['RELEASE_BRANCH']}...origin/{env['TARGET_BRANCH']}",
             "--", f"etc/kayobe/{filename}"], text=True)

    print(release_note(read_diff), end="")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(required=True)
    load = commands.add_parser("load", help="save the results in the pull request description read from stdin")
    load.set_defaults(func=load_command)
    description = commands.add_parser("pr-description", help="print the pull request description")
    description.add_argument("--commits", required=True, help="Markdown list of commits, or empty")
    description.add_argument("--snapshots", required=True, help="hash of the current package snapshots")
    description.set_defaults(func=pr_description_command)
    note = commands.add_parser("release-note", help="print a release note")
    note.set_defaults(func=release_note_command)
    for command in (load, description):
        command.add_argument("--pr-number", required=True, help="number of the existing pull request, or empty")
    args = parser.parse_args()
    args.func(args, os.environ, pathlib.Path(os.environ["STATE_DIR"]))


if __name__ == "__main__":
    main()
