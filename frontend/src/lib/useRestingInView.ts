import { useEffect, useEffectEvent, useRef, type RefObject } from "react";

const REST_MS = 300;

export function useRestingInView<T extends Element>(onRest: () => void): RefObject<T | null> {
  const ref = useRef<T>(null);
  const rested = useEffectEvent(onRest);

  useEffect(() => {
    if (!ref.current) return;
    let timer = 0;
    const observer = new IntersectionObserver((entries) => {
      window.clearTimeout(timer);
      if (!entries.at(-1)?.isIntersecting) return;
      timer = window.setTimeout(() => {
        observer.disconnect();
        rested();
      }, REST_MS);
    });
    observer.observe(ref.current);
    return () => {
      window.clearTimeout(timer);
      observer.disconnect();
    };
  }, []);

  return ref;
}
