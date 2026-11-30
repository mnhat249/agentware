import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";

const storyTitle = "Inkling-2-Mini (6 quantized uploads merged)";
const navigation = (page: Page) => page.getByRole("navigation", { name: "Main" });

async function more(page: Page, label: string) {
  const navigationButton = navigation(page).getByRole("button", { name: label, exact: true });
  if (await navigationButton.count()) {
    await navigationButton.click();
  } else {
    await navigation(page).getByRole("button", { name: "More", exact: true }).click();
    await page.getByRole("button", { name: label, exact: true }).click();
  }
}

async function checkAxe(page: Page) {
  const results = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21aa"]).analyze();
  expect(results.violations.filter((v) => v.impact === "critical" || v.impact === "serious")
    .map((v) => v.id + " " + v.nodes.map((n) => n.html.slice(0, 120)).join(" "))).toEqual([]);
}

test("profile selection, feedback and persistent rating round", async ({ page }) => {
  await page.goto("/?fake");
  await page.getByRole("button", { name: "Manage profiles" }).click();
  await page.getByRole("button", { name: "Add profile" }).click();
  await page.getByRole("textbox", { name: "Profile name" }).fill("Efficient inference");
  await page.getByRole("textbox", { name: "Research interests" }).fill("Quantized language models");
  await page.getByRole("textbox", { name: "arXiv seed papers" }).fill("2410.11111\n2410.22222\n2410.33333");
  await page.getByRole("button", { name: "Save profile" }).click();
  await expect(page.getByText("Efficient inference · Active", { exact: true })).toBeVisible();
  await navigation(page).getByRole("button", { name: "Today", exact: true }).click();
  await expect(page.getByLabel("Interest profile")).toHaveValue("2");
  const card = page.locator("article").filter({ hasText: storyTitle }).first();
  await card.getByRole("button", { name: "Like this story", exact: true }).click();
  await expect(card.getByRole("button", { name: "Like this story", exact: true })).toHaveAttribute("aria-pressed", "true");
  await page.getByLabel("Interest profile").selectOption("1");
  await expect(card.getByRole("button", { name: "Like this story", exact: true })).toHaveAttribute("aria-pressed", "false");
  await page.getByRole("button", { name: "Rate stories", exact: true }).click();
  await expect(page.getByText(/^1 of \d+$/)).toBeVisible();
  await page.getByRole("button", { name: "Skip", exact: true }).click();
  await expect(page.getByText(/^2 of \d+$/)).toBeVisible();
  await page.getByRole("button", { name: "Finish later" }).click();
  await page.getByRole("button", { name: "Rate stories", exact: true }).click();
  await expect(page.getByText(/^2 of \d+$/)).toBeVisible();
  await checkAxe(page);
});

test("reading queue, takeaway, daily review and weekly note", async ({ page }) => {
  await page.goto("/?fake");
  await page.getByRole("button", { name: storyTitle, exact: true }).click();
  await page.getByRole("button", { name: "Save", exact: true }).click();
  await page.getByLabel("Reading priority").selectOption("now");
  await page.getByLabel(/Why I'm saving this/).fill("Compare quantization results");
  await page.getByRole("button", { name: "Save to queue" }).click();
  await page.getByRole("button", { name: "Add takeaway" }).click();
  await page.getByRole("textbox", { name: "What did you take away?" }).fill("Measure latency for each quantization level.");
  await page.getByRole("textbox", { name: "Review question (optional)" }).fill("What should we measure?");
  await page.getByRole("button", { name: "Save takeaway" }).click();
  await expect(page.getByText("Measure latency for each quantization level.")).toBeVisible();
  await navigation(page).getByRole("button", { name: "Saved", exact: true }).click();
  const now = page.getByRole("region", { name: "Now", exact: true });
  await expect(now.getByText("Compare quantization results")).toBeVisible();
  await now.getByRole("button", { name: "Change priority" }).click();
  await now.getByLabel("Reading priority").selectOption("someday");
  await now.getByRole("button", { name: "Save to queue" }).click();
  await expect(page.getByRole("region", { name: "Someday" }).getByText("Compare quantization results")).toBeVisible();

  await more(page, "Review");
  await expect(page.getByText("What should we measure?")).toBeVisible();
  await page.getByRole("button", { name: "Show answer" }).click();
  await expect(page.getByText("Measure latency for each quantization level.")).toBeVisible();
  await page.getByRole("button", { name: "Good", exact: true }).click();
  await expect(page.getByText(/caught up/)).toBeVisible();
  await page.getByRole("button", { name: "Weekly reflection" }).click();
  await page.getByRole("textbox", { name: "What surprised you?" }).fill("Speed was more sensitive than expected.");
  await page.getByRole("button", { name: "Save reflection" }).click();
  await expect(page.getByText("Reflection saved.")).toBeVisible();
  await checkAxe(page);
});

test("story-linked idea search and calendar export", async ({ page }) => {
  await page.goto("/?fake");
  await page.getByRole("button", { name: storyTitle, exact: true }).click();
  await page.getByRole("button", { name: "Add to idea" }).click();
  await expect(page.getByRole("button", { name: storyTitle, exact: true })).toBeVisible();
  await page.getByRole("textbox", { name: "Idea title" }).fill("Benchmark kế tiếp");
  await page.getByRole("textbox", { name: "Idea notes" }).fill("Test document retrieval with smaller models.");
  await page.getByRole("button", { name: "Save idea" }).click();
  await page.getByRole("searchbox", { name: "Search ideas" }).fill("kế tiếp");
  await page.getByRole("checkbox", { name: "Select Benchmark kế tiếp for export" }).check();
  await page.getByRole("button", { name: /Export to Obsidian/ }).click();
  await expect(page.getByText("Exported 1 idea.")).toBeVisible();
  await checkAxe(page);

  await more(page, "Deadlines");
  await page.getByRole("combobox", { name: "Field" }).selectOption("AI");
  await page.getByRole("checkbox", { name: "Select Example AI Conference Submission Deadline" }).check();
  await page.getByRole("button", { name: /Export calendar/ }).click();
  await expect(page.getByText("Saved agentware-deadlines.ics.")).toBeVisible();
  await checkAxe(page);
});
