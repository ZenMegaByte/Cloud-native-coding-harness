import { test, expect } from "@playwright/test";

test("submit, inspect, stream and cancel real tasks", async ({
  page,
  baseURL,
}) => {
  const origin = new URL(baseURL!);
  if (!["127.0.0.1", "localhost"].includes(origin.hostname))
    throw Error("Use a loopback test instance");
  const key = process.env.PRPRDK_TEST_KEY;
  if (!key) throw Error("Set PRPRDK_TEST_KEY on a disposable instance");
  await page.goto("/");
  await page.getByLabel("Access key").fill(key);
  await page.getByRole("button", { name: "Open workspace" }).click();
  const inspector = page.locator(".detail");
  const submit = async (recipe: string) => {
    const title = recipe + " " + Date.now();
    await page.getByRole("button", { name: "New task" }).click();
    await page.getByLabel("Task title").fill(title);
    await page.getByLabel("Operation").selectOption(recipe);
    await page.getByRole("button", { name: "Run task" }).click();
    await expect(inspector.getByRole("heading")).toHaveText(title);
  };
  await submit("format-json");
  await expect(inspector.locator(".badge")).toHaveText("passed");
  await page.getByRole("button", { name: "Git diff" }).click();
  await expect(inspector).toContainText("+++ b/input.json");
  await page.getByRole("button", { name: "Test report" }).click();
  await expect(inspector).toContainText("JSON parses and round-trips");
  await submit("sandbox-id");
  await expect(inspector.locator(".stdout")).toContainText("uid=65534");
  await expect(inspector.locator(".badge")).toHaveText("passed");
  await submit("sandbox-delay");
  await expect(inspector).toContainText("$ sleep 15");
  await inspector.getByRole("button", { name: "Cancel" }).click();
  await expect(inspector.locator(".badge")).toHaveText("cancelled");
  await page.setViewportSize({ width: 375, height: 720 });
  expect(
    await page.evaluate(() => document.body.scrollWidth),
  ).toBeLessThanOrEqual(375);
  await page.reload();
  await expect(page.getByLabel("Access key")).toBeVisible();
});
