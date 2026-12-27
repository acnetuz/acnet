// Renders the acnet.uz brand assets from brand/src/*.html with headless Chromium.
// The logo is site/public/brand/icon.svg; brand strings and colours come from config/botconfig.json.
// Usage: node brand/build.mjs [site|webapp|backend|misc ...]   (default: all targets)
// Browser: $CHROME, or the Playwright headless shell (`bunx playwright install chromium`).
import { readFileSync, writeFileSync, mkdirSync, mkdtempSync, readdirSync, existsSync, copyFileSync, rmSync } from 'node:fs';
import { execFileSync } from 'node:child_process';
import { dirname, join, resolve } from 'node:path';
import { homedir, tmpdir } from 'node:os';
import { fileURLToPath, pathToFileURL } from 'node:url';

const BRAND = dirname(fileURLToPath(import.meta.url));
const ROOT = resolve(BRAND, '..');
const { brand, bot } = JSON.parse(readFileSync(join(ROOT, 'config/botconfig.json'), 'utf8'));
const C = brand.colors;
const LOGO = readFileSync(join(ROOT, 'site/public/brand/icon.svg'), 'utf8');
const only = process.argv.slice(2);

function findBrowser() {
  if (process.env.CHROME) return process.env.CHROME;
  for (const cache of [join(homedir(), 'Library/Caches/ms-playwright'), join(homedir(), '.cache/ms-playwright')]) {
    if (!existsSync(cache)) continue;
    const builds = readdirSync(cache).filter((d) => d.startsWith('chromium_headless_shell-')).sort().reverse();
    for (const build of builds) {
      for (const dir of readdirSync(join(cache, build))) {
        const bin = join(cache, build, dir, 'chrome-headless-shell');
        if (existsSync(bin)) return bin;
      }
    }
  }
  throw new Error('No headless Chromium found: set CHROME or run `bunx playwright install chromium`.');
}
const browser = findBrowser();

// The logo is 913x406; a square icon keeps it centred on white.
const [, LOGO_W, LOGO_H] = LOGO.match(/viewBox="0 0 (\d+) (\d+)"/).map(Number);
const logoBody = LOGO.slice(LOGO.indexOf('>') + 1, LOGO.lastIndexOf('</svg>'));
const squareSvg = (radius) =>
  `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 960 960" fill="none">\n` +
  `<rect width="960" height="960" rx="${radius}" fill="white"/>\n` +
  `<g transform="translate(${(960 - LOGO_W) / 2} ${(960 - LOGO_H) / 2})">${logoBody}</g>\n</svg>\n`;

const tmp = mkdtempSync(join(tmpdir(), 'acnet-brand-'));
const dataUrl = (type, data) => `data:${type};base64,${Buffer.from(data).toString('base64')}`;
const fontFace = [400, 600, 700]
  .map((w) => `@font-face{font-family:'${brand.fonts.body}';font-weight:${w};src:url(${pathToFileURL(join(BRAND, 'fonts', `inter-latin-${w}-normal.woff2`))}) format('woff2');}`)
  .join('\n');

const base = {
  NAME: brand.name,
  SHORT_UZ: bot.short_description.uz,
  SHORT_EN: bot.short_description.en,
  BODY_FONT: brand.fonts.body,
  PRIMARY: C.primary,
  SURFACE: C.surface,
  ACCENT: C.accent,
  BG: C.bg,
  INK: C.ink,
  MUTED: C.muted,
  FONT_FACE: fontFace,
  LOGO: dataUrl('image/svg+xml', LOGO),
};

function fill(template, vars) {
  return template.replace(/\{\{([A-Z_]+)\}\}/g, (_, key) => {
    if (!(key in vars)) throw new Error(`unfilled placeholder: ${key}`);
    return vars[key];
  });
}

function render(template, width, height, vars = {}) {
  const html = join(tmp, `${template}.html`);
  const png = join(tmp, `${template}-${width}x${height}.png`);
  writeFileSync(html, fill(readFileSync(join(BRAND, 'src', `${template}.html`), 'utf8'), { ...base, ...vars }));
  execFileSync(browser, [
    '--headless', '--hide-scrollbars', '--force-device-scale-factor=1', '--default-background-color=00000000',
    '--allow-file-access-from-files', '--virtual-time-budget=2000',
    `--window-size=${width},${height}`, `--screenshot=${png}`, pathToFileURL(html).href,
  ], { stdio: 'ignore', timeout: 60000 });
  return png;
}

const icon = (size, radius = 0) =>
  render('icon', size, size, { SIZE: String(size), ICON: dataUrl('image/svg+xml', squareSvg(radius)) });

const wanted = (dest) => !only.length || only.includes(dest.split('/')[0]);

function place(src, dests) {
  for (const dest of dests.filter(wanted)) {
    const abs = join(ROOT, dest);
    mkdirSync(dirname(abs), { recursive: true });
    copyFileSync(src, abs);
    console.log('wrote', dest);
  }
}

function write(content, dests) {
  for (const dest of dests.filter(wanted)) {
    writeFileSync(join(ROOT, dest), content);
    console.log('wrote', dest);
  }
}

const web = (name) => [`site/public/brand/${name}`, `webapp/public/brand/${name}`];

write(LOGO, web('icon.svg'));
write(squareSvg(180), web('favicon.svg'));
place(icon(32, 180), web('favicon-32.png'));
place(icon(180), web('apple-touch-icon.png'));
place(icon(512), [...web('icon.png'), ...web('icon-512.png')]);
// Telegram crops the profile photo to a circle; the logo's ellipse fits inside it.
place(icon(640), ['backend/assets/bot-photo.png']);
place(render('banner', 1280, 400), ['misc/images/banner.png', 'site/public/brand/banner.png']);
place(render('og', 1200, 630), ['site/public/brand/og.png']);

rmSync(tmp, { recursive: true, force: true });
