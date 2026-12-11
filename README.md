# LegalAI — Flask legal intake prototype

A fresh web interface for the existing LegalAI research concept. One case, two actions: chat for preliminary legal information or find matching solicitor practices in England and Wales. Single pretrained Groq GPT-OSS 20B; no model training, fine-tuning, RAG, ensemble or custom graph/search algorithm.

## Run locally (Python 3.10+)

1. Extract the ZIP and open the `LegalAI` folder in VS Code.
2. Create an environment: `python -m venv .venv`.
3. Activate it on Windows PowerShell: `.\.venv\Scripts\Activate.ps1` (or use `.venv\Scripts\python.exe` directly if activation is restricted). On macOS/Linux: `source .venv/bin/activate`.
4. `python -m pip install -r requirements.txt`
5. Copy `.env.example` to `.env` and replace `your_groq_api_key` with your key from https://console.groq.com/keys. Never commit or share the key.
6. `python app.py`
7. Open http://127.0.0.1:5000 in Chrome or Edge. Browser geolocation works on localhost or HTTPS; permission is requested only after clicking Use my location. If unavailable, use a postcode or town.

## Architecture

- `app.py`: Flask API, server-side in-memory case sessions, CSRF checks, validation, routes.
- `templates/index.html`, `static/style.css`, `static/app.js`: responsive interactive frontend; no external JavaScript dependencies.
- `legalai/documents.py`: PDF/TXT extraction (selectable text, up to 5 MB/20 pages/20,000 characters; no scanned PDF OCR).
- `legalai/classifier.py`: structured classification with GPT-OSS 20B (`openai/gpt-oss-20b`); allowed categories and clarification gate. Classification runs on choosing Find a solicitor; case can be reused for chat.
- `legalai/guidance.py`: case-aware chat with recent messages and fixed, limited source notes from official guidance. The model cannot browse legal sources; source IDs are validated against a fixed list. It may still hallucinate; not qualified legal advice.
- `legalai/solicitors.py`: read/filter the original supplied CSV, match exact directory work areas to the model category and exclude ineligible/out-of-jurisdiction snapshot records.
- `legalai/location.py`: user-initiated browser coordinates -> Postcodes.io nearby outward districts -> anchored regex on full practice postcodes. Manual postcode and offline exact-district/town fallback. Nearby results ordered by district proximity, then name, not individual firm distance or quality. No live geocoding of individual firms.
- `evaluation/`: fictional labelled starter cases and reproducible zero-shot vs few-shot benchmark.

## Location implementation

`POST /api/find` supports location coordinates with explicit consent, postcode district lookup via Postcodes.io, exact district offline, and town offline. Radius choices: 5, 10 and 25 km. For manual postcode lookup the reference point is the outward district centroid. The API returns at most 100 districts, and individual office locations may lie outside the stated district radius. Exact district matching uses anchored regular expressions, escaped values and full postcode pattern validation, avoiding e.g. CA1 matching CA10. Work area matching is exact by parsed label, including a label containing an internal comma. No raw coordinates are retained by the app after the request. The external geocoder receives coordinates or postcode district, not the legal case. The Groq API receives the case/chat, not the device coordinates. Use fictitious/anonymised data; this is not production software.

## Data and ethical limitations

The supplied CSV is included unchanged. It contains 25,089 records, not 25,089 verified active solicitors. Conservative eligibility filters include England/Wales, `YES` authorisation status, `FIRMSRA` organisation and recognised authorisation types. These are snapshot-based assumptions, not independently confirmed current regulatory status. The CSV date, provenance and reuse rights are not established here; verify them before public distribution. Results are matching practices, not endorsements or individual solicitors. Check the SRA register before engaging anyone. The app has no legal decision authority. Notes cover selected common procedures, not a comprehensive law corpus; do not use to calculate legal deadlines. The local server holds session content in memory; New case clears it, inactive sessions are pruned on later requests after an hour; restart clears all cases. No production authentication, database encryption, audit system or deployment hardening. Do not expose the local development server publicly.

## Tests

`python -m pip install pytest`

`python -m pytest -q`

At packaging: 25 offline tests passed, Flask route test module skipped because Flask was unavailable and installation could not complete in the build environment. Python compilation and JavaScript syntax checks passed. Flask tests use mocked LLM responses; install dependencies and run them locally. Live Groq, live Postcodes.io and interactive browser flows have not been verified. Test these before submitting the ICA; do not report unmeasured accuracy.

## ICA evaluation

Run `python -m evaluation.run` after installing dependencies and setting your API key. It makes 72 live model requests (36 scenarios x 2 strategies); API costs/rate limits apply. It writes `evaluation/results.csv` and `evaluation/results_summary.json`. The script measures accuracy including failures, macro F1, confusion counts, API errors, abstention, referral coverage, accepted-case accuracy and latency. These are illustrative author-labelled cases, not expert-validated or a representative real-world dataset. Before final evaluation, independently review labels, add harder multi-issue and Welsh-jurisdiction cases and separate prompt examples from held-out cases. Do not tune on the test set. Repeat experiments if stochasticity matters. For guidance, separately evaluate factual support against official sources, unsupported claims, useful next steps, and context retention with a human rubric. For referral, check matching work-area precision, district filtering, declined permission, empty results and API failures. Document risks, limitations and your own learning. No performance results are fabricated.

Suggested report structure: problem and scope; technical background; methodology and architecture; implementation; experimental design and results; ethical and practical limitations; reflection. Distinction is determined by your university rubric, not the application appearance alone.

## References

- Groq structured outputs: https://console.groq.com/docs/structured-outputs
- Postcodes.io reverse outcode geocoding: https://postcodes.io/docs/outcode/reverse-geocode/
- Postcodes.io nearest outcodes: https://postcodes.io/docs/outcode/nearest/
- GOV.UK legal adviser: https://www.gov.uk/find-legal-advice/find-legal-adviser
- SRA register: https://www.sra.org.uk/consumers/register/
- Additional official reference notes are listed in `legalai/guidance.py`.
