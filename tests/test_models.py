from models import Casino


def test_casino_to_dict_returns_serializable_mapping() -> None:
    c = Casino(name="Stake.us", states=["TX", "FL"], url="https://stake.us")
    assert c.to_dict() == {
        "name": "Stake.us",
        "states": ["TX", "FL"],
        "url": "https://stake.us",
    }


def test_casino_normalized_name_lowercases_and_strips() -> None:
    assert Casino(name="  Stake.us  ", states=[], url=None).normalized_name == "stake.us"
