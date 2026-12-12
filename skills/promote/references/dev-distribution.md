# DEV Community distribution

Use `scripts/dev.py` in the installed skill directory with Python 3.9 or later. All commands take the campaign directory. An existing v1 campaign works if its manifest selects `dev` and its DEV post follows the four headings in the platform guide. For an older layout, preserve the author's wording and move editorial notes to distribution.md before previewing.

## Review and publish

1. Check the actual draft against the current DEV rules. The AI article guidelines call for author disclosure and exclude promotion of businesses, programs and courses. Record the decision and grounds in `distribution.md` and the manifest's `dev_review`. A genuine technical contribution can be assessed on its own merits. Mark a promotional AI draft excluded. [DEV guidelines](https://dev.to/guidelines-for-ai-assisted-articles-on-dev/)
   Run `python scripts/dev.py preview CAMPAIGN --account USERNAME`. This runs locally and returns the account, immediate publication timing, full article fields, rules review and approval digest. Only an eligible decision permits a POST. Resolve outstanding conditions with evidence before revising the review.
2. Show the user the exact title, description, tags and body with the destination account and timing. Obtain explicit approval for this preview. If anything changes, show the new preview. The digest identifies what the user reviewed. Possession of it does not grant permission.
3. With the approved personal account's API key in the `DEV_API_KEY` environment variable, run `python scripts/dev.py publish CAMPAIGN --account USERNAME --approve DIGEST`. Keep the key in the environment. The tool verifies the account and returns the published article ID and URL.

The tool stores the attempt and receipt in `CAMPAIGN/dev-distribution.sqlite3`. Keep it with the drafts, including when moving a campaign. A repeated invocation for the same approved publication returns its receipt. The manifest continues describing the source drafts. Use the same campaign directory for retries.

## Recover a publication

Run `python scripts/dev.py status CAMPAIGN`. A pending attempt means the outcome needs verification. Check the account's DEV dashboard, including drafts. If the article is published, run `python scripts/dev.py reconcile CAMPAIGN ARTICLE_ID`. The tool checks the public ID, author, title and body against the reserved article before recording its receipt. This performs a read on DEV.

If DEV has definitively rejected the request, the command reports the HTTP status and releases the reservation. Fix the cause, review the preview and obtain approval before a new attempt. If the outcome was uncertain and the account owner has explicitly confirmed the article is absent, use `python scripts/dev.py confirm-absent CAMPAIGN --attempt ATTEMPT_ID` from the status output. This clears that pending local attempt. For an inconclusive dashboard check, leave the attempt pending.

## Measure and compare

Use `compare FIRST_CAMPAIGN SECOND_CAMPAIGN --age-day 1` to compare observations taken 24 to under 48 hours after each article was published. The response includes the observed age in seconds for each article. Day 0 covers the first 24 hours.

`python scripts/dev.py metrics CAMPAIGN` fetches public reactions and comments for the recorded article and saves a UTC observation. `python scripts/dev.py status CAMPAIGN` shows its latest sample. `python scripts/dev.py compare FIRST_CAMPAIGN SECOND_CAMPAIGN` works offline and reports both latest samples plus the signed difference (second minus first). Include publication and observation times in comparisons so readers can judge differences in exposure. These are cumulative counts.

The integration targets personal DEV articles using the [Forem API](https://developers.forem.com/api/v1).
