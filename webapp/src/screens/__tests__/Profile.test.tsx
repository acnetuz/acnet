// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "@/api/client";
import type { Me } from "@/api/types";
import Profile from "../Profile";
import { config, makeApi, t, type MockApi } from "./fixtures";

afterEach(cleanup);

const me: Me = {
  id: "u1",
  telegram_id: 42,
  locale: "en",
  verified: true,
  provider: "kundalik",
  original_name: { first: "Aziz", last: "Karimov" },
  display_name: { first: "Aziz", last: "Karimov" },
  institution: { id: "i1", name: "200-maktab", provider: "kundalik", status: "active", domain: "200maktab.acnet.uz" },
};

function renderScreen(api: MockApi, onMeChange = vi.fn()) {
  render(<Profile api={api} t={t} config={config} me={me} onMeChange={onMeChange} />);
  return { onMeChange };
}

describe("Profile screen", () => {
  it("keeps the original name read-only", () => {
    renderScreen(makeApi());

    expect(screen.getByText("Aziz Karimov", { selector: "[data-original-name]" })).toBeTruthy();
    expect(screen.queryByLabelText(t("profile.originalName"))).toBeNull();
  });

  it("sends a changed display name and tells the user it awaits approval", async () => {
    const api = makeApi();
    const changed: Me = { ...me, display_name: { first: "Aziz", last: "Qarimov" } };
    api.patchMe.mockResolvedValue(changed);
    const { onMeChange } = renderScreen(api);

    fireEvent.change(screen.getByLabelText(t("profile.lastName")), { target: { value: "Qarimov" } });
    fireEvent.click(screen.getByRole("button", { name: t("profile.saveDisplayName") }));

    await waitFor(() => expect(onMeChange).toHaveBeenCalledWith(changed));
    expect(api.patchMe).toHaveBeenCalledWith({ display_name: { first: "Aziz", last: "Qarimov" } });
    expect(await screen.findByText(t("profile.pendingApproval"))).toBeTruthy();
  });

  it("changes the language through the API", async () => {
    const api = makeApi();
    const updated: Me = { ...me, locale: "ru" };
    api.patchMe.mockResolvedValue(updated);
    const { onMeChange } = renderScreen(api);

    fireEvent.change(screen.getByLabelText(t("profile.language")), { target: { value: "ru" } });

    await waitFor(() => expect(onMeChange).toHaveBeenCalledWith(updated));
    expect(api.patchMe).toHaveBeenCalledWith({ locale: "ru" });
  });

  it("offers the institution, sent and domains screens", () => {
    renderScreen(makeApi());

    expect(screen.getByRole("link", { name: t("institution.title") }).getAttribute("href")).toBe("#/institution");
    expect(screen.getByRole("link", { name: t("nav.outbound") }).getAttribute("href")).toBe("#/outbox");
    expect(screen.getByRole("link", { name: t("nav.domains") }).getAttribute("href")).toBe("#/domains");
  });
});

describe("Profile forwarding", () => {
  it("adds an address and confirms it with the emailed code", async () => {
    const api = makeApi();
    api.setForwarding.mockResolvedValue({ email: "a@example.com", status: "pending" });
    api.verifyForwarding.mockRejectedValueOnce(new ApiError(422, "invalid_code", "bad"));
    api.verifyForwarding.mockResolvedValue({ email: "a@example.com", status: "verified" });
    renderScreen(api);

    fireEvent.change(await screen.findByLabelText(t("forwarding.email")), { target: { value: "a@example.com" } });
    fireEvent.click(screen.getByRole("button", { name: t("forwarding.send") }));
    const code = await screen.findByLabelText(t("forwarding.code"));
    expect((screen.getByRole("button", { name: t("forwarding.resendIn", { seconds: 60 }) }) as HTMLButtonElement).disabled).toBe(true);

    fireEvent.change(code, { target: { value: "000000" } });
    fireEvent.click(screen.getByRole("button", { name: t("forwarding.confirm") }));
    expect(await screen.findByText(t("forwarding.errors.invalid_code"))).toBeTruthy();

    fireEvent.change(code, { target: { value: "123456" } });
    fireEvent.click(screen.getByRole("button", { name: t("forwarding.confirm") }));
    expect(await screen.findByText(t("forwarding.status.verified"))).toBeTruthy();
    expect(api.verifyForwarding).toHaveBeenLastCalledWith("123456");
  });
});
