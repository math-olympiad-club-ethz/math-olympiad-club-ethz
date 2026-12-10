// The site's pictures of the club's seal that cannot be an .svg: what a browser tab, a phone's home screen and a link
// preview show.  They are made from the seal's drawings, site/static/images/seal-small.svg and seal-light.svg, the only
// files to change when the seal changes (the header shows seal-light.svg and seal-dark.svg as they are).
//
//     node tools/seal_images.mjs        (from website-code/, after `npm ci`: Chromium draws them, through Playwright)
//
//   favicon.png, favicon_dark.png    64 px, see-through: the small seal for a light and for a dark tab bar
//   apple-touch-icon.png             180 px, the small seal on the pages' paper (a phone puts black under a see-through icon)
//   club_logo_preview_600.png        600 px, the whole seal on the pages' paper: the picture of a link to the site
//
// After a run, raise the ?v= of the icons in templates/base.html: browsers keep an icon for a long time.
import { readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { chromium } from 'playwright';

const IMAGES = join(dirname(fileURLToPath(import.meta.url)), '..', 'site', 'static', 'images');
const PAPER = '#f4f1e8';                 // the pages' --bg in the light theme (css/site.css)
const NAVY = '#06325d';                  // the sigma of the drawings; white in the dark tab icon, as in seal-dark.svg
const drawing = name => readFileSync(join(IMAGES, name), 'utf8');
const small = drawing('seal-small.svg'), whole = drawing('seal-light.svg');
if (!small.includes(`fill="${NAVY}"`)) throw new Error(`seal-small.svg has no fill="${NAVY}": the dark icon is made by turning it white`);

// share: how much of the picture's width the seal takes
const PICTURES = [
  { file: 'favicon.png', size: 64, seal: small, share: 1 },
  { file: 'favicon_dark.png', size: 64, seal: small.replaceAll(`fill="${NAVY}"`, 'fill="#fff"'), share: 1 },
  { file: 'apple-touch-icon.png', size: 180, seal: small, share: 0.76, ground: PAPER },
  { file: 'club_logo_preview_600.png', size: 600, seal: whole, share: 0.64, ground: PAPER },
];

const browser = await chromium.launch();
try {
  const page = await browser.newPage({ viewport: { width: 600, height: 600 }, deviceScaleFactor: 1 });
  for (const p of PICTURES) {
    const width = Math.round(p.size * p.share), at = (p.size - width) / 2;
    await page.setContent(`<body style="margin:0;background:${p.ground || 'transparent'}"><img alt="" src="data:image/svg+xml;charset=utf-8,${encodeURIComponent(p.seal)}" `
      + `style="position:absolute;left:${at}px;top:${at}px;width:${width}px;height:${width}px">`);
    await page.waitForFunction(() => document.images[0].complete && document.images[0].naturalWidth > 0);
    await page.screenshot({ path: join(IMAGES, p.file), clip: { x: 0, y: 0, width: p.size, height: p.size }, omitBackground: !p.ground });
    console.log(`${p.file}: ${p.size} px, the seal ${width} px wide${p.ground ? ` on ${p.ground}` : ', see-through'}`);
  }
} finally {
  await browser.close();
}
