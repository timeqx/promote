# Promote skill 0.4.0

**Audience.** Maintainers and solo developers who have a release to explain and a coding agent that already has access to the project.

**Angle.** What should happen between drafting a release announcement and publishing it? A GitHub maintainer can review notes tied to a particular tag and commit. A Hacker News submission stays with its human author, who can later associate the public story with the campaign. These examples explain why a launch workflow needs different handoffs for different sites.

**First use.** From the pinned repository, extract `promote-skill.zip` into a supported project skill directory. Ask the host agent to prepare a text-only campaign for that project. Open `brief.md` and follow one claim back to the release. [Pinned project and installation instructions](https://github.com/timeqx/promote/tree/af4d74163fdcd20e9688bd34fe0ced3cc2d9d303)

## Evidence for the copy

All file and symbol names below refer to `af4d74163fdcd20e9688bd34fe0ced3cc2d9d303` in `timeqx/promote`. Its parent `e14b9a9a1271619c754f6add4bac63014f084e73` contains skill version 0.2.0. The repository has no local tags. The supplied commit, its versioned skill file and its checked-in distribution archive establish the **public skill version**. This campaign makes no claim about a GitHub Release object.

| Claim used | Evidence |
| --- | --- |
| The downloadable skill is version 0.4.0, MIT licensed. | `skills/promote/SKILL.md` front matter and `skills/promote/LICENSE`. The versioned ZIP contains `promote/SKILL.md` and its associated references and scripts. All packaged source files matched the pinned tree after normalizing line endings. The pinned GitHub tree returned HTTP 200 to an anonymous request. |
| The host agent can turn release evidence into local platform drafts and community notes. Running the skill uses the existing agent session without an additional AI key. | `README.md`, introduction and “The campaign”; `SKILL.md`, “Establish what shipped” and “Write the campaign.” The prescribed review includes a source locator per factual claim and flags rules that need a manual check. Normal host usage or subscription costs can still apply. |
| A Claude Code project installs the folder under `.claude/skills/`. A new text-only run can target a single platform. | `README.md`, “Use it in a project”; `skills/promote/scripts/options.json`, platform and video-mode options. The agent interprets the natural-language prompt. |
| The pinned change adds GitHub release preview, approved creation and tracking. The preview covers the notes and target. An approval mismatch or a tag resolving to a different commit stops creation. | Parent diff introduces `skills/promote/scripts/github_release.py`. Its `preview`, `publish` and `verify_tag` functions bind and check the target. `references/github-distribution.md` records the race if someone deletes the tag between verification and the API call. Avoid any claim of atomicity. |
| The pinned change adds private Hacker News handoff and verified tracking. A maker writes and submits the story. For link stories, tracking checks item ID, type, visibility, exact author and expected source before recording a receipt. Later samples use score and comment count. | Parent diff introduces `skills/promote/scripts/hackernews.py`. See `handoff`, `receipt_for`, `track` and `measure`; `tests/test_hackernews.py` includes wrong-author and URL-mismatch fixtures. DEV publication already existed at the parent revision. |
| An educational example demonstrates how exact author and source matching can prevent counting the wrong story. | The DEV example is a small independent exercise based on the documented behavior of `receipt_for`. It deliberately uses canonical input and omits the release implementation’s additional URL and timestamp handling. |

The pinned implementation commit is credited to Timothy Osorio. That supports the maker attribution. It does not establish the owner of a social account, the maker’s personal experience running this release in production, or which tools they used to build it. The copy omits adoption, productivity and launch-performance claims.
