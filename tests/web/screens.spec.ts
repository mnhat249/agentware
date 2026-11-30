// Reader flow in light and dark at compact and large sizes,
// with its key content, one interaction, no page errors, axe-core (WCAG 2.1 AA) and a check
// that no engineering words reach reader screens. Screenshots go to tests/web/screenshots/.
import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";
import path from "node:path";
import { fileURLToPath } from "node:url";

const SHOTS = process.env.AGENTWARE_SCREENSHOTS
  ?? path.resolve(path.dirname(fileURLToPath(import.meta.url)), "screenshots");
// Words from the old, engineer-facing UI that must not appear on reader screens.
const DEV_WORDS = /\b(pipeline|serve|run_id|probation|rss:custom|Step \d of 4|pending|trace file|Run monitor|items)\b/i;

async function open(page: Page, query = "?fake"): Promise<string[]> {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("console", (m) => m.type() === "error" && errors.push(m.text()));
  await page.goto(`/${query}`);
  return errors;
}

async function shot(page: Page, name: string, size = "compact") {
  const theme = test.info().project.name;
  await page.screenshot({ path: path.join(SHOTS, `${name}-${size}-${theme}.png`) });
  const result = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21aa"]).analyze();
  const bad = result.violations
    .filter((v) => v.impact === "serious" || v.impact === "critical")
    .map((v) => `${v.id}: ${v.help} (${v.nodes.map((n) => n.html.slice(0, 120)).slice(0, 3).join(" | ")})`);
  expect(bad, `accessibility on ${name} (${theme})`).toEqual([]);
}

async function noDevWords(page: Page, where: string) {
  const text = await page.locator("main").innerText();
  expect(text.match(DEV_WORDS)?.[0] ?? null, `engineering word on ${where}`).toBeNull();
}

const tab = (page: Page, name: string) => page.getByRole("navigation", { name: "Main" }).getByRole("button", { name });

test("setup: welcome to first briefing", async ({ page }) => {
  const errors = await open(page, "?fake&first&checking");
  await expect(page.getByRole("heading", { name: "Your daily AI briefing, in plain English" })).toBeVisible();
  await shot(page, "setup-welcome");
  await page.getByRole("button", { name: "Set up (1 minute)" }).click();
  await expect(page.getByRole("heading", { name: "What do you want to follow?" })).toBeVisible();
  await expect(page.getByRole("row", { name: "Language models" })).toBeVisible();
  await shot(page, "setup-topics");
  await page.getByRole("button", { name: "Next" }).click();
  await expect(page.getByRole("heading", { name: "Personalize your briefing" })).toBeVisible();
  await shot(page, "setup-profile");
  await page.getByRole("button", { name: "Skip personalization" }).click();
  await expect(page.getByText("Summaries are on")).toBeVisible();
  await page.getByRole("button", { name: "Next" }).click();
  await expect(page.getByRole("heading", { name: "Let it work in the background" })).toBeVisible();
  await shot(page, "setup-background");
  await page.getByRole("button", { name: "Start my first briefing" }).click();
  await expect(page.getByRole("heading", { name: "Preparing your first briefing…" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Stop the agent" })).toBeVisible();
  await expect(page.getByText("Claude and I found a dwarf planet candidate")).toBeVisible(); // stories arrive during the check
  await shot(page, "first-briefing");
  await noDevWords(page, "first briefing");
  expect(errors).toEqual([]);
});

test("today: top stories, days, topic filter", async ({ page }) => {
  const errors = await open(page);
  await expect(page.getByRole("heading", { name: "Top stories today" })).toBeVisible();
  await expect(page.getByText(/Updated .* · next /)).toBeVisible();
  await expect(page.getByText("Claude and I found a dwarf planet candidate")).toBeVisible();
  await shot(page, "today");
  await noDevWords(page, "today");
  // Every day heading appears once, however the stories are ranked.
  const headings = await page.getByRole("heading", { level: 2 }).allInnerTexts();
  expect(headings).toEqual([...new Set(headings)]);
  await page.getByRole("row", { name: "Robotics" }).click();
  await expect(page.getByText("The End of Robot Learning and the Last Research Agenda")).toBeVisible();
  await expect(page.getByText("Claude and I found a dwarf planet candidate")).toHaveCount(0);
  expect(errors).toEqual([]);
});

test("story: summary, term popover, sources", async ({ page }) => {
  const errors = await open(page);
  await page.getByRole("button", { name: "Inkling-2-Mini (6 quantized uploads merged)" }).click();
  await expect(page.getByRole("heading", { name: "Inkling-2-Mini (6 quantized uploads merged)" })).toBeVisible();
  await expect(page.getByText("Why it matters")).toBeVisible();
  await page.getByRole("button", { name: "GGUF: what this means" }).click();
  await expect(page.getByText("A file format for running quantized models locally")).toBeVisible();
  await shot(page, "story-term");
  await page.keyboard.press("Escape");
  await expect(page.getByRole("button", { name: "Open original" })).toBeVisible();
  await noDevWords(page, "story");
  expect(errors).toEqual([]);
});

test("saved", async ({ page }) => {
  const errors = await open(page);
  await tab(page, "Saved").click();
  await expect(page.getByRole("heading", { name: "Saved" })).toBeVisible();
  await expect(page.getByText("Supercharging transformer residual connections")).toBeVisible();
  await shot(page, "saved");
  expect(errors).toEqual([]);
});

test("following: topics, sources, terms", async ({ page }) => {
  const errors = await open(page);
  await tab(page, "Following").click();
  await expect(page.getByRole("switch", { name: "Language models" })).toBeChecked();
  await expect(page.getByRole("switch", { name: "Reinforcement learning" })).not.toBeChecked();
  await shot(page, "following-topics");
  await page.getByRole("tab", { name: "Sources" }).click();
  await expect(page.getByText("Hacker News")).toBeVisible();
  await page.getByRole("textbox", { name: "Add a feed" }).fill("ftp://not-a-feed");
  await page.getByRole("button", { name: "Add feed" }).click();
  await expect(page.getByText("The feed URL must start with http:// or https://.")).toBeVisible();
  await shot(page, "following-sources");
  // Removing one of your own feeds asks first.
  await page.getByRole("button", { name: "Remove My old feed" }).click();
  await page.getByRole("button", { name: "Keep", exact: true }).click();
  await expect(page.getByText("My old feed")).toBeVisible();
  await page.getByRole("button", { name: "Remove My old feed" }).click();
  await page.getByRole("button", { name: "Confirm: Remove My old feed" }).click();
  await expect(page.getByText("My old feed")).toHaveCount(0);

  await page.getByRole("tab", { name: "AI terms" }).click();
  await page.getByRole("textbox", { name: "Search AI terms" }).fill("lora");
  await expect(page.getByText("LoRA — Low-Rank Adaptation")).toBeVisible();
  await noDevWords(page, "following");
  expect(errors).toEqual([]);
});

test("activity: stop the agent and start it again", async ({ page }) => {
  const errors = await open(page);
  await page.getByRole("button", { name: /Open Activity/ }).click();
  await expect(page.getByRole("heading", { name: "Activity" })).toBeVisible();
  await expect(page.getByText(/This is the kill switch/)).toBeVisible();
  await expect(page.getByRole("button", { name: "Open the log folder" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "What came in" })).toBeVisible();
  await expect(page.getByText(/Also checked: .*nothing new/)).toBeVisible();
  await shot(page, "activity");
  await page.getByRole("button", { name: "Stop the agent" }).click();
  await expect(page.getByRole("button", { name: "Start the agent again" })).toBeVisible();
  await expect(page.getByText("Stopped — nothing new will arrive")).toBeVisible(); // status line
  await shot(page, "activity-stopped");
  await page.getByRole("button", { name: "Start the agent again" }).click();
  await expect(page.getByRole("button", { name: "Stop the agent" })).toBeVisible();
  expect(errors).toEqual([]);
});

test("settings: presets and advanced", async ({ page }) => {
  const errors = await open(page);
  await tab(page, "Settings").click();
  await expect(page.getByRole("heading", { name: "Settings" })).toBeVisible();
  await expect(page.getByText("✓ On")).toBeVisible();
  await shot(page, "settings");
  await page.getByRole("button", { name: /Advanced/ }).click();
  await expect(page.getByRole("button", { name: "Keep GGUF" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Run setup again" })).toBeVisible();
  await noDevWords(page, "settings");
  expect(errors).toEqual([]);
});

test.describe("large window", () => {
  test.use({ viewport: { width: 1200, height: 800 } });

  test("rail, list and story side by side", async ({ page }) => {
    const errors = await open(page);
    const rail = page.getByRole("navigation", { name: "Main" });
    await expect(rail.getByRole("button", { name: "Activity" })).toBeVisible();
    await shot(page, "today", "large");
    await page.getByRole("button", { name: "Claude and I found a dwarf planet candidate" }).click();
    await expect(page.getByRole("heading", { name: "Claude and I found a dwarf planet candidate" })).toBeVisible();
    await expect(page.getByText("The End of Robot Learning and the Last Research Agenda")).toBeVisible(); // list stays
    await shot(page, "story", "large");
    expect(errors).toEqual([]);
  });
});

test("paper card: quotes, not-stated fields, self-check, abstract", async ({ page }) => {
  const errors = await open(page);
  await tab(page, "Saved").click();
  await page.getByRole("button", { name: /Supercharging transformer residual connections/ }).click();
  await expect(page.getByRole("heading", { name: "About this paper" })).toBeVisible();
  await expect(page.getByText("GatedRes adds a learned gate to each residual path.")).toBeVisible();
  await expect(page.getByText("Not stated in the abstract.").first()).toBeVisible();
  await expect(page.getByText("Know these first")).toBeVisible();
  await page.getByRole("button", { name: "Show the answer" }).click();
  await expect(page.getByText("A learned gate on each residual path.")).toBeVisible();
  await page.getByText("Show the abstract").click();
  await expect(page.locator(".paper-abstract").getByText(/is tested on language modelling/)).toBeVisible();
  await expect(page.getByRole("button", { name: /^PDF/ })).toBeVisible();
  await shot(page, "paper-card");
  await noDevWords(page, "paper-card");
  expect(errors).toEqual([]);
});

test("threads: list, open a thread, new stories and overlap", async ({ page }) => {
  const errors = await open(page);
  await tab(page, "Threads").click();
  await expect(page.getByRole("heading", { name: "Threads" })).toBeVisible();
  await expect(page.getByText("2 papers · 2 stories · 1 new")).toBeVisible();
  await page.getByRole("button", { name: "Open", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Efficient RL" })).toBeVisible();
  await expect(page.getByText(/New · Supercharging transformer/)).toBeVisible();
  await expect(page.getByText(/cites 2 of your seed papers/)).toBeVisible();
  await shot(page, "threads");
  await page.getByRole("button", { name: /New · Supercharging/ }).click();
  await expect(page.getByRole("heading", { name: "Supercharging transformer residual connections" })).toBeVisible();
  await page.getByRole("button", { name: "Follow Ada L." }).click();
  await expect(page.getByRole("button", { name: "Following Ada L." })).toBeVisible();
  await expect(page.getByText("Earlier work (1)")).toBeVisible();
  await noDevWords(page, "threads");
  expect(errors).toEqual([]);
});

test("compare, related-work board and BibTeX export", async ({ page }) => {
  const errors = await open(page);
  await tab(page, "Threads").click();
  await page.getByRole("button", { name: "Open", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Related-work board" })).toBeVisible();
  await expect(page.getByText("Nothing here is written by AI.")).toBeVisible();
  await expect(page.getByText(/\[@lovelace2026offline\]/)).toBeVisible();
  await page.getByRole("button", { name: "Export Markdown and BibTeX" }).click();
  await expect(page.getByText(/related-work-1\.md/)).toBeVisible();
  await page.getByRole("button", { name: "Export all thread papers (BibTeX)" }).click();
  await expect(page.getByText(/Saved 3 entries/)).toBeVisible();
  await expect(page.getByRole("button", { name: /^Delete claim:/ })).toHaveCount(2);
  await shot(page, "board");
  await page.getByRole("button", { name: "All threads" }).click();
  await page.getByRole("button", { name: "Compare papers" }).click();
  await expect(page.getByRole("heading", { name: "Compare papers" })).toBeVisible();
  await page.getByRole("button", { name: "Export saved papers (BibTeX)" }).click();
  await expect(page.getByText(/Saved 3 entries/)).toBeVisible();
  // The native checkbox is visually hidden (react-aria), so tick it as a user does: on the label.
  for (const title of [/Supercharging transformer/, /End of Robot Learning/]) {
    await page.getByText(title).click();
    await expect(page.getByRole("checkbox", { name: title })).toBeChecked();
  }
  await page.getByRole("button", { name: "Compare 2" }).click();
  await expect(page.getByText("Adds a learned gate to each residual path.")).toBeVisible();
  await expect(page.getByText("Not stated in the abstract.").first()).toBeVisible();
  await shot(page, "compare");
  await noDevWords(page, "compare");
  expect(errors).toEqual([]);
});
