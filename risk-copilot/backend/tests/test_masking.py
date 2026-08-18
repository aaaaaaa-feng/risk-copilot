from __future__ import annotations

from backend.app.masking import mask_record, mask_value


def test_sensitive_columns_are_masked() -> None:
    record = mask_record(
        {
            "customer_name": "张三",
            "phone": "13812348888",
            "id_card": "110101199001011234",
            "bank_card": "6222021234567890123",
            "email": "alice@example.com",
            "channel": "APP",
        }
    )

    assert record["customer_name"] == "张**"
    assert record["phone"] == "138****8888"
    assert str(record["id_card"]).startswith("110")
    assert str(record["id_card"]).endswith("1234")
    assert str(record["bank_card"]).startswith("622202")
    assert str(record["bank_card"]).endswith("0123")
    assert record["email"] == "a***@example.com"
    assert record["channel"] == "APP"


def test_short_and_null_values_fail_closed() -> None:
    assert mask_value("phone", "123") == "***"
    assert mask_value("customer_name", "") == ""
    assert mask_value("email", "not-an-email") == "***"
    assert mask_value("phone", None) is None
    assert mask_value("payload", b"secret") == "[binary omitted]"
