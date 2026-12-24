import { cn } from "@/brand/cn";
import { formatCount } from "@/domain/format";

const DIGITS = Array.from({ length: 10 }, (_, digit) => digit);

function TickerNumber({ value, className }: { value: number; className?: string }) {
  const shown = formatCount(value);
  return (
    <span data-slot="ticker-number" className={cn("inline-flex tabular-nums", className)}>
      <span className="sr-only">{shown}</span>
      {Array.from(shown, (character, i) => {
        const place = shown.length - i;
        const digit = Number(character);
        if (Number.isNaN(digit)) {
          return (
            <span key={place} aria-hidden>
              {character}
            </span>
          );
        }
        return (
          <span key={place} aria-hidden className="relative h-lh overflow-hidden">
            <span className="invisible">{character}</span>
            <span
              data-slot="ticker-digit"
              data-digit={digit}
              className="absolute inset-x-0 top-0 flex flex-col items-center transition-transform duration-500 ease-out motion-reduce:transition-none"
              style={{ transform: `translateY(-${digit * DIGITS.length}%)` }}
            >
              {DIGITS.map((option) => (
                <span key={option} className="h-lh">
                  {option}
                </span>
              ))}
            </span>
          </span>
        );
      })}
    </span>
  );
}

export { TickerNumber };
