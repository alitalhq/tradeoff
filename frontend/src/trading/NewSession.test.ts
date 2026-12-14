import { describe, expect, test } from "vitest";
import { dayAfter, dayStart } from "./NewSession";

describe("session dates", () => {
  test("a date starts at midnight in New York, winter or summer", () => {
    expect(dayStart("2025-01-02")).toBe("2025-01-02T05:00:00Z");
    expect(dayStart("2025-07-01")).toBe("2025-07-01T04:00:00Z");
  });

  test("daylight saving days keep the midnight that day had", () => {
    expect(dayStart("2025-03-09")).toBe("2025-03-09T05:00:00Z");
    expect(dayStart("2025-11-02")).toBe("2025-11-02T04:00:00Z");
  });

  test("the end date is included up to the next midnight", () => {
    expect(dayAfter("2025-06-30")).toBe("2025-07-01T04:00:00Z");
    expect(dayAfter("2025-12-31")).toBe("2026-01-01T05:00:00Z");
  });
});
