from models import Casino, NewsItem


def test_casino_to_dict_returns_serializable_mapping() -> None:
    c = Casino(name="Stake.us", states=["TX", "FL"], url="https://stake.us")
    assert c.to_dict() == {
        "name": "Stake.us",
        "states": ["TX", "FL"],
        "url": "https://stake.us",
    }


def test_casino_normalized_name_lowercases_and_strips() -> None:
    assert Casino(name="  Stake.us  ", states=[], url=None).normalized_name == "stake.us"


def test_casino_canonical_key_matches_across_punctuation_and_spacing() -> None:
    """Different sources spell the same casino slightly differently.
    Canonical key collapses these so merge can dedupe."""
    examples = [
        ("Stake.us", "stake"),  # strip .us TLD
        ("Stake", "stake"),
        ("McLuck", "mcluck"),
        ("McLuck Casino", "mcluck"),  # strip trailing "casino"
        ("Mcluck", "mcluck"),
        ("WOW Vegas", "wowvegas"),
        ("Wow Vegas", "wowvegas"),
        ("Mega Bonanza", "megabonanza"),
        ("MegaBonanza", "megabonanza"),
        ("Hello Millions", "hellomillions"),
        ("Hello Millions Casino", "hellomillions"),
        ("Crown Coins", "crowncoins"),
        ("CrownCoinsCasino", "crowncoins"),
        ("Sidepot.us", "sidepot"),
        # Bug fix: TLD followed by " Casino" must still dedupe.
        ("Modo.us", "modo"),
        ("Modo.us Casino", "modo"),
        ("MyPrize.US", "myprize"),
        ("MyPrize.US Casino", "myprize"),
        ("LuckyBird.io", "luckybird"),
        # "Social Casino" is the same brand as "Casino" — strip both.
        ("Sixty6 Casino", "sixty6"),
        ("Sixty6 Social Casino", "sixty6"),
    ]
    for raw, expected in examples:
        actual = Casino(name=raw, states=[], url=None).canonical_key
        assert actual == expected, f"{raw!r} -> {actual!r}, expected {expected!r}"


def test_newsitem_to_dict_returns_serializable_mapping() -> None:
    n = NewsItem(
        title="Title",
        url="https://example.com/x",
        snippet="A short summary",
        published_date="Tue, 05 May 2026 12:33:06 GMT",
        score=0.99,
    )
    assert n.to_dict() == {
        "title": "Title",
        "url": "https://example.com/x",
        "snippet": "A short summary",
        "published_date": "Tue, 05 May 2026 12:33:06 GMT",
        "score": 0.99,
    }


def test_newsitem_published_date_optional() -> None:
    n = NewsItem(title="t", url="u", snippet="s", published_date=None, score=0.5)
    assert n.to_dict()["published_date"] is None
