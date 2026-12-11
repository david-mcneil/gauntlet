// Renders the video in build/video.html frame by frame with headless Chrome.
//
//   node build/render.cjs <clip-id>                     all frames → build/frames/<clip-id>/00000.jpg …
//   node build/render.cjs <clip-id> --preview 3,20.5    PNG stills → build/preview/<clip-id>/t-<sec>.png
//
// The clip's timeline comes from narration.json (lead, gaps, tail) and the
// narration lengths in audio/durations.json; it is written to
// build/timeline/<clip-id>.json for the audio mix (build/encode.py).
const fs = require('fs');
const path = require('path');

const HERE = __dirname;
const FPS = 30;
// The tools are in .tools/ beside this folder (see setup.sh). Chrome comes from the puppeteer package (npm install
// puts its headless shell in .tools/puppeteer); a puppeteer-core with its own headless shell in .tools/chrome is used
// instead when there is one. .tools/fonts/fonts.conf limits Chrome to the fonts the video was drawn with.
const TOOLS = path.join(HERE, '..', '.tools');
const LOCAL = path.join(TOOLS, 'chrome');
const useLocal = fs.existsSync(path.join(LOCAL, 'node_modules', 'puppeteer-core'));
const puppeteer = require(useLocal ? path.join(LOCAL, 'node_modules', 'puppeteer-core') : 'puppeteer');
const LAUNCH = {
  args: ['--no-sandbox', '--disable-dev-shm-usage', '--allow-file-access-from-files', '--font-render-hinting=none'],
  env: { ...process.env },
};
if (useLocal) LAUNCH.executablePath = path.join(LOCAL, 'browsers', 'chrome-headless-shell-linux64', 'chrome-headless-shell');
else LAUNCH.headless = 'shell';
if (fs.existsSync(path.join(LOCAL, 'root'))) LAUNCH.env.LD_LIBRARY_PATH = path.join(LOCAL, 'root', 'usr', 'lib', 'x86_64-linux-gnu');
if (fs.existsSync(path.join(TOOLS, 'fonts', 'fonts.conf'))) LAUNCH.env.FONTCONFIG_FILE = path.join(TOOLS, 'fonts', 'fonts.conf');
const id = process.argv[2];
const clip = JSON.parse(fs.readFileSync(path.join(HERE, 'narration.json'))).find((c) => c.id === id);
if (!clip) { console.error('unknown clip', id); process.exit(2); }
const { durations } = JSON.parse(fs.readFileSync(path.join(HERE, 'audio', 'durations.json')));
const words = JSON.parse(fs.readFileSync(path.join(HERE, 'audio', 'words.json')));

let tt = clip.lead;
const parts = [], W = [];
clip.parts.forEach((p, i) => {
  if (i) tt += p.gap ?? 1.0;
  const name = `${id}-${i}`;
  parts.push({ name, start: +tt.toFixed(3), dur: durations[name] });
  (words[name] || []).forEach(([w, s, e]) => W.push([w, +(tt + s).toFixed(3), +(tt + e).toFixed(3)]));
  tt += durations[name];
});
const CLIP = { id, parts, words: W, voEnd: +tt.toFixed(3), total: +(tt + clip.tail).toFixed(3) };
fs.mkdirSync(path.join(HERE, 'timeline'), { recursive: true });
fs.writeFileSync(path.join(HERE, 'timeline', `${id}.json`), JSON.stringify({ fps: FPS, ...CLIP }, null, 1));
console.log(id, 'total', CLIP.total, 's; voice', parts.map((p) => `${p.start}+${p.dur}`).join(', '));

(async () => {
  const i = process.argv.indexOf('--preview');
  const preview = i > 0 ? process.argv[i + 1].split(',').map(Number) : null;
  const browser = await puppeteer.launch(LAUNCH);
  const page = await browser.newPage();
  await page.setViewport({ width: 1920, height: 1080, deviceScaleFactor: 1 });
  const errs = [];
  page.on('pageerror', (e) => errs.push(e.message));
  page.on('requestfailed', (r) => errs.push('failed: ' + r.url()));
  await page.goto('file://' + path.join(HERE, 'video.html'), { waitUntil: 'load' });
  // load every font before the first frame, and stop if Inter isn't there: without its fonts Chrome can draw text
  // invisibly, with no error
  const fonts = await page.evaluate(async (c) => {
    window.CLIP = c;
    await Promise.all([...document.fonts].map((f) => f.load().catch(() => {})));
    await document.fonts.ready;
    return [...document.fonts].map((f) => `${f.family} ${f.weight}: ${f.status}`);
  }, CLIP);
  if (fonts.some((f) => !f.endsWith('loaded')) || !fonts.length) {
    console.error('fonts did not load (run ./setup.sh?):\n  ' + fonts.join('\n  '));
    process.exit(1);
  }
  const draw = async (t) => {
    await page.evaluate((t) => window.render(t), t);
    if (errs.length) throw new Error(errs.join('\n'));
  };
  try {
    if (preview) {
      const dir = path.join(HERE, 'preview', id);
      fs.mkdirSync(dir, { recursive: true });
      for (const t of preview) {
        await draw(t);
        await page.screenshot({ path: path.join(dir, `t-${t}.png`) });
      }
      console.log('previews in', dir);
    } else {
      const dir = path.join(HERE, 'frames', id);
      fs.rmSync(dir, { recursive: true, force: true });
      fs.mkdirSync(dir, { recursive: true });
      const n = Math.ceil(CLIP.total * FPS), t0 = Date.now();
      for (let f = 0; f < n; f++) {
        await draw(f / FPS);
        await page.screenshot({ path: path.join(dir, String(f).padStart(5, '0') + '.jpg'), type: 'jpeg', quality: 92 });
        if (f % 300 === 0) console.log(`frame ${f}/${n}  ${((Date.now() - t0) / 1000).toFixed(0)}s`);
      }
    }
  } catch (e) {
    console.error(e.message);
    process.exitCode = 1;
  }
  await browser.close();
})();
