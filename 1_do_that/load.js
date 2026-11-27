import http from "k6/http";
import { check } from "k6";

export const options = {
  discardResponseBodies: true,
  scenarios: {
    open_load: {
      executor: "constant-arrival-rate",
      rate: Number(__ENV.RATE || 500),
      timeUnit: "1s",
      duration: __ENV.DURATION || "120s",
      preAllocatedVUs: Number(__ENV.VUS || 2000),
      maxVUs: Number(__ENV.VUS || 2000),
    },
  },
  summaryTrendStats: ["avg", "med", "p(95)", "p(99)", "max"],
};

export default function () {
  const r = http.get(__ENV.URL || "http://localhost:8001/work");
  check(r, { "status 200": (x) => x.status === 200 });
}
