import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ReviewFlow } from "../pages/ReviewPage";
import type { PublicLink } from "../lib/types";

const LINK: PublicLink = {
  business_name: "Sharma Store", category: "Grocery", location_name: "Main", address: "MG Road",
  brand_color: "#0f766e", welcome_message: "", logo_url: null,
  google_review_url: "https://g.page/r/sharma/review", default_language: "en", default_tone: "natural",
};

function setup(link = LINK) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  render(<QueryClientProvider client={qc}><ReviewFlow slug="abc12345" link={link} /></QueryClientProvider>);
  return userEvent.setup();
}

const json = (body: unknown, status = 200) => Promise.resolve(new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } }));
let fetchMock: ReturnType<typeof vi.fn>;
const bodyOf = (url: string) => JSON.parse(fetchMock.mock.calls.find(([u]) => u === url)![1].body);

beforeEach(() => {
  fetchMock = vi.fn((url: string) => {
    if (url.endsWith("/suggestions")) return json({ suggestions: ["Friendly staff.", "The staff were friendly and quick.", "Great visit."] });
    if (url.endsWith("/reviews")) return json({ customer_label: "Customer 7" }, 201);
    return json({}, 204);
  });
  vi.stubGlobal("fetch", fetchMock);
});
afterEach(() => vi.unstubAllGlobals());

describe("happy customer (4-5 stars)", () => {
  it("ticks what they liked, picks a suggestion, then copies it and goes to Google", async () => {
    const user = setup();
    await user.click(screen.getByLabelText(/^5 –/));
    await user.click(screen.getByRole("button", { name: "Friendly staff" }));
    await user.click(screen.getByRole("button", { name: "Quick service" }));
    await user.click(screen.getByRole("button", { name: /show review options/i }));

    await user.click(await screen.findByRole("radio", { name: "The staff were friendly and quick." }));
    expect(screen.getByLabelText("Your review")).toHaveValue("The staff were friendly and quick.");
    expect(bodyOf("/api/v1/public/links/abc12345/suggestions")).toEqual({ rating: 5, liked: ["staff", "speed"], text: "", language: "en" });

    const google = screen.getByRole("link", { name: /copy & post on google/i });
    expect(google).toHaveAttribute("href", LINK.google_review_url);
    await user.click(google);
    await waitFor(async () => expect(await navigator.clipboard.readText()).toBe("The staff were friendly and quick."));
    await waitFor(() => expect(bodyOf("/api/v1/public/links/abc12345/reviews")).toEqual(
      { rating: 5, text: "The staff were friendly and quick.", chips: ["staff", "speed"] }));
  });

  it("can write their own review without suggestions", async () => {
    const user = setup();
    await user.click(screen.getByLabelText(/^4 –/));
    await user.click(screen.getByRole("button", { name: /write my own/i }));
    await user.type(screen.getByLabelText("Your review"), "Nice shop");
    expect(screen.getByRole("link", { name: /copy & post on google/i })).toBeInTheDocument();
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("can ask AI to turn what they wrote into review options", async () => {
    const user = setup();
    await user.click(screen.getByLabelText(/^5 –/));
    await user.click(screen.getByRole("button", { name: "Friendly staff" }));
    await user.click(screen.getByRole("button", { name: /write my own/i }));
    await user.type(screen.getByLabelText("Your review"), "staff v nice, quick billing");
    await user.click(screen.getByRole("button", { name: /get ai suggestions/i }));
    await user.click(await screen.findByRole("radio", { name: "Great visit." }));
    expect(bodyOf("/api/v1/public/links/abc12345/suggestions"))
      .toEqual({ rating: 5, liked: ["staff"], text: "staff v nice, quick billing", language: "en" });
    expect(screen.getByLabelText("Your review")).toHaveValue("Great visit.");
    expect(screen.queryByRole("button", { name: /get ai suggestions/i })).not.toBeInTheDocument();
  });
});

describe("unhappy customer (1-3 stars)", () => {
  it("ticks problems and sends them to the owner, with no Google button", async () => {
    const user = setup();
    await user.click(screen.getByLabelText(/^2 –/));
    expect(screen.queryByRole("link", { name: /copy & post on google/i })).not.toBeInTheDocument();
    const send = screen.getByRole("button", { name: /send to the owner/i });
    expect(send).toBeDisabled();
    await user.click(screen.getByRole("button", { name: "Billing" }));
    await user.click(screen.getByRole("button", { name: "Staff" }));
    await user.click(send);
    expect(await screen.findByText(/the owner will see this \(Customer 7\)/i)).toBeInTheDocument();
    expect(bodyOf("/api/v1/public/links/abc12345/reviews")).toEqual({ rating: 2, text: "", chips: ["billing", "staff"] });
  });

  it("switching to a happy rating resets the chips", async () => {
    const user = setup();
    await user.click(screen.getByLabelText(/^1 –/));
    await user.click(screen.getByRole("button", { name: "Billing" }));
    await user.click(screen.getByLabelText(/^5 –/));
    expect(screen.getByRole("button", { name: "Friendly staff" })).toHaveAttribute("aria-pressed", "false");
  });
});

it("switches language", async () => {
  const user = setup();
  await user.click(within(screen.getByRole("radiogroup", { name: "Language" })).getByRole("radio", { name: "हिन्दी" }));
  expect(screen.getByText("Sharma Store पर आपका अनुभव कैसा रहा?")).toBeInTheDocument();
  await user.click(screen.getByLabelText(/^2 –/));
  expect(screen.getByRole("button", { name: "बिलिंग" })).toBeInTheDocument();
});
