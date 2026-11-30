// Every screen renders its key content from the fake bridge, in light and dark, without
// page errors; a screenshot of each is written to docs/ui/screens/ (S07 definition of done).
import { expect, test, type Page } from "@playwright/test";
import path from "node:path";
import { fileURLToPath } from "node:url";

const SHOTS = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../../../docs/ui/screens");

async function open(page: Page): Promise<string[]> {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("console", (m) => m.type() === "error" && errors.push(m.text()));
  await page.goto("/?fake");
  await expect(page.getByText("Agentware", { exact: true })).toBeVisible();
  return errors;
}

async function menu(page: Page, item: string) {
  await page.getByRole("button", { name: "Menu" }).click();
  await page.getByRole("menuitem", { name: item }).click();
}

async function shot(page: Page, name: string) {
  const theme = test.info().project.name;
  await page.screenshot({ path: path.join(SHOTS, `${name}-compact-${theme}.png`) });
}

test("feed", async ({ page }) => {
  const errors = await open(page);
  await expect(page.getByText("Claude and I found a dwarf planet candidate")).toBeVisible();
  await expect(page.getByText(/Summaries are off until you add a free Gemini key/)).toBeVisible();
  await expect(page.getByText("Hot").first()).toBeVisible();
  await shot(page, "feed");

  // The read filter is an SDS Tag Toggle Group (an ARIA grid of rows).
  await page.getByRole("row", { name: "Saved" }).click();
  await expect(page.getByText("Supercharging transformer residual connections")).toBeVisible();
  await expect(page.getByText("Claude and I found a dwarf planet candidate")).toHaveCount(0);
  expect(errors).toEqual([]);
});

test("story detail", async ({ page }) => {
  const errors = await open(page);
  await page.getByRole("button", { name: "The End of Robot Learning and the Last Research Agenda" }).click();
  await expect(page.getByText("From the source")).toBeVisible();
  await expect(page.getByRole("button", { name: /Hacker News/ })).toBeVisible();
  await expect(page.getByRole("button", { name: "Mark unread" })).toBeVisible();
  await shot(page, "story-detail");
  expect(errors).toEqual([]);
});

test("run monitor and kill switch", async ({ page }) => {
  const errors = await open(page);
  await page.getByRole("button", { name: "Open the run monitor" }).click();
  await expect(page.getByRole("heading", { name: "Run monitor" })).toBeVisible();
  await expect(page.getByRole("progressbar")).toBeVisible();
  await expect(page.getByRole("rowheader", { name: /Hacker News/ })).toBeVisible();
  await expect(page.getByText("HTTP 404 - feed moved?").first()).toBeVisible();
  await expect(page.getByRole("log")).toContainText("Run started");
  await shot(page, "run-monitor");

  await page.getByRole("button", { name: "Stop run" }).click();
  await expect(page.getByText("Kill switch is on")).toBeVisible();
  await expect(page.getByRole("button", { name: "Resume runs" })).toBeVisible();
  await shot(page, "run-monitor-stopped");
  await page.getByRole("button", { name: "Resume runs" }).click();
  await expect(page.getByRole("button", { name: "Stop run" })).toBeVisible();
  expect(errors).toEqual([]);
});

test("glossary and review", async ({ page }) => {
  const errors = await open(page);
  await menu(page, "Glossary");
  await expect(page.getByText("MoE — Mixture of Experts")).toBeVisible();
  await page.getByRole("textbox", { name: "Search terms" }).fill("lora");
  await expect(page.getByText("LoRA — Low-Rank Adaptation")).toBeVisible();
  await expect(page.getByText("MoE — Mixture of Experts")).toHaveCount(0);
  await shot(page, "glossary");

  await page.getByRole("tab", { name: /Review/ }).click();
  await expect(page.getByRole("button", { name: "Approve" }).first()).toBeVisible();
  await shot(page, "glossary-review");
  await page.getByRole("button", { name: "Approve" }).first().click();
  await expect(page.getByRole("button", { name: "Approve" })).toHaveCount(1);
  expect(errors).toEqual([]);
});

test("sources", async ({ page }) => {
  const errors = await open(page);
  await menu(page, "Sources");
  await expect(page.getByText("4 of 5 on", { exact: false })).toBeVisible();
  await expect(page.getByRole("button", { name: "Remove My old feed" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Remove Hacker News" })).toHaveCount(0);
  await shot(page, "sources");

  await page.getByRole("button", { name: "Add feed" }).click();
  await page.getByRole("textbox", { name: "Name" }).fill("Test feed");
  await page.getByRole("textbox", { name: "Feed URL" }).fill("ftp://bad");
  await page.getByRole("textbox", { name: "Short id" }).fill("test");
  await page.getByRole("button", { name: "Add feed" }).last().click();
  await expect(page.getByText("The feed URL must start with http:// or https://.")).toBeVisible();
  expect(errors).toEqual([]);
});

test("runs", async ({ page }) => {
  const errors = await open(page);
  await menu(page, "Runs");
  await expect(page.getByRole("heading", { name: "Runs" })).toBeVisible();
  await expect(page.getByRole("row")).toHaveCount(4); // header + 3 runs
  await expect(page.getByText("Stopped")).toBeVisible();
  await shot(page, "runs");
  expect(errors).toEqual([]);
});

test("settings", async ({ page }) => {
  const errors = await open(page);
  await menu(page, "Settings");
  await expect(page.getByRole("textbox", { name: "Run every (minutes)" })).toHaveValue("60");
  await expect(page.getByText("Gemini (summaries)")).toBeVisible();
  await expect(page.getByText("Not set").first()).toBeVisible();
  await shot(page, "settings");

  await page.getByRole("textbox", { name: "Run every (minutes)" }).fill("2");
  await page.getByRole("button", { name: "Save settings" }).click();
  await expect(page.getByText(/interval_min/)).toBeVisible();
  expect(errors).toEqual([]);
});
