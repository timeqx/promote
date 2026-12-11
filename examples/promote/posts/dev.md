# Title

Before you count the comments, prove you have the right story

# Description

A small Python exercise for testing the identity of a Hacker News link story before storing its engagement numbers.

# Tags

python, testing, api

# Article

Suppose two people submit the same project to Hacker News. Both stories point to the right URL. Which comment count belongs in the maintainer’s launch report?

A counter that checks only the URL could quietly attribute somebody else’s discussion to the maintainer. A counter that checks only the username could pick up a different project from the same person. You can test both mistakes locally with a single example.

## Make the wrong matches explicit

Take the item ID, the expected account and the original source URL from the person requesting the report. Compare them with the item you fetched. Keep account and URL-path case intact. For this exercise the URLs are already in canonical form.

```python
def matches_link_story(item, item_id, author, source):
    return (
        item.get("type") == "story"
        and item.get("id") == item_id
        and not item.get("dead")
        and not item.get("deleted")
        and item.get("by") == author
        and item.get("url") == source
    )

source = "https://example.org/tool"
story = {"type": "story", "id": 17, "by": "Maker", "url": source}

assert matches_link_story(story, 17, "Maker", source)
assert not matches_link_story(story, 18, "Maker", source)
assert not matches_link_story(story, 17, "maker", source)
assert not matches_link_story({**story, "url": source + "/docs"}, 17, "Maker", source)
assert not matches_link_story({**story, "deleted": True}, 17, "Maker", source)
print("Five identity checks passed.")
```

Save the block as `story_identity.py` and run `python story_identity.py`. To see the failure, remove the comparison with `item.get("by")` and run it again. The third assertion fails because changing the expected account now has no effect.

## Put the check before the write

Validate the item before creating the database receipt that identifies the tracked story. A rejected item should leave no receipt. That lets the maintainer correct a mistyped ID and retry. Later, when you collect a sample, validate the identity again and record the observation time with the score and comment count.

A text-only story needs a different test. Its source-URL field is absent. Ask for the exact human-written title and check that the returned item contains text before accepting it. An empty URL on its own tells you very little.

An AI agent drafted this article using the maintainer’s implementation and tests as source material.
