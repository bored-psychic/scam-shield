import { lazy, Suspense, useCallback, useEffect, useEffectEvent, useRef, useState, type CSSProperties } from "react";
import { useReducedMotion } from "motion/react";
import gsap from "gsap";
import Globe from "./components/Globe";
import { useHomeLayout, basePlacement } from "./components/LayoutControls";
import Header from "./components/Header";
import Home from "./components/Home";
import Footer from "./components/Footer";
import Checking, { type CheckOutcome } from "./components/Checking";
import ErrorPanel from "./components/ErrorPanel";
import NotFound from "./components/NotFound";
import { appFailureText, uploadApk, check as checkInput, CheckError, type CheckRequest, type Failure, type LiveOptions } from "./api";
import { markLiveFailed, needsLive, raisedByLive } from "./lib/facts";
import { listenForExtensionHandoff } from "./lib/extensionHandoff";
import { automaticLiveOptions, ensureReviewTicket, pendingReviewTicket, REVIEW_WINDOW_MS, useReviewPolling } from "./lib/reviews";
import { isCheckerPath } from "./lib/routing";
import { mayAnimate, onSwitchStart } from "./lib/motion";
import { clearChecked, NO_INPUTS, nounOf, requestOf, textToCheck, type Inputs, type Noun, type Sample, type TabKey } from "./lib/tabs";
import { useTheme } from "./lib/theme";
import type { Report } from "./types/report";

type Screen = "home" | "checking" | "result" | "error";
const loadResult = () => import("./components/Result");
const Result = lazy(loadResult);

export default function App({ pathname = typeof window === "undefined" ? "/" : window.location.pathname }: { pathname?: string }) {
  return isCheckerPath(pathname) ? <Checker /> : <NotFound />;
}

function Checker() {
  const [screen, setScreen] = useState<Screen>("home");
  const [tab, setTab] = useState<TabKey>("message");   // not stored (ARCHITECTURE 5.4); SMS / Email is the default
  const [inputs, setInputs] = useState<Inputs>(NO_INPUTS);
  const [checkedAs, setCheckedAs] = useState<{ tab: TabKey; noun: Noun }>({ tab: "message", noun: "message" });   // which tab the current result came from
  const [appCheckMode, setAppCheckMode] = useState<"name" | "questionnaire" | "upload">("name");
  const appError = useRef<HTMLHeadingElement>(null);
  const [checked, setChecked] = useState("");   // the text the current result is about: its evidence spans index this string
  const [report, setReport] = useState<Report | null>(null);
  const [reviewDeadline, setReviewDeadline] = useState(0);
  const [hasQrResult, setHasQrResult] = useState(false);
  const [failure, setFailure] = useState<Failure | null>(null);
  const [raised, setRaised] = useState(false);                       // D23: the live link checks raised the verdict
  const [expanding, setExpanding] = useState<string | null>(null);   // the short link being revealed
  const [expandFailed, setExpandFailed] = useState<string[]>([]);
  const queuedLive = useRef<{ req: CheckRequest; id: number; offline: Report; options: LiveOptions } | null>(null);
  const expandBatch = useRef<string[]>([]);
  const [focusBox, setFocusBox] = useState(false);   // focus the box when coming back to it, not on first load (as the prototype)
  const run = useRef(0);
  const historyId = useRef<string | null>(null);
  const restoreScreen = useEffectEvent((state: { scamShieldCheck?: string } | null) => {
    if (historyId.current && state?.scamShieldCheck === historyId.current) {
      setScreen(report ? "result" : failure ? "error" : "checking");
    } else {
      setFocusBox(true);
      setScreen("home");
    }
  });
  useEffect(() => {
    const onPop = (event: PopStateEvent) => restoreScreen(event.state);
    window.addEventListener("popstate", onPop);
    return () => window.removeEventListener("popstate", onPop);
  }, []);
  function returnToChecker() {
    if (historyId.current && history.state?.scamShieldCheck === historyId.current) history.back();
    else { setFocusBox(true); setScreen("home"); }
  }
  useEffect(() => {
    if (screen !== "result" && screen !== "error") return;
    const onKey = (event: KeyboardEvent) => {
      const backShortcut = (event.metaKey && !event.altKey && event.key === "[")
        || (event.altKey && !event.metaKey && event.key === "ArrowLeft");
      if (!backShortcut || event.ctrlKey || event.shiftKey || event.defaultPrevented) return;
      if (event.target instanceof Element && event.target.closest('input, textarea, [contenteditable="true"], dialog[open]')) return;
      event.preventDefault();
      if (!event.repeat) history.back();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [screen]);
  const sent = useRef<CheckRequest | null>(null);   // the request the current result answers: the live re-check and "Where does this short link go?" post it again
  const messageInput = useRef<HTMLTextAreaElement>(null), linkInput = useRef<HTMLInputElement>(null);
  const reduced = useReducedMotion();
  const [layout] = useHomeLayout();
  const [theme, toggleTheme] = useTheme();

  // The globe rises on load (D30): its .stage wrapper, from outside (Globe.tsx is not touched). The stage's own transition is off during it; every inline style goes at the end, also when a
  // theme switch starts mid-way and it jumps there. Reduced motion: no rise.
  useEffect(() => {
    const stage = document.querySelector<HTMLElement>(".stage");
    if (!stage || !mayAnimate()) return;
    stage.style.transition = "none";
    const rise = gsap.fromTo(stage, { yPercent: 45, opacity: 0 }, { yPercent: 0, opacity: 1, duration: 2.2, ease: "expo.out", clearProps: "transform,opacity,transition" });
    const off = onSwitchStart(() => { rise.progress(1); });
    return () => { off(); rise.kill(); gsap.set(stage, { clearProps: "transform,opacity,transition" }); };
  }, []);

  function acceptReport(next: Report) {
    setReviewDeadline(Date.now() + REVIEW_WINDOW_MS);
    setReport(ensureReviewTicket(next));
  }

  function live(req: CheckRequest, id: number, offline: Report, options: LiveOptions) {
    expandBatch.current = options.expand ?? [];
    checkInput(req, options).then(
      (r) => { if (run.current === id) { setRaised(raisedByLive(offline, r)); acceptReport(r); } },
      () => {
        if (run.current !== id) return;
        setReport(markLiveFailed(ensureReviewTicket(offline)));
        setExpandFailed(options.expand ?? []);
      },
    );
  }
  const patch = useCallback((change: Partial<Inputs>) => setInputs((i) => ({ ...i, ...change })), []);
  function check() {
    runCheck(tab, inputs);
  }
  const checkHandoff = useEffectEvent(({ tab, inputs }: { tab: TabKey; inputs: Inputs }) => {
    setTab(tab);
    setInputs(inputs);
    runCheck(tab, inputs);
  });
  useEffect(() => listenForExtensionHandoff(window, checkHandoff), []);

  function runCheck(tab: TabKey, inputs: Inputs) {
    const req = requestOf(tab, inputs);
    if (!req) return;
    const id = ++run.current;   // only the latest check may change the screen
    // Push during submission so browser Back gestures recognize the navigation.
    // A retry replaces the failed check. Only the opaque ID goes in browser history.
    const retry = screen === "error" && historyId.current === history.state?.scamShieldCheck;
    historyId.current = `${performance.timeOrigin}-${id}`;
    const entry = { ...history.state, scamShieldCheck: historyId.current };
    if (retry) history.replaceState(entry, "");
    else history.pushState(entry, "");
    sent.current = req;
    queuedLive.current = null;
    expandBatch.current = [];
    if (tab === "app") setAppCheckMode(inputs.appMode);
    setCheckedAs({ tab, noun: nounOf(tab, inputs) });
    setReport(null); setFailure(null); setRaised(false); setExpanding(null); setExpandFailed([]); setScreen("checking");
    const request = tab === "app" && inputs.appMode === "upload" && inputs.apkFile ? uploadApk(inputs.apkFile, req) : checkInput(req);
    Promise.all([request, loadResult()]).then(
      ([r]) => {
        if (run.current !== id) return;
        setChecked(textToCheck(tab, inputs));
        acceptReport(r);
        if (tab === "app") return;
        const options = automaticLiveOptions(tab, inputs, r);
        if (needsLive(r) || options.expand?.length) queuedLive.current = { req, id, offline: r, options };
      },
      (e) => { if (run.current === id) setFailure(e instanceof CheckError ? e.failure : { kind: "unreachable" }); },
    );
  }
  function expand(url: string) {
    const id = run.current, before = report, req = sent.current;
    if (!req || expanding || !expandBatch.current.includes(url)) return;
    const options: LiveOptions = { live: true, expand: expandBatch.current };
    setExpanding(url);
    checkInput(req, options).then(
      (r) => { if (run.current === id) { if (before) setRaised((was) => was || raisedByLive(before, r)); acceptReport(r); setExpanding(null); setExpandFailed([]); } },
      () => { if (run.current === id) { setExpanding(null); setExpandFailed(options.expand ?? []); } },
    );
  }
  const finishChecking = () => setScreen(report ? "result" : "error");   // called by Checking once the answer is in and the steps have ticked
  const again = () => { setTab(checkedAs.tab); setInputs(i => clearChecked(checkedAs.tab, i)); returnToChecker(); };
  const back = returnToChecker;
  const appNavigate = (mode: "questionnaire" | "upload") => { setTab("app"); patch({ appMode: mode }); returnToChecker(); };
  const homeOn = (k: TabKey) => { setTab(k); returnToChecker(); };
  const selectScenario = (key: TabKey) => {
    setFocusBox(false);
    setTab(key);
    requestAnimationFrame(() => document.getElementById(`tab-${key}`)?.focus());
  };
  const pick = (s: Sample) => {   // a sample chip fills in its tab; the user still presses Check
    patch(s.set);
    if (s.tab === "message" && s.set.kind !== "email") messageInput.current?.focus();
  };

  useEffect(() => {
    if (screen === "result") {
      window.scrollTo({ top: 0, behavior: reduced ? "auto" : "smooth" });
      // Commit the offline report before requesting the live result.
      const next = queuedLive.current;
      queuedLive.current = null;
      if (next?.id === run.current) live(next.req, next.id, next.offline, next.options);
    }
    if (screen === "error" && checkedAs.tab === "app") appError.current?.focus();
  }, [screen, reduced]);

  useReviewPolling(pendingReviewTicket(report), run, setReport, screen === "result" && checkedAs.tab === "link", reviewDeadline);

  const outcome: CheckOutcome = failure ? "failed" : report ? "answered" : "pending";


  return (
    <>
      {(!hasQrResult || screen === "result") && <Globe dim={screen === "result"} theme={theme} placement={screen === "home" ? layout.earth : basePlacement} />}
      {screen === "home" && <a className="skip-checker" href={`#panel-${tab}`} onClick={event => {
        const panel = document.getElementById(`panel-${tab}`);
        const target = panel?.querySelector<HTMLElement>(".field, .dropbtn, #apk-choose")
          ?? panel?.querySelector<HTMLElement>("button");
        if (target) { event.preventDefault(); target.focus(); }
      }}>Skip to message checker</a>}
      <Header theme={theme} onToggleTheme={toggleTheme} />
      <main>
        <div style={screen === "home" ? {
          translate: layout.checker.x || layout.checker.y ? `${layout.checker.x}vw ${layout.checker.y}vh` : undefined,
          scale: layout.checker.size === 100 ? undefined : layout.checker.size / 100,
          "--inbox-opacity": layout.inboxOpacity / 100,
        } as CSSProperties : undefined} className={screen === "result" ? "col wide" : screen === "home" ? "col home" : "col"}>
          {screen === "home" && (
            <Home tab={tab} onTab={setTab} inputs={inputs} patch={patch} onCheck={check} onSample={pick} messageRef={messageInput} linkRef={linkInput} autoFocus={focusBox}
              inboxGlassOpacity={layout.inboxOpacity} onQrResultChange={setHasQrResult} />
          )}
          {screen === "checking" && <Checking outcome={outcome} onFinished={finishChecking} noun={checkedAs.noun} appMode={appCheckMode} />}
          {screen === "result" && report && <Suspense fallback={<p role="status">Loading result…</p>}>
            <Result report={report} text={checked} onAgain={again} raised={raised} onExpand={expand} expanding={expanding} expandFailed={expandFailed}
              tab={checkedAs.tab} noun={checkedAs.noun} onTab={homeOn} onAppNavigate={appNavigate} />
          </Suspense>}
          {screen === "error" && failure && (checkedAs.tab === "app" ? <section className="box app-ui" role="alert">
            <h2 ref={appError} tabIndex={-1} className="app-heading">App check could not be completed</h2>
            <p className="app-help">{appFailureText(failure)}</p>
            <div className="app-actions">
              {failure.kind !== "rejected" && failure.kind !== "unavailable" && <button type="button" className="go" onClick={check}>Retry App check</button>}
              <button type="button" className="ghost" onClick={back}>Back to App</button>
            </div>
          </section> : <ErrorPanel failure={failure} onRetry={check} onBack={back} noun={checkedAs.noun} />)}
        </div>
      </main>
      {screen !== "result" && <Footer onSelectScenario={screen === "home" ? selectScenario : undefined} />}
    </>
  );
}
