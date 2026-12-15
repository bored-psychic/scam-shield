import assert from "node:assert/strict";
import {requests} from "./fixtures.mjs";
import {check} from "../src/request.mjs";
const bodies = requests();
if (process.argv.includes("--bodies")) console.log(JSON.stringify(bodies));
else for (const [name, body] of Object.entries(bodies)) {
  const report = await check(body, process.argv[2] || 8000);
  const ids = report.evidence.map(e => e.id);
  console.log(name, report.level, ids);
  if (name === "advance") {
    assert.ok(["suspicious", "likely_scam"].includes(report.level));
    for (const id of ["rule.shop_no_refund", "rule.shop_cod_advance"]) assert.ok(ids.includes(id));
  }
}
