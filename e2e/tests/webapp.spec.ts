import { expect, test } from "@playwright/test";
import { expectNoHorizontalOverflow } from "./support";
import { WEBAPP_URL } from "./urls";
import botconfig from "../../config/botconfig.json" with { type: "json" };
import uz from "../../webapp/src/i18n/uz.json" with { type: "json" };

// The mock user is created with botconfig default_language (uz); its strings label the screens.
const t = uz as Record<string, string>;
const rootDomain = botconfig.brand.root_domain.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");

test.describe("webapp mock", () => {
  test("mailboxes: new button label stays on one line", async ({ page }) => {
    await page.goto(`${WEBAPP_URL}/?mock=active#/`);
    await expect(page.getByRole("heading", { level: 1, name: t["mailboxes.title"] })).toBeVisible();
    const address = page.getByText(new RegExp(`@\\S*${rootDomain}`)).first();
    const button = page.getByRole("button", { name: t["mailboxes.new"] });
    await expect(address).toBeVisible();
    await expect(button).toBeVisible();

    const buttonBox = await button.boundingBox();
    if (!buttonBox) throw new Error("new button has no bounding box");
    expect(buttonBox.height).toBeLessThan(48);

    await expectNoHorizontalOverflow(page);
    await expect(page).toHaveScreenshot("webapp-mailboxes.png", { maxDiffPixelRatio: 0.02, animations: "disabled" });
  });

  test("onboarding: provider choice shows the matching fields", async ({ page }) => {
    await page.goto(`${WEBAPP_URL}/?mock=unverified#/`);
    await expect(page.getByRole("heading", { level: 1, name: t["onboarding.title"] })).toBeVisible();
    await page.getByRole("radio", { name: /^HEMIS/ }).check();
    await page.getByLabel(t["onboarding.hemisUniversity"]).fill("tuit");
    await expect(page.getByText("student.tuit.uz")).toBeVisible();
    await expect(page.getByLabel(t["onboarding.login.hemis"])).toBeVisible();
    await expectNoHorizontalOverflow(page);
  });

  test("bottom tabs open their screens", async ({ page }) => {
    await page.goto(`${WEBAPP_URL}/?mock=active#/`);
    const tabs = [
      { label: t["nav.compose"], heading: t["compose.title"], name: "compose" },
      { label: t["nav.transfers"], heading: t["transfers.title"], name: "transfers" },
      { label: t["nav.profile"], heading: t["profile.title"], name: "profile" },
    ];
    for (const tab of tabs) {
      await page.getByRole("link", { name: tab.label }).click();
      await expect(page.getByRole("heading", { level: 1, name: tab.heading })).toBeVisible();
      // The mock answers after a delay; a baseline of the loading state would compare nothing.
      if (tab.name === "compose") await expect(page.getByLabel(t["compose.from"])).toHaveValue(/.+/);
      if (tab.name === "transfers") await expect(page.getByText(new RegExp(`@\\S*${rootDomain}`)).first()).toBeVisible();
      if (tab.name === "profile") await expect(page.getByText(t["common.loading"])).toHaveCount(0);
      await expectNoHorizontalOverflow(page);
      await expect(page).toHaveScreenshot(`webapp-${tab.name}.png`, { maxDiffPixelRatio: 0.02, animations: "disabled" });
    }
  });
});
