import { useId } from "react";
import { CALL_URL, CYBERCRIME_URL, HELP_COPY } from "../lib/helpline";
import Light from "./Light";

/* The helpline row (shown on Suspicious and Likely scam only, inside What to do now, under the steps): a label, [Call 1930] and
   [cybercrime.gov.in ↗]. The "if money was lost, call within one hour" hint is only the Call button's aria-label and title. */
export default function Helpline() {
  const id = useId();
  const { label, call, portal, hint } = HELP_COPY;
  return (
    <div className="helprow" role="group" aria-labelledby={`${id}-label`}>
      <div className="helphead">
        <span className="helplabel" id={`${id}-label`} lang="en">{label}</span>
      </div>
      <div className="helpbtns" lang="en">
        <a className="callbtn" href={CALL_URL} aria-label={`${call}. ${hint}`} title={hint}>{call}</a>
        <a className="ghost helplink" href={CYBERCRIME_URL} target="_blank" rel="noopener noreferrer"><Light /><span>{portal}<span className="arrow" aria-hidden="true">↗</span></span></a>
      </div>
    </div>
  );
}
