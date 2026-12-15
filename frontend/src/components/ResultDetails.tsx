import { useId, useState, type ReactNode } from "react";
import type { Fact } from "../types/report";
import FactRows from "./FactRows";
import Light from "./Light";

export default function ResultDetails({ title, facts, children }: { title: string; facts: Fact[]; children: ReactNode }) {
  const [open, setOpen] = useState(false);
  const id = useId();
  return <section className="box result-details" aria-label={title}>
    <Light />
    <button className="ghost details-toggle" type="button" aria-expanded={open} aria-controls={id} onClick={() => setOpen(!open)}>{title}</button>
    {!open && <div className="facts sheet details-preview"><FactRows facts={facts.slice(0, 4)} /></div>}
    <div id={id} hidden={!open}>{children}</div>
  </section>;
}
