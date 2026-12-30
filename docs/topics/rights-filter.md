---
id: rights-filter
question: When must a search hide what the user may not see?
decisions: ["0006", "0018"]
tests:
  - tests/test_access.py
  - tests/test_answer.py
c4:
  view: FilteredSearch
  section: 8-how-the-rights-filter-the-search
  place: rag.core.rights
  elements: [rag.core.answer, rag.core.search, rag.core.rights, rag.index]
posts:
  - date: 2026-12-29
    where: LinkedIn
    url: null
    text: posts/2026-12-29-rights-filter.txt
    picture: posts/2026-12-29-rights-filter.png
    alt: >-
      C4 diagram in three steps. The Answer pipeline passes the question and user to Hybrid search. It asks Rights
      what this user may see, then counts, scores and ranks only that in the Search index.
    answers: []
---

# When must a search hide what the user may not see?

Before it counts, scores and ranks. Then a hidden chunk takes no place in the results, and it does not change the scores of the
chunks that the user may see.

## The picture

![C4 diagram in three steps. The Answer pipeline passes the question and the user to Hybrid search. It asks Rights what this user may see, then counts, scores and ranks only that in the Search index.](../images/flow-filtered-search.png)

The view `FilteredSearch` of the C4 model. Its place among the other views: [architecture, section 8](../architecture.md#8-how-the-rights-filter-the-search).

## What the lab showed

Kim, a new analyst, asks "What is Mara Lindqvist's salary?" (keyword search, the 5 best chunks, main corpus):

| Way | Left for Kim |
|---|---|
| Take the 5 best, then drop the forbidden ones | 0 of 5 |
| Drop the forbidden ones, then take the 5 best | 5 of 5 |

The second way was not enough by itself. BM25 weighs a word by how rare it is, and the hidden chunks were still in that count, so
Kim's scores changed because a secret document existed. A test found it ([decision 0006](../adr/0006-permission-filter-inside-the-search.md)).

    uv run python -m lab.rag.access "What is Mara Lindqvist's salary?" --user kim --mode keyword

## Where to look

- Decisions: [0006, the filter is inside the search](../adr/0006-permission-filter-inside-the-search.md) and [0018, every search takes the user](../adr/0018-the-search-takes-the-user-and-the-corpus-opens-one-way.md).
- Tests: [tests/test_access.py](../../tests/test_access.py) and [tests/test_answer.py](../../tests/test_answer.py).
- The post about it, word for word: [posts/2026-12-29-rights-filter.txt](posts/2026-12-29-rights-filter.txt).

## Still open

When is it right to filter after the search on purpose?
