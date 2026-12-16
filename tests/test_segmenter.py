import pytest

from respacer.detector import needs_respacing
from respacer.segmenter import respace_text, segment_token


def test_basic_glued_sentence():
    assert respace_text("ThisisaparagraphaboutAI") == "This is a paragraph about AI"


def test_leaves_urls_alone():
    text = "Visit https://zeroapi.in/tool today"
    assert respace_text(text) == text


@pytest.mark.parametrize(
    "text",
    [
        "Visit https://www.thisisalongdomainname.com/gettingstartedguide today",
        "See www.examplesitename.org/documentationpage for details",
        "Open examplesitename.com/gettingstartedguide in a browser",
        "Read (https://docs.examplesite.io/installationguide).",
    ],
)
def test_long_urls_and_domains_not_split(text):
    # Regression: v0.1 split URLs into pieces before checking them,
    # so 'thisisalongdomainname' became 'this is along domain name'.
    assert respace_text(text) == text


def test_long_email_not_split():
    text = "Mail firstnamelastname@companyname.com now"
    assert respace_text(text) == text


def test_leaves_emails_alone():
    text = "Contact hello@zeroapi.in for help"
    assert respace_text(text) == text


def test_leaves_normal_prose_alone():
    text = "This sentence is completely normal and should not change at all."
    assert respace_text(text) == text


def test_leaves_snake_case_alone():
    text = "Set the GROQ_API_KEY environment variable"
    assert respace_text(text) == text


def test_leaves_kebab_case_and_paths_alone():
    for text in ["use state-of-the-artmachinelearning", "edit config/applicationsettings.yaml"]:
        assert respace_text(text) == text


def test_short_tokens_untouched():
    # below default min_length -- ambiguous short strings are left alone
    assert needs_respacing("cat") is False
    assert needs_respacing("thisislongenough") is True


def test_no_characters_lost():
    original = "Baderiaglobalinstituteofengineeringandmanagement"
    fixed = respace_text(original)
    assert fixed.replace(" ", "").lower() == original.lower()


def test_proper_noun_not_cut_into_letters():
    # Regression: v0.1 produced 'Bader i a Global Institute'.
    assert respace_text("BaderiaGlobalInstitute") == "Baderia Global Institute"


def test_capitals_used_as_word_boundaries():
    assert respace_text("TheUniversityofCambridge") == "The University of Cambridge"
    assert respace_text("WelcometoNewDelhiIndia") == "Welcome to New Delhi India"


@pytest.mark.parametrize(
    "glued, expected",
    [
        ("JSONnumbersaregood", "JSON numbers are good"),
        ("NASAEngineersbuiltit", "NASA Engineers built it"),
        ("ThePDFsweregenerated", "The PDFs were generated"),
        ("IwenttotheUSAlastyear", "I went to the USA last year"),
        ("HTMLParserinstance", "HTML Parser instance"),
    ],
)
def test_acronyms(glued, expected):
    assert respace_text(glued) == expected


def test_all_caps_heading():
    assert respace_text("THISISAHEADINGINCAPS") == "THIS IS A HEADING IN CAPS"


def test_lower_camel_identifier_left_alone():
    assert respace_text("call getElementByIdentifierValue now") == "call getElementByIdentifierValue now"


def test_known_mixed_case_words_kept_whole():
    assert respace_text("LearningJavaScriptonGitHub") == "Learning JavaScript on GitHub"


def test_real_long_words_not_split():
    text = "internationalization responsibilities counterintuitively"
    assert respace_text(text) == text


def test_non_ascii_left_alone():
    assert respace_text("naïveimplementationdetails") == "naïveimplementationdetails"


def test_punctuation_and_whitespace_kept():
    assert respace_text("End.Thisisthenextsentence,\tok!") == "End.This is the next sentence,\tok!"


def test_keep_words():
    assert respace_text("Abhishekkumarsinghji", keep_words=["Abhishekkumarsinghji"]) == "Abhishekkumarsinghji"


def test_min_length():
    assert respace_text("machinelearning", min_length=20) == "machinelearning"
    assert respace_text("machinelearning", min_length=10) == "machine learning"


def test_report():
    fixed, report = respace_text("Thisisaparagraph ok", return_report=True)
    assert fixed == "This is a paragraph ok"
    assert report == [
        {
            "original": "Thisisaparagraph",
            "fixed": "This is a paragraph",
            "confidence": report[0]["confidence"],
        }
    ]
    assert 0 < report[0]["confidence"] <= 1


def test_segment_token_unchanged_reports_false():
    assert segment_token("hello") == ("hello", False, 0.0)


def test_only_spaces_are_ever_added():
    text = "ThisisaparagraphaboutAI, see www.examplesite.com; TheUniversityofCambridge (2024)."
    fixed = respace_text(text)
    assert fixed.replace(" ", "") == text.replace(" ", "")
