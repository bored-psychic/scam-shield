"""--heads option of src/eval_real.py (2026-12-16). FAKE data only: invented rows written to a tmp dir; nothing here reads data/real/.

  H1  default unchanged: --heads defaults to muril,baseline; the report and ledger line name MuRIL + baseline exactly as on 2026-11-04
  H2  RoBERTa only: no KeyError for the missing MuRIL; the ledger line says "heads RoBERTa" and holds only RoBERTa's headline; one line per run
  H3  report-path guard: a non-default --heads without --report, or with --report = reports/real_eval_v1.md (also spelled differently), is refused
      before anything is read or written; the recorded report and the ledger are untouched
  H4  --heads parsing: unknown / empty / repeated names refused
  H5  end to end with the real RoBERTa bundle on invented rows (skipped when the bundle is not on this machine)

H1-H4 stub the heads (no model load); H5 loads RobertaScorer through config.ROBERTA_DIR, whatever SHIELD_TEXT_HEAD says.
"""
import csv, hashlib, os, subprocess, sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src")]
import eval_real  # noqa: E402

PY = sys.executable
REAL_REPORT = ROOT / "reports" / "real_eval_v1.md"

FAKE = [("Dear customer, FakeBank KYC expires today. Update now at https://fakebank-kyc.example.invalid/login or your account is blocked.", 1),
        ("Congratulations, you won a prize. Pay the processing fee to claim it: https://fake-prize.example.invalid/claim", 1),
        ("Your parcel is held. Pay the customs charge now at https://fake-parcel.example.invalid/pay", 1),
        ("Dinner at 8, will you come? Let me know by 6.", 0),
        ("Your OTP for the cab booking is on the app. Do not share it. Have a safe ride.", 0),
        ("The meeting moved to 3 pm in room 4. Please bring the printed report.", 0),
        ("Happy birthday! Cake at the office at 4.", 0),
        ("Your electricity bill for the month is generated. Pay on the official app by the 10th.", 0),
        ("Reminder: parent teacher meeting on Saturday at 10 am.", 0),
        ("Order delivered. Thank you for shopping with us. Rate your experience in the app.", 0),
        ("Call me when you reach the station, I will pick you up.", 0),
        ("Your credit card statement is ready. View it in the bank's own app.", 0)]


def fake_csv(path):
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["text", "label", "language", "overlap", "label_priority"])
        for t, y in FAKE:
            w.writerow([t, y, "en", "False", "1"])
    return path


def stub_score_rows(calls):
    """A score_rows that loads nothing: one deterministic result per requested head, keyed by the report name, like the real one."""
    def stub(rows, live, heads=None, head_names=eval_real.DEFAULT_HEADS):
        calls.append(tuple(head_names))
        y = np.array([int(r["label"]) for r in rows])
        return {eval_real.HEAD_LABELS[k]: (y.astype(bool), y.astype(float), 0) for k in head_names}
    return stub


def run_main(monkeypatch, argv, calls):
    monkeypatch.setattr(sys, "argv", ["eval_real.py"] + argv)
    monkeypatch.setattr(eval_real, "score_rows", stub_score_rows(calls))
    eval_real.main()


def ledger_lines(p):
    return [l for l in Path(p).read_text().splitlines() if l.startswith("| 20")]


def test_h1_default_unchanged(tmp_path, monkeypatch):
    assert eval_real.DEFAULT_HEADS == ("muril", "baseline")
    assert [eval_real.HEAD_LABELS[k] for k in eval_real.DEFAULT_HEADS] == ["MuRIL", "baseline"]
    data, led, rep = fake_csv(tmp_path / "d.csv"), tmp_path / "ledger.md", tmp_path / "rep.md"
    calls = []
    run_main(monkeypatch, ["--final", "--data", str(data), "--ledger", str(led), "--report", str(rep)], calls)
    assert calls == [("muril", "baseline")]
    (line,) = ledger_lines(led)
    assert "| heads MuRIL + baseline; live=no; n=12; report rep.md |" in line
    assert "| MuRIL: " in line and " ; baseline: " in line and "RoBERTa" not in line
    text = rep.read_text()
    assert "\n## MuRIL\n" in text and "\n## baseline\n" in text and "RoBERTa" not in text
    # --report may still be omitted with the default heads (the default path is not written here: the ledger / report args are tmp)
    assert eval_real.REPORT == REAL_REPORT


def test_h2_roberta_only_ledger_line(tmp_path, monkeypatch):
    data, led, rep = fake_csv(tmp_path / "d.csv"), tmp_path / "ledger.md", tmp_path / "rep_roberta.md"
    calls = []
    run_main(monkeypatch, ["--final", "--data", str(data), "--ledger", str(led), "--report", str(rep), "--heads", "roberta",
                           "--again", "unit test"], calls)
    assert calls == [("roberta",)]
    (line,) = ledger_lines(led)
    assert "| heads RoBERTa; live=no; n=12; report rep_roberta.md |" in line
    assert "RoBERTa: " in line and "MuRIL" not in line and "baseline" not in line and " ; " not in line
    assert line.rstrip().endswith("| unit test |")
    text = rep.read_text()
    assert "\n## RoBERTa\n" in text and "## MuRIL" not in text and "AUROC" in text
    assert "Dinner at 8" not in text   # numbers only, no message text
    # a second run on the same file is still refused without --again, and writes nothing
    with pytest.raises(SystemExit) as e:
        run_main(monkeypatch, ["--final", "--data", str(data), "--ledger", str(led), "--report", str(rep), "--heads", "roberta"], calls)
    assert "already in" in str(e.value)
    assert len(ledger_lines(led)) == 1


@pytest.mark.parametrize("report_arg", [None, str(REAL_REPORT), str(ROOT / "reports" / ".." / "reports" / "real_eval_v1.md"), "reports/real_eval_v1.md"])
def test_h3_report_path_guard(tmp_path, monkeypatch, report_arg):
    data, led = fake_csv(tmp_path / "d.csv"), tmp_path / "ledger.md"
    before = hashlib.sha256(REAL_REPORT.read_bytes()).hexdigest() if REAL_REPORT.exists() else None
    argv = ["--final", "--data", str(data), "--ledger", str(led), "--heads", "roberta"] + (["--report", report_arg] if report_arg else [])
    calls = []
    monkeypatch.chdir(ROOT)   # "reports/real_eval_v1.md" is relative to the project root
    with pytest.raises(SystemExit) as e:
        run_main(monkeypatch, argv, calls)
    assert "refused" in str(e.value) and "--report" in str(e.value)
    assert calls == [] and not led.exists()   # refused before any head was scored or any ledger line written
    after = hashlib.sha256(REAL_REPORT.read_bytes()).hexdigest() if REAL_REPORT.exists() else None
    assert before == after


def test_h3_default_heads_may_omit_report(tmp_path, monkeypatch):
    """With the default heads and no --report the guard does not fire (the run goes on to the next check, here a missing data file), and writes nothing."""
    led = tmp_path / "ledger.md"
    calls = []
    with pytest.raises(SystemExit) as e:
        run_main(monkeypatch, ["--final", "--data", str(tmp_path / "missing.csv"), "--ledger", str(led)], calls)
    assert "not found" in str(e.value) and "--report" not in str(e.value)
    assert calls == [] and not led.exists()


@pytest.mark.parametrize("arg", ["", "gpt", "roberta,roberta", "muril,nope", ","])
def test_h4_bad_heads_refused(arg):
    with pytest.raises(SystemExit) as e:
        eval_real.parse_heads(arg)
    assert "refused" in str(e.value)


def test_h4_parse_ok():
    assert eval_real.parse_heads("roberta") == ("roberta",)
    assert eval_real.parse_heads("muril,baseline") == eval_real.DEFAULT_HEADS
    assert eval_real.parse_heads(" RoBERTa ") == ("roberta",)


@pytest.mark.skipif(not (ROOT / "models" / "finetune" / "roberta_len128_b64_20261117T121457883495Z" / "model" / "model.safetensors").exists(),
                    reason="RoBERTa bundle not on this machine")
def test_h5_real_roberta_on_invented_rows(tmp_path):
    data, led, rep = fake_csv(tmp_path / "d.csv"), tmp_path / "ledger.md", tmp_path / "rep.md"
    env = {k: v for k, v in os.environ.items() if k != "SHIELD_TEXT_HEAD"}
    env["SHIELD_TEXT_HEAD"] = "baseline"   # the --heads choice must not depend on the app's head setting
    p = subprocess.run([PY, "src/eval_real.py", "--final", "--heads", "roberta", "--data", str(data), "--ledger", str(led), "--report", str(rep)],
                       cwd=ROOT, capture_output=True, text=True, env=env)
    assert p.returncode == 0, (p.stderr + p.stdout)[-600:]
    (line,) = ledger_lines(led)
    assert "| heads RoBERTa; " in line and "MuRIL" not in line
    assert "\n## RoBERTa\n" in rep.read_text()
