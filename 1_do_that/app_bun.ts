const ITERS = Number(process.env.CPU_ITERS ?? 2000);
const IO_MS = Number(process.env.IO_MS ?? 20);
const PAYLOAD = "x".repeat(Number(process.env.PAYLOAD ?? 1024));
const PORT = Number(process.env.PORT ?? 8002);

function cpuWork(): string {
  let h = new TextEncoder().encode("seed");
  for (let i = 0; i < ITERS; i++) h = new Bun.CryptoHasher("sha256").update(h).digest() as Uint8Array;
  return Buffer.from(h).toString("hex");
}

const server = Bun.serve({
  port: PORT,
  async fetch(req) {
    if (new URL(req.url).pathname !== "/work") return new Response(null, { status: 404 });
    const digest = cpuWork();
    await Bun.sleep(IO_MS);
    return Response.json({ h: digest, p: PAYLOAD });
  },
});
console.log(`bun ready on ${server.port}`);
for (const sig of ["SIGINT", "SIGTERM"] as const) process.on(sig, () => { server.stop(); process.exit(0); });
