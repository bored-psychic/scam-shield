import { useEffect, useRef } from "react";
import { mountInboxGlass } from "../lib/glassShader";

export default function CheckerGlass({ opacity }: { opacity: number }) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const redraw = useRef<(() => void) | undefined>(undefined);

  useEffect(() => {
    if (!canvas.current) return;
    const glass = mountInboxGlass(canvas.current);
    redraw.current = glass?.draw;
    return () => {
      redraw.current = undefined;
      glass?.dispose();
      window.dispatchEvent(new Event("inboxglasschange"));
    };
  }, []);

  useEffect(() => {
    redraw.current?.();
    window.dispatchEvent(new Event("inboxglasschange"));
  }, [opacity]);

  return <canvas ref={canvas} className="inbox-glass" aria-hidden="true" />;
}
