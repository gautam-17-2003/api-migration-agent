"""Tests for the sample Pydantic models.

These tests verify the behaviour of the models and should continue
to pass after migration from v1 to v2.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest
# pyrefly: ignore [missing-import]
from models import Address, User


class TestAddress:
    def test_create_valid_address(self):
        addr = Address(street="123 Main St", city="Springfield", zip_code="62701")
        assert addr.city == "Springfield"
        assert addr.country == "US"

    def test_invalid_zip_code(self):
        with pytest.raises(ValueError):
            Address(street="123 Main St", city="Springfield", zip_code="abc")

    def test_short_zip_code(self):
        with pytest.raises(ValueError):
            Address(street="123 Main St", city="Springfield", zip_code="123")


class TestUser:
    def test_create_valid_user(self):
        user = User(name="John Doe", email="john@example.com")
        assert user.name == "John Doe"
        assert user.email == "john@example.com"

    def test_email_lowercase(self):
        user = User(name="John", email="JOHN@EXAMPLE.COM")
        assert user.email == "john@example.com"

    def test_invalid_email(self):
        with pytest.raises(ValueError):
            User(name="John", email="not-an-email")

    def test_empty_name(self):
        with pytest.raises(ValueError):
            User(name="   ", email="john@example.com")

    def test_name_stripped(self):
        user = User(name="  John  ", email="john@example.com")
        assert user.name == "John"

    def test_to_dict(self):
        user = User(name="John", email="john@example.com", age=30)
        d = user.to_dict()
        assert isinstance(d, dict)
        assert d["name"] == "John"
        assert d["age"] == 30

    def test_to_json(self):
        user = User(name="John", email="john@example.com")
        j = user.to_json()
        assert isinstance(j, str)
        assert "john@example.com" in j

    def test_from_data(self):
        data = {"name": "Jane", "email": "jane@example.com", "age": 25}
        user = User.from_data(data)
        assert user.name == "Jane"
        assert user.age == 25

    def test_with_addresses(self):
        user = User(
            name="John",
            email="john@example.com",
            addresses=[
                Address(street="123 Main St", city="Springfield", zip_code="62701")
            ],
        )
        assert len(user.addresses) == 1
        assert user.addresses[0].city == "Springfield"
