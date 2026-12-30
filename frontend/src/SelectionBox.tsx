import {
  type MouseEvent as ReactMouseEvent,
  type PointerEvent as ReactPointerEvent,
  useEffect,
  useRef,
  useState,
} from "react";

export type Corner = [x: number, y: number];

type Drag = { pointerId: number; from: Corner; to: Corner };

type Pan = { pointerId: number; last: Corner };

type Rect = { left: number; top: number; width: number; height: number };

const LEFT_BUTTON = 0;
const MIDDLE_BUTTON = 1;

function normalize(a: Corner, b: Corner): [Corner, Corner] {
  return [
    [Math.min(a[0], b[0]), Math.min(a[1], b[1])],
    [Math.max(a[0], b[0]), Math.max(a[1], b[1])],
  ];
}

function toRect(drag: Drag): Rect {
  const [from, to] = normalize(drag.from, drag.to);
  return { left: from[0], top: from[1], width: to[0] - from[0], height: to[1] - from[1] };
}

interface SelectionBoxProps {
  onSelect: (from: Corner, to: Corner) => void;
  onPan: (dx: number, dy: number) => void;
  onWheel: (event: WheelEvent) => void;
}

export function SelectionBox({ onSelect, onPan, onWheel }: SelectionBoxProps) {
  const overlayRef = useRef<HTMLDivElement>(null);
  const dragRef = useRef<Drag | null>(null);
  const panRef = useRef<Pan | null>(null);
  const [panning, setPanning] = useState(false);
  const [rect, setRect] = useState<Rect | null>(null);

  // React's own wheel listeners are passive, so they cannot stop a trackpad pinch from zooming the page.
  useEffect(() => {
    const overlay = overlayRef.current;
    const handleWheel = (event: WheelEvent) => {
      event.preventDefault();
      if (!dragRef.current) onWheel(event);
    };
    overlay?.addEventListener("wheel", handleWheel, { passive: false });
    return () => overlay?.removeEventListener("wheel", handleWheel);
  }, [onWheel]);

  function setDrag(drag: Drag | null) {
    dragRef.current = drag;
    setRect(drag && toRect(drag));
  }

  function setPan(pan: Pan | null) {
    panRef.current = pan;
    setPanning(pan !== null);
  }

  function locate(event: ReactPointerEvent<HTMLDivElement>): Corner {
    const bounds = event.currentTarget.getBoundingClientRect();
    return [event.clientX - bounds.left, event.clientY - bounds.top];
  }

  function handlePointerDown(event: ReactPointerEvent<HTMLDivElement>) {
    if (dragRef.current || panRef.current || !event.isPrimary) return;
    if (event.button !== LEFT_BUTTON && event.button !== MIDDLE_BUTTON) return;
    event.currentTarget.setPointerCapture(event.pointerId);
    const point = locate(event);
    if (event.button === MIDDLE_BUTTON) setPan({ pointerId: event.pointerId, last: point });
    else setDrag({ pointerId: event.pointerId, from: point, to: point });
  }

  function handlePointerMove(event: ReactPointerEvent<HTMLDivElement>) {
    const pan = panRef.current;
    if (pan?.pointerId === event.pointerId) {
      const point = locate(event);
      onPan(point[0] - pan.last[0], point[1] - pan.last[1]);
      panRef.current = { ...pan, last: point };
      return;
    }
    const drag = dragRef.current;
    if (!drag || drag.pointerId !== event.pointerId) return;
    setDrag({ ...drag, to: locate(event) });
  }

  function handlePointerUp(event: ReactPointerEvent<HTMLDivElement>) {
    if (panRef.current?.pointerId === event.pointerId) setPan(null);
    const drag = dragRef.current;
    if (!drag || drag.pointerId !== event.pointerId) return;
    const [from, to] = normalize(drag.from, locate(event));
    setDrag(null);
    onSelect(from, to);
  }

  function handlePointerCancel(event: ReactPointerEvent<HTMLDivElement>) {
    if (panRef.current?.pointerId === event.pointerId) setPan(null);
    if (dragRef.current?.pointerId === event.pointerId) setDrag(null);
  }

  // Browsers on Windows start their own scrolling mode when the wheel is pressed.
  function preventAutoscroll(event: ReactMouseEvent<HTMLDivElement>) {
    if (event.button === MIDDLE_BUTTON) event.preventDefault();
  }

  return (
    <div
      ref={overlayRef}
      className={panning ? "selection-overlay panning" : "selection-overlay"}
      data-testid="selection-overlay"
      onMouseDown={preventAutoscroll}
      onPointerDown={handlePointerDown}
      onPointerMove={handlePointerMove}
      onPointerUp={handlePointerUp}
      onPointerCancel={handlePointerCancel}
    >
      {rect && (
        <div
          className="selection-box"
          style={{ left: `${rect.left}px`, top: `${rect.top}px`, width: `${rect.width}px`, height: `${rect.height}px` }}
        />
      )}
    </div>
  );
}
