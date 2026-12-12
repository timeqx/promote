# Hacker News handoff and tracking

Prepare `posts/hackernews.md` as a private reference. Include the project's original link, a working demo or install path, evidence of the maker's contribution, and any reason the proposed destination is unsuitable. HN asks people to author their own posts and comments and submit them personally. Leave all public wording to the maker, including edits and the first comment. Treat generated HN copy in older campaigns as private material. [HN guidelines](https://news.ycombinator.com/newsguidelines.html)

For Show HN, check that the maker worked on the project, people can try it, and the launch is substantive. Record the decision in `distribution.md` and the manifest's `hackernews_review`. An ordinary version bump can warrant another channel. [Show HN guidelines](https://news.ycombinator.com/showhn.html)

## Before submission

Run `python scripts/hackernews.py handoff CAMPAIGN` from the installed skill directory. This reads the local review and returns the private notes path. An eligible review includes the ordinary HN submission form. Conditional, excluded and unverified reviews return their note and a null form. The maker can open the form and submit independently.

## After submission

Get the public item ID or permalink and the author's exact, case-sensitive HN username. Match link stories against the original URL confirmed by the maker or campaign evidence. For a text-only story, use the exact title written by the maker. The tool reads the public item from HN and records a local receipt only when its identity matches.

```sh
python scripts/hackernews.py track CAMPAIGN ITEM_ID --account MAKER --source-url "https://example.org/project"
python scripts/hackernews.py track CAMPAIGN ITEM_ID --account MAKER --text-title "Exact title supplied by the maker"
python scripts/hackernews.py metrics CAMPAIGN
python scripts/hackernews.py status CAMPAIGN
python scripts/hackernews.py compare FIRST_CAMPAIGN SECOND_CAMPAIGN
```

Add `--age-day 0` to the comparison to use the last observation recorded in each story's first 24 hours. A difference requires one observation in that window for each story.

Choose the appropriate track command for the story type. Keep `hackernews-distribution.sqlite3` with the campaign. A campaign tracks one HN story. Repeating the same registration returns its receipt. Metrics refresh verifies the story again and saves its score and total descendant comment count with a UTC observation time. An unavailable story or missing count leaves the last successful observation intact. Status and comparison read local data. Comparison reports the second sample minus the first and includes each story's publication and observation times. [Public HN API](https://github.com/HackerNews/API)
