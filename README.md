# DocuFlow

DocuFlow reads invoices for you. You upload a PDF or a photo of an invoice, and it pulls out the supplier, dates, line items, tax and totals, checks that the maths adds up, and shows you exactly where on the page each value came from. You fix anything that looks wrong, approve it, and export the result as JSON or CSV.

It runs entirely on your own computer. Nothing leaves your machine unless you choose to switch on the optional Gemini provider.

![Review screen](docs/screenshots/review.png)

## What it does

- **Upload safely.** Only PDF, PNG and JPG files up to 10 MB are accepted, and duplicates are detected.
- **Reads the document.** It uses the PDF's own text when there is some, and OCR for scans and photos.
- **Extracts the fields.** By default it uses built-in rules that work offline. You can also use a local LLM through Ollama, or Gemini if you're fine with sending text to Google.
- **Shows its evidence.** Every value is linked to the text it came from on the page. If a value can't be found in the document, it gets flagged instead of trusted.
- **Checks the numbers.** Line totals, subtotal, tax and grand total are all checked, along with the dates. Problems are flagged, never silently "fixed".
- **Lets you review.** You can edit fields and line items, then approve or reject. Your corrections are kept separately, so the original extraction is never lost.
- **Exports.** You get JSON per invoice, or a CSV of all or only approved invoices.

| Dashboard | Upload |
|---|---|
| ![Dashboard](docs/screenshots/dashboard.png) | ![Upload](docs/screenshots/upload.png) |
| **Documents** | **Analytics** |
| ![Documents](docs/screenshots/documents.png) | ![Analytics](docs/screenshots/analytics.png) |

## Running it locally

You'll need Python 3.12 and Node.js. You don't need Docker, a GPU or any API keys.

```powershell
# Backend
cd backend
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
copy .env.example .env        # optional, every setting has a default
.venv\Scripts\python -m uvicorn app.main:app --reload

# Frontend (in a second terminal)
cd frontend
npm ci
npm run dev
```

Then open http://localhost:5173 and try the three invoices in `samples/`. The API docs are at http://127.0.0.1:8000/docs.

## Using a local LLM (optional)

Install [Ollama](https://ollama.com/download), run `ollama pull llama3.2:3b`, then pick "Ollama" on the Settings page. It's private and free, but slow on a normal laptop CPU: expect a minute or more per invoice.

## Benchmark

The `benchmark/` folder generates 30 synthetic invoices with known answers and scores the extractor against them. These include different layouts, currencies, date formats and scanned copies.

```powershell
backend\.venv\Scripts\python benchmark\generate_invoices.py
backend\.venv\Scripts\python benchmark\run_benchmark.py --provider fixture
```

With the built-in rules, it gets 93.3% of fields exactly right, every amount correct, and a line-item F1 of 98.1%. The rules and the test invoices were written in the same project, though, so treat this as a regression check rather than real-world accuracy.

## Tests

```powershell
cd backend;  .venv\Scripts\python -m pytest
cd frontend; npm test
```

## Built with

FastAPI, SQLAlchemy, PyMuPDF, pdfplumber and RapidOCR on the backend, and React, Vite and TypeScript on the frontend.
