package vn.hcmut.spe.loom;

import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.HexFormat;
import java.util.Map;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RestController;

@RestController
public class WorkController {

    private final int cpuIters;
    private final long ioMs;
    private final String payload;

    public WorkController(@Value("${CPU_ITERS:2000}") int cpuIters,
                          @Value("${IO_MS:20}") long ioMs,
                          @Value("${PAYLOAD:1024}") int payloadBytes) {
        this.cpuIters = cpuIters;
        this.ioMs = ioMs;
        this.payload = "x".repeat(payloadBytes);
    }

    @GetMapping("/work")
    public Map<String, String> work() throws Exception {
        String digest = cpuWork();
        Thread.sleep(ioMs);
        return Map.of("h", digest, "p", payload);
    }

    private String cpuWork() throws Exception {
        byte[] h = "seed".getBytes(StandardCharsets.UTF_8);
        for (int i = 0; i < cpuIters; i++) {
            h = MessageDigest.getInstance("SHA-256").digest(h);
        }
        return HexFormat.of().formatHex(h);
    }

    @GetMapping("/thread")
    public Map<String, Object> thread() {
        Thread t = Thread.currentThread();
        return Map.of("virtual", t.isVirtual(), "name", t.toString());
    }
}
