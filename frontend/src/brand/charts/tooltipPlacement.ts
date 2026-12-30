interface Size {
  width: number;
  height: number;
}

interface Anchor {
  x: number;
  y?: number;
}

export interface TooltipPlacement {
  left: number;
  top: number;
}

function clamp(value: number, max: number): number {
  return Math.min(Math.max(value, 0), Math.max(max, 0));
}

export function placeTooltip(box: Size, tip: Size, at: Anchor, gap: number): TooltipPlacement {
  const pointX = at.x * box.width;
  const right = pointX + gap;
  const left = right + tip.width <= box.width ? right : pointX - gap - tip.width;
  if (at.y == null) return { left: clamp(left, box.width - tip.width), top: 0 };
  const pointY = at.y * box.height;
  const above = pointY - tip.height;
  const top = above >= 0 ? above : pointY;
  return { left: clamp(left, box.width - tip.width), top: clamp(top, box.height - tip.height) };
}
