# GitHub Releases

Run `scripts/github_release.py` from the installed skill directory with Python 3.9 or later. A campaign needs a GitHub draft and a named release. Resolve the exact repository, tag and commit from the project. For a prerelease, add `--prerelease` to preview, publish or track.

## Publish a release

1. Check the repository's release instructions and maintainer expectations. Record the actual decision in the [campaign manifest](campaign.md) and distribution.md. Only a review marked eligible for this repository permits publication.
2. Run `python scripts/github_release.py preview CAMPAIGN --repo OWNER/REPO --account LOGIN`. Show the user the full title and notes, repository, publishing account, commit, tag, release type and immediate publication timing. The request asks GitHub to leave its latest-release designation alone.
3. Obtain explicit approval of this preview. With a user token for the approved login in `GITHUB_TOKEN`, run `python scripts/github_release.py publish CAMPAIGN --repo OWNER/REPO --account LOGIN --approve DIGEST`. The token needs repository contents write access. The script verifies the authenticated user and resolves the remote tag, including annotated tags, to the reviewed commit. A missing tag stops publication. GitHub can recreate a tag at the supplied commit if someone deletes it between the check and the POST, so coordinate concurrent tag changes with maintainers. [GitHub release API](https://docs.github.com/en/rest/releases/releases#create-a-release)

The script creates a release and returns its ID and URL. It never edits an existing release or uploads assets. An old draft without the two headings can be reformatted while preserving its author's text. If its release evidence lacks a full SHA, verify the commit before adding it to the manifest.

## Existing releases and recovery

Use `python scripts/github_release.py track CAMPAIGN --repo OWNER/REPO --account AUTHOR` for a release already published by that author. It verifies the release title, body, type, repository, author and tag commit, then saves a local receipt. This works for campaigns started by the release-event workflow. Public releases can be tracked and measured without a token. Private releases require read access.

Keep `github-distribution.sqlite3` with the campaign. `status CAMPAIGN` reports draft, pending or published. After a timeout, `reconcile CAMPAIGN` looks up the release using the saved preview and records a matching publication. It performs only reads on GitHub. If the account owner verifies that the attempted publication is absent, `confirm-absent CAMPAIGN --attempt ATTEMPT_ID` clears that pending local reservation. Obtain fresh approval before another send.

## Engagement

`metrics CAMPAIGN` records a UTC sample of release reactions and the cumulative download counts across attached release assets. GitHub's generated source archives are outside the asset count. Removing or replacing an asset can reduce the total. `compare FIRST_CAMPAIGN SECOND_CAMPAIGN` reads both latest local samples and reports second minus first for each count. Add `--age-day 1` to select observations taken 24 to under 48 hours after each release. Include publication and observation times when explaining the comparison. [GitHub release assets](https://docs.github.com/en/rest/releases/assets#list-release-assets)
