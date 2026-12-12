# promote.

Turn a shipped project or a specific release into a launch campaign from inside your coding agent. Promote reads the project, checks the evidence for its claims, and writes posts for the platforms you choose. It uses your existing agent session and requires no separate AI API key.

## Use it in a project

From the project you want to promote, run:

```sh
npx skills add https://github.com/timeqx/promote --skill promote
```

Select your coding agent when prompted. For a versioned offline install, extract `promote-skill.zip` from a release into one of the directories below. You can also extract the [bundled ZIP](promote-skill.zip) or copy the [skill folder](skills/promote). The installed path ends in `skills/promote/SKILL.md`. [GitHub releases](https://github.com/timeqx/promote/releases) · [Skills installer](https://github.com/vercel-labs/skills)

| Agent | Project skill directory |
| --- | --- |
| [Codex](https://developers.openai.com/codex/skills/) | `.agents/skills/` |
| [Claude Code](https://code.claude.com/docs/en/skills) | `.claude/skills/` |
| [Cursor](https://cursor.com/docs/context/skills) | `.cursor/skills/` |
| [OpenCode](https://opencode.ai/docs/skills/) | `.opencode/skills/` |

Open the project in your agent and ask:

> Use the promote skill for this project. Reuse the demo I attached and draft posts for Reddit, DEV and LinkedIn.

In Codex, select `$promote`. In agents with slash-skill invocation, use any of these prompts:

```text
/promote
/promote --video ./demo.mp4
/promote --release v1.2.0 --platforms github,dev
/promote --video-mode none
```

The default `auto` mode looks for an existing video first. Choose `existing` to reuse media, `generate` to request a fresh Brag render, or `none` for text only. If a requested video is unavailable, the package records what is missing and still includes the text drafts. Generation uses the separately installed [Brag skill](https://github.com/latent-spaces/brag).

## The campaign

Open `strategy.md` for the recommended destinations, audience fit and posting conditions. In `brief.md` you can trace product claims to source. The `posts/` directory contains the selected drafts, including individual subreddit drafts when their audience or rules differ. In `distribution.md`, the agent records rules, sources and any manual checks.

`manifest.json` identifies the release, draft files, and media reference. Existing videos stay where they are. New runs keep prior campaign directories. Publication is a separate, explicitly approved action.

To repeat the package check locally, run this from the Promote source directory with Python 3:

```sh
python skills/promote/scripts/check_campaign.py path/to/promote-output
```

For a Git-backed release, the manifest can pair exact wording from a draft with a source excerpt. Pass the project's local checkout to check both quotes against the draft and the recorded commit. This command checks Promote's own launch campaign.

```sh
python skills/promote/scripts/check_campaign.py examples/promote --source-repo .
```

The check identifies the draft or source file when a quote has changed. The reviewer decides whether the cited passage supports the claim.

### Promote launches itself

The [complete campaign](examples/promote) uses the public 0.4.0 source snapshot. Follow the [Reddit community handoffs](examples/promote/posts/reddit.md), read the [DEV technical article](examples/promote/posts/dev.md), or see the [LinkedIn post](examples/promote/posts/linkedin.md). The [launch strategy](examples/promote/strategy.md) explains which destinations to try and which need a maker review.

![Terminal demo showing the example campaign passing validation, its DEV preview and its offline campaign report](docs/campaign-demo.gif)

## Optional Rust CLI

The release workflow packages a native CLI for each tested runner OS and architecture. Place the matching executable on PATH as `promote` (Windows: `promote.exe`) and set its execute bit on Unix. To build locally, run `cargo install --path . --locked` from the Promote source directory. Each command prints JSON.

| Command | Result |
| --- | --- |
| `promote release v1.2.0` | Exact local tag, its commit and the current project defaults. Omit the tag to find the nearest tag on the first-parent history of HEAD. Requires Git. |
| `promote config` | Validated project defaults. With no config file, the agent chooses platforms and uses automatic video selection. |
| `promote history` | Summaries of numbered campaign directories in the current project, in run order. An incomplete or unreadable manifest appears under `issues`. Use the package checker to validate individual drafts. |
| `promote media ./demo.mp4` | Video stream codec, dimensions and container metadata for a local file. Requires `ffprobe` on PATH. |

Set defaults in a `.promote.json` file at the project root. Individual campaign requests override these values.

```json
{
  "platforms": ["github", "dev"],
  "video_mode": "existing"
}
```

The [GitHub Actions workflow](.github/workflows/release-context.yml) attaches a `promote-release-context` artifact to the workflow run when a GitHub release is published or a maintainer runs the workflow for a tag. Download the JSON and give it to the agent with the project. To use the [composite action](action.yml) from another repository, check out the target project's full Git history and reference this action at its published repository and revision. Its `tag` input names the exact release. Its `path` output points to the resulting JSON on the runner.

To generate drafts on a Linux runner, enable `generate` on the manual workflow and supply the `OPENAI_API_KEY` repository secret. A calling workflow can pass `generate: 'true'` and the `openai-api-key` input to the composite action. Codex reads the tagged source and returns a text-only campaign. A separate step verifies the release identity, campaign files and cited draft and source excerpts before exposing `campaign-path`. Download the `promote-campaign` artifact to review. This opt-in run uses the supplied OpenAI account.

## Publish and measure a DEV article

Ask the agent to preview the campaign's DEV article for your username. It shows the complete post, its destination rules review, and requests approval before publishing. A draft needs an eligible review in its manifest. Older campaigns can be previewed while that review is pending. For direct use, run these commands from the installed skill folder with Python 3.9 or later. Replace the campaign paths with your own.

```sh
python scripts/dev.py preview ../promote-output --account myusername
python scripts/dev.py publish ../promote-output --account myusername --approve REVIEWED_DIGEST
python scripts/dev.py metrics ../promote-output
python scripts/dev.py compare ../promote-output ../promote-output-2
```

Publishing reads the personal account's `DEV_API_KEY` from the environment. Preview and comparison work offline. Metrics use the published article's public reaction and comment counts. Keep the campaign's `dev-distribution.sqlite3` beside its manifest so future runs can find the receipt, recover interrupted attempts, and compare observations. [Distribution and recovery guide](skills/promote/references/dev-distribution.md)

## Publish or track a GitHub release

Ask the agent to preview the release notes for a specific repository and tag. The offline preview binds the full notes, author, repository, tagged commit and release type to the approval. Publishing checks the remote tag and requires an eligible repository review and a user token in `GITHUB_TOKEN`.

```sh
python scripts/github_release.py preview ../promote-output --repo OWNER/REPO --account LOGIN
python scripts/github_release.py publish ../promote-output --repo OWNER/REPO --account LOGIN --approve REVIEWED_DIGEST
python scripts/github_release.py metrics ../promote-output
```

If matching notes are already published, use `track` with the same repository and the release author's login. Tracking performs only reads on GitHub. The campaign retains the receipt and samples for offline comparison of release reactions and asset downloads. [GitHub distribution and recovery guide](skills/promote/references/github-distribution.md)

## Hand off and track a Hacker News launch

Ask Promote to check whether your project fits HN or Show HN and prepare private maker notes. You write and submit the story yourself. Once it is public, give Promote the item link, your exact HN username and the original source URL. For a text-only story, give it your exact title. It verifies the public story and can record its score and comment count without credentials. [HN guidelines](https://news.ycombinator.com/newsguidelines.html)

```sh
python scripts/hackernews.py handoff ../promote-output
python scripts/hackernews.py track ../promote-output ITEM_ID --account USERNAME --source-url "https://example.org/project"
python scripts/hackernews.py metrics ../promote-output
```

The handoff and saved campaign comparisons work offline. The tracking and metrics commands use the public HN API. [Hacker News workflow](skills/promote/references/hackernews.md)

## Read campaign results

From the installed skill folder, point the report at a project or pass individual campaign directories in the order you want to compare them.

```sh
python scripts/report.py --project path/to/project
python scripts/report.py path/to/promote-output path/to/promote-output-2 --json
```

The report reads local receipts and the latest dated engagement or release-download samples. It labels manual channels and missing measurements. To include attributed traffic, save a `traffic.json` beside the campaign manifest using your analytics export. For example, a measured zero can be recorded as `{"visits":0,"source":"Campaign-tagged visits from server logs","from":"2026-12-01","through":"2026-12-07"}`. Keep the source and observation window with the count.

To compare launches after similar exposure, select a day since each publication. Day 0 covers the first 24 hours. Day 1 starts at 24 hours and ends just before 48 hours.

```sh
python scripts/report.py --project path/to/project --age-day 1
python scripts/dev.py compare path/to/promote-output path/to/promote-output-2 --age-day 1
```

The report uses the last observation recorded within that window and shows its actual age. GitHub and Hacker News accept the same option on `compare`. The provider commands calculate a difference when both publications have a matching sample. A missed day appears as a gap in the report. Traffic keeps the dates from its analytics export.

DEV and GitHub require an eligible rules review dated within the last 30 UTC calendar days before a new publication. Renew an expired review by checking the destination rules, updating the manifest and previewing again. Previously recorded receipts remain available offline.

[Roadmap](docs/roadmap.md) · [Agent generation evaluations](docs/evaluations.md) · [MIT License](LICENSE)
