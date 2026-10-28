from monitor.notify import _chunks


def test_chunks_respect_limit():
    text = "\n".join(f"line {index} " + "x" * 100 for index in range(30))
    chunks = _chunks(text, 300)
    assert len(chunks) > 1
    assert all(len(chunk) <= 300 for chunk in chunks)


def test_short_text_single_chunk():
    assert _chunks("hello", 100) == ["hello"]
