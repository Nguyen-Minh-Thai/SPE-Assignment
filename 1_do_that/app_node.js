const http = require("node:http");
const crypto = require("node:crypto");

const ITERS = Number(process.env.CPU_ITERS ?? 2000);
const IO_MS = Number(process.env.IO_MS ?? 20);
const PAYLOAD = "x".repeat(Number(process.env.PAYLOAD ?? 1024));
const PORT = Number(process.env.PORT ?? 8001);

function cpuWork() {
  let h = Buffer.from("seed");
  for (let i = 0; i < ITERS; i++) h = crypto.createHash("sha256").update(h).digest();
  return h.toString("hex");
}

const server = http.createServer((req, res) => {
  if (req.url !== "/work") {
    res.writeHead(404).end();
    return;
  }
  const digest = cpuWork();
  setTimeout(() => {
    res.writeHead(200, { "content-type": "application/json" });
    res.end(JSON.stringify({ h: digest, p: PAYLOAD }));
  }, IO_MS);
});
server.keepAliveTimeout = 65_000;
server.listen(PORT, () => console.log(`node ready on ${PORT}`));
for (const sig of ["SIGINT", "SIGTERM"]) process.on(sig, () => server.close(() => process.exit(0)));
