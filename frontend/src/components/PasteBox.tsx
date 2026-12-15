import { useLayoutEffect, useMemo, useRef, type ReactNode, type RefObject } from "react";
import { emailMetadata } from "../lib/emailFields";
import { IMAGE_TYPES } from "../lib/screenshot";
import { INPUT_TEXT_LIMIT, parseEmail, type AddMode, type Inputs, type MessageKind } from "../lib/tabs";
import { useScreenshot } from "../lib/useScreenshot";
import Light from "./Light";
import Seg from "./Seg";
import { DropArea, ShotCard } from "./ShotParts";

// The glass paste box. The chips only count what has been typed, with the prototype's DETECT patterns (unchanged); the verdict comes from the API.
const DETECT: [name: string, rx: RegExp, warn: boolean][] = [
  ["link", /\b(?:https?:\/\/|www\.)\S+|\b[a-z0-9-]+(?:\.[a-z0-9-]+)*\.(?:com|in|xyz|top|info|net|org|co|online|site|link)(?:\/\S*)?/gi, false],
  ["UPI ID", /\b[\w.\-]{2,}@(?:ybl|okaxis|oksbi|okhdfcbank|okicici|paytm|upi|ibl|axl|apl)\b/gi, false],
  ["phone number", /(?:\+?91[\s-]?)?\b[6-9]\d{9}\b/g, false],
  ["amount", /(?:₹|rs\.?|inr)\s?[\d,]+(?:\.\d+)?/gi, false],
  ["OTP / PIN mention", /\b(?:otp|pin|cvv)\b/gi, true],
];
const COUNT_FROM = 18000;   // show the length counter past this

const KINDS = [["sms", "SMS or chat"], ["email", "Email"]] as const;
const MODES = [["type", "Paste text"], ["shot", "Screenshot"]] as const;

type Props = {
  inputs: Inputs;
  patch: (change: Partial<Inputs>) => void;
  onSubmit: () => void;
  inputRef: RefObject<HTMLTextAreaElement | null>;
  autoFocus: boolean;
  glass?: ReactNode;
};

/* Email is one box (D37): a first line "Subject: ..." gives the subject and the rest is the body (lib/tabs.ts parseEmail). Without a subject line the
   text is checked as a message, as a screenshot's text always was; the optional fields go to the local checker only with a subject. */
export default function PasteBox({ inputs, patch, onSubmit, inputRef, autoFocus, glass }: Props) {
  const { kind, messageMode: mode } = inputs, email = kind === "email";
  const value = email ? inputs.email : inputs.sms;
  const toTop = useRef(false);
  const focusBox = () => inputRef.current?.focus({ preventScroll: true });
  const s = useScreenshot({
    value, toTop, focusBox,
    onChange: (text) => patch(email ? { email: text, messageMode: "type" } : { sms: text, messageMode: "type" }),
  });
  const { busy, setBox, addImage } = s;
  const picker = useRef<HTMLInputElement>(null);
  const parsed = email ? parseEmail(value) : null;
  const blank = parsed ? !parsed.body.trim() : !value.trim();   // an email needs a body; the subject line is optional
  const metadataError = parsed?.subject ? emailMetadata(inputs).error : null;
  const room = INPUT_TEXT_LIMIT;   // the checked subject + blank line + body is always shorter than the box, which holds "Subject:" and the line breaks too

  const found = useMemo(() => DETECT.flatMap(([name, rx, warn]) => {
    const n = value.match(rx)?.length ?? 0;
    return n ? [{ name, warn, label: `${n} ${name}${n > 1 && !name.endsWith("mention") ? "s" : ""}` }] : [];
  }), [value]);

  useLayoutEffect(() => {   // grow with the text up to the CSS max-height, as the prototype's detect() did
    const ta = inputRef.current;
    if (!ta) return;
    ta.style.height = "auto";
    ta.style.height = Math.min(260, ta.scrollHeight + ta.offsetHeight - ta.clientHeight) + "px";
    if (toTop.current) {   // text just read from a screenshot: start the user at its first line
      toTop.current = false;
      ta.focus({ preventScroll: true });
      ta.setSelectionRange(0, 0);
      ta.scrollTop = 0;
    }
  }, [value, mode, kind, inputRef]);

  const field = (id: string, text: string, key: keyof Inputs, mono = false) => (
    <input id={id} className={mono ? "field mono" : "field"} type="text" aria-label={text} placeholder={text} autoCapitalize="off" spellCheck={false}
      value={inputs[key] as string} onChange={(e) => patch({ [key]: e.target.value })} />
  );
  const submitKeys = (e: React.KeyboardEvent) => {
    if ((e.metaKey || e.ctrlKey) && e.key === "Enter" && !e.nativeEvent.isComposing && !blank && !busy && !metadataError) { e.preventDefault(); onSubmit(); }
  };

  return (
    <div className="paste">
      <ShotCard s={s} />
      <div className={s.dragging ? "box entry drop" : "box entry"} role="group" aria-label="Message box: paste a message, or drop a screenshot here" {...s.boxProps}>
        {glass}
        <Light />
        <div className="bar">
          <Seg<MessageKind> label="What is it?" options={KINDS} value={kind} onPick={(k) => patch({ kind: k })} />
          <Seg<AddMode> label="How do you want to add it?" options={MODES} value={mode} onPick={(m) => patch({ messageMode: m })} />
        </div>
        {mode === "shot" ? (
          <>
            <DropArea title={email ? "Choose a screenshot of the email" : "Choose a screenshot of the message"} small="or drop it here" onClick={() => picker.current?.click()} />
            {email && <p className="hintc">Show the sender's full address before you take the screenshot.</p>}
          </>
        ) : email ? (
          <>
            <label htmlFor="em-text" className="sr-only">Paste the email</label>
            <textarea id="em-text" ref={inputRef} className="field" rows={3} maxLength={room} autoFocus={autoFocus} value={value}
              placeholder="Paste the email" aria-describedby="em-help"
              onChange={(e) => setBox(e.target.value)} onKeyDown={submitKeys} />
            <p id="em-help" className="hintc">Include the subject line if you have it.</p>
            <details className="more">
              <summary>Sender, reply-to, attachments and headers <span>(optional)</span></summary>
              <div className="two">
                {field("em-name", "Display name", "displayName")}
                {field("em-from", "From", "from", true)}
              </div>
              {field("em-reply", "Reply-To", "replyTo", true)}
              {field("em-att", "Attachment names (comma-separated)", "attachments", true)}
              <textarea id="em-head" className="field mono" rows={3} aria-label="Headers" placeholder="Headers. Gmail: ⋮ > Show original, then copy the part above the message"
                value={inputs.headers} onChange={(e) => patch({ headers: e.target.value })} />
              <p className="hintc">Only attachment names are checked. Pasted headers take precedence over the sender fields, and their sender checks are unverified.</p>
              {!parsed?.subject && <p className="hintc">Start the email with a line beginning “Subject:” to include these details in the email check.</p>}
            </details>
            {metadataError && <p className="hintc" role="status">{metadataError}</p>}
          </>
        ) : (
          <>
            <label htmlFor="msg" className="sr-only">Message to check</label>
            <textarea id="msg" ref={inputRef} className="field" rows={3} maxLength={INPUT_TEXT_LIMIT} autoFocus={autoFocus} value={value}
              placeholder="Paste the SMS, WhatsApp or chat message"
              onChange={(e) => setBox(e.target.value)} onKeyDown={submitKeys} />
          </>
        )}
        <input ref={picker} type="file" accept={IMAGE_TYPES.join(",")} hidden
          onChange={(e) => {
            const file = e.target.files?.[0];
            e.target.value = "";   // the input lets go of the file; picking the same one again still fires
            if (file) addImage(file);
          }} />
        <div className="boxfoot">
          <div className="found">
            {found.length > 0
              ? found.map((f) => <span key={f.name} className={f.warn ? "fchip warn" : "fchip"}><b></b>{f.label}</span>)
              : <p className="hintc">Read on this device. Nothing is stored.</p>}
          </div>
          <div className="acts">
            {value.length > COUNT_FROM && (
              <span className={value.length >= room ? "count full" : "count"}>{value.length.toLocaleString("en-IN")} / {room.toLocaleString("en-IN")}</span>
            )}
            <button className="go" type="button" disabled={blank || busy || !!metadataError || mode === "shot"} onClick={onSubmit}>{email ? "Check email" : "Check message"}</button>
          </div>
        </div>
        {s.dragging && <div className="dropzone" aria-hidden="true">Drop the screenshot to read its text</div>}
      </div>
    </div>
  );
}
