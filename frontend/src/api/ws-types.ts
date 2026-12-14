/* Generated from contracts/ws-schema.json. Do not edit. */

export type WsSchema =
  | ClockMessage
  | BarMessage
  | NewsMessage
  | QuoteMessage
  | FillMessage
  | PeriodMessage
  | AdjustmentMessage
  | DecisionMessage;
export type SimTime = string;
export type Status = "created" | "running" | "paused" | "awaiting_limits" | "finished";
export type Type = "clock";
export type AssetId = number;
export type AssetId1 = number;
export type BarEnd = string;
export type BarStart = string;
export type Close = string;
export type High = string;
export type Low = string;
export type Open = string;
export type Timeframe = string;
export type Volume = number;
export type Type1 = "bar";
export type Headline = string;
export type Id = number;
export type PublishedAt = string;
export type Source = string;
export type Summary = string;
export type Url = string;
export type Type2 = "news";
export type AssetId2 = number;
export type Open24H = string;
export type Price = string;
export type QuotedAt = string;
export type Type3 = "quote";
export type OrderId = number;
export type PortfolioId = number;
export type Price1 = string | null;
export type Reason = string | null;
export type Status1 = "filled" | "rejected";
export type Type4 = "fill";
export type AwaitingLimits = boolean;
export type EndsAt = string;
export type PeriodNo = number;
export type StartsAt = string;
export type Type5 = "period";
export type ActionType = "split" | "dividend";
export type AssetId3 = number;
export type CashDelta = string;
export type PortfolioId1 = number;
export type QtyDelta = string;
export type Type6 = "adjustment";
export type Actions = number;
export type CompetitorId = number;
export type Error =
  ("timeout" | "credentials_unavailable" | "refusal" | "truncated" | "invalid_reply" | "provider_error") | null;
export type SimTime1 = string;
export type Type7 = "decision";

export interface ClockMessage {
  sim_time: SimTime;
  status: Status;
  type: Type;
}
export interface BarMessage {
  asset_id: AssetId;
  bar: Bar;
  type: Type1;
}
export interface Bar {
  asset_id: AssetId1;
  bar_end: BarEnd;
  bar_start: BarStart;
  close: Close;
  high: High;
  low: Low;
  open: Open;
  timeframe: Timeframe;
  volume: Volume;
}
export interface NewsMessage {
  item: NewsItem;
  type: Type2;
}
export interface NewsItem {
  headline: Headline;
  id: Id;
  published_at: PublishedAt;
  source: Source;
  summary: Summary;
  url: Url;
}
/**
 * The newest price of a live asset, about once a second. open_24h gives the day's change.
 */
export interface QuoteMessage {
  asset_id: AssetId2;
  open_24h: Open24H;
  price: Price;
  quoted_at: QuotedAt;
  type: Type3;
}
export interface FillMessage {
  order_id: OrderId;
  portfolio_id: PortfolioId;
  price: Price1;
  reason: Reason;
  status: Status1;
  type: Type4;
}
export interface PeriodMessage {
  awaiting_limits: AwaitingLimits;
  ends_at: EndsAt;
  period_no: PeriodNo;
  starts_at: StartsAt;
  type: Type5;
}
export interface AdjustmentMessage {
  action_type: ActionType;
  asset_id: AssetId3;
  cash_delta: CashDelta;
  portfolio_id: PortfolioId1;
  qty_delta: QtyDelta;
  type: Type6;
}
/**
 * An agent decided (or failed to). Carries no prompt or rationale; those stay with the owner.
 */
export interface DecisionMessage {
  actions: Actions;
  competitor_id: CompetitorId;
  error: Error;
  sim_time: SimTime1;
  type: Type7;
}
