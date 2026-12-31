===========================
StackHPC OpenStack Releases
===========================

StackHPC Kayobe Configuration provides tagged releases to ensure stability and
consistency in deployments. These releases are created by following the
workflow below and are processed by SKC release managers. The artifact refresh
workflow currently targets ``stackhpc/2025.1`` and ``stackhpc/2026.1``;
component availability depends on the child workflows present on each branch.

The release candidate and stable-release steps below describe the current
2026.1 process. For ``stackhpc/2025.1``, open pull requests directly against
the release branch; merging there tags and publishes a release automatically
through ``tag-and-release.yml``.

Release cadence
===============

StackHPC OpenStack will have a new release at least every 3 months. Release
candidates may be branched up to 3 weeks before release to ensure sufficient
testing. Essential bug and security fixes may be backported to stable if
required.

Release candidate
=================

``stackhpc-rc/<current_release>`` is the release candidate branch. This branch
is deleted following a stable release merge. To branch a release candidate; run
the ``stackhpc-release.yml`` CI workflow. This will create a merge request
targeting ``stackhpc-dev/<current_release>`` into
``stackhpc-rc/<current_release>``.

Release Train
-------------

After a release candidate is branched, Release Train needs to be prepared for
the upcoming release. The
`Bump all artifacts workflow
<https://github.com/stackhpc/stackhpc-kayobe-config/actions/workflows/bump-all-artifacts.yml>`_
automates the preparation of a PR containing the refreshed artifacts.

Run it from the release branch and leave ``artifact_branch`` empty to create a
new preparation branch. The workflow can refresh package snapshots and build
the artifact components whose child workflows support preparation-branch
updates. Components without that interface are reported and skipped rather
than dispatched with incompatible inputs when ``all_components`` is selected;
explicitly selecting an unsupported component fails with an actionable error.

The workflow records the preparation branch and component results in the PR. If
a component fails or times out, wait for its build to finish or cancel it, then
run the command in the ``Retrying`` section of the PR description. If no
changes were committed, no PR is created; use the command in the workflow run
summary instead, which may start a new preparation branch. Selecting
``all_components`` is not required for a retry.

OFED version changes, such as a new DOCA version or Rocky minor release, remain
intentional configuration changes and must be made on the preparation branch
before resuming the relevant components.

Merging the PR triggers the promotion workflows for the refreshed artifacts, via
``stackhpc-promote.yml``. After merging, check that they succeed.

The workflow also generates a release note listing the refreshed artifacts and
when they were built, and updates it when the workflow is run again for the
same preparation branch. Edit the note to add anything operators need to know,
such as CVE fixes. Once edited, it is no longer updated automatically.

For an older release, first backport the workflow changes and all child
workflow changes it dispatches to that release branch. Check that the release
has matching workflow inputs, image/version files, package snapshot variable
names, supported distributions, and required runner/environment
configuration; do not assume that a newer workflow can run unchanged against
an earlier release. The ``stackhpc/2025.1`` backport adapts the child
workflows for preparation-branch updates while preserving its Rocky 9, Rocky
10, and Ubuntu matrices; older releases may still need components omitted.

Syncing package repositories
^^^^^^^^^^^^^^^^^^^^^^^^^^^^

In the ``stackhpc-release-train`` repository; run a full package sync
(``package-sync.yml``) with Ark. To get an updated package repository versions
for SKC run ``package-update-kayobe.yml``, then commit this to the development
branch.

More information on Release Train workflows is available in the
``stackhpc-release-train`` repository:
https://github.com/stackhpc/stackhpc-release-train/blob/main/docs/usage/content-workflows.md#syncing-package-repositories

DOCA
^^^^

It's likely that with the latest package sync, a newer kernel version will be
available. To ensure DOCA compatibility with the available kernel version, run
the ``package-build-ofed.yml`` workflow. This workflow must be run after new
package versions are commited to ensure modules are built for the correct
kernel. Commit the new DOCA releases to development in
``pulp-repo-versions.yml``.

IPA
^^^

Note: Release Train IPA uses CentOS Stream 9 and 10 as bases, so will not use
newer kernel and package versions bumped in ``pulp-repo-versions.yml``.

To build new IPA images from the latest package sync; run the
``ipa-image-build.yml`` and ``ipa-image-promote.yml`` workflows. Commit the new
IPA release to development in ``pulp-ipa-image-versions.yml``.

Amphora
^^^^^^^

To build new Amphora images from the latest package sync; run the
``amphora-image-build.yml`` and ``amphora-image-promote.yml`` workflows. Commit
the new IPA release to the development branch in ``stackhpc.yml`` as
``stackhpc_amphora_image_version``.

Host images
^^^^^^^^^^^

To build new host images from the latest package sync; run the
``overcloud-host-image-build.yml`` and ``overcloud-host-image-promote.yml``
workflows. Commit the new host image releases to the development branch in
``pulp-host-image-versions.yml``.

Container images
^^^^^^^^^^^^^^^^

A full Kolla container image rebuild is required for a new release. (Note:
Ensure hotfix or backport images in ``kolla-image-tags.yml`` aren't overwritten
unless the patched image is either not needed or is available in upstream or
downstream ``stackhpc/<current_release>`` fork sources).

Run a full ``stackhpc-container-image-build.yml`` workflow to ensure new images
are built.

Image builds could fail due to a critical CVE detection. This should either be
mitigated in the Kolla source or (if the bug is deemed to not be an issue), an
exemption aadded to ``allowed-vulnerabilities.yml``.

Multinode testing
-----------------

Multinode testing should be completed before a release candidate is merged. To
begin a multinode test; run the ``stackhpc-multinode.yml`` workflow with
default options. More extensive multinode testing should be done following
release candiate merge including: Ubuntu testing; ML2/OVS testing; upgrades
etc.

Stable release
==============

Following sufficient testing of a release candidate (usually 2-3 weeks) a
stable release can be made. Run the ``stackhpc-release.yml`` workflow to create
a merge request of RC ``stackhpc-rc/current_release>`` targeting stable
``stackhpc/<current_release>``.

Ensure all CI passes and a release manager reviews before merging. It's
encouraged to repeat a basic multinode test to ensure testing consistency
before merging. Once merged, the ``stackhpc-rc/<current_release>`` branch can
be deleted.

For ``stackhpc/2026.1``, releases are created manually following a merge. A
release manager should use the GitHub release tool to create a new tagged
release, and the automatic release notes tool to populate the release notes
with a changelog. The ``stackhpc/2025.1`` branch instead uses
``tag-and-release.yml`` to tag and publish releases automatically after merge.
