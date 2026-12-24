import { useRef, useState } from "react";
import { ArrowDown, ArrowUp, GripVertical } from "lucide-react";
import { cn } from "@/brand/cn";
import type { CardRow } from "@/domain";
import { Button } from "./Button";

const LABELS: Record<CardRow, string> = { score: "Score", putts: "Putts", shots: "Shots to green" };
const HOLES = ["1", "2"] as const;

interface CardRowOrderProps {
  rows: readonly CardRow[];
  nameRow: CardRow;
  golfer?: string;
  onChange: (rows: CardRow[], nameRow: CardRow) => void;
  className?: string;
}

type Drag = { type: "row"; row: CardRow } | { type: "name" };

function CardRowOrder({ rows, nameRow, golfer = "", onChange, className }: CardRowOrderProps) {
  const dragging = useRef<Drag | null>(null);
  const [picked, setPicked] = useState<CardRow | null>(null);
  const nameOn = rows.includes(nameRow) ? nameRow : "score";
  const selected = picked !== null && rows.includes(picked) ? picked : null;
  const selectedAt = selected === null ? -1 : rows.indexOf(selected);
  const chip = golfer.trim() === "" ? "Name" : golfer.trim();

  const move = (row: CardRow, to: number) => {
    const from = rows.indexOf(row);
    if (from === to || to < 0 || to >= rows.length) return;
    const next = [...rows];
    next.splice(from, 1);
    next.splice(to, 0, row);
    onChange(next, nameOn);
  };

  const dragTo = (to: number) => {
    const drag = dragging.current;
    if (!drag || to < 0 || to >= rows.length) return;
    if (drag.type === "name") {
      if (rows[to] !== nameOn) onChange([...rows], rows[to]);
      return;
    }
    move(drag.row, to);
  };

  const onTouchMove = (event: React.TouchEvent) => {
    if (!dragging.current || event.touches.length === 0) return;
    const touch = event.touches[0];
    const host = document.elementFromPoint(touch.clientX, touch.clientY)?.closest<HTMLElement>("[data-row-index]");
    const index = host?.dataset.rowIndex;
    if (index == null) return;
    dragTo(Number.parseInt(index, 10));
  };
  const end = () => {
    dragging.current = null;
  };
  const startRow = (row: CardRow) => {
    dragging.current = { type: "row", row };
  };
  const startName = (event: React.SyntheticEvent) => {
    event.stopPropagation();
    dragging.current = { type: "name" };
  };
  const shift = (by: number) => {
    if (selected !== null) move(selected, selectedAt + by);
  };
  const moveLabel = (way: string) => (selected === null ? `Move ${way}` : `Move ${LABELS[selected].toLowerCase()} ${way}`);

  return (
    <div data-slot="card-row-order" className={cn("flex flex-col gap-2.5", className)}>
      <p className="text-body text-foreground-secondary">
        Drag the rows to match your card, and your name to the row it’s on.
      </p>
      <div
        className="overflow-hidden rounded-lg border border-border-strong bg-card"
        onTouchMove={onTouchMove}
        onTouchEnd={end}
        onTouchCancel={end}
      >
        <div aria-hidden className="flex h-7 items-center bg-muted text-meta font-semibold text-foreground-secondary">
          <span className="w-27 shrink-0 pl-2.5 md:w-32">Name</span>
          <span className="w-28 shrink-0 border-l border-border pl-2.5 md:w-36">Hole</span>
          {HOLES.map((hole) => (
            <span key={hole} className="flex-1 text-center">
              {hole}
            </span>
          ))}
        </div>
        {rows.map((row, i) => (
          <div
            key={row}
            data-row-index={i}
            className={cn(
              "flex h-13 items-stretch border-t border-border md:h-12",
              row === selected && "ring-2 ring-primary ring-inset",
            )}
            onDragOver={(event) => {
              event.preventDefault();
              dragTo(i);
            }}
            onDrop={end}
          >
            <div className="flex w-27 shrink-0 p-1.5 md:w-32">
              {row === nameOn ? (
                <button
                  type="button"
                  draggable
                  data-slot="card-row-name"
                  aria-label={`Your name, on the ${LABELS[row].toLowerCase()} row`}
                  onDragStart={startName}
                  onDragEnd={end}
                  onTouchStart={startName}
                  className="relative z-0 flex w-max min-w-full cursor-grab touch-none! items-center justify-center gap-1 rounded-lg bg-foreground px-2 text-meta font-bold whitespace-nowrap text-card select-none active:cursor-grabbing"
                >
                  <GripVertical aria-hidden className="size-icon-xs shrink-0" />
                  {chip}
                </button>
              ) : (
                <button
                  type="button"
                  aria-label={`Put your name on the ${LABELS[row].toLowerCase()} row`}
                  onClick={() => onChange([...rows], row)}
                  className="flex-1 rounded-lg border border-dashed border-border-strong"
                />
              )}
            </div>
            <button
              type="button"
              draggable
              aria-pressed={row === selected}
              onClick={() => setPicked(row === selected ? null : row)}
              onDragStart={() => {
                startRow(row);
                setPicked(row);
              }}
              onDragEnd={end}
              onTouchStart={() => startRow(row)}
              className="relative z-10 flex min-w-0 flex-1 cursor-grab touch-none! items-stretch border-l border-border bg-card text-left select-none active:cursor-grabbing"
            >
              <span className="flex w-28 shrink-0 items-center gap-1.5 pr-1.5 pl-2 md:w-36">
                <GripVertical aria-hidden className="size-icon-sm shrink-0 text-muted-foreground" />
                <span data-slot="card-row-label" className="text-body-sm font-semibold text-foreground">
                  {LABELS[row]}
                </span>
              </span>
              {HOLES.map((hole) => (
                <span key={hole} className="flex-1 border-l border-border" />
              ))}
            </button>
          </div>
        ))}
      </div>
      <div className="flex items-center gap-2">
        <Button variant="outline" size="icon" aria-label={moveLabel("up")} disabled={selectedAt <= 0} onClick={() => shift(-1)}>
          <ArrowUp aria-hidden />
        </Button>
        <Button
          variant="outline"
          size="icon"
          aria-label={moveLabel("down")}
          disabled={selectedAt < 0 || selectedAt >= rows.length - 1}
          onClick={() => shift(1)}
        >
          <ArrowDown aria-hidden />
        </Button>
        <span className="text-body-sm text-muted-foreground">Or tap a row and use the arrows.</span>
      </div>
    </div>
  );
}

export { CardRowOrder };
