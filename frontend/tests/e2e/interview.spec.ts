import { test, expect } from "@playwright/test";
import path from "node:path";
const shots = path.resolve("../screenshots");
test("Complete synthetic text interview, settings, follow-ups and report exports", async ({
  page,
}) => {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  // Exercise asynchronous question transitions on fast machines as well as CI.
  await page.route("**/api/interview/answer", async (route) => {
    await new Promise((resolve) => setTimeout(resolve, 100));
    await route.continue();
  });
  await page.goto("/");
  await expect(page).toHaveTitle(/Cadence/);
  await expect(
    page.getByRole("heading", { name: "Your next chapter starts here." }),
  ).toBeVisible();
  await page.screenshot({
    path: path.join(shots, "01-setup.png"),
    fullPage: true,
  });
  await page.getByLabel("Number of questions", { exact: true }).fill("2");
  await page
    .getByRole("button", { name: "AI settings", exact: true })
    .first()
    .click();
  await page
    .getByRole("button", { name: "Test connection", exact: true })
    .click();
  await expect(page.getByRole("status")).toContainText(
    "Synthetic demo is ready",
  );
  await page.getByLabel("Assign separate models to individual tasks").check();
  await page
    .getByRole("combobox", { name: "Interview task", exact: true })
    .selectOption("followup");
  await page.getByLabel("Model ID", { exact: true }).fill("synthetic-coach-v1");
  await page
    .getByRole("button", { name: "Save AI settings", exact: true })
    .click();
  await expect(page.getByRole("status")).toContainText("Settings saved");
  await page.screenshot({
    path: path.join(shots, "02-ai-settings.png"),
    fullPage: true,
  });
  await page
    .getByRole("button", { name: "Back to setup", exact: true })
    .click();
  await page
    .getByRole("button", { name: "Check devices", exact: true })
    .filter({ visible: true })
    .click();
  await expect(
    page.getByRole("heading", { name: "Ready when you are." }),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Test camera", exact: true }),
  ).toBeDisabled();
  await page
    .getByRole("button", { name: "Check connection", exact: true })
    .click();
  await page.screenshot({
    path: path.join(shots, "03-device-check.png"),
    fullPage: true,
  });
  await page
    .getByRole("button", { name: "Start interview", exact: true })
    .click();
  await expect(
    page.getByRole("button", { name: "Submit answer", exact: true }),
  ).toBeDisabled();
  await page.screenshot({
    path: path.join(shots, "04-interview-studio.png"),
    fullPage: true,
  });
  await page
    .getByRole("textbox", { name: "Your answer", exact: true })
    .fill(
      "SYNTHETIC DEMO RESPONSE: I established requirements, measured the latency baseline, compared a queue with synchronous processing, and validated the trade-off with load tests.",
    );
  await page
    .getByRole("button", { name: "Submit answer", exact: true })
    .click();
  await expect(
    page.getByText("Follow-up question", { exact: true }),
  ).toBeVisible();
  await page.screenshot({
    path: path.join(shots, "05-follow-up.png"),
    fullPage: true,
  });
  await page
    .getByRole("textbox", { name: "Your answer", exact: true })
    .fill(
      "SYNTHETIC DEMO RESPONSE: I chose asynchronous processing to absorb traffic spikes, accepting delayed consistency. I would compare p95 latency and failure rates against a baseline.",
    );
  const firstFollowup = await page.locator(".questionpanel h2").innerText();
  await page
    .getByRole("button", { name: "Submit answer", exact: true })
    .click();
  await expect(page.locator(".questionpanel h2")).not.toHaveText(firstFollowup);
  await expect(page.getByRole("textbox", { name: "Your answer", exact: true })).toHaveValue("");
  await page
    .getByRole("textbox", { name: "Your answer", exact: true })
    .fill(
      "SYNTHETIC DEMO RESPONSE: During an incident I first clarified the impact, restored the previous release, and used logs and metrics to isolate the root cause.",
    );
  const secondCore = await page.locator(".questionpanel h2").innerText();
  await page
    .getByRole("button", { name: "Submit answer", exact: true })
    .click();
  await expect(page.locator(".questionpanel h2")).not.toHaveText(secondCore);
  await expect(page.getByRole("textbox", { name: "Your answer", exact: true })).toHaveValue("");
  await page
    .getByRole("textbox", { name: "Your answer", exact: true })
    .fill(
      "SYNTHETIC DEMO RESPONSE: I would compare mitigations by time to recovery and verify that the error rate returned to its baseline before resuming the release.",
    );
  await page.route("**/api/interview/finish", async (route) => {
    await new Promise((r) => setTimeout(r, 800));
    await route.continue();
  });
  await page
    .getByRole("button", { name: "Submit answer", exact: true })
    .click();
  await expect(
    page.getByRole("heading", { name: "Making your practice count." }),
  ).toBeVisible();
  await page.screenshot({
    path: path.join(shots, "06-processing.png"),
    fullPage: true,
  });
  await expect(
    page.getByRole("heading", { name: "Turn insight into progress." }),
  ).toBeVisible({ timeout: 30000 });
  await expect(
    page.getByText("Synthetic demonstration", { exact: true }),
  ).toBeVisible();
  await page.screenshot({
    path: path.join(shots, "07-results.png"),
    fullPage: true,
  });
  await page.locator(".reviews details").first().locator("summary").click();
  await expect(
    page.getByRole("heading", { name: "A stronger answer approach" }).first(),
  ).toBeVisible();
  await page.screenshot({
    path: path.join(shots, "08-detailed-review.png"),
    fullPage: true,
  });
  for (const [button, file] of [
    ["Download PDF", "synthetic-interview-report.pdf"],
    ["JSON", "synthetic-interview-report.json"],
    ["Export transcript", "synthetic-transcript.txt"],
  ]) {
    const promise = page.waitForEvent("download");
    await page.getByRole("button", { name: button, exact: true }).click();
    const d = await promise;
    await d.saveAs(path.resolve("../examples", file));
    expect(await d.failure()).toBeNull();
  }
  await page
    .getByRole("button", { name: "Use light theme", exact: true })
    .click();
  await page.screenshot({
    path: path.join(shots, "09-light-results.png"),
    fullPage: true,
  });
  expect(errors).toEqual([]);
});
test("Mobile setup, navigation and responsive layout", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/");
  await expect(
    page.getByRole("heading", { name: "Interview setup", exact: true }),
  ).toBeVisible();
  const size = await page.evaluate(() => ({
    scroll: document.documentElement.scrollWidth,
    width: innerWidth,
  }));
  expect(size.scroll).toBeLessThanOrEqual(size.width);
  await page.screenshot({
    path: path.join(shots, "10-mobile-setup.png"),
    fullPage: true,
  });
  await page
    .getByRole("button", { name: "AI settings", exact: true })
    .filter({ visible: true })
    .click();
  await expect(
    page.getByRole("heading", { name: "Your AI, your choice." }),
  ).toBeVisible();
  await page.screenshot({
    path: path.join(shots, "11-mobile-settings.png"),
    fullPage: true,
  });
});
test("Permission denial preserves text mode and recording controls", async ({
  page,
  context,
}) => {
  await context.clearPermissions();
  await page.goto("/");
  await page.getByLabel("Text-only interview", { exact: true }).uncheck();
  await page.getByLabel("Microphone", { exact: true }).check();
  await page.getByLabel("Camera preview", { exact: true }).check();
  await page.getByLabel("Number of questions", { exact: true }).fill("1");
  await page
    .getByLabel("Maximum follow-ups per question", { exact: true })
    .fill("0");
  await page
    .getByRole("button", { name: "Check devices", exact: true })
    .filter({ visible: true })
    .click();
  await page.getByRole("button", { name: "Test camera", exact: true }).click();
  await expect(
    page
      .getByRole("status")
      .filter({ hasText: "Camera permission was denied" }),
  ).toBeVisible();
  await page
    .getByRole("button", { name: "Start interview", exact: true })
    .click();
  await expect(
    page.getByRole("button", { name: "Record / retry answer", exact: true }),
  ).toBeVisible();
  await page
    .getByRole("button", { name: "Record / retry answer", exact: true })
    .click();
  await expect(
    page.getByText(/Microphone permission was denied/),
  ).toBeVisible();
  await page
    .getByRole("textbox", { name: "Your answer", exact: true })
    .fill("Synthetic typed response after a device failure.");
  await page
    .getByRole("button", { name: "Submit answer", exact: true })
    .click();
  await expect(
    page.getByRole("heading", { name: "Turn insight into progress." }),
  ).toBeVisible();
});

test("Synthetic microphone recording, transcript editing, playback and media cleanup", async ({
  page,
  context,
}) => {
  await context.grantPermissions(["microphone", "camera"]);
  await page.addInitScript(() => {
    (window as any).__mediaTracks = [];
    const original = navigator.mediaDevices.getUserMedia.bind(
      navigator.mediaDevices,
    );
    navigator.mediaDevices.getUserMedia = async (...args) => {
      const stream = await original(...args);
      (window as any).__mediaTracks.push(...stream.getTracks());
      return stream;
    };
    class MockRecognition {
      continuous = true;
      interimResults = true;
      lang = "en-US";
      onresult: any;
      onerror: any;
      start() {
        setTimeout(
          () =>
            this.onresult?.({
              results: [
                [{ transcript: "Synthetic speech recognition example." }],
              ],
            }),
          150,
        );
      }
      stop() {}
      abort() {}
    }
    (window as any).SpeechRecognition = MockRecognition;
  });
  await page.goto("/");
  await page.getByLabel("Text-only interview", { exact: true }).uncheck();
  await page.getByLabel("Microphone", { exact: true }).check();
  await page.getByLabel("Camera preview", { exact: true }).check();
  await page.getByLabel("Number of questions", { exact: true }).fill("1");
  await page
    .getByLabel("Maximum follow-ups per question", { exact: true })
    .fill("0");
  await page
    .getByRole("button", { name: "Check devices", exact: true })
    .filter({ visible: true })
    .click();
  await page.getByRole("button", { name: "Test camera", exact: true }).click();
  await expect(
    page.getByRole("button", { name: "Turn camera off", exact: true }),
  ).toBeVisible();
  await page
    .getByRole("button", { name: "Start interview", exact: true })
    .click();
  await page
    .getByRole("button", { name: "Record / retry answer", exact: true })
    .click();
  await expect(
    page.getByRole("button", { name: "Submit answer", exact: true }),
  ).toBeDisabled();
  await expect(
    page.getByRole("textbox", { name: "Your answer", exact: true }),
  ).toHaveValue("Synthetic speech recognition example.");
  await page
    .getByRole("button", { name: "Stop recording", exact: true })
    .click();
  await expect(page.locator("audio")).toHaveAttribute("src", /^blob:/);
  await page.locator("audio").evaluate((el: HTMLAudioElement) => el.play());
  await page
    .getByRole("textbox", { name: "Your answer", exact: true })
    .fill(
      "Edited synthetic transcript: I measured a baseline, compared alternatives and validated the outcome.",
    );
  await page.screenshot({
    path: path.join(shots, "12-synthetic-recording.png"),
    fullPage: true,
  });
  await page
    .getByRole("button", { name: "Submit answer", exact: true })
    .click();
  await expect(
    page.getByRole("heading", { name: "Turn insight into progress." }),
  ).toBeVisible();
  const tracks = await page.evaluate(() =>
    (window as any).__mediaTracks.map((t: MediaStreamTrack) => t.readyState),
  );
  expect(tracks.length).toBeGreaterThan(0);
  expect(tracks.every((s: string) => s === "ended")).toBe(true);
  await page.reload();
  await expect(
    page.getByRole("heading", { name: "Turn insight into progress." }),
  ).toBeVisible();
});

test("Capture device selection and camera disconnect/reconnect preserve text practice", async ({
  page,
  context,
}) => {
  await context.grantPermissions(["camera", "microphone"]);
  await page.addInitScript(() => {
    (window as any).__capture = [];
    const acquire = navigator.mediaDevices.getUserMedia.bind(
      navigator.mediaDevices,
    );
    navigator.mediaDevices.getUserMedia = async (constraints) => {
      const s = await acquire(constraints);
      (window as any).__capture.push({ constraints, tracks: s.getTracks() });
      return s;
    };
  });
  await page.goto("/");
  await page.getByLabel("Text-only interview", { exact: true }).uncheck();
  await page.getByLabel("Camera preview", { exact: true }).check();
  await page.getByLabel("Microphone", { exact: true }).check();
  await page
    .getByRole("button", { name: "Check devices", exact: true })
    .filter({ visible: true })
    .click();
  await page.getByText("Choose capture devices", { exact: true }).click();
  await page
    .getByRole("button", { name: "Refresh device list", exact: true })
    .click();
  await expect(
    page
      .getByRole("combobox", { name: "Capture camera", exact: true })
      .locator("option"),
  ).not.toHaveCount(1);
  await page
    .getByRole("combobox", { name: "Capture camera", exact: true })
    .selectOption({ index: 1 });
  await page.getByRole("button", { name: "Test camera", exact: true }).click();
  await expect(
    page.getByRole("button", { name: "Turn camera off", exact: true }),
  ).toBeVisible();
  await expect(
    page.getByRole("combobox", { name: "Capture camera", exact: true }),
  ).toBeDisabled();
  await page.evaluate(() => {
    const t = (window as any).__capture[0].tracks[0];
    t.stop();
    t.dispatchEvent(new Event("ended"));
  });
  await expect(
    page.getByText("Camera disconnected. Text practice remains available.", {
      exact: true,
    }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Test camera", exact: true }).click();
  await expect(
    page.getByRole("button", { name: "Turn camera off", exact: true }),
  ).toBeVisible();
  const inputs = await page.evaluate(() =>
    (window as any).__capture.map(
      (x: any) => x.constraints.video.deviceId.exact,
    ),
  );
  expect(inputs.every((id: string) => id === inputs[0] && id.length > 0)).toBe(
    true,
  );
  await page
    .getByRole("button", { name: "Turn camera off", exact: true })
    .click();
  const states = await page.evaluate(() =>
    (window as any).__capture.flatMap((x: any) =>
      x.tracks.map((t: MediaStreamTrack) => t.readyState),
    ),
  );
  expect(states.every((s: string) => s === "ended")).toBe(true);
});
