import { existsSync } from "node:fs";
import { join } from "node:path";
import { expect, test } from "@playwright/test";
import { createSpaceViaApi, editor, login, uniqueKey } from "./helpers";

test("create, edit, publish, search and ask", async ({ page }) => {
  await login(page);
  const key = uniqueKey("E2E");

  await test.step("create a space", async () => {
    await page.getByRole("button", { name: "+ Create space" }).click();
    await page.getByLabel("Name").fill("E2E Space");
    await page.getByLabel(/^Key/).fill(key);
    await page.getByRole("button", { name: "Create space", exact: true }).click();
    await expect(page.getByRole("complementary", { name: "Space navigation" })).toContainText(
      "E2E Space",
    );
  });

  await test.step("create a page", async () => {
    await page.getByRole("link", { name: "+ New page" }).click();
    await page.getByLabel("Title").fill("Deploy Guide");
    await editor(page).click();
    await page.keyboard.type("How we ship the wiki.");
    await page.getByRole("button", { name: "Create", exact: true }).click();
    await expect(page.getByRole("heading", { level: 1, name: "Deploy Guide" })).toBeVisible();
  });

  await test.step("edit: heading, panel and table, then publish", async () => {
    await page.getByRole("link", { name: "Edit" }).click();
    await editor(page).click();
    await page.keyboard.press("Control+End");
    await page.keyboard.press("Enter");
    await page.keyboard.type("## Rollback");
    await page.keyboard.press("Enter");
    await page.keyboard.type("Redeploy the previous release tag with make deploy.");
    await page.keyboard.press("Enter");
    await page.getByLabel("Insert panel").selectOption("warning");
    await page.keyboard.type("Never skip the smoke test.");
    await page.keyboard.press("Control+End");
    await page.getByRole("button", { name: "Insert table" }).click();
    await page.keyboard.type("Env");
    await page.getByLabel("Change message").fill("Add rollback steps");
    await page.getByRole("button", { name: "Publish" }).click();

    const content = page.getByTestId("page-content");
    await expect(content.locator("h2#rollback")).toHaveText("Rollback");
    await expect(content.locator('.panel[data-kind="warning"]')).toContainText(
      "Never skip the smoke test.",
    );
    await expect(content.locator("table")).toContainText("Env");
    await expect(page.getByText(/^v2 ·/)).toBeVisible();
  });

  await test.step("history shows both versions", async () => {
    await page.getByRole("button", { name: "History" }).click();
    await expect(page.getByRole("cell", { name: "Add rollback steps" })).toBeVisible();
    await page.getByRole("link", { name: "← Deploy Guide" }).click();
  });

  await test.step("search finds the page", async () => {
    await expect(async () => {
      await page.goto(`/search?q=rollback&space=${key}`);
      await expect(page.getByTestId("search-results")).toContainText("Deploy Guide", {
        timeout: 2_000,
      });
    }).toPass({ timeout: 30_000 });
    await expect(page.getByTestId("search-results").locator("mark").first()).toBeVisible();
  });

  await test.step("Ask AI answers with a citation", async () => {
    await page.getByRole("button", { name: "✨ Ask AI" }).click();
    await page.getByLabel("Question").fill("How do I rollback a deploy?");
    await page.getByRole("button", { name: "Ask", exact: true }).click();
    const citations = page.getByTestId("ask-citations");
    await expect(citations).toContainText("Deploy Guide");
    await citations.getByRole("link", { name: "Deploy Guide" }).first().click();
    await expect(page).toHaveURL(/\/pages\/[0-9a-z]+/);
  });
});

test("upload a draw.io diagram and see it rendered", async ({ page }) => {
  const viewer = join(import.meta.dirname, "..", "public", "drawio", "js", "viewer-static.min.js");
  test.skip(
    !existsSync(viewer),
    "draw.io is not installed: run `make fetch-drawio` to enable this test",
  );

  await login(page);
  const key = await createSpaceViaApi(page, "DIA");
  await page.goto(`/spaces/${key}`);
  await expect(page.locator("header h1")).toHaveText(`Space ${key}`);
  await page.getByRole("link", { name: "Edit" }).click();
  await editor(page).click();
  await page.keyboard.press("Control+End");
  await page
    .getByTestId("editor-upload")
    .setInputFiles(join(import.meta.dirname, "fixtures", "flow.drawio"));
  await expect(page.getByLabel("Page content").locator("[data-drawio]")).toBeVisible();
  await page.getByRole("button", { name: "Publish" }).click();

  const diagram = page.getByTestId("page-content").getByTestId("diagram-viewer");
  await expect(diagram.locator("svg").first()).toBeVisible({ timeout: 30_000 });
  await expect(diagram).toContainText("API Gateway");
  await expect(page.getByRole("region", { name: "Attachments" })).toContainText("flow.drawio");

  // The embedded editor loads the stored XML over the postMessage protocol.
  await page.getByRole("link", { name: "Edit" }).click();
  await page.getByRole("button", { name: "Edit diagram" }).click();
  const dialog = page.getByRole("dialog", { name: "Edit flow.drawio" });
  await expect(dialog).toBeVisible();
  await expect(dialog.getByText("Loading editor…")).toBeHidden({ timeout: 45_000 });
  await expect(dialog.frameLocator("iframe").getByText("API Gateway").first()).toBeVisible({
    timeout: 30_000,
  });
  await dialog.getByRole("button", { name: "Close" }).click();
  await expect(dialog).toBeHidden();
});
