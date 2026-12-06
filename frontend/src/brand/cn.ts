import { type ClassValue, clsx } from "clsx";
import { extendTailwindMerge } from "tailwind-merge";
import { borderWidth, shadow, type } from "./theme/tokens";

// tailwind-merge reads the kit's text-*, border-callout and shadow-surface roles as colours unless told they are sizes.
const twMerge = extendTailwindMerge({
  extend: {
    classGroups: {
      "font-size": [{ text: Object.keys(type) }],
      "border-w": [{ border: Object.keys(borderWidth) }],
      shadow: [{ shadow: Object.keys(shadow) }],
    },
  },
});

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}
