# Writing for each platform

Use the IDs below for filenames and manifest keys. Follow the requested selection. For an unspecified selection, choose channels where the audience can act on this particular release and explain that choice in distribution. Match the user's language and voice. Format pasteable copy for the destination's editor. For plain-text fields such as a YouTube description or LinkedIn post, use literal URLs where links are appropriate. Verify current submission limits and rules at the destination when they affect the draft.

| ID | Deliverable | Editorial direction |
| --- | --- | --- |
| `reddit` | Community-specific posts or thread comments, indexed in `posts/reddit.md` | Disclose affiliation. For a maker community, ask about the workflow. For a technical community, discuss a concrete implementation choice. Use the member's actual problem and the community's rules to choose the angle. If only a recurring thread permits promotion, draft a comment for that thread. Keep flair and review notes outside the copy. |
| `dev` | Title, short description, technical article, relevant tags | Write four sections headed `# Title`, `# Description`, `# Tags` and `# Article`, in order. Give tags as a comma-separated line. Teach one reproducible implementation detail and verify commands against the source. Everything after the Article heading is public copy. Put editorial notes in distribution.md. |
| `x` | Standalone short announcement and, if useful, a thread | Fit the intended account's ordinary post limit. Give the first post a complete thought. Use a thread only when each reply adds a demonstration or technical detail. |
| `linkedin` | Professional launch post with engineering highlights | Explain who encountered the problem, one concrete design decision, and how the reader can try it. Attribute results and avoid invented business metrics. |
| `hackernews` | Private maker brief | Record the original source, how readers can try the project, relevant implementation evidence, and its fit with HN or Show HN. The maker chooses the title and writes the submission and comments in their own words. [HN guidelines](https://news.ycombinator.com/newsguidelines.html) |
| `producthunt` | Tagline, product description, first maker comment | Give the tagline one clear use case. Put the origin, a demonstrable workflow and a focused feedback question in the maker comment. |
| `youtube` | Video title, description, tags | Lead with the workflow visible in the video. Add chapters only from inspected timestamps. If media is pending, describe the project and leave scene-specific copy until review. |
| `tiktok` | Opening hook, caption, hashtags | Build the hook around one visible action a viewer can understand immediately. For a pending clip, put the proposed shot in the production notes. |
| `github` | Release title and announcement body | Use the headings `# Release title` and `# Announcement body`. Everything under the latter is release copy. Emphasize user-visible changes, verified upgrade steps, and evidence for breaking changes. Put maintainer instructions in distribution.md. |
| `indiehackers` | Product introduction and development story | Tell the maker's reason for building, a specific tradeoff, and what they want to learn from early users. Include traction or revenue figures only with evidence and permission to share them. |

When community rules exclude the project, record that decision in distribution. For an explicitly requested channel that disallows generated copy, provide private research notes. Label an unavailable destination and explain the relevant rule.

For DEV, verify the author's firsthand technical contribution and include an accurate disclosure of AI assistance in the copy or an accepted tag. Check the current restrictions on promotional content before marking the article eligible. [DEV guidelines](https://dev.to/guidelines-for-ai-assisted-articles-on-dev/)
