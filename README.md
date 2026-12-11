# promote.

Turn a shipped project or a specific release into a launch campaign from inside your coding agent. Promote reads the project, checks the evidence for its claims, and writes posts for the platforms you choose. It uses your existing agent session and requires no separate AI API key.

## Use it in a project

Extract [promote-skill.zip](promote-skill.zip) into your project's skill directory, or copy the entire [promote skill folder](skills/promote) there. The installed path should end in `skills/promote/SKILL.md`.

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

Open `promote-output/brief.md` for the launch angle and evidence. The `posts/` directory contains the selected drafts for Reddit, DEV, X, LinkedIn, Hacker News, Product Hunt, YouTube, TikTok, GitHub, or Indie Hackers. In `distribution.md`, the agent records community rules, sources, and conditions for posting. Offline runs flag destinations for manual checks.

`manifest.json` identifies the release, draft files, and media reference. Existing videos stay where they are. New runs keep prior campaign directories. Publication is a separate, explicitly approved action.

To repeat the package check locally, run this from the Promote source directory with Python 3:

```sh
python skills/promote/scripts/check_campaign.py path/to/promote-output
```

## Optional Rust CLI

Run `cargo install --path . --locked` from the Promote source directory to install the CLI. Then run these commands from the project you want to promote. Each command prints JSON.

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

DEV Community and GitHub Releases support approved publication. Hacker News supports manual submission and verified tracking. The other seven channels produce manual posting packages. [Phase 4 roadmap](promote) · [MIT License](skills/promote/LICENSE)
