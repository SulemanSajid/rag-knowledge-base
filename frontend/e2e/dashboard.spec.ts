import { expect, test } from "@playwright/test";
test("uploads, asks, refuses, and deletes through the complete UI", async ({
  page,
}) => {
  test.setTimeout(120_000);
  await page.goto("/");

  page.on("dialog", (dialog) => dialog.accept());
  const existingFixtureRows = page
    .getByRole("listitem")
    .filter({ hasText: "e2e_fixture.txt" });
  while ((await existingFixtureRows.count()) > 0) {
    await existingFixtureRows
      .first()
      .getByRole("button", { name: "Delete" })
      .click();
  }

  const upload = page.locator('input[type="file"]');
  await upload.setInputFiles(
    {
      name: "e2e_fixture.txt",
      mimeType: "text/plain",
      buffer: Buffer.from(
        "FAQ fixture\n\nPhone support is available Monday to Friday, 8:00 AM to 6:00 PM Eastern.\nEmail support is available around the clock for general questions.",
      ),
    },
  );
  await page.getByRole("button", { name: "Upload and index" }).click();
  await expect(page.getByText("e2e_fixture.txt").first()).toBeVisible();

  await page
    .getByLabel("Your question")
    .fill("When is phone support available?");
  await page.getByRole("button", { name: "Ask question" }).click();
  await expect(page.getByText("Grounded response")).toBeVisible({
    timeout: 45_000,
  });

  await page
    .getByLabel("Your question")
    .fill("What is the CEO salary?");
  await page.getByRole("button", { name: "Ask question" }).click();
  await expect(
    page.getByText("I could not find this in the provided documents."),
  ).toBeVisible({ timeout: 45_000 });

  const fixtureRow = page
    .getByRole("listitem")
    .filter({ hasText: "e2e_fixture.txt" })
    .filter({ hasText: "ready" });
  await fixtureRow.getByRole("button", { name: "Delete" }).click();
  await expect(fixtureRow).not.toBeVisible();
});
