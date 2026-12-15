import { test, expect, vi, afterEach } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import PaymentBox from "../components/PaymentBox";
import { decodeQr } from "../api";
import { NO_INPUTS, requestOf } from "./tabs";

afterEach(() => vi.unstubAllGlobals());
test("QR is distinct from screenshot OCR and has accessible input", () => {
  const html = renderToStaticMarkup(<PaymentBox inputs={{ ...NO_INPUTS, payMode: "qr" }} patch={() => {}} onSubmit={() => {}} />);
  expect(html).toContain('QR code');
  expect(html).toContain('id="qr-image"');
  expect(html).not.toContain('Read from a screenshot');
  expect(html).toContain('role="status"');
  expect(html).not.toContain('Show me what to do');
  expect(requestOf('payment', { ...NO_INPUTS, payMode: 'qr', upi: 'test@ybl' })).toBeNull();
});
test("Inline screenshot input has its own drop target and leaves the QR input out", () => {
  const html = renderToStaticMarkup(<PaymentBox inputs={{ ...NO_INPUTS, payMode: "type" }} patch={() => {}} onSubmit={() => {}} />);
  expect(html).toContain('type="file"');
  expect(html).toContain('Read from a screenshot');
  expect(html).toContain('data-drop="true"');
  expect(html).toContain('id="upi"');
  expect(html).not.toContain('id="qr-image"');
  expect(requestOf("payment", { ...NO_INPUTS, payMode: "type" })).toBeNull();
});
test("oversized images never reach fetch", async () => {
  const fetcher = vi.fn(); vi.stubGlobal('fetch', fetcher);
  const image = new File([new Uint8Array(8*1024*1024+1)], 'private.png', { type: 'image/png' });
  await expect(decodeQr(image, new AbortController().signal)).rejects.toThrow('too large');
  expect(fetcher).not.toHaveBeenCalled();
});
test("one multipart upload and no automatic live request", async () => {
  const answer = { schema_version: '6', codes: [], coverage: 'complete', message: 'No readable QR code was found.' };
  const fetcher = vi.fn().mockResolvedValue(new Response(JSON.stringify(answer)));
  vi.stubGlobal('fetch', fetcher);
  await expect(decodeQr(new File(['x'], 'private.png', { type: 'image/png' }), new AbortController().signal)).resolves.toEqual(answer);
  expect(fetcher).toHaveBeenCalledTimes(1);
  const [path, options] = fetcher.mock.calls[0];
  expect(path).toBe('/api/qr');
  expect(options.body.get('image').name).toBe('qr-image');
});
test("malformed response rejected", async () => {
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response('{}')));
  await expect(decodeQr(new File(['x'], 'x.png', { type: 'image/png' }), new AbortController().signal)).rejects.toThrow('could not be read');
});
import { qrImageProblem, QR_MESSAGES } from "./qrDrop";
import QrCheck from "../components/QrCheck";
test("QR mode shows a labelled drop zone with a Choose image button", () => {
  const html = renderToStaticMarkup(<PaymentBox inputs={{ ...NO_INPUTS, payMode: "qr" }} patch={() => {}} onSubmit={() => {}} />);
  expect(html).toContain('data-drop="qr"');
  expect(html).toContain('role="group"');
  expect(html).toContain('Choose image');
  expect(html).toContain('id="qr-image"');
  expect(html).toContain('No image selected.');
  expect(html).not.toContain('Remove image');
  expect(renderToStaticMarkup(<QrCheck />)).toContain('Upload a QR image');
});
test("qrImageProblem refuses a wrong type, an empty file and an oversized image", () => {
  expect(qrImageProblem({ type: "application/pdf", size: 10 })).toBe("Use a PNG, JPEG or WEBP image.");
  expect(qrImageProblem({ type: "image/png", size: 0 })).toBe("This file is empty. Choose a QR image.");
  expect(qrImageProblem({ type: "image/png", size: 8 * 1024 * 1024 + 1 })).toBe(QR_MESSAGES.size);
  expect(qrImageProblem({ type: "image/webp", size: 8 * 1024 * 1024 })).toBeNull();
  expect(qrImageProblem({ type: "image/jpeg", size: 5 })).toBeNull();
});
