# Comment body

[Template/Skill Pack] I maintain Promote, a skill for turning a shipped project into a set of launch drafts. Here’s a small test for version 0.4.0 if you have a Claude Code project with a tagged release.

1. From the pinned source below, extract `promote-skill.zip` into that project’s `.claude/skills/`. You should see `.claude/skills/promote/SKILL.md`.
2. Open the project in Claude Code. Ask it to use Promote for your release tag, draft a LinkedIn post, and skip video.
3. Open `promote-output/brief.md`, pick one claim, and follow its source. Then compare it with the line the agent wrote in `posts/linkedin.md` inside the same output directory.

A missing release tag is a good failure case. If the agent can’t establish the release from the tag or its notes, it should ask you for evidence. Generating the draft uses your existing agent session. There’s no separate key for an AI service, and your usual host usage costs apply.

I’d like to know where you lose the trail from the final sentence to the release. AI helped draft this comment. [Version 0.4.0 source and skill archive](https://github.com/timeqx/promote/tree/af4d74163fdcd20e9688bd34fe0ced3cc2d9d303)
