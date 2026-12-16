from respacer import llm_enhancer
from respacer.llm_enhancer import enhance_if_still_broken, only_spaces_added, respace_text_with_llm


def test_only_spaces_added():
    assert only_spaces_added("abcdef", "abc def")
    assert not only_spaces_added("abcdef", "abc deg")
    assert not only_spaces_added("abcdef", '"abc def"')
    assert not only_spaces_added("abc def", "abcdef")


def test_no_call_when_nothing_broken(monkeypatch):
    def boom(*a, **k):
        raise AssertionError("LLM should not be called")

    monkeypatch.setattr(llm_enhancer, "enhance_paragraph", boom)
    assert respace_text_with_llm("A normal sentence.", api_key="x") == "A normal sentence."


def test_llm_answer_used_when_it_only_adds_spaces(monkeypatch):
    monkeypatch.setattr(llm_enhancer, "enhance_paragraph", lambda text, **k: "Bhopal madhya Pradesh region")
    text = "Bhopalmadhya Pradeshregion"
    out = enhance_if_still_broken(text, api_key="x", min_length=10)
    assert out == "Bhopal madhya Pradesh region"


def test_llm_answer_rejected_if_it_rewrites(monkeypatch):
    monkeypatch.setattr(llm_enhancer, "enhance_paragraph", lambda text, **k: "Here is the fixed text: Bhopal")
    text = "Bhopalmadhyapradeshregionx"
    assert enhance_if_still_broken(text, api_key="x") == text


def test_network_error_falls_back(monkeypatch):
    def fail(*a, **k):
        raise OSError("network down")

    monkeypatch.setattr(llm_enhancer, "enhance_paragraph", fail)
    text = "Bhopalmadhyapradeshregionx"
    assert enhance_if_still_broken(text, api_key="x") == text
