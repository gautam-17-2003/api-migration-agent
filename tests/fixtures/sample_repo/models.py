"""Sample Pydantic v1 model for testing the migration agent.

This file deliberately uses Pydantic v1 API patterns that should
be detected and migrated to v2 by the agent.
"""

from typing import List, Optional
from pydantic import BaseModel, validator


class Address(BaseModel):
    """A simple address model using Pydantic v1 patterns."""

    street: str
    city: str
    zip_code: str
    country: str = "US"

    class Config:
        orm_mode = True
        schema_extra = {
            "example": {
                "street": "123 Main St",
                "city": "Springfield",
                "zip_code": "62701",
                "country": "US",
            }
        }

    @validator("zip_code")
    def validate_zip(cls, v):
        """Ensure zip code is numeric and 5 digits."""
        if not v.isdigit() or len(v) != 5:
            raise ValueError("Zip code must be exactly 5 digits")
        return v


class User(BaseModel):
    """A user model with multiple v1 patterns."""

    name: str
    email: str
    age: Optional[int] = None
    addresses: List[Address] = []

    class Config:
        allow_population_by_field_name = True

    @validator("email")
    def validate_email(cls, v):
        """Basic email validation."""
        if "@" not in v:
            raise ValueError("Invalid email address")
        return v.lower()

    @validator("name")
    def validate_name(cls, v):
        """Ensure name is not empty."""
        if not v.strip():
            raise ValueError("Name cannot be empty")
        return v.strip()

    def to_dict(self):
        """Convert to dictionary using v1 .dict() method."""
        return self.dict()

    def to_json(self):
        """Convert to JSON using v1 .json() method."""
        return self.json()

    @classmethod
    def from_data(cls, data: dict) -> "User":
        """Create from dict using v1 .parse_obj() method."""
        return cls.parse_obj(data)
