# OCR readability guard

The 23-message demo exposed a bug: malformed Indic screenshot renders were returned as text and could be classified as Likely scam. Tesseract runs locally with eng+hin+kan installed. Its TSV already contains word boxes and confidence; previously confidence was discarded. This Pillow build lacks RAQM shaping and the default demo renderer uses a Latin font, so its Hindi/Kannada output is not representative of phone text.

Reject a nonempty OCR result whose word-mean and character-weighted level-5 confidence are both below 80, with HTTP 422 and “This screenshot could not be read clearly. Paste the message text instead.” The existing frontend OCR error path displays the notice without filling or submitting text. Empty images retain the existing no-text response. Models, language caps and classification thresholds are unchanged.

The broken d15/d16/g07 renders measure 77.59/73.46/72.25 (CER .7475/1/.641). All 20 Latin demo renders measure at least 91.37 (CER at most .0236). The Jio screenshot has word mean 82.11 but character-weighted mean 78.04. The payment fixture has word mean 62.40 but character-weighted mean 81.60 (two short labels score 15.82, the address 87.95). Taking the larger mean preserves both: the boundary leaves 2.41 points above the broken renders and 1.60 below the lowest passing fixture. O3's dedicated Hindi font render has word mean 94.17.

The baseline d14 screenshot also inserted spaces around @, splitting a UPI ID into a dotted link-like name. The OCR cleanup now joins horizontal spaces around @ between word characters. Both text heads must retain the original verdict; no verdict assertion was relaxed. This is an empirical guard, not proof that arbitrary high-confidence OCR is correct; users still review extracted text.

Z7 now locks exact changes per head: MuRIL d14/hinglish, d15/hi, d16/kn; baseline d15/hi and d16/kn. Baseline d14 scores .261 and never enters the cap. Every recorded transition is Likely scam to Suspicious.
