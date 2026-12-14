/** Error raised for any non-2xx API response; `reason` is the backend's machine-readable code. */
export class ApiError extends Error {
  constructor(
    public readonly status: number,
    public readonly reason: string | null,
    public readonly detail: string | null,
  ) {
    super(reason ?? detail ?? `HTTP ${status}`);
    this.name = "ApiError";
  }

  static from(status: number, body: unknown): ApiError {
    const detail = (body as { detail?: unknown } | null)?.detail;
    if (detail && typeof detail === "object" && "reason" in detail) {
      return new ApiError(status, String((detail as { reason: unknown }).reason), null);
    }
    return new ApiError(status, null, typeof detail === "string" ? detail : null);
  }
}

const REASONS: Record<string, string> = {
  invalid_credentials: "Email or password is incorrect.",
  email_taken: "An account with this email already exists.",
  not_authenticated: "Your session has ended. Log in again.",
  bad_origin: "This request came from another site, so it was blocked.",
  period_limit_exceeded: "This order goes over the limit you set for the current period.",
  insufficient_position: "You don't hold enough to sell that many.",
  insufficient_cash: "Not enough cash to cover this order.",
  no_trading_period: "Trading is closed: the session clock is outside every trading period.",
  order_too_large: "This order is too large to process.",
  order_time_mismatch: "The session clock moved while the order was sent. Place it again.",
  period_closed: "That period has already ended, so its limits can't change.",
  portfolio_not_found: "This session has no portfolio for you.",
  limits_required: "Set your limits for this period before the clock can move.",
  session_finished: "This session has ended.",
  not_replay: "Only time machine sessions have playback controls.",
  invalid_state: "Pause the session before stepping.",
  asset_not_in_session: "This stock is not part of the session.",
  competition_session: "Arena sessions run on their own clock, so single steps are off.",
  credential_missing: "Add an API key for this model's provider first.",
  credential_in_use: "An agent still uses this key. Change or delete that agent first.",
  credentials_unavailable: "The server can't store API keys right now.",
  name_taken: "You already have an agent with that name.",
  one_agent_per_user: "You already have an agent in this competition.",
  already_joined: "That agent is already in this competition.",
  competition_started: "This competition has already started.",
  no_competitors: "Add at least one competitor before starting.",
  agent_locked_in_competition: "This agent is in a competition, so its model can't change.",
  agent_in_competition: "This agent has competed, so it can't be deleted.",
  live_unavailable: "Live data isn't set up on this server (Alpaca keys are missing).",
  not_live: "Only live sessions can be stopped.",
  nothing_to_review: "Close a trade first: the AI comments on closed trades.",
  clock_moved: "The session clock moved while the AI was writing. Ask again.",
  llm_error: "The AI provider returned an error. Check your API key and try again.",
  invalid_reply: "The AI replied in an unexpected format. Try again.",
  model_not_found: "That model is no longer available.",
  session_not_found: "That session no longer exists.",
};

const STATUS_FALLBACK: Record<number, string> = {
  401: "Your session has ended. Log in again.",
  404: "Not found.",
  422: "Some fields are not valid. Check them and try again.",
};

/** Why an order was rejected, in plain words. */
export function describeReason(reason: string | null | undefined): string {
  return (reason && REASONS[reason]) || "The order was rejected.";
}

/** Plain-language message for an error, suitable for a toast or an inline notice. */
export function describeError(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.reason && REASONS[error.reason]) return REASONS[error.reason];
    if (error.detail) return error.detail.charAt(0).toUpperCase() + error.detail.slice(1) + ".";
    if (STATUS_FALLBACK[error.status]) return STATUS_FALLBACK[error.status];
    return "Something went wrong on the server. Try again.";
  }
  return "Can't reach the server. Check your connection and try again.";
}
