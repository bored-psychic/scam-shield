import { useId, useRef, type CSSProperties, type ReactNode } from "react";
import { RESULT_TILT_MEDIA } from "../lib/pointerLight";
import { useMedia } from "../lib/useMedia";
import Light from "./Light";

type Props = { title: string; order: number; className?: string; children: ReactNode; detail: ReactNode; describedBy?: string };

export default function ResultTile({ title, order, className = "", children, detail, describedBy }: Props) {
  const trigger = useRef<HTMLButtonElement>(null), panel = useRef<HTMLDialogElement>(null);
  const animation = useRef<Animation | null>(null);
  const closing = useRef(false);
  const id = useId();
  const showLight = useMedia(RESULT_TILT_MEDIA);
  function finishClose(d: HTMLDialogElement, tile: HTMLButtonElement) {
    d.close();
    closing.current = false;
    // A queued close event could steal focus after the next tile has opened.
    tile.focus({ preventScroll: true });
  }
  function animate(back: boolean) {
    const d = panel.current, tile = trigger.current;
    if (!d || !tile) return;
    animation.current?.cancel();
    if (matchMedia("(prefers-reduced-motion: reduce)").matches || !d.animate) {
      if (back) finishClose(d, tile);
      return;
    }
    const from = tile.getBoundingClientRect(), to = d.getBoundingClientRect();
    const x = from.left - to.left + (from.width - to.width) / 2;
    const y = from.top - to.top + (from.height - to.height) / 2;
    const sx = from.width / to.width, sy = from.height / to.height;
    const frames = [
      { transform: `translate(${x}px,${y}px) scale(${sx},${sy})`, opacity: .35 },
      { transform: `translate(${x * .45}px,${y * .25}px) scale(${.35 + .65 * sx},${.75 + .25 * sy}) skewX(${x > 0 ? -2 : 2}deg)`, opacity: .9, offset: .45 },
      { transform: "none", opacity: 1 },
    ];
    const a = d.animate(frames, { direction: back ? "reverse" : "normal", duration: back ? 340 : 460, easing: "cubic-bezier(.2,.8,.2,1)" });
    animation.current = a;
    if (back) a.onfinish = () => { finishClose(d, tile); a.cancel(); };
  }
  function close() {
    if (closing.current) return;
    closing.current = true;
    animate(true);
  }
  return <div className="rv-tile-shell">
    <div className={`rv-tile ${className}`} style={{ "--order": order } as CSSProperties}>
      {showLight && <Light tilt />}
      {children}
      <button ref={trigger} className="rv-open" type="button" aria-label={`Open ${title}`} aria-describedby={describedBy} aria-haspopup="dialog" aria-controls={id} onClick={() => { panel.current!.showModal(); animate(false); }} />
      <dialog id={id} className="rv-dialog" aria-label={title} ref={panel} onCancel={(e) => { e.preventDefault(); close(); }} onClick={(e) => {
        if (e.target !== e.currentTarget) return;
        const r = e.currentTarget.getBoundingClientRect();
        if (e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom) close();
      }}>
        <button type="button" className="ghost rv-close" onClick={close}>Close</button>
        <div className="rv-detail">{detail}</div>
      </dialog>
    </div>
  </div>;
}
