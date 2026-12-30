# Topics

A topic is one question that the lab gave an answer to. One file per topic. The file joins everything that says something
about it: the decisions, the tests, the C4 diagram and the posts.

`tests/test_topics.py` fails when a file of a topic points at a thing that does not exist.

## The file

The head of `docs/topics/<id>.md` is YAML:

| Key | What it is |
|---|---|
| `id` | The name of the file |
| `question` | The question, in plain words |
| `decisions` | Numbers of the decision records in `docs/adr/` |
| `tests` | Test files that show the answer |
| `c4.view` | The key of the C4 view that shows it (`docs/structurizr/workspace.dsl`) |
| `c4.section` | The heading of that view in `docs/architecture.md`, as GitHub writes it in a link |
| `c4.place` | The one C4 element that the topic is about |
| `c4.elements` | Every C4 element that takes part |
| `posts` | What was written about it for people, oldest first |

A post has `date`, `where`, `url`, `text` (the file with the exact text), `picture`, `alt` and `answers`. A post with `url: null` is
ready and not published. `answers` holds what readers made clearer or put right: `date`, `url` and one line in our own words. No
names of people.

## A new post

1. Write the topic file, or add a post to it.
2. Put the text and the picture into `docs/topics/posts/`, with the date in the name.
3. Run `uv run pytest tests/test_topics.py`.
4. After it is published, put its address into `url`.
