import "@testing-library/jest-dom/vitest";
import { cleanup } from "@testing-library/react";
import { afterEach, beforeEach, vi } from "vitest";

beforeEach(() => {
  window.matchMedia = vi.fn((media: string) =>
    Object.assign(new EventTarget(), { matches: false, media }) as MediaQueryList,
  );
});
afterEach(cleanup);
