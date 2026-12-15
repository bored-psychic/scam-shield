import {validPort} from "../request.mjs";
import {buildModelRequest} from "./request.js";
import {closing, paid, recovery, template} from "./templates.js";
import {guard} from "./guard.js";

async function helper(request, port, signal, origin) {
  const headers = {"Content-Type": "application/json"};
  if (origin) headers.Origin = origin; // CLI fixture runner. Chrome supplies its own Origin.
  const response = await fetch(`http://127.0.0.1:${validPort(port)}/chat`, {
    method: "POST", headers, body: JSON.stringify(request), signal,
    credentials: "omit", redirect: "error", cache: "no-store", referrerPolicy: "no-referrer"
  });
  if (!response.ok) throw new Error("HELPER");
  return (await response.json()).text;
}

async function builtin(request, signal) {
  const options = {expectedInputs: [{type: "text", languages: ["en"]}], expectedOutputs: [{type: "text", languages: ["en"]}]};
  if (!("LanguageModel" in globalThis) || await LanguageModel.availability(options) !== "available")
    throw new Error("BUILTIN");
  const session = await LanguageModel.create({...options, signal, initialPrompts: [{role: "system", content: request.system}]});
  try { return await session.prompt(request.messages[0].text, {signal}); }
  finally { session.destroy(); }
}

export async function answer(result, question, {provider, helperPort = 8002, origin, signal = AbortSignal.timeout(20000)} = {}) {
  let body = template(result, question), code = "TEMPLATE";
  if (result.english && ["helper", "builtin"].includes(provider)) {
    const request = buildModelRequest(result, question);
    try {
      const reply = provider === "helper" ? await helper(request, helperPort, signal, origin) : await builtin(request, signal);
      code = guard(reply, result) || "PASS";
      if (code === "PASS") body = paid(question) ? recovery : reply.trim();
    } catch {
      code = "UNAVAILABLE";
      const notice = provider === "builtin" ? "The built-in model is not available on this browser." : "Detailed explanation is unavailable.";
      body = notice + " " + body;
    }
  }
  return {text: body + "\n\n" + closing, code};
}
