import { afterEach, expect, test, vi } from "vitest";
import type { ProxyOptions } from "vite";
import config from "../../vite.config";

type Incoming = Parameters<NonNullable<ProxyOptions["bypass"]>>[0];
const proxy = config.server?.proxy?.["/api"] as ProxyOptions;
afterEach(() => vi.unstubAllEnvs());

test.each(["::1", "192.0.2.8"])("the Vite proxy supplies the socket peer %s and replaces all client-supplied proof", async peer => {
  const key = crypto.randomUUID();
  vi.stubEnv("SHIELD_PROXY_KEY", key);
  const headers = {
    "x-shield-client": "127.0.0.1", "x-shield-proxy-key": crypto.randomUUID(),
    "x-forwarded-for": "127.0.0.1", "forwarded": "for=127.0.0.1", "x-real-ip": "127.0.0.1",
    "x-forwarded-proto": "https", "content-type": "application/json", expect: "100-continue",
  };
  await proxy.bypass!({ headers, socket: { remoteAddress: peer } } as unknown as Incoming, undefined, proxy);
  expect(headers).toEqual({
    "x-shield-client": peer, "x-shield-proxy-key": key, "content-type": "application/json", expect: "100-continue",
  });
});

test("the proxy strips client proof with no configured key or socket address", async () => {
  const headers = { "x-shield-client": "::1", "x-shield-proxy-key": crypto.randomUUID() };
  vi.stubEnv("SHIELD_PROXY_KEY", undefined);
  await proxy.bypass!({ headers, socket: { remoteAddress: "::1" } } as unknown as Incoming, undefined, proxy);
  expect(headers).toEqual({});
  vi.stubEnv("SHIELD_PROXY_KEY", crypto.randomUUID());
  await proxy.bypass!({ headers, socket: {} } as unknown as Incoming, undefined, proxy);
  expect(headers).toEqual({});
});
