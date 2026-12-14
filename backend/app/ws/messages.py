from datetime import datetime
from typing import Annotated, Literal, Union

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter

from app.market.models import Bar, NewsItem
from app.types import Money


SessionStatus = Literal["created", "running", "paused", "awaiting_limits", "finished"]


class _Message(BaseModel):
    # Serialized messages always carry their `type`, so the schema marks it required.
    model_config = ConfigDict(json_schema_serialization_defaults_required=True)


class ClockMessage(_Message):
    type: Literal["clock"] = "clock"
    sim_time: datetime
    status: SessionStatus


class BarMessage(_Message):
    type: Literal["bar"] = "bar"
    asset_id: int
    bar: Bar


class NewsMessage(_Message):
    type: Literal["news"] = "news"
    item: NewsItem


class FillMessage(_Message):
    type: Literal["fill"] = "fill"
    portfolio_id: int
    order_id: int
    status: Literal["filled", "rejected"]
    price: Money | None
    reason: str | None


class QuoteMessage(_Message):
    """The newest price of a live asset, about once a second. open_24h gives the day's change."""
    type: Literal["quote"] = "quote"
    asset_id: int
    price: Money
    open_24h: Money
    quoted_at: datetime


class PeriodMessage(_Message):
    type: Literal["period"] = "period"
    period_no: int
    starts_at: datetime
    ends_at: datetime
    awaiting_limits: bool


class AdjustmentMessage(_Message):
    type: Literal["adjustment"] = "adjustment"
    portfolio_id: int
    asset_id: int
    action_type: Literal["split", "dividend"]
    qty_delta: Money
    cash_delta: Money


class DecisionMessage(_Message):
    """An agent decided (or failed to). Carries no prompt or rationale; those stay with the owner."""
    type: Literal["decision"] = "decision"
    competitor_id: int
    sim_time: datetime
    actions: int
    error: Literal["timeout", "credentials_unavailable", "refusal", "truncated", "invalid_reply",
                   "provider_error"] | None


ServerMessage = Annotated[
    Union[ClockMessage, BarMessage, NewsMessage, QuoteMessage, FillMessage, PeriodMessage, AdjustmentMessage, DecisionMessage],
    Field(discriminator="type"),
]
server_message_adapter: TypeAdapter = TypeAdapter(ServerMessage)
