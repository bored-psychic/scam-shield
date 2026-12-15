import { useEffect, useRef, type CSSProperties } from "react";
import { mountSliderGlass } from "../lib/glassShader";

export default function InboxOpacitySlider({ value, min, max, renderGlass, onChange }: {
  value: number; min: number; max: number; renderGlass: boolean; onChange: (value: number) => void;
}) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const input = useRef<HTMLInputElement>(null);
  const redraw = useRef<(() => void) | null>(null);

  useEffect(() => {
    if (!canvas.current || !input.current) return;
    const glass = mountSliderGlass(canvas.current, input.current);
    if (!glass) return;
    redraw.current = glass.draw;
    return () => {
      redraw.current = null;
      glass.dispose();
    };
  }, [renderGlass]);

  useEffect(() => { redraw.current?.(); }, [value]);

  return <label className="layout-opacity" style={{ "--slider-progress": `${value}%` } as CSSProperties}>
    {renderGlass && <canvas ref={canvas} className="layout-opacity-glass" aria-hidden="true" />}
    <span>Inbox opacity</span>
    <output>{value}%</output>
    <input ref={input} type="range" min={min} max={max} value={value}
      aria-label="Inbox opacity" aria-valuetext={`${value}% opaque`}
      onChange={event => onChange(event.target.valueAsNumber)} />
  </label>;
}
