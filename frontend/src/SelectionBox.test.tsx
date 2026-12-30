import { fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";
import { SelectionBox } from "./SelectionBox";

class PointerEventStub extends MouseEvent {
  readonly pointerId: number;
  readonly isPrimary: boolean;

  constructor(type: string, init: MouseEventInit & { pointerId?: number; isPrimary?: boolean } = {}) {
    super(type, init);
    this.pointerId = init.pointerId ?? 1;
    this.isPrimary = init.isPrimary ?? true;
  }
}

beforeAll(() => {
  if (!("PointerEvent" in window)) {
    Object.defineProperty(window, "PointerEvent", { value: PointerEventStub });
  }
  if (!("setPointerCapture" in HTMLElement.prototype)) {
    Object.defineProperty(HTMLElement.prototype, "setPointerCapture", { value: () => {} });
  }
});

const ORIGIN = { left: 10, top: 20 };

beforeEach(() => {
  vi.spyOn(HTMLElement.prototype, "getBoundingClientRect").mockReturnValue({
    ...ORIGIN, right: 0, bottom: 0, width: 0, height: 0, x: ORIGIN.left, y: ORIGIN.top, toJSON: () => ({}),
  } as DOMRect);
});

afterEach(() => {
  vi.restoreAllMocks();
});

function at(x: number, y: number, init: MouseEventInit & { pointerId?: number; isPrimary?: boolean } = {}) {
  return { clientX: ORIGIN.left + x, clientY: ORIGIN.top + y, button: 0, pointerId: 1, isPrimary: true, ...init };
}

function setup() {
  const onSelect = vi.fn();
  const onPan = vi.fn();
  const onWheel = vi.fn();
  const { container } = render(<SelectionBox onSelect={onSelect} onPan={onPan} onWheel={onWheel} />);
  const overlay = screen.getByTestId("selection-overlay");
  return { onSelect, onPan, onWheel, container, overlay };
}

describe("SelectionBox", () => {
  it("normalizes a drag from top-left to bottom-right", () => {
    const { onSelect, overlay } = setup();

    fireEvent.pointerDown(overlay, at(30, 40));
    fireEvent.pointerMove(overlay, at(100, 100));
    fireEvent.pointerUp(overlay, at(100, 100));

    expect(onSelect).toHaveBeenCalledTimes(1);
    expect(onSelect).toHaveBeenCalledWith([30, 40], [100, 100]);
  });

  it("normalizes a drag from bottom-right to top-left", () => {
    const { onSelect, overlay } = setup();

    fireEvent.pointerDown(overlay, at(100, 100));
    fireEvent.pointerMove(overlay, at(30, 40));
    fireEvent.pointerUp(overlay, at(30, 40));

    expect(onSelect).toHaveBeenCalledWith([30, 40], [100, 100]);
  });

  it("draws the box during a drag and removes it afterwards", () => {
    const { overlay, container } = setup();

    fireEvent.pointerDown(overlay, at(30, 40));
    fireEvent.pointerMove(overlay, at(100, 100));

    const box = container.querySelector<HTMLElement>(".selection-box");
    expect(box?.style.left).toBe("30px");
    expect(box?.style.top).toBe("40px");
    expect(box?.style.width).toBe("70px");
    expect(box?.style.height).toBe("60px");

    fireEvent.pointerUp(overlay, at(100, 100));

    expect(container.querySelector(".selection-box")).toBeNull();
  });

  it("calls onSelect with a zero-size box on a tap", () => {
    const { onSelect, overlay } = setup();

    fireEvent.pointerDown(overlay, at(50, 50));
    fireEvent.pointerUp(overlay, at(50, 50));

    expect(onSelect).toHaveBeenCalledWith([50, 50], [50, 50]);
  });

  it("removes the box on pointercancel without calling onSelect", () => {
    const { onSelect, overlay, container } = setup();

    fireEvent.pointerDown(overlay, at(30, 40));
    fireEvent.pointerMove(overlay, at(100, 100));
    fireEvent.pointerCancel(overlay, at(100, 100));

    expect(container.querySelector(".selection-box")).toBeNull();
    expect(onSelect).not.toHaveBeenCalled();
  });

  it("ignores a second pointer while the first is dragging", () => {
    const { onSelect, overlay, container } = setup();

    fireEvent.pointerDown(overlay, at(30, 40, { pointerId: 1 }));
    fireEvent.pointerDown(overlay, at(200, 200, { pointerId: 2, isPrimary: false }));
    fireEvent.pointerMove(overlay, at(300, 300, { pointerId: 2, isPrimary: false }));
    fireEvent.pointerUp(overlay, at(300, 300, { pointerId: 2, isPrimary: false }));

    expect(onSelect).not.toHaveBeenCalled();
    expect(container.querySelector(".selection-box")).not.toBeNull();

    fireEvent.pointerMove(overlay, at(100, 100, { pointerId: 1 }));
    fireEvent.pointerUp(overlay, at(100, 100, { pointerId: 1 }));

    expect(onSelect).toHaveBeenCalledTimes(1);
    expect(onSelect).toHaveBeenCalledWith([30, 40], [100, 100]);
  });

  it("pans while the wheel is held down, without selecting", () => {
    const { onSelect, onPan, overlay, container } = setup();

    fireEvent.pointerDown(overlay, at(50, 50, { button: 1 }));
    expect(overlay).toHaveClass("panning");
    fireEvent.pointerMove(overlay, at(60, 45, { button: -1 }));
    fireEvent.pointerMove(overlay, at(80, 45, { button: -1 }));
    expect(container.querySelector(".selection-box")).toBeNull();
    fireEvent.pointerUp(overlay, at(80, 45, { button: 1 }));
    fireEvent.pointerMove(overlay, at(200, 200, { button: -1 }));

    expect(onPan.mock.calls).toEqual([[10, -5], [20, 0]]);
    expect(onSelect).not.toHaveBeenCalled();
    expect(overlay).not.toHaveClass("panning");
  });

  it("stops the browser's own scrolling when the wheel is pressed", () => {
    const { overlay } = setup();

    expect(fireEvent.mouseDown(overlay, { button: 1 })).toBe(false);
    expect(fireEvent.mouseDown(overlay, { button: 0 })).toBe(true);
  });

  it("passes the wheel on and keeps the page still, except while a box is being drawn", () => {
    const { onWheel, overlay } = setup();

    expect(fireEvent.wheel(overlay, { deltaY: -100 })).toBe(false);
    expect(onWheel).toHaveBeenCalledTimes(1);

    fireEvent.pointerDown(overlay, at(30, 40));
    expect(fireEvent.wheel(overlay, { deltaY: -100 })).toBe(false);
    expect(onWheel).toHaveBeenCalledTimes(1);

    fireEvent.pointerUp(overlay, at(100, 100));
    fireEvent.wheel(overlay, { deltaY: -100 });
    expect(onWheel).toHaveBeenCalledTimes(2);
  });

  it("ignores the right mouse button", () => {
    const { onSelect, overlay, container } = setup();

    fireEvent.pointerDown(overlay, at(30, 40, { button: 2 }));
    fireEvent.pointerMove(overlay, at(100, 100, { button: 2 }));
    fireEvent.pointerUp(overlay, at(100, 100, { button: 2 }));

    expect(container.querySelector(".selection-box")).toBeNull();
    expect(onSelect).not.toHaveBeenCalled();
  });
});
