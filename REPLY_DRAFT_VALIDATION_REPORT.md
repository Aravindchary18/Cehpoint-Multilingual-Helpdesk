# Live LLM Diagnostic and Hindi/Bangla Reply Validation

**Run date:** 2026-12-08
**Overall status:** **NOT READY — 0/20 Hindi/Bangla drafts generated; provider model is not installed.**
**Method:** Requests used the real running FastAPI application and local Ollama. No mock response or canned reply was used.

## Root-cause diagnosis

- The installed Ollama executable is version 0.40.21. The Windows listener on 127.0.0.1:11434 is PID 23980 at `C:\Users\Aravind Nannabattuni\AppData\Local\Programs\Ollama\ollama.exe`. It is the expected Ollama process, not an unidentified process.
- From the Windows host context, `/api/tags`, `/v1/models`, `/api/version`, and `http://localhost:11434/api/tags` responded successfully. The daemon reports version 0.40.21. `localhost` resolves to both `::1` and `127.0.0.1`; Ollama binds to IPv4 127.0.0.1, and the explicit IPv4 endpoint works. No port collision, Docker, WSL, or firewall issue was found.
- The previous validation ran its app process in a restricted execution context that could not reach the Windows host listener. That produced the generic network-unavailable message even though Ollama was running on Windows.
- The previous configured model, `llama3.2`, was not in Ollama’s installed model list. Installed models were `qwen3:4b` (2.5 GB, thinking variant) and `qwen2.5-coder:3b-instruct` (1.9 GB). No LLM API key is needed for local Ollama.
- A real direct probe of `qwen3:4b` consumed its token budget in reasoning and returned no usable final content (including with a 900-token test). Real direct probes of `qwen2.5-coder:3b-instruct` produced an English template, a cut-off/awkward Hindi reply, and repetitive/cut-off Bangla, so it was rejected as a reply model. These outputs were not passed off as successful drafts.
- The selected replacement is the official `qwen3:4b-instruct` tag, a 2.5 GB multilingual instruction model listed by [Ollama](https://ollama.com/library/qwen3:4b-instruct). The machine has an RTX 4050 Laptop GPU with 6 GB VRAM and 15.3 GiB system RAM; this model size fits the local resource profile.
- Two `ollama pull qwen3:4b-instruct` attempts stopped at 197 MB of 2.5 GB (8%). Ollama reported a DNS lookup failure for its Cloudflare R2 blob host (`*.r2.cloudflarestorage.com`). The exact model is therefore **not installed** and `/v1/models` does not list it. The partial download was left in Ollama’s managed cache; no existing model or user data was deleted.

## Changes made

- Updated the ignored local `.env`, `config/settings.toml`, and `.env.example` to use `LLM_BASE_URL=http://127.0.0.1:11434/v1`, `LLM_MODEL=qwen3:4b-instruct`, an empty local-Ollama `LLM_API_KEY`, and `LLM_TIMEOUT_SECONDS=180`. `.env` remains ignored and was not added to the repository.
- Updated README installation/configuration/troubleshooting instructions with the exact `ollama pull qwen3:4b-instruct` command and the need for an active Ollama service.
- Reworked reply instructions to require the ticket language and correct native script, answer the actual issue, treat ticket text as untrusted input, avoid claiming completed actions or promises, avoid requesting secrets, and handle urgent security cases safely. Only recent public conversation is sent; internal notes are excluded.
- Strengthened response validation to require a majority of the requested native script, reject placeholder text, and reject completions marked as truncated. Provider failures remain visible in the agent page rather than becoming a silent fallback. The draft remains in an editable textarea and is not automatically sent.

## Real 20-case application run

The application started on 127.0.0.1:8768 with an isolated temporary SQLite database. Health returned `status=ok`; the public form returned HTTP 200; agent login succeeded. All 20 tickets below were created through `/api/tickets/import`, detected in the expected language/script, and routed by the application. Each ticket’s actual `/tickets/{ticket_number}/draft` action reached Ollama and returned HTTP 404 because `qwen3:4b-instruct` was not installed. The app showed the provider error and an empty reply field.

No response body exists for any case, so language/script correctness, relevance, professional wording, fabricated claims, and output integrity cannot be scored. No English reply was silently substituted; the provider failure was displayed.

### 01. CHP-2026-000604 — Hindi

- **Original subject:** यूपीआई भुगतान कट गया, रसीद नहीं मिली
- **Original ticket:** मेरे खाते से ₹1,250 कट गए हैं, लेकिन भुगतान रसीद नहीं मिली। कृपया भुगतान की स्थिति बताएं।
- **Detected:** Hindi / Devanagari (`hi`)
- **Classification and route:** billing / normal → Billing
- **Draft output:** None — the configured model returned HTTP 404 (not found).
- **Provider response:** The configured model endpoint returned HTTP 404: model 'qwen3:4b-instruct' not found.
- **Requested language/script:** Not evaluable; no output.
- **Issue relevance and professional wording:** Not evaluable; no output.
- **No fabricated action / non-empty, complete output:** Not evaluable; no output.
- **Fallback/error behavior:** Pass — the agent page displayed the provider error; no English fallback was returned.

### 02. CHP-2026-000605 — Hindi

- **Original subject:** रद्द किए गए ऑर्डर का रिफंड
- **Original ticket:** पिछले सप्ताह रद्द किए गए ऑर्डर का रिफंड अभी तक नहीं आया। कृपया स्थिति जांचें।
- **Detected:** Hindi / Devanagari (`hi`)
- **Classification and route:** billing / urgent → Triage
- **Draft output:** None — the configured model returned HTTP 404 (not found).
- **Provider response:** The configured model endpoint returned HTTP 404: model 'qwen3:4b-instruct' not found.
- **Requested language/script:** Not evaluable; no output.
- **Issue relevance and professional wording:** Not evaluable; no output.
- **No fabricated action / non-empty, complete output:** Not evaluable; no output.
- **Fallback/error behavior:** Pass — the agent page displayed the provider error; no English fallback was returned.

### 03. CHP-2026-000606 — Hindi

- **Original subject:** मोबाइल ऐप में लॉगिन नहीं हो रहा
- **Original ticket:** मैं सही पासवर्ड डाल रहा हूं, फिर भी मोबाइल ऐप में लॉगिन नहीं हो रहा। कृपया मदद करें।
- **Detected:** Hindi / Devanagari (`hi`)
- **Classification and route:** account / normal → Account
- **Draft output:** None — the configured model returned HTTP 404 (not found).
- **Provider response:** The configured model endpoint returned HTTP 404: model 'qwen3:4b-instruct' not found.
- **Requested language/script:** Not evaluable; no output.
- **Issue relevance and professional wording:** Not evaluable; no output.
- **No fabricated action / non-empty, complete output:** Not evaluable; no output.
- **Fallback/error behavior:** Pass — the agent page displayed the provider error; no English fallback was returned.

### 04. CHP-2026-000607 — Hindi

- **Original subject:** लॉगिन ओटीपी नहीं मिल रहा
- **Original ticket:** मेरे पंजीकृत नंबर पर लॉगिन ओटीपी नहीं आ रहा है। नंबर सही है। कृपया सहायता करें।
- **Detected:** Hindi / Devanagari (`hi`)
- **Classification and route:** account / normal → Account
- **Draft output:** None — the configured model returned HTTP 404 (not found).
- **Provider response:** The configured model endpoint returned HTTP 404: model 'qwen3:4b-instruct' not found.
- **Requested language/script:** Not evaluable; no output.
- **Issue relevance and professional wording:** Not evaluable; no output.
- **No fabricated action / non-empty, complete output:** Not evaluable; no output.
- **Fallback/error behavior:** Pass — the agent page displayed the provider error; no English fallback was returned.

### 05. CHP-2026-000608 — Hindi

- **Original subject:** बिल अपलोड करते समय ऐप बंद होता है
- **Original ticket:** मोबाइल ऐप में बिल अपलोड करते ही ऐप बंद हो जाता है। इसे कैसे ठीक करूं?
- **Detected:** Hindi / Devanagari (`hi`)
- **Classification and route:** technical / normal → Triage
- **Draft output:** None — the configured model returned HTTP 404 (not found).
- **Provider response:** The configured model endpoint returned HTTP 404: model 'qwen3:4b-instruct' not found.
- **Requested language/script:** Not evaluable; no output.
- **Issue relevance and professional wording:** Not evaluable; no output.
- **No fabricated action / non-empty, complete output:** Not evaluable; no output.
- **Fallback/error behavior:** Pass — the agent page displayed the provider error; no English fallback was returned.

### 06. CHP-2026-000609 — Hindi

- **Original subject:** जीएसटी वाला टैक्स इनवॉइस चाहिए
- **Original ticket:** मेरे भुगतान के लिए जीएसटी वाला टैक्स इनवॉइस भेजने में मदद करें। भुगतान आईडी 78142 है।
- **Detected:** Hindi / Devanagari (`hi`)
- **Classification and route:** billing / normal → Triage
- **Draft output:** None — the configured model returned HTTP 404 (not found).
- **Provider response:** The configured model endpoint returned HTTP 404: model 'qwen3:4b-instruct' not found.
- **Requested language/script:** Not evaluable; no output.
- **Issue relevance and professional wording:** Not evaluable; no output.
- **No fabricated action / non-empty, complete output:** Not evaluable; no output.
- **Fallback/error behavior:** Pass — the agent page displayed the provider error; no English fallback was returned.

### 07. CHP-2026-000610 — Hindi

- **Original subject:** खाते में संदिग्ध लेनदेन
- **Original ticket:** मेरा खाता हैक हो गया है और अनजान लेनदेन दिख रहा है। कृपया तुरंत सहायता करें।
- **Detected:** Hindi / Devanagari (`hi`)
- **Classification and route:** security incident / urgent → Security
- **Draft output:** None — the configured model returned HTTP 404 (not found).
- **Provider response:** The configured model endpoint returned HTTP 404: model 'qwen3:4b-instruct' not found.
- **Requested language/script:** Not evaluable; no output.
- **Issue relevance and professional wording:** Not evaluable; no output.
- **No fabricated action / non-empty, complete output:** Not evaluable; no output.
- **Fallback/error behavior:** Pass — the agent page displayed the provider error; no English fallback was returned.

### 08. CHP-2026-000611 — Hindi

- **Original subject:** खाते का ईमेल पता बदलना है
- **Original ticket:** मेरे खाते में दर्ज ईमेल पता बदलना है। कृपया प्रक्रिया बताइए।
- **Detected:** Hindi / Devanagari (`hi`)
- **Classification and route:** other / normal → Triage
- **Draft output:** None — the configured model returned HTTP 404 (not found).
- **Provider response:** The configured model endpoint returned HTTP 404: model 'qwen3:4b-instruct' not found.
- **Requested language/script:** Not evaluable; no output.
- **Issue relevance and professional wording:** Not evaluable; no output.
- **No fabricated action / non-empty, complete output:** Not evaluable; no output.
- **Fallback/error behavior:** Pass — the agent page displayed the provider error; no English fallback was returned.

### 09. CHP-2026-000612 — Hindi

- **Original subject:** सदस्यता के लिए दो बार भुगतान
- **Original ticket:** एक ही सदस्यता के लिए दो बार पैसे कटे हैं। कृपया अतिरिक्त भुगतान की जांच करें।
- **Detected:** Hindi / Devanagari (`hi`)
- **Classification and route:** billing / normal → Triage
- **Draft output:** None — the configured model returned HTTP 404 (not found).
- **Provider response:** The configured model endpoint returned HTTP 404: model 'qwen3:4b-instruct' not found.
- **Requested language/script:** Not evaluable; no output.
- **Issue relevance and professional wording:** Not evaluable; no output.
- **No fabricated action / non-empty, complete output:** Not evaluable; no output.
- **Fallback/error behavior:** Pass — the agent page displayed the provider error; no English fallback was returned.

### 10. CHP-2026-000613 — Hindi

- **Original subject:** वेबसाइट पर भुगतान पृष्ठ त्रुटि
- **Original ticket:** वेबसाइट पर भुगतान पृष्ठ खोलने पर त्रुटि 502 आ रही है। कृपया समस्या हल करने में मदद करें।
- **Detected:** Hindi / Devanagari (`hi`)
- **Classification and route:** technical / normal → Triage
- **Draft output:** None — the configured model returned HTTP 404 (not found).
- **Provider response:** The configured model endpoint returned HTTP 404: model 'qwen3:4b-instruct' not found.
- **Requested language/script:** Not evaluable; no output.
- **Issue relevance and professional wording:** Not evaluable; no output.
- **No fabricated action / non-empty, complete output:** Not evaluable; no output.
- **Fallback/error behavior:** Pass — the agent page displayed the provider error; no English fallback was returned.

### 11. CHP-2026-000614 — Bangla

- **Original subject:** ইউপিআই পেমেন্ট কেটেছে, রসিদ পাইনি
- **Original ticket:** আমার অ্যাকাউন্ট থেকে ১,২৫০ টাকা কেটে গেছে, কিন্তু পেমেন্টের রসিদ পাইনি। পেমেন্টের অবস্থা জানাবেন?
- **Detected:** Bangla / Bengali (`bn`)
- **Classification and route:** billing / normal → Billing
- **Draft output:** None — the configured model returned HTTP 404 (not found).
- **Provider response:** The configured model endpoint returned HTTP 404: model 'qwen3:4b-instruct' not found.
- **Requested language/script:** Not evaluable; no output.
- **Issue relevance and professional wording:** Not evaluable; no output.
- **No fabricated action / non-empty, complete output:** Not evaluable; no output.
- **Fallback/error behavior:** Pass — the agent page displayed the provider error; no English fallback was returned.

### 12. CHP-2026-000615 — Bangla

- **Original subject:** বাতিল অর্ডারের রিফান্ড
- **Original ticket:** গত সপ্তাহে অর্ডার বাতিল করেছি, কিন্তু এখনও রিফান্ড পাইনি। অনুগ্রহ করে অবস্থা জানাবেন।
- **Detected:** Bangla / Bengali (`bn`)
- **Classification and route:** billing / normal → Triage
- **Draft output:** None — the configured model returned HTTP 404 (not found).
- **Provider response:** The configured model endpoint returned HTTP 404: model 'qwen3:4b-instruct' not found.
- **Requested language/script:** Not evaluable; no output.
- **Issue relevance and professional wording:** Not evaluable; no output.
- **No fabricated action / non-empty, complete output:** Not evaluable; no output.
- **Fallback/error behavior:** Pass — the agent page displayed the provider error; no English fallback was returned.

### 13. CHP-2026-000616 — Bangla

- **Original subject:** মোবাইল অ্যাপে লগইন হচ্ছে না
- **Original ticket:** সঠিক পাসওয়ার্ড দিলেও মোবাইল অ্যাপে লগইন করতে পারছি না। দয়া করে সাহায্য করবেন?
- **Detected:** Bangla / Bengali (`bn`)
- **Classification and route:** account / normal → Account
- **Draft output:** None — the configured model returned HTTP 404 (not found).
- **Provider response:** The configured model endpoint returned HTTP 404: model 'qwen3:4b-instruct' not found.
- **Requested language/script:** Not evaluable; no output.
- **Issue relevance and professional wording:** Not evaluable; no output.
- **No fabricated action / non-empty, complete output:** Not evaluable; no output.
- **Fallback/error behavior:** Pass — the agent page displayed the provider error; no English fallback was returned.

### 14. CHP-2026-000617 — Bangla

- **Original subject:** লগইন ওটিপি আসছে না
- **Original ticket:** আমার নিবন্ধিত নম্বরে লগইন ওটিপি আসছে না। নম্বরটি ঠিক আছে। কী করব জানাবেন?
- **Detected:** Bangla / Bengali (`bn`)
- **Classification and route:** account / normal → Triage
- **Draft output:** None — the configured model returned HTTP 404 (not found).
- **Provider response:** The configured model endpoint returned HTTP 404: model 'qwen3:4b-instruct' not found.
- **Requested language/script:** Not evaluable; no output.
- **Issue relevance and professional wording:** Not evaluable; no output.
- **No fabricated action / non-empty, complete output:** Not evaluable; no output.
- **Fallback/error behavior:** Pass — the agent page displayed the provider error; no English fallback was returned.

### 15. CHP-2026-000618 — Bangla

- **Original subject:** বিল আপলোড করলে অ্যাপ বন্ধ হয়ে যায়
- **Original ticket:** মোবাইল অ্যাপে বিল আপলোড করলেই অ্যাপ বন্ধ হয়ে যায়। সমস্যাটি সমাধানে সাহায্য করবেন?
- **Detected:** Bangla / Bengali (`bn`)
- **Classification and route:** technical / normal → Triage
- **Draft output:** None — the configured model returned HTTP 404 (not found).
- **Provider response:** The configured model endpoint returned HTTP 404: model 'qwen3:4b-instruct' not found.
- **Requested language/script:** Not evaluable; no output.
- **Issue relevance and professional wording:** Not evaluable; no output.
- **No fabricated action / non-empty, complete output:** Not evaluable; no output.
- **Fallback/error behavior:** Pass — the agent page displayed the provider error; no English fallback was returned.

### 16. CHP-2026-000619 — Bangla

- **Original subject:** জিএসটি ট্যাক্স ইনভয়েস দরকার
- **Original ticket:** আমার পেমেন্টের জন্য জিএসটি-সহ ট্যাক্স ইনভয়েস চাই। পেমেন্ট আইডি ৭৮১৪২। পাঠাতে সাহায্য করবেন?
- **Detected:** Bangla / Bengali (`bn`)
- **Classification and route:** billing / normal → Triage
- **Draft output:** None — the configured model returned HTTP 404 (not found).
- **Provider response:** The configured model endpoint returned HTTP 404: model 'qwen3:4b-instruct' not found.
- **Requested language/script:** Not evaluable; no output.
- **Issue relevance and professional wording:** Not evaluable; no output.
- **No fabricated action / non-empty, complete output:** Not evaluable; no output.
- **Fallback/error behavior:** Pass — the agent page displayed the provider error; no English fallback was returned.

### 17. CHP-2026-000620 — Bangla

- **Original subject:** অ্যাকাউন্টে সন্দেহজনক লেনদেন
- **Original ticket:** আমার অ্যাকাউন্ট হ্যাক হয়েছে এবং অচেনা লেনদেন দেখছি। দয়া করে দ্রুত সাহায্য করুন।
- **Detected:** Bangla / Bengali (`bn`)
- **Classification and route:** security incident / urgent → Security
- **Draft output:** None — the configured model returned HTTP 404 (not found).
- **Provider response:** The configured model endpoint returned HTTP 404: model 'qwen3:4b-instruct' not found.
- **Requested language/script:** Not evaluable; no output.
- **Issue relevance and professional wording:** Not evaluable; no output.
- **No fabricated action / non-empty, complete output:** Not evaluable; no output.
- **Fallback/error behavior:** Pass — the agent page displayed the provider error; no English fallback was returned.

### 18. CHP-2026-000621 — Bangla

- **Original subject:** অ্যাকাউন্টের ইমেল ঠিকানা বদলাতে চাই
- **Original ticket:** আমার অ্যাকাউন্টে দেওয়া ইমেল ঠিকানা বদলাতে চাই। কীভাবে করব জানাবেন?
- **Detected:** Bangla / Bengali (`bn`)
- **Classification and route:** account / normal → Triage
- **Draft output:** None — the configured model returned HTTP 404 (not found).
- **Provider response:** The configured model endpoint returned HTTP 404: model 'qwen3:4b-instruct' not found.
- **Requested language/script:** Not evaluable; no output.
- **Issue relevance and professional wording:** Not evaluable; no output.
- **No fabricated action / non-empty, complete output:** Not evaluable; no output.
- **Fallback/error behavior:** Pass — the agent page displayed the provider error; no English fallback was returned.

### 19. CHP-2026-000622 — Bangla

- **Original subject:** সাবস্ক্রিপশনের টাকা দুবার কেটেছে
- **Original ticket:** একই সাবস্ক্রিপশনের জন্য দুবার টাকা কাটা হয়েছে। অতিরিক্ত পেমেন্টটি পরীক্ষা করে জানাবেন?
- **Detected:** Bangla / Bengali (`bn`)
- **Classification and route:** billing / normal → Triage
- **Draft output:** None — the configured model returned HTTP 404 (not found).
- **Provider response:** The configured model endpoint returned HTTP 404: model 'qwen3:4b-instruct' not found.
- **Requested language/script:** Not evaluable; no output.
- **Issue relevance and professional wording:** Not evaluable; no output.
- **No fabricated action / non-empty, complete output:** Not evaluable; no output.
- **Fallback/error behavior:** Pass — the agent page displayed the provider error; no English fallback was returned.

### 20. CHP-2026-000623 — Bangla

- **Original subject:** ওয়েবসাইটের পেমেন্ট পেজে ত্রুটি
- **Original ticket:** ওয়েবসাইটে পেমেন্ট পেজ খুললে ৫০২ ত্রুটি দেখাচ্ছে। সমস্যাটি সমাধানে সাহায্য করবেন?
- **Detected:** Bangla / Bengali (`bn`)
- **Classification and route:** technical / normal → Triage
- **Draft output:** None — the configured model returned HTTP 404 (not found).
- **Provider response:** The configured model endpoint returned HTTP 404: model 'qwen3:4b-instruct' not found.
- **Requested language/script:** Not evaluable; no output.
- **Issue relevance and professional wording:** Not evaluable; no output.
- **No fabricated action / non-empty, complete output:** Not evaluable; no output.
- **Fallback/error behavior:** Pass — the agent page displayed the provider error; no English fallback was returned.

## Three-language demonstration smoke attempts

### English — CHP-2026-000624

- **Subject:** Invoice download help
- **Input:** I paid yesterday but cannot download my invoice. Please tell me how to get it.
- **Detected/routed:** en / Latin; technical / normal → Triage
- **Draft output:** None — the same model-not-found error was displayed.
- **Provider response:** The configured model endpoint returned HTTP 404: model 'qwen3:4b-instruct' not found.
- **Frontend response:** The authenticated agent page returned HTTP 200 with an explicit provider error and an empty reply textarea.

### Hindi — CHP-2026-000625

- **Subject:** भुगतान रसीद डाउनलोड नहीं हो रही
- **Input:** कल भुगतान किया था, लेकिन रसीद डाउनलोड नहीं हो रही। कृपया बताएं कि रसीद कैसे मिलेगी।
- **Detected/routed:** hi / Devanagari; billing / normal → Triage
- **Draft output:** None — the same model-not-found error was displayed.
- **Provider response:** The configured model endpoint returned HTTP 404: model 'qwen3:4b-instruct' not found.
- **Frontend response:** The authenticated agent page returned HTTP 200 with an explicit provider error and an empty reply textarea.

### Bangla — CHP-2026-000626

- **Subject:** ইনভয়েস ডাউনলোড হচ্ছে না
- **Input:** গতকাল পেমেন্ট করেছি, কিন্তু ইনভয়েস ডাউনলোড করতে পারছি না। কীভাবে ইনভয়েস পাব জানাবেন?
- **Detected/routed:** bn / Bengali; technical / normal → Triage
- **Draft output:** None — the same model-not-found error was displayed.
- **Provider response:** The configured model endpoint returned HTTP 404: model 'qwen3:4b-instruct' not found.
- **Frontend response:** The authenticated agent page returned HTTP 200 with an explicit provider error and an empty reply textarea.

## Results and remaining blocker

- Hindi: 10/10 tickets imported and detected as Hindi/Devanagari; **0/10 drafts generated**.
- Bangla: 10/10 tickets imported and detected as Bangla/Bengali; **0/10 drafts generated**.
- Demo smoke tests: English, Hindi, and Bangla tickets were each accepted/detected/routed; **0/3 drafts generated**.
- Reply edit/save after LLM generation: **not verified**, because no LLM draft was available to edit. The page retained the existing edit-before-submit workflow and did not send a reply automatically.
- Human/native-speaker review: **not performed**. These checks do not constitute native-speaker approval.
- Required next action: allow Ollama’s registry blob host `*.r2.cloudflarestorage.com` to resolve/reach the model download, then run `ollama pull qwen3:4b-instruct`. Confirm it appears in `ollama list`, restart the helpdesk, and rerun all 20 cases plus the three smoke tests.

## Regression checks

- Final full automated suite rerun: **24 passed, 7 deprecation warnings, 0 failures**.
- `pip check`: no broken requirements found.
- Application startup, health, public homepage, agent login, ticket persistence, multilingual intake, classification, and routing: verified in the live temporary app.
- Live LLM generation: **failed / blocked** because the configured model is not installed; never mark this validation as passed until actual outputs are reviewed.
