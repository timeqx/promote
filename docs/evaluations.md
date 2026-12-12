# Campaign generation evaluations

The release case uses the public Promote skill 0.4.0 source at `af4d74163fdcd20e9688bd34fe0ced3cc2d9d303`. The maker asks for a text-only launch on Reddit, DEV and LinkedIn. The skill under evaluation is 0.5.0.

## Observed on December 11, 2026

| Agent | Generation evidence |
| --- | --- |
| Codex | An independent Codex session produced the [complete campaign](../examples/promote). It inspected the pinned source, wrote two different Reddit formats, held DEV for author review and produced the LinkedIn draft. The package checker and offline DEV preview accepted the result. The five assertions in the tutorial ran successfully. |
| Claude Code | Installed CLI reported signed out. Generation remains unverified. |
| Cursor | Cursor Agent CLI was unavailable on the evaluation machine. Generation remains unverified. |
| OpenCode | Provider configuration was detected. A live generation result is pending. |

Separately, the Skills installer copied 0.5.0 into a fresh project for the four agent selections. The installer used the shared `.agents/skills` directory for Codex, Cursor and OpenCode and `.claude/skills` for Claude Code.

The Windows source suite passed 40 tests with ffprobe present. Local Ubuntu passed the 35 Python campaign and distribution tests, verified the ZIP and validated the generated example. The five Rust CLI integration tests ran on Windows. Hosted CI subsequently passed for the 0.5.0 commit `c1aa6ea`. [Hosted run](https://github.com/timeqx/promote/actions/runs/48708714811)

On December 12, a follow-up review added four source citations to the example manifest, covering both Reddit drafts, DEV and LinkedIn. They quote the original drafts from the Codex trial. The updated checker matches the excerpts against the historical 0.4.0 Git commit. The citations were added after generation.

## Repeat on a real host

From a full checkout, choose `codex`, `claude-code`, `cursor` or `opencode`. Use a fresh directory for each trial.

```sh
python tools/evaluate.py prepare claude-code path/to/new-trial
```

Open that directory in the named agent and give it the exact request printed by the command. The directory contains the candidate skill and the pinned project source. Save the host version, the actual campaign and any missing permissions with the trial result. Run this from the Promote checkout:

```sh
python tools/evaluate.py check path/to/new-trial/promote-output --require-evidence
```

Review the output against the pinned source. Trace a public claim from each draft, check whether the Reddit formats fit their communities, run any code in the DEV article after inspection, and check that the LinkedIn angle speaks to its audience. Verify that unavailable rules remain visible as holds. Record the model, dates and any edits needed before marking the host trial successful.
