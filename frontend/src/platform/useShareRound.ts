import { useCallback, useRef, useState } from "react";
import { toPng } from "html-to-image";
import { tokens } from "@/brand/theme";
import type { ShareMessage } from "@/domain/share";
import { downloadDataUrl } from "@/platform/downloadDataUrl";

const chartColors = [tokens.color.card, tokens.color.primary, tokens.color.borderStrong];
const motion = /^(animation|transition|timeline|view|scroll|overscroll)-/;
const logicalTwin = /-(block|inline)(-|$)|^(block|inline)-size$|-(start|end)-(start|end)-/;

function pictureStyles(): string[] {
  return Array.from(getComputedStyle(document.documentElement)).filter((name) =>
    name.startsWith("--") ? chartColors.includes(`var(${name})`) : !motion.test(name) && !logicalTwin.test(name),
  );
}

export function useShareRound(draw: typeof toPng = toPng) {
  const cardRef = useRef<HTMLDivElement>(null);
  const [sharing, setSharing] = useState(false);

  const share = useCallback(async (message: ShareMessage) => {
    if (!cardRef.current) return;
    setSharing(true);
    try {
      const dataUrl = await draw(cardRef.current, {
        pixelRatio: 2,
        includeStyleProperties: pictureStyles(),
      });
      const blob = await (await fetch(dataUrl)).blob();
      const file = new File([blob], "round.png", { type: "image/png" });

      if (navigator.canShare?.({ files: [file] })) {
        await navigator.share({ files: [file], title: message.title, text: message.text });
      } else {
        downloadDataUrl(dataUrl, message.fileName);
      }
    } catch (err) {
      if (err instanceof Error && err.name !== "AbortError") {
        console.error("Share failed:", err);
      }
    } finally {
      setSharing(false);
    }
  }, [draw]);

  return { cardRef, share, sharing };
}
