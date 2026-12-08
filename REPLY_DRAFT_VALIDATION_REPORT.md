# Live Hindi and Bangla Reply Draft Validation

**Run date:** 2026-12-08
**Result:** Blocked by the configured LLM provider; 0 of 20 drafts were generated.
**Validation mode:** Requests were sent through the running application to its configured provider. No reply outputs were mocked or substituted.

## Method and environment

The application was started with its real FastAPI backend, a temporary SQLite database, and the project's configured OpenAI-compatible provider settings: `http://localhost:11434/v1`, model `llama3.2`. The LLM request timeout was shortened to 2 seconds for this bounded validation run; this did not replace or simulate the provider. Each case was created through `/api/tickets/import`, then its draft action was invoked through `/tickets/{ticket_number}/draft` using an authenticated agent session.

The application health endpoint returned `status=ok` and reported the 600 synthetic samples. All 20 ticket imports succeeded. The app detected all 10 Hindi cases as `hi` with Devanagari script and all 10 Bangla cases as `bn` with Bengali script. For every draft request, the application returned the explicit error “The reply model is unavailable; no draft returned”. No draft text was returned, so response language/script, relevance, professionalism, and formatting could not be assessed. The observed result was not a silent English fallback: there was no generated reply, and the UI/API reported the provider failure.

The provider was independently unreachable during the run: Ollama's local CLI could not connect to `127.0.0.1:11434`, the local tags endpoint did not respond, and attempting to start another Ollama server reported that the port was already in use even though no listener was visible to this process. No provider API key was configured. This points to an unavailable local provider/runtime, not evidence of a generated draft defect. No code change can make genuine LLM-generated drafts verifiable while the configured service is unavailable.

## Case results

“Quality checks” below refers to requested-language/script output, ticket relevance, understandable professional wording, and non-empty/well-formed output. With no response body, those checks are **not evaluable**, not passed. All test tickets used synthetic contact addresses and contained no personal information.

| # | Ticket | Requested language / detected script | Ticket subject | Classified category / urgency → queue | Actual draft result | Quality checks |
|---:|---|---|---|---|---|---|
| 1 | CHP-2026-000601 | Hindi / Devanagari (`hi`) | यूपीआई भुगतान कट गया, रसीद नहीं मिली | billing / normal → Billing | Failed: provider unavailable; no draft | Not evaluable |
| 2 | CHP-2026-000602 | Hindi / Devanagari (`hi`) | रद्द किए गए ऑर्डर का रिफंड | billing / urgent → Triage | Failed: provider unavailable; no draft | Not evaluable |
| 3 | CHP-2026-000603 | Hindi / Devanagari (`hi`) | मोबाइल ऐप में लॉगिन नहीं हो रहा | account / normal → Account | Failed: provider unavailable; no draft | Not evaluable |
| 4 | CHP-2026-000604 | Hindi / Devanagari (`hi`) | लॉगिन ओटीपी नहीं मिल रहा | account / normal → Account | Failed: provider unavailable; no draft | Not evaluable |
| 5 | CHP-2026-000605 | Hindi / Devanagari (`hi`) | बिल अपलोड करते समय ऐप बंद होता है | technical / normal → Triage | Failed: provider unavailable; no draft | Not evaluable |
| 6 | CHP-2026-000606 | Hindi / Devanagari (`hi`) | जीएसटी वाला टैक्स इनवॉइस चाहिए | billing / normal → Triage | Failed: provider unavailable; no draft | Not evaluable |
| 7 | CHP-2026-000607 | Hindi / Devanagari (`hi`) | खाते में संदिग्ध लेनदेन | security incident / urgent → Security | Failed: provider unavailable; no draft | Not evaluable |
| 8 | CHP-2026-000608 | Hindi / Devanagari (`hi`) | खाते का ईमेल पता बदलना है | other / normal → Triage | Failed: provider unavailable; no draft | Not evaluable |
| 9 | CHP-2026-000609 | Hindi / Devanagari (`hi`) | सदस्यता के लिए दो बार भुगतान | billing / normal → Triage | Failed: provider unavailable; no draft | Not evaluable |
| 10 | CHP-2026-000610 | Hindi / Devanagari (`hi`) | वेबसाइट पर भुगतान पृष्ठ त्रुटि | technical / normal → Triage | Failed: provider unavailable; no draft | Not evaluable |
| 11 | CHP-2026-000611 | Bangla / Bengali (`bn`) | ইউপিআই পেমেন্ট কেটেছে, রসিদ পাইনি | billing / normal → Billing | Failed: provider unavailable; no draft | Not evaluable |
| 12 | CHP-2026-000612 | Bangla / Bengali (`bn`) | বাতিল অর্ডারের রিফান্ড | billing / normal → Triage | Failed: provider unavailable; no draft | Not evaluable |
| 13 | CHP-2026-000613 | Bangla / Bengali (`bn`) | মোবাইল অ্যাপে লগইন হচ্ছে না | account / normal → Account | Failed: provider unavailable; no draft | Not evaluable |
| 14 | CHP-2026-000614 | Bangla / Bengali (`bn`) | লগইন ওটিপি আসছে না | account / normal → Triage | Failed: provider unavailable; no draft | Not evaluable |
| 15 | CHP-2026-000615 | Bangla / Bengali (`bn`) | বিল আপলোড করলে অ্যাপ বন্ধ হয়ে যায় | technical / normal → Triage | Failed: provider unavailable; no draft | Not evaluable |
| 16 | CHP-2026-000616 | Bangla / Bengali (`bn`) | জিএসটি ট্যাক্স ইনভয়েস দরকার | billing / normal → Triage | Failed: provider unavailable; no draft | Not evaluable |
| 17 | CHP-2026-000617 | Bangla / Bengali (`bn`) | অ্যাকাউন্টে সন্দেহজনক লেনদেন | security incident / urgent → Security | Failed: provider unavailable; no draft | Not evaluable |
| 18 | CHP-2026-000618 | Bangla / Bengali (`bn`) | অ্যাকাউন্টের ইমেল ঠিকানা বদলাতে চাই | account / normal → Triage | Failed: provider unavailable; no draft | Not evaluable |
| 19 | CHP-2026-000619 | Bangla / Bengali (`bn`) | সাবস্ক্রিপশনের টাকা দুবার কেটেছে | billing / normal → Triage | Failed: provider unavailable; no draft | Not evaluable |
| 20 | CHP-2026-000620 | Bangla / Bengali (`bn`) | ওয়েবসাইটের পেমেন্ট পেজে ত্রুটি | technical / normal → Triage | Failed: provider unavailable; no draft | Not evaluable |

## Totals and limitations

- Hindi: 10 tickets submitted and detected as Hindi; 0 drafts generated; 10 provider failures.
- Bangla: 10 tickets submitted and detected as Bangla; 0 drafts generated; 10 provider failures.
- English fallback: none observed. All 20 draft actions produced an explicit unavailable-provider error and no English (or other) draft text.
- Draft language, script, relevance, clarity, tone, and output integrity: not evaluable for all 20 cases because the provider returned no completion.
- Human/native-speaker review: not performed. These results do not constitute native-speaker approval.
- Remaining blocker: start/configure a reachable Ollama service with the configured `llama3.2` model, or configure another supported OpenAI-compatible endpoint and credentials as needed, then rerun this 20-case validation. Do not mark the draft feature or this validation complete until actual outputs are reviewed.
