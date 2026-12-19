from app.textclean import (clean_segment, collapse_repeats, drop_hallucinated_sentences, looks_gibberish, strip_garbage)


def test_collapse_loop():
    t, looped = collapse_repeats("Diyeloog Diyeloog Diyeloog Diyeloog ang klase")
    assert looped and t == "Diyeloog ang klase"


def test_two_repeats_are_kept():
    t, looped = collapse_repeats("ha ha okay na gyud")
    assert not looped and t == "ha ha okay na gyud"


def test_phrase_loop():
    t, looped = collapse_repeats("so the cell so the cell so the cell divides")
    assert looped and t == "so the cell divides"


def test_strip_garbage_removes_foreign_scripts():
    assert strip_garbage("hello ក្នុង world") == "hello world"
    assert strip_garbage("wait!!!!!") == "wait!"


def test_hallucination_sentence_dropped_speech_kept():
    out = drop_hallucinated_sentences("Open your books. Thanks for watching. Page ten.")
    assert out == "Open your books. Page ten."


def test_clean_segment_flags():
    text, flags = clean_segment("Thank you for watching")
    assert text == "" and "hallucination" in flags
    text, flags = clean_segment("na na na na na na na na na na")      # a loop collapses to one copy
    assert text == "na" and "loop" in flags
    text, flags = clean_segment("Ang photosynthesis kay proseso sa tanom.")
    assert text and not flags


def test_gibberish():
    assert looks_gibberish("Abediniadidaouerdolodloilioia")
    assert not looks_gibberish("Ang characterization sa kwento kay importante")
