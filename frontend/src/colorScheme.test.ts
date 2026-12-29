import { act, renderHook } from "@testing-library/react";
import { expect, it, vi } from "vitest";
import { useColorScheme } from "./colorScheme";

it("follows the browser's color scheme when it changes", () => {
  const query = Object.assign(new EventTarget(), { matches: false });
  vi.mocked(window.matchMedia).mockReturnValue(query as unknown as MediaQueryList);
  const { result } = renderHook(() => useColorScheme());
  expect(result.current).toBe("light");

  act(() => {
    query.matches = true;
    query.dispatchEvent(new Event("change"));
  });

  expect(result.current).toBe("dark");
});
