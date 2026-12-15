/** Email metadata content limits, mirrored from the API. No fields are stored. */
export type EmailFields = {
  from_address?: string;
  display_name?: string;
  reply_to?: string;
  attachment_names?: string[];
  headers?: string;
};

type Form = { from: string; displayName: string; replyTo: string; attachments: string; headers: string };
const encoder = new TextEncoder();
const control = /[\u0000-\u001f\u007f-\u009f]/u;
const surrogate = /\p{Surrogate}/u;
const bytes = (s: string) => encoder.encode(s).length;

export function emailMetadata(form: Form): { fields: EmailFields; error: string | null } {
  const { from, displayName, replyTo, headers } = form;
  const attachmentNames = form.attachments.split(",").map((name) => name.trim()).filter(Boolean);
  const lines: [string, number, string][] = [
    [from, 320, "From"], [displayName, 256, "Display name"], [replyTo, 320, "Reply-To"],
  ];
  const invalid = (error: string) => ({ fields: {}, error });
  for (const [value, limit, label] of lines) {
    if (surrogate.test(value) || control.test(value) || bytes(value) > limit) {
      return invalid(`${label} must be one line and at most ${limit} UTF-8 bytes.`);
    }
  }
  if (attachmentNames.length > 10 || attachmentNames.some((value) =>
    control.test(value) || surrogate.test(value) || /[/\\]/u.test(value) || [".", ".."].includes(value) || bytes(value) > 255)) {
    return invalid("Enter at most 10 attachment names without paths, each at most 255 UTF-8 bytes.");
  }
  if (surrogate.test(headers) || bytes(headers) > 65536) {
    return invalid("Pasted headers must be at most 64 KiB (65,536 UTF-8 bytes).");
  }
  if ([from, displayName, replyTo, headers, ...attachmentNames].reduce((sum, value) => sum + bytes(value), 0) > 67584) {
    return invalid("The optional email details must total at most 66 KiB.");
  }
  return {
    fields: {
      ...(from ? { from_address: from } : {}),
      ...(displayName ? { display_name: displayName } : {}),
      ...(replyTo ? { reply_to: replyTo } : {}),
      ...(attachmentNames.length ? { attachment_names: attachmentNames } : {}),
      ...(headers ? { headers } : {}),
    },
    error: null,
  };
}
