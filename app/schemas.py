"""Request and response shapes. Every field is checked before it reaches the model."""
import re
from typing import Literal, Optional

from pydantic import BaseModel, Field, field_validator, model_validator

from rent_analyzer.features import AMENITY_RULES

AmenityName = Literal[tuple(AMENITY_RULES)]
USERNAME_PATTERN = re.compile(r"^[A-Za-z0-9_.]{3,30}$")
LOCATION_DECIMALS = 3


class Credentials(BaseModel):
    username: str = Field(min_length=3, max_length=30)
    password: str = Field(min_length=8, max_length=128)

    @field_validator("username")
    @classmethod
    def username_characters(cls, value):
        # fullmatch, because "$" in match() also accepts a hidden newline at the end
        if not USERNAME_PATTERN.fullmatch(value):
            raise ValueError("Use 3 to 30 letters, numbers, dots or underscores")
        return value


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in_minutes: int


class ListingRequest(BaseModel):
    """What a property manager tells us about one listing."""
    borough: str
    room_type: str
    property_group: str
    accommodates: int = Field(ge=1, le=16)
    bedrooms: int = Field(ge=0, le=10)
    beds: int = Field(ge=0, le=20)
    bathrooms: float = Field(ge=0, le=10)
    bath_shared: bool = False
    amenities: list[AmenityName] = Field(default_factory=list)
    amenities_count: int = Field(ge=0, le=150, description="Total amenities listed")
    minimum_nights: int = Field(ge=1, le=365)
    availability_365: int = Field(ge=0, le=365)
    number_of_reviews: int = Field(ge=0, le=5000)
    review_scores_rating: Optional[float] = Field(default=None, ge=0, le=5)
    review_scores_location: Optional[float] = Field(default=None, ge=0, le=5)
    review_scores_value: Optional[float] = Field(default=None, ge=0, le=5)
    host_is_superhost: bool = False
    calculated_host_listings_count: int = Field(ge=1, le=1000)
    latitude: Optional[float] = Field(default=None, ge=51.2, le=51.8)
    longitude: Optional[float] = Field(default=None, ge=-0.6, le=0.4)
    current_price: float = Field(gt=0, le=20000, description="Your nightly price in £")

    @field_validator("latitude", "longitude")
    @classmethod
    def round_location(cls, value):
        # About 100 m: Inside Airbnb already blurs listings by up to 150 m, so more detail adds nothing
        return None if value is None else round(value, LOCATION_DECIMALS)

    @model_validator(mode="after")
    def consistent_details(self):
        if (self.latitude is None) != (self.longitude is None):
            raise ValueError("Give both latitude and longitude, or neither")
        if self.number_of_reviews == 0 and self.review_scores_rating is not None:
            raise ValueError("A listing with no reviews cannot have a review score")
        if len(set(self.amenities)) > self.amenities_count:
            raise ValueError("Total amenities cannot be lower than the number ticked")
        return self
