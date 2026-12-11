// npm install puts puppeteer's browser in .tools/puppeteer, with the other build tools. build/render.cjs uses only
// the headless shell, so the full Chrome isn't downloaded.
const path = require('path');
module.exports = {
  cacheDirectory: path.join(__dirname, '.tools', 'puppeteer'),
  chrome: { skipDownload: true },
  'chrome-headless-shell': { skipDownload: false },
};
