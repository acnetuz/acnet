export const PAGES = ["overview", "schools", "addresses", "transfers", "outbound", "domains", "users", "recipients"] as const;
export type PageName = (typeof PAGES)[number];
export type Route = { page: PageName; status: string | null };

export function parseRoute(hash: string): Route {
  const [path, query] = hash.replace(/^#\/?/, "").split("?");
  const page = PAGES.includes(path as PageName) ? (path as PageName) : "overview";
  return { page, status: new URLSearchParams(query).get("status") };
}
