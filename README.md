# Claim Denial Checker
Live @ https://claim-denial-checker.onrender.com/

<img width="1209" height="787" alt="Screenshot 2026-12-26 at 3 50 37 AM" src="https://github.com/user-attachments/assets/4821586b-e450-4e2b-b3fd-9cd42a07a281" />
<img width="1093" height="521" alt="Screenshot 2026-12-26 at 3 50 48 AM" src="https://github.com/user-attachments/assets/3c18a37f-7a0f-4062-b3cb-122005a44645" />


Four agents check a medical claim before a clinic sends it. A billing worker decides.

1. **Claim Reader**: loads the claim.
2. **Rule Finder**: finds the coverage rules for each line. No rule found means it says so; it never guesses.
3. **Insurer Critic**: acts like the insurer and tries to reject the claim.
4. **Fix Writer**: suggests a fix that cites the same rule as the warning.

Verdicts: `ready_to_send`, `fix_before_sending`, `needs_billing_worker`.

## LLM

`llm.py` reads `LLM_PROVIDER`, `ANTHROPIC_API_KEY` and `ANTHROPIC_MODEL` from `.env` and adds a short AI note to the final case. If the key is missing or the call fails, the app still works without the note.

## Uploading claim PDFs and saving to Supabase

The **Upload claim PDF** tab reads a CMS-1500 PDF. PDFs from `make_claim_pdfs.py` carry their claim data inside and are read exactly; any other PDF is read by Claude and the result is validated by code. Scanned PDFs work too: each page without a text layer is first read with OCR (Claude vision, using the same API key; the model is `claude-sonnet-5-6` unless `OCR_MODEL` says otherwise, because smaller models misread low resolution forms). If a required field is not on the document, the app lists what is missing, shows the text it read, and does not guess.

To save uploads and see past reviews:

1. Create a free project at supabase.com.
2. SQL Editor: paste and run `supabase_setup.sql` (makes a private bucket and a `claim_reviews` table).
3. Project Settings > API: copy the Project URL and the `service_role` key into `.env` (or into Render's environment variables) as `SUPABASE_URL` and `SUPABASE_SERVICE_KEY`.

Without these, the app works the same but saves nothing. The service key stays on the server and the bucket is private; PDFs open through 10-minute links. Use made-up data only.

## Run

```bash
pip install -r requirements.txt
python claim_checker.py CLM-002 CLM-008
streamlit run streamlit_dashboard.py
```

Files: `agents.py` (agents), `claim_checker.py` (graph), `streamlit_dashboard.py` (UI), `smooth_scroll.py` (scrolling), `sample_data/` (synthetic data).

## Deploy on Render

1. Push this folder to its own GitHub repo.
2. In Render: New > Blueprint, pick the repo. It reads `render.yaml`.
3. Render asks for `ANTHROPIC_API_KEY` (marked secret in `render.yaml`). Paste it there. `.env` is git-ignored and is not uploaded.
