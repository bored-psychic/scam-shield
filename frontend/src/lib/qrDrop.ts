// QR image drop zone: checks made before a dropped or chosen image is accepted. Only type and size are looked at; the name is never read.
import { IMAGE_TYPES, MAX_IMAGE_BYTES } from "./screenshot";

export const QR_MESSAGES = {
  type: "Use a PNG, JPEG or WEBP image.",
  size: "This image is too large (maximum 8 MiB).",
  empty: "This file is empty. Choose a QR image.",
  extra: "Only the first image was used.",
  selected: "Image selected. Ready to check.",
  none: "No image selected.",
} as const;

/** null when the image may be used, else the message to show (nothing is selected or sent). */
export function qrImageProblem(file: Pick<Blob, "type" | "size">): string | null {
  if (!(IMAGE_TYPES as readonly string[]).includes(file.type)) return QR_MESSAGES.type;
  if (file.size === 0) return QR_MESSAGES.empty;
  if (file.size > MAX_IMAGE_BYTES) return QR_MESSAGES.size;
  return null;
}

/** Only a drag that carries files is a drop target; text or link drags are ignored. */
export const dragHasFiles = (data: Pick<DataTransfer, "types"> | null): boolean => !!data && Array.from(data.types).includes("Files");
