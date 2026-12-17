// End-to-end check in a real browser (Microsoft Edge via Playwright).
// Needs the backend on :8000 and `npm run dev` on :5173.
// Usage: node e2e/review-flow.mjs <invoice-with-wrong-total.pdf> <output-dir>
// Flow: upload -> wait for processing -> open review -> fix total -> warning clears -> approve -> download JSON.
import { readFileSync } from 'node:fs'
import path from 'node:path'
import { chromium } from 'playwright'

const [pdf, outDir] = process.argv.slice(2)
const BASE = 'http://localhost:5173'
const step = (msg) => console.log(`- ${msg}`)

const browser = await chromium.launch({ channel: 'msedge' })
const page = await browser.newPage({ viewport: { width: 1440, height: 900 }, acceptDownloads: true })
try {
  await page.goto(`${BASE}/upload`)
  await page.getByTestId('file-input').setInputFiles(pdf)
  await page.getByText(/Finished at validated/i).waitFor({ timeout: 60_000 })
  step('upload processed to VALIDATED')

  await page.goto(`${BASE}/documents`)
  await page.getByRole('link', { name: path.basename(pdf) }).first().click()
  const total = page.getByLabel('Amounts Total')
  await total.waitFor()
  const chip = page.getByTestId('field-total_amount').getByRole('status')
  await chip.waitFor()
  step(`warning shown: "${(await chip.innerText()).trim()}"`)
  await page.screenshot({ path: path.join(outDir, 'review-before.png') })

  await total.fill('1180.00')
  await page.getByRole('button', { name: 'Save changes' }).click()
  await chip.waitFor({ state: 'detached', timeout: 15_000 })
  step('after saving 1180.00 the warning is gone')
  await page.getByText('VALID', { exact: true }).first().waitFor()

  await page.getByRole('button', { name: 'Approve' }).click()
  await page.getByText('APPROVED', { exact: true }).waitFor()
  step('approved')
  await page.screenshot({ path: path.join(outDir, 'review-after.png') })

  const [download] = await Promise.all([page.waitForEvent('download'), page.getByRole('link', { name: 'JSON' }).click()])
  const file = path.join(outDir, download.suggestedFilename())
  await download.saveAs(file)
  const data = JSON.parse(readFileSync(file, 'utf8'))
  if (data.fields.total_amount !== '1180' || data.review_status !== 'APPROVED') {
    throw new Error(`unexpected export: total=${data.fields.total_amount} review=${data.review_status}`)
  }
  step(`downloaded ${download.suggestedFilename()}: total ${data.fields.total_amount}, ${data.review_status}, ${data.validation_status}`)
  console.log('E2E PASSED')
} catch (err) {
  await page.screenshot({ path: path.join(outDir, 'e2e-failure.png') }).catch(() => {})
  console.error('E2E FAILED:', err.message)
  process.exitCode = 1
} finally {
  await browser.close()
}
