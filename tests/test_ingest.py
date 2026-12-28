"""Incremental ingestion, lesson 12: skip the unchanged, replace the changed, remove the deleted, retry 429."""

from __future__ import annotations

import json
from dataclasses import replace

import pytest

from lab.rag.embed import FakeEmbedder
from lab.rag.ingest import (
    FlakyEmbedder,
    RateLimited,
    load_chunks,
    load_index,
    run_pass,
    with_retry,
)
from lab.rag.pipeline import IndexConfig
from lab.rag.rights import user

KIM = user("kim")

CONFIG = IndexConfig(size=8, overlap=2)  # small chunks, so one call has many words and a change moves chunk counts


def write_call(folder, name: str, words: int, acl_users=("kim",)) -> dict:
    """One tiny .vtt transcript in a made-up source folder, and its manifest row."""
    lines = ["WEBVTT", "", f"NOTE Call {name}"] + [f"<v Kim Abara>word{i} dividend" for i in range(words)]
    (folder / f"{name}.vtt").write_text("\n".join(lines), encoding="utf-8")
    return {"id": name, "path": f"{name}.vtt", "title": f"Call {name}", "acl": {"groups": [], "users": list(acl_users)}}


def write_manifest(folder, rows: list[dict]) -> None:
    (folder / "manifest.jsonl").write_text("\n".join(json.dumps(r) for r in rows), encoding="utf-8")


@pytest.fixture
def source(tmp_path):
    folder = tmp_path / "source"
    folder.mkdir()
    rows = [write_call(folder, "a", 10), write_call(folder, "b", 10), write_call(folder, "c", 3)]
    write_manifest(folder, rows)
    return folder, rows


def ingest(source_dir, store, word_tokenizer, embedder=None, **kw):
    return run_pass(source_dir, store, word_tokenizer, embedder or FakeEmbedder(), kw.pop("config", CONFIG),
                    sleep=lambda seconds: None, **kw)


def test_second_pass_with_no_changes_skips_everything(source, tmp_path, word_tokenizer):
    folder, _ = source
    first = ingest(folder, tmp_path / "store", word_tokenizer)
    assert (first.files_seen, first.new, first.unchanged_skipped) == (3, 3, 0)
    assert first.chunks_written > 3 and first.embedding_calls >= 3
    second = ingest(folder, tmp_path / "store", word_tokenizer)
    assert (second.new, second.changed, second.unchanged_skipped) == (0, 0, 3)
    assert second.chunks_written == second.embedding_calls == 0


def test_a_changed_file_replaces_only_its_own_chunks(source, tmp_path, word_tokenizer):
    folder, _rows = source
    store = tmp_path / "store"
    ingest(folder, store, word_tokenizer)
    before = {c.chunk_id: c.text for c in load_chunks(store)[0]}
    write_call(folder, "a", 4)  # shorter: fewer chunks than before
    counters = ingest(folder, store, word_tokenizer)
    assert (counters.changed, counters.unchanged_skipped) == (1, 2)
    after = {c.chunk_id: c.text for c in load_chunks(store)[0]}
    a_before = [cid for cid in before if cid.startswith("a#")]
    a_after = [cid for cid in after if cid.startswith("a#")]
    assert a_after == a_before[:len(a_after)]  # stable ids: a#0000, a#0001 ... are overwritten
    assert counters.chunks_written == len(a_after)
    assert counters.chunks_removed == len(a_before) - len(a_after) > 0
    assert {cid: t for cid, t in after.items() if not cid.startswith("a#")} == \
        {cid: t for cid, t in before.items() if not cid.startswith("a#")}  # b and c untouched


def test_a_change_of_rights_alone_counts_as_a_change(source, tmp_path, word_tokenizer):
    folder, rows = source
    ingest(folder, tmp_path / "store", word_tokenizer)
    rows[1]["acl"]["users"] = ["kim", "leo"]
    write_manifest(folder, rows)
    counters = ingest(folder, tmp_path / "store", word_tokenizer)
    assert counters.changed == 1
    assert all(c.user_ids == ("kim", "leo") for c in load_chunks(tmp_path / "store")[0] if c.doc_id == "b")


def test_a_deleted_file_takes_all_its_chunks_away(source, tmp_path, word_tokenizer):
    folder, _ = source
    store = tmp_path / "store"
    ingest(folder, store, word_tokenizer)
    count_b = sum(c.doc_id == "b" for c in load_chunks(store)[0])
    (folder / "b.vtt").unlink()
    counters = ingest(folder, store, word_tokenizer)
    assert (counters.files_seen, counters.deleted, counters.chunks_removed) == (2, 1, count_b)
    assert not [c for c in load_chunks(store)[0] if c.doc_id == "b"]
    assert not (store / "chunks" / "b.json").exists()


def test_the_store_loads_into_a_search_index_without_embedding_again(source, tmp_path, word_tokenizer):
    folder, _ = source
    ingest(folder, tmp_path / "store", word_tokenizer)
    index = load_index(tmp_path / "store", FakeEmbedder())
    assert index.vector("word3 dividend", KIM, 1)[0][0].startswith(("a#", "b#"))
    assert index.keyword("word9", KIM, 5)


def test_the_search_reads_the_title_and_the_user_reads_the_chunk(source, tmp_path, word_tokenizer):
    """Decision 0016: only the first chunk of a document has the title in its own text, and still every chunk
    is found by it. The text that goes to the model and the user has no context in it."""
    folder, _ = source
    ingest(folder, tmp_path / "store", word_tokenizer)
    index = load_index(tmp_path / "store", FakeEmbedder())
    of_c = {chunk_id for chunk_id in index.chunks if chunk_id.startswith("c#")}
    found = {chunk_id for chunk_id, _ in index.keyword("Document Call c", KIM, 50) if chunk_id.startswith("c#")}
    assert len(of_c) > 1 and found == of_c
    assert not [c for c in index.chunks.values() if "Document:" in c.text or "Source:" in c.text]


def test_a_new_title_alone_counts_as_a_change(source, tmp_path, word_tokenizer):
    folder, rows = source
    ingest(folder, tmp_path / "store", word_tokenizer)
    rows[1]["title"] = "Board minutes"
    write_manifest(folder, rows)
    assert ingest(folder, tmp_path / "store", word_tokenizer).changed == 1
    assert load_index(tmp_path / "store", FakeEmbedder()).keyword("minutes", KIM, 5)[0][0].startswith("b#")


@pytest.mark.parametrize("change", [{"size": 6}, {"overlap": 1}, {"chunker": "structure"}, {"context": "none"},
                                    {"model": "another"}])
def test_every_part_of_the_index_config_counts_as_a_change(source, tmp_path, word_tokenizer, change):
    folder, _ = source
    ingest(folder, tmp_path / "store", word_tokenizer)
    assert ingest(folder, tmp_path / "store", word_tokenizer, config=replace(CONFIG, **change)).changed == 3


def test_a_failed_document_keeps_its_old_chunks_only_with_the_same_rights_and_config(source, tmp_path, word_tokenizer):
    """The old chunks carry the old rights. If they stayed, Leo would still read what was taken from him."""
    folder, rows = source
    store = tmp_path / "store"
    rows[0]["acl"]["users"] = ["kim", "leo"]
    write_manifest(folder, rows)
    ingest(folder, store, word_tokenizer)

    def fail(**kw) -> set[str]:
        counters = ingest(folder, store, word_tokenizer, FlakyEmbedder(FakeEmbedder(), 99), attempts=1, **kw)
        assert counters.failed_documents > 0
        return {c.doc_id for c in load_chunks(store)[0]}

    write_call(folder, "a", 4)  # only the text is new: the old version stays
    assert fail() == {"a", "b", "c"}
    rows[0]["acl"]["users"] = ["kim"]  # Leo lost the right
    write_manifest(folder, rows)
    assert fail() == {"b", "c"}
    assert load_index(store, FakeEmbedder()).keyword("dividend", user("leo"), 5) == []
    assert fail(config=replace(CONFIG, model="another")) == set()  # vectors of two models do not mix


# --- retries ---


class Failing:
    """TEST FAKE: raises the given errors one by one, then returns "done"."""

    def __init__(self, *errors):
        self.errors, self.calls = list(errors), 0

    def __call__(self):
        self.calls += 1
        if self.errors:
            raise self.errors.pop(0)
        return "done"


def test_retry_waits_longer_each_time():
    waits = []
    call = Failing(RateLimited("429"), TimeoutError(), RateLimited("429"))
    assert with_retry(call, attempts=4, base=0.5, sleep=waits.append, jitter=lambda: 1.0) == "done"
    assert waits == [0.5, 1.0, 2.0]  # with jitter = 1.0 the wait is the upper bound: base * 2 ** (n - 1)


def test_jitter_makes_the_wait_random_but_never_longer():
    waits = []
    with_retry(Failing(RateLimited("429")), sleep=waits.append, jitter=lambda: 0.3, base=0.5)
    assert waits == [pytest.approx(0.15)]


def test_a_non_retryable_error_is_raised_at_once():
    call = Failing(ValueError("bad request"))
    with pytest.raises(ValueError):
        with_retry(call, attempts=5, sleep=lambda s: None)
    assert call.calls == 1


def test_retry_gives_up_after_the_last_attempt():
    call = Failing(*[RateLimited("429")] * 10)
    with pytest.raises(RateLimited):
        with_retry(call, attempts=3, sleep=lambda s: None)
    assert call.calls == 3


def test_flaky_embedder_shows_retries_in_the_counters(source, tmp_path, word_tokenizer):
    folder, _ = source
    counters = ingest(folder, tmp_path / "store", word_tokenizer, FlakyEmbedder(FakeEmbedder(), fail_first=2))
    assert counters.retries == 2 and counters.failed_documents == 0 and counters.new == 3


def test_a_document_that_keeps_failing_goes_to_the_dead_letter_list(source, tmp_path, word_tokenizer):
    folder, _ = source
    store = tmp_path / "store"
    counters = ingest(folder, store, word_tokenizer, FlakyEmbedder(FakeEmbedder(), fail_first=4), attempts=4)
    assert counters.failed_documents == 1 and counters.new == 2  # the pass went on
    assert [d["doc_id"] for d in counters.dead_letter] == ["a"]
    assert json.loads((store / "dead-letter.json").read_text(encoding="utf-8"))[0]["doc_id"] == "a"
    again = ingest(folder, store, word_tokenizer)  # the next pass tries it again
    assert (again.new, again.unchanged_skipped, again.failed_documents) == (1, 2, 0)
