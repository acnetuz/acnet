import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

const botconfig = JSON.parse(readFileSync(new URL("../config/botconfig.json", import.meta.url), "utf8"));
const { brand } = botconfig;
const src = fileURLToPath(new URL("./src", import.meta.url));

// Brand colours and name come from botconfig at build time, so the shell paints correctly before any request.
const brandVars = Object.entries(brand.colors)
  .map(([key, value]) => `--c-${key}:${value}`)
  .join(";");

export default defineConfig({
  plugins: [
    react(),
    tailwindcss(),
    {
      name: "brand",
      transformIndexHtml: (html) => ({
        html: html.replace(/<title>.*<\/title>/, `<title>${brand.name} admin</title>`),
        tags: [{ tag: "style", children: `:root{${brandVars}}`, injectTo: "head" }],
      }),
    },
  ],
  define: {
    __BRAND_NAME__: JSON.stringify(brand.name),
    __ROOT_DOMAIN__: JSON.stringify(brand.root_domain),
    __BOT_USERNAME__: JSON.stringify(brand.bot_username),
    __BOT_URL__: JSON.stringify(`https://t.me/${brand.bot_username}`),
  },
  resolve: { alias: [{ find: /^@\/(.*)$/, replacement: `${src}/$1` }] },
  server: {
    port: 3001,
    proxy: { "/api": process.env.ADMIN_API_PROXY ?? "http://127.0.0.1:8000" },
  },
});
