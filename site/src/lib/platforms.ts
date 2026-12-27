import { providers } from "./config";

export interface PlatformLogo {
  id: string;
  title: string;
  src: string;
}

/** Logo files per identity provider; titles and enabled flags come from botconfig. */
const logoFiles: Record<string, string> = {
  kundalik: "/platforms/kundalik.ico",
  emis: "/platforms/emis.svg",
  hemis: "/platforms/hemis.svg",
};

export const platformLogos: PlatformLogo[] = Object.entries(logoFiles)
  .filter(([id]) => providers[id as keyof typeof providers]?.enabled)
  .map(([id, src]) => ({ id, src, title: providers[id as keyof typeof providers].title }));
