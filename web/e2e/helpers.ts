import { expect, type Page } from "@playwright/test";
import { E2E_USER } from "../playwright.config";

export async function login(page: Page): Promise<void> {
  await page.goto("/login");
  await page.getByLabel("Email").fill(E2E_USER.email);
  await page.getByLabel("Password").fill(E2E_USER.password);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByRole("heading", { name: "Spaces" })).toBeVisible();
}

export function uniqueKey(prefix: string): string {
  return `${prefix}${String(Date.now()).slice(-7)}`;
}

/** Create a space through the API (cookie session + CSRF header) and return its key. */
export async function createSpaceViaApi(page: Page, prefix: string): Promise<string> {
  const key = uniqueKey(prefix);
  const response = await page.request.post("/api/v1/spaces", {
    data: { key, name: `Space ${key}`, description: "" },
    headers: { "X-Requested-With": "wiki" },
  });
  expect(response.ok()).toBeTruthy();
  return key;
}

export const editor = (page: Page) => page.getByLabel("Page content");
