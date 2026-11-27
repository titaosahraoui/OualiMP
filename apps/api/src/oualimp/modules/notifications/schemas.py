from pydantic import BaseModel, Field

# A push service URL (Apple, Google, Mozilla): always HTTPS. Refusing anything else keeps the API from
# posting to an arbitrary internal address.
ENDPOINT = Field(min_length=9, max_length=2048, pattern=r"^https://[^\s]+$")


class SubscriptionKeys(BaseModel):
    p256dh: str = Field(min_length=1, max_length=256)
    auth: str = Field(min_length=1, max_length=256)


class SubscriptionIn(BaseModel):
    endpoint: str = ENDPOINT
    keys: SubscriptionKeys


class EndpointIn(BaseModel):
    endpoint: str = ENDPOINT


class VapidKeyOut(BaseModel):
    key: str | None
