import type { LinkInfo } from "../types/report";
import { openByDefault } from "../lib/facts";
import { reviewNote } from "../lib/reviews";
import FactRows from "./FactRows";

type Props = {
  info: LinkInfo;
  onExpand?: (url: string) => void;   // the "Where does this short link go?" button; absent = no button
  expanding: boolean;                 // the request for this link is under way
  expandFailed: boolean;              // the last request for it got no answer from the checker
};

// D23 "Website details": a fact sheet about the link's background (registry, DNS, certificate logs, lists, popularity, owner), each row with
// a shape + colour per effect and, for a red flag, one line on why it matters. The link itself is never opened:
// the button asks only the shortener where a short link points.
export default function WebsiteDetails({ info, onExpand, expanding, expandFailed }: Props) {
  const short = info.host;
  const retry = expandFailed || info.facts.some((f) => f.key === "destination" && f.status === "failed");
  const review = info.web_reviews;
  const note = reviewNote(review);
  const ready = review?.state === "ready";
  const rating = ready ? review.trustpilot : null;
  return (
    <details className="facts" open={(openByDefault(info) || retry || !!note || ready) || undefined}>
      <summary>Website details</summary>
      {info.shortener && !info.destination && (retry || expanding) && onExpand && (
        <div className="expand">
          <button type="button" className="ghost" onClick={() => onExpand(info.url)} disabled={expanding} aria-busy={expanding}>
            {expanding ? `Asking ${short}…` : "Where does this short link go?"}
          </button>
          <div className="note">
            {expandFailed ? "Could not reveal it: the checker did not answer." : `Asks ${short} only, and ${short} may count it as a click. The destination is not opened.`}
          </div>
        </div>
      )}
      <FactRows facts={info.facts} />
      {(note || ready) && <div className="note" role="status" aria-live="polite" aria-atomic="true">
        <strong>Public reviews</strong>
        {note && <div>{note}</div>}
        {ready && review.reasons.map(line => <div key={line}>{line}</div>)}
        {rating && <div>Trustpilot: {rating.value} from {rating.votes} reviews</div>}
      </div>}
      {info.sent.length > 0 && (
        <div className="note sent">Sent off this device: {info.sent.join("; ")}</div>
      )}
    </details>
  );
}
