# Campaign contract · v1

Write UTF-8 files to `promote-output/` in the target project, or in the working directory for a URL-only project. Use a user-specified output location if provided. Reserve a fresh directory before writing. If the default is already occupied, use the next available `promote-output-2/`, `promote-output-3/`, etc. Keep the original media in place.

Each package has `brief.md`, `distribution.md`, `manifest.json`, and one nonempty Markdown file per selected platform under `posts/`. In distribution, identify which draft and media to use, where to post it, what to check, and which destinations to skip. Distinguish a verified platform rule from a writing suggestion.

The following illustrates the exact manifest shape for a text-only campaign. Replace the sample values with actual project evidence.

```json
{
  "schema_version": 1,
  "status": "draft",
  "project": "Pocket Index",
  "release": null,
  "video": {
    "mode": "none",
    "outcome": "none",
    "reference": null,
    "note": "Text-only campaign requested."
  },
  "posts": {
    "dev": "posts/dev.md",
    "github": "posts/github.md"
  }
}
```

- `release` is null for a project-wide campaign. Otherwise use an object with a nonempty `label` and `source`, such as a verified tag and its commit hash, or the URL/section of the supplied release notes.
- `video.mode` is the requested mode. The outcome for `none` is `none`. For `auto`, use `existing`, `generated`, or `none`. For `existing`, use `existing` or `unavailable`. For `generate`, use `generated` or `unavailable`.
- For existing or generated videos, `reference` is a nonempty media URL, local path relative to the campaign directory, or an attachment/private-input label. Otherwise it is null. In `note`, describe what was verified, or the reason the campaign has no video.
- `posts` maps each selected canonical platform ID to `posts/<id>.md`, relative to the campaign directory. Its keys are the complete platform selection. All campaigns produced by this skill have `status` set to `draft`.
- For a selected DEV destination, include a `dev_review` object recording the specific draft's `status` (eligible, conditional, excluded or unverified) and explanatory `note`. For verified decisions include a direct DEV rules URL in `source` and the actual ISO review date in `checked_on`. The publisher treats older manifests without this optional field as unverified.
- For a GitHub release, include a `github_review` with the same status, note and date conventions. Identify the reviewed `repository` as `OWNER/REPO` and cite its release instructions or other applicable maintainer guidance in `source`. An absent review is unverified. Record the tag's full commit SHA in `release.commit`. Existing campaigns can also supply a single full SHA in `release.source`.
- For Hacker News, `posts/hackernews.md` holds private maker notes. Record the destination decision in `hackernews_review` with the same status, note and date conventions. For a verified review cite the [HN guidelines](https://news.ycombinator.com/newsguidelines.html) or [Show HN guidelines](https://news.ycombinator.com/showhn.html). The manual handoff treats an absent review as unverified.

From any working directory, run the script from the **installed skill folder**, passing the actual output directory. Quote both paths if needed.

New campaigns include `"strategy": "strategy.md"`. Older v1 packages can omit it. For Reddit, keep `posts/reddit.md` as the index and add a `reddit_drafts` object keyed by lowercase subreddit name (without `r/`). Each entry has `path`, `status`, and `note`. Use `posts/reddit/<name>.md`. Eligible and conditional reviews also require a direct community rules or designated-thread URL in `source` and the ISO date in `checked_on`. Omit excluded drafts and document the decision in distribution. Example entry:

```json
"reddit_drafts": {
  "sideproject": {
    "path": "posts/reddit/sideproject.md",
    "status": "unverified",
    "note": "Hold until the maker confirms current rules and the correct flair."
  }
}
```

For new DEV and GitHub publications, review dates must be today or within the previous 30 UTC calendar days. When renewing a review, check the live rules, revise the draft if necessary, and preview again for a new approval.

```sh
python "<skill-folder>/scripts/check_campaign.py" "<campaign-directory>"
```

The checker validates package structure, manifest fields, mode/outcome consistency, and the files listed under `posts/`. The agent reviews claim accuracy, the media itself, copy quality and destination rules.

### Cite source for a release claim

When a draft makes a product claim backed by an inspected Git revision, include a `source_evidence` array in the manifest. Pin the full Git commit hash in `release.commit`, or in `release.source` if that field contains only the hash. Use a short, exact quote from the registered draft, the path from the repository root with forward slashes, and a short UTF-8 excerpt from the file at that commit. Choose material that can travel with the campaign. Each record can point to a platform post or an individual Reddit draft.

```json
"source_evidence": [
  {
    "draft": "posts/reddit/agentskills.md",
    "claim": "Generating the draft uses your existing agent session.",
    "source_path": "README.md",
    "excerpt": "It uses your existing agent session and requires no separate AI API key."
  }
]
```

The standard package check matches each recorded claim to its draft. To also match every excerpt to the committed file, run the command below with a checkout containing the recorded commit. This mode requires at least one evidence record. Earlier v1 packages and campaigns based on other kinds of evidence can use the standard check.

```sh
python "<skill-folder>/scripts/check_campaign.py" "<campaign-directory>" --source-repo "<project-checkout>"
```

Review the surrounding source to decide whether it supports the meaning and scope of the claim.
