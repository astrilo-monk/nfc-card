from types import SimpleNamespace

from app.services.analysis import analyze_review, theme_summary, top_terms


def _r(i, rating, text):
    a = analyze_review(text, rating)
    return SimpleNamespace(id=f"r{i}", rating=rating, text=text, themes=a.themes, sentiment=a.sentiment)


def test_sentiment_follows_rating_and_text():
    assert analyze_review("Excellent service, very friendly staff", 5).sentiment == "positive"
    assert analyze_review("Rude staff and dirty floor", 1).sentiment == "negative"
    assert analyze_review("", 3).sentiment == "neutral"
    assert analyze_review("", 5).sentiment == "positive"
    # Mixed text pulls an extreme rating toward neutral.
    assert analyze_review("Worst, terrible, rude, slow", 5).sentiment == "neutral"


def test_negation_flips_polarity():
    assert analyze_review("The staff was not friendly", 3).themes == [{"theme": "staff", "polarity": "negative"}]
    assert analyze_review("Prices are not expensive at all", 3).themes == [{"theme": "pricing", "polarity": "positive"}]


def test_themes_are_scoped_per_sentence():
    a = analyze_review("Staff was polite. But the wait was terrible.", 3)
    assert {"theme": "staff", "polarity": "positive"} in a.themes
    assert {"theme": "waiting_time", "polarity": "negative"} in a.themes


def test_theme_summary_counts_and_excerpts():
    reviews = [_r(1, 5, "Very polite staff."), _r(2, 1, "Rude staff. Long wait."), _r(3, 4, "Friendly staff and fresh paneer.")]
    summary = {t["theme"]: t for t in theme_summary(reviews)}
    assert summary["staff"]["positive"] == 2 and summary["staff"]["negative"] == 1
    assert summary["staff"]["negative_examples"][0] == {"review_id": "r2", "rating": 1, "text": "Rude staff."}


def test_top_terms_need_two_reviews():
    reviews = [_r(1, 5, "Paneer was fresh"), _r(2, 4, "Loved the paneer"), _r(3, 3, "Samosa okay")]
    terms = [t["term"] for t in top_terms(reviews)]
    assert "paneer" in terms and "samosa" not in terms
