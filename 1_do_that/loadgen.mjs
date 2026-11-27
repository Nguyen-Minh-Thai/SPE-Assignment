// Máy phát tải mở (open-loop) viết bằng Node.js: gửi đúng RATE request/giây, tổng REQUESTS request.
// Độ trễ tính từ thời điểm LẼ RA phải gửi, nên không bị lỗi coordinated omission.
// node loadgen.mjs --url http://localhost:8001/work --rate 500 --requests 10000
import http from "node:http";
import { performance } from "node:perf_hooks";
import { setTimeout as sleep } from "node:timers/promises";

const MAX_REQUESTS = 10_000;

function parseArgs(argv) {
  const a = { url: "http://localhost:8001/work", rate: 500, requests: MAX_REQUESTS, connections: 1000, timeout: 10_000, warmup: 0.1 };
  for (let i = 2; i < argv.length; i += 2) {
    const k = argv[i].replace(/^--/, "");
    if (!(k in a)) throw new Error(`tham số lạ: ${argv[i]}`);
    a[k] = k === "url" ? argv[i + 1] : Number(argv[i + 1]);
  }
  if (!(a.rate > 0)) throw new Error("--rate phải > 0");
  if (!(a.requests >= 10 && a.requests <= MAX_REQUESTS)) throw new Error(`--requests phải trong 10..${MAX_REQUESTS}`);
  if (!(a.connections >= 1 && a.connections <= MAX_REQUESTS)) throw new Error(`--connections phải trong 1..${MAX_REQUESTS}`);
  return a;
}

function pct(sorted, q) {
  return sorted.length ? sorted[Math.floor(q * (sorted.length - 1))] : null;
}

export async function run(opts) {
  const agent = new http.Agent({ keepAlive: true, maxSockets: opts.connections });
  const warmN = Math.floor(opts.requests * opts.warmup);
  const lat = [];
  const doneAt = [];
  let ok = 0, errors = 0, finished = 0, sent = 0;
  let resolveAll;
  const allDone = new Promise((r) => (resolveAll = r));
  const start = performance.now();
  const interval = 1000 / opts.rate;

  const fire = (i, tSched) => {
    const req = http.get(opts.url, { agent, timeout: opts.timeout }, (res) => {
      res.resume();
      res.on("end", () => {
        const t = performance.now();
        if (res.statusCode === 200) {
          ok++;
          if (i >= warmN) { lat.push(t - tSched); doneAt.push(t); }
        } else errors++;
        if (++finished === opts.requests) resolveAll();
      });
    });
    req.on("timeout", () => req.destroy(new Error("timeout")));
    req.on("error", () => { errors++; if (++finished === opts.requests) resolveAll(); });
  };

  while (sent < opts.requests) {
    const due = Math.min(opts.requests, Math.floor((performance.now() - start) / interval) + 1);
    while (sent < due) { fire(sent, start + sent * interval); sent++; }
    await sleep(1);
  }
  const tLastSched = start + (opts.requests - 1) * interval;
  await allDone;
  agent.destroy();

  const tWarm = start + warmN * interval;
  const inWindow = doneAt.filter((t) => t > tWarm && t <= tLastSched).length;
  const window = (tLastSched - tWarm) / 1000;
  lat.sort((x, y) => x - y);
  return {
    url: opts.url, rate_target: opts.rate, requests: opts.requests, ok, errors,
    throughput_rps: window > 0 ? inWindow / window : null,
    latency_ms: {
      mean: lat.length ? lat.reduce((s, x) => s + x, 0) / lat.length : null,
      median: pct(lat, 0.5), p95: pct(lat, 0.95), p99: pct(lat, 0.99), max: lat.at(-1) ?? null,
    },
    duration_s: (performance.now() - start) / 1000,
  };
}

if (import.meta.url === `file://${process.argv[1]}` || process.argv[1]?.endsWith("loadgen.mjs")) {
  try {
    const result = await run(parseArgs(process.argv));
    console.log(JSON.stringify(result));
  } catch (e) {
    console.error(String(e.message ?? e));
    process.exit(2);
  }
}
