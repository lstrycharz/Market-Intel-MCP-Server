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
