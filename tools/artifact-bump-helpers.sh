# Functions used by .github/workflows/bump-all-artifacts.yml, which sets the
# environment variables that are used here. This file is sourced, not executed.
#
# Each component has these files in STATE_DIR:
#   COMPONENT.status and COMPONENT.detail: its result, set by record. The
#     pr-description command of the report updates it if the build is outdated.
#   COMPONENT.url: the run that builds it, set by dispatch
#   COMPONENT.finished: exists once that run has finished

# record COMPONENT STATUS [DETAIL]
# Record the result of a component. Only "success" is a success. The report
# looks for "still be in progress" in DETAIL.
record() {
  echo "$2" > "$STATE_DIR/$1.status"
  echo "${3:-}" > "$STATE_DIR/$1.detail"
  echo "$1: $2${3:+ ($3)}"
}

# requested COMPONENT
# Check whether a component was requested in this run.
requested() {
  [[ " $COMPONENTS " == *" $1 "* ]]
}

# workflow_for COMPONENT
# Print the name of the workflow in this repository that builds a
# component.
workflow_for() {
  case "$1" in
    ipa) echo ipa-image-build.yml ;;
    host) echo overcloud-host-image-build.yml ;;
    containers) echo stackhpc-container-image-build.yml ;;
    amphora) echo amphora-image-build.yml ;;
    ofed) echo package-build-ofed.yml ;;
    *) return 1 ;;
  esac
}

# find_pr
# Print the number of the open pull request for the preparation branch,
# if there is one.
find_pr() {
  gh pr list \
    --repo "$GITHUB_REPOSITORY" \
    --head "$TARGET_BRANCH" \
    --base "$RELEASE_BRANCH" \
    --state open \
    --json number,isCrossRepository \
    --jq '[.[] | select(.isCrossRepository | not) | .number][0] // empty'
}

# fetch BRANCH...
# Fetch branches, retrying so that a brief outage does not lose results.
fetch() {
  local attempt
  for attempt in 1 2 3 4 5; do
    git fetch origin "$@" && return 0
    sleep $((attempt * 5))
  done
  return 1
}

# snapshots_hash
# Hash package snapshots while ignoring OFED module snapshots, which
# are updated by the OFED workflow itself.
snapshots_hash() {
  git show "origin/$TARGET_BRANCH:etc/kayobe/pulp-repo-versions.yml" |
    grep -v '_modules_' |
    git hash-object --stdin
}

# dispatch COMPONENT REPO WORKFLOW REF [-f INPUT=VALUE...]
# Dispatch a workflow, and save the URL of the run that was created.
dispatch() {
  local component=$1 repo=$2 workflow=$3 ref=$4 result=1
  local url_file="$STATE_DIR/$component.url"
  shift 4
  if (( $(date +%s) >= DEADLINE )); then
    record "$component" "not run" "no time left to run $workflow"
    return 1
  fi
  # This is only the result if the job is cancelled during the request.
  record "$component" starting "$workflow may still be in progress"
  # If this job is cancelled during the request, bash waits for the request to
  # finish before exiting. The URL is saved, so the run can be cancelled too.
  trap 'exit 130' INT TERM
  # NOTE: This prints the URL of the new run, since gh 2.87.0.
  if ! gh workflow run "$workflow" --repo "$repo" --ref "$ref" "$@" > "$url_file"; then
    echo "::error::Failed to dispatch $workflow in $repo on $ref"
    # GitHub may have accepted the request, e.g. if the response was lost.
    record "$component" failure "failed to dispatch $workflow, but it may still be in progress"
  elif [[ ! -s "$url_file" ]]; then
    echo "::error::$workflow was dispatched but GitHub did not return a run URL, so the run cannot be tracked or cancelled"
    record "$component" failure "unable to identify the $workflow run, so it may still be in progress"
  else
    record "$component" running "$(cat "$url_file")"
    result=0
  fi
  trap - INT TERM
  return "$result"
}

# dispatch_build COMPONENT [-f INPUT=VALUE...]
# Dispatch the workflow in this repository that builds a component.
dispatch_build() {
  local component=$1
  shift
  dispatch "$component" "$GITHUB_REPOSITORY" "$(workflow_for "$component")" \
    "$TARGET_BRANCH" -f "update_branch=$TARGET_BRANCH" "$@"
}

# run_path COMPONENT
# Print the API path of the run started by dispatch.
run_path() {
  sed 's|^https://github.com/|repos/|' "$STATE_DIR/$1.url"
}

# wait_for COMPONENT
# Wait for the run started by dispatch, and record its result. Uses one API
# request per minute.
wait_for() {
  local component=$1 path conclusion errors=0
  path=$(run_path "$component")
  while true; do
    # The conclusion is empty until the run has completed.
    if conclusion=$(gh api "$path" --jq '.conclusion // ""'); then
      errors=0
      if [[ -n "$conclusion" ]]; then
        break
      fi
    else
      errors=$((errors + 1))
      if [[ "$errors" -ge 10 ]]; then
        echo "::error::Unable to query the $component run"
        record "$component" unknown "unable to query the run, so it may still be in progress"
        return 1
      fi
    fi
    if (( $(date +%s) >= DEADLINE )); then
      echo "::error::Timed out waiting for the $component run"
      record "$component" "timed out" "the run may still be in progress"
      return 1
    fi
    sleep 60
  done
  touch "$STATE_DIR/$component.finished"
  if [[ "$conclusion" != "success" ]]; then
    echo "::error::$component run finished with: $conclusion"
    record "$component" failure "run finished with: $conclusion"
    return 1
  fi
  record "$component" success
}
