import pytest

from app.rag import chunk_text


def test_empty_text():
    assert chunk_text("   \n ") == []


def test_short_text_single_chunk():
    assert chunk_text("hello world", size=100, overlap=10) == ["hello world"]


def test_long_text_is_split_with_overlap():
    text = " ".join(f"word{i}" for i in range(500))
    chunks = chunk_text(text, size=200, overlap=40)
    assert len(chunks) > 5
    assert all(len(c) <= 200 for c in chunks)
    # every word is covered
    joined = " ".join(chunks)
    assert "word0" in joined and "word499" in joined


def test_overlap_must_be_smaller_than_size():
    with pytest.raises(ValueError):
        chunk_text("abc", size=10, overlap=10)
