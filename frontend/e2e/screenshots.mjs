// Capture full-page screenshots of app routes in Microsoft Edge (via Playwright).
// Needs the backend on :8000 and `npm run dev` on :5173.
// Usage: node e2e/screenshots.mjs <output-dir> <name>=<route> [<name>=<route> ...]
//   e.g. node e2e/screenshots.mjs ../docs/screenshots dashboard=/ analytics=/analytics
import path from 'node:path'
import { chromium } from 'playwright'

const [outDir, ...pairs] = process.argv.slice(2)
const browser = await chromium.launch({ channel: 'msedge' })
const page = await browser.newPage({ viewport: { width: 1440, height: 900 } })
try {
  for (const pair of pairs) {
    const [name, route] = pair.split('=')
    await page.goto(`http://localhost:5173${route}`)
    await page.waitForLoadState('networkidle')
    await page.waitForTimeout(500) // let charts finish layout
    const file = path.join(outDir, `${name}.png`)
    await page.screenshot({ path: file, fullPage: !route.includes('/review') })
    console.log(`saved ${file}`)
  }
} finally {
  await browser.close()
}
