"""Produce named, retrospective milestone reports without rewriting historical notes."""
from pathlib import Path
import textwrap
import zipfile
from build_m4_documentation import ROOT, OUT, pdf

AUTHOR = 'Hrishikesh D. Nayak'


def sections(*items):
    return [(title, textwrap.dedent(body).strip()) for title, body in items]


def milestone1():
    return sections(
        ('Introduction and problem statement', '''
        MoodMentor is an AI-Based Employee Wellness Management Platform. Free-form reflections are difficult to summarize consistently, and a simple positive or negative label cannot describe every feeling. The project begins with a usable, private journal and a reproducible sentiment baseline before adding contextual emotion modelling.

        Milestone 1 covers the foundation: project structure, input handling, text preprocessing, VADER sentiment, accounts, saved journal entries and basic visual analysis. This report describes those foundation modules as they exist in the current repository on 30 November 2026. It does not claim that every current screen or later feature existed at the original milestone date.

        The application describes language patterns. It does not diagnose health conditions, monitor emergencies or assess employee suitability. Journal content is private to the signed-in account; workplace roles do not make personal reflections visible to managers.
        '''),
        ('Objectives and key highlights', '''
        | Objective | Foundation implementation |
        |---|---|
        | Accept reflections | Text input and supported document extraction |
        | Normalize text | Unicode normalization, HTML/control-character removal and whitespace cleanup |
        | Establish a baseline | VADER positive, neutral, negative and compound scores |
        | Provide usable accounts | Registration, login, password hashing and JWT authentication |
        | Retain chosen reflections | PostgreSQL journal records scoped to the account |
        | Present trends | Journal counts, sentiment summaries and history |
        | Handle failures | Validation messages, explicit extraction errors and retry paths |

        Punctuation and capitalization remain available to VADER. A document is extracted into readable text; a successful upload does not establish that every original layout element has been preserved.
        '''),
        ('Technology stack and project structure', '''
        | Layer | Technology / location |
        |---|---|
        | Interface | Next.js / React, frontend/src |
        | HTTP services | FastAPI / Uvicorn, backend/app/api |
        | Data access | Async SQLAlchemy and PostgreSQL |
        | Baseline analysis | NLTK VADER, backend/app/nlp/vader_engine.py |
        | Text processing | backend/app/nlp/preprocessor.py |
        | Document extraction | backend/app/nlp/document_reader.py |
        | Accounts and journal | backend/app/models and authenticated API dependencies |
        | Verification | backend/tests; frontend production build |

        ```text
        backend/app/main.py             Application and route registration
        backend/app/api/routes_auth.py  Registration, login and account actions
        backend/app/api/routes_checkin.py  Baseline reflection workflow
        backend/app/nlp/                Extraction, preprocessing and VADER
        backend/app/models/             Persisted account and journal records
        frontend/src/app/               Landing, authentication and dashboard
        frontend/src/components/        Reflection input, charts and journal UI
        ```
        '''),
        ('Input preparation and sentiment implementation', '''
        **Text preparation.** clean_text applies NFKC Unicode normalization, removes HTML tags and non-printable controls, normalizes horizontal whitespace and removes empty lines. It preserves normal punctuation and case rather than applying stop-word removal or stemming that could damage sentiment cues.

        **Document input.** The current reader supports TXT, CSV, XLSX and text-based PDF with route-enforced validation and size limits. PDF extraction uses pypdf; scanned pages need OCR outside the current implementation. CSV cells and spreadsheet values are converted into text for analysis rather than treated as labelled training data.

        **VADER baseline.** The engine uses an English sentiment lexicon with lexical/context rules. It returns pos, neu and neg proportions and a compound score in the range -1 to +1. Compound >=0.05 is Positive, <=-0.05 is Negative, and the interval between is Neutral. These outputs describe sentiment scoring, not calibrated emotion probabilities.

        **Interpretation.** A high neutral proportion can coexist with a positive or negative compound score. Neutral word share does not mean that a person has no emotion. Negation, contrast, sarcasm and context can produce errors. Later mixed analysis presents the transformer result separately rather than overwriting VADER.
        '''),
        ('System flow and account-scoped storage', '''
        1. The user signs in and writes a reflection or uploads a supported document.
        2. The API authenticates the request, validates input and extracts readable text.
        3. Preprocessing standardizes the text; VADER produces sentiment scores.
        4. The current result appears immediately so analysis is visible without relying on updated aggregate totals.
        5. When saving is requested, the account's journal receives the entry and scores. Temporary analysis is not added to history.
        6. Dashboard summaries read the signed-in user's stored entries; deletion removes the corresponding live records.

        ![Current application architecture; optional transformer and suggestion modules are later extensions](../output/milestone4/diagrams/architecture.png)

        Requests derive the owner from the authenticated account. A client-supplied resource ID does not grant access to another person's journal. Passwords are hashed and tokens are validated; real secrets and database files are excluded from the handoff source archive.
        '''),
        ('Installation and baseline demonstration', r'''
        From the repository root, create the environment and install API dependencies:

        ```powershell
        py -3.12 -m venv backend/.venv
        .\backend\.venv\Scripts\python.exe -m pip install -e ".[api,test]"
        .\backend\.venv\Scripts\moodmentor.exe setup
        Copy-Item backend/.env.example backend/.env
        Copy-Item frontend/.env.local.example frontend/.env.local
        ```

        Configure PostgreSQL DATABASE_URL and a persistent random SECRET_KEY in backend/.env. Use docs/DEPLOYMENT.md for complete database and frontend setup. VADER-only use does not require model weights or a GPU. The CLI shown here is a later packaging convenience for reproducing the baseline.

        ```powershell
        .\backend\start.ps1
        ```

        In another terminal, run npm ci and npm run dev from frontend. Open localhost:3000, create a demonstration account and choose VADER analysis. Save one reflection, inspect the visible scores, refresh history, and delete the demonstration record. Use synthetic text rather than employee records for a presentation.
        '''),
        ('Interface and visual analysis', '''
        The current overview displays saved journal counts, average sentiment and tone distribution alongside charts. Journal entries provide timestamps and saved details. Light and dark themes are available. These screenshots were captured from the final integrated application; they illustrate foundation features rather than documenting an unrecorded historical UI.

        ![Current overview header and navigation into reflection and journal features](../output/milestone4/screenshots/overview.png)

        Charts summarize stored predictions. An average sentiment score is not a wellbeing score, and a count of negative entries is not evidence of a medical condition. Mixed-emotion charts and recommendation feedback are later milestones and are documented separately.
        '''),
        ('Testing, errors and evidence', '''
        The final verification record contains 124 passing backend regression tests and a successful frontend production build. This is a current cumulative suite, not a newly reconstructed count of tests run at Milestone 1. The isolated browser workflow also verified saved entries, persistence and account deletion against the actual API and PostgreSQL.

        | Case | Expected behaviour |
        |---|---|
        | Empty or unreadable input | Validation or extraction error; no fabricated analysis |
        | Unsupported / oversized file | Explicit rejection; user can submit supported text |
        | Missing VADER data | Run the explicit setup command and retry |
        | Unauthenticated history request | Authentication required |
        | Another account's saved resource | Owner checks prevent disclosure |
        | Temporary analysis | Current result without new stored journal data |

        Evidence: output/milestone4/evidence/verification-summary.json, backend-regression.log and ui-workflow.json. Software tests establish behaviour under tested conditions; they do not establish sentiment accuracy or clinical validity.
        '''),
        ('Limitations, future scope and conclusion', '''
        The English lexicon baseline can miss subtle emotion, sarcasm, dialect and sentence meaning. Text-based PDF extraction is not OCR. Sensitive saved text is database content; application-level field encryption and managed production migrations are not implemented. HTTPS, database access controls and retention practices are deployment responsibilities.

        Milestone 1 provides the input-to-sentiment and private-journal foundation. Milestone 2 adds multi-label DistilBERT, Milestone 3 adds contextual suggestions and feedback, and Milestone 4 supplies packaging, expanded search/exports and final evidence. These extensions build on the baseline without turning sentiment into a diagnosis.
        ''')
    )


def milestone2():
    return sections(
        ('Introduction and milestone scope', '''
        Milestone 2 extends MoodMentor from word-based sentiment to contextual multi-label emotion recognition. A reflection can contain more than one supported emotion, so the classifier must evaluate each label independently rather than force a single winning category.

        The deployed architecture is DistilBERT only, following the revised project scope. Its current six labels are Joy, Sadness, Anger, Fear, Disgust and Optimism. Earlier GoEmotions experiments used different label sets, including Neutral. Those results remain historical evidence and are not directly comparable to the current task.

        This retrospective report describes the current implementation and preserved experiment notes as of 30 November 2026. It does not claim that an aspirational target was achieved. The present descriptive test macro F1 is 74.10%; the 85% goal remains unmet.
        '''),
        ('Objectives, highlights and stack', '''
        | Objective | Implementation |
        |---|---|
        | Multiple emotions per input | Independent sigmoid scores and per-label selection |
        | Compact local inference | Local DistilBERT with CPU support |
        | Compare with sentiment | Separate VADER output in mixed mode |
        | Preserve provenance | Model metadata, source/split hashes, label order and thresholds |
        | Inspect errors | Macro/micro/weighted F1 and per-class reports |
        | Handle unavailable model | Explicit error state and retry; no fabricated mixed result |
        | Support UI integration | Current analysis, ranked scores and emotion mix |

        PyTorch and Transformers load trusted local weights and tokenizer files. Scikit-learn is used by offline evaluation/head-fitting tools, not required for the exported classifier's inference path. The API remains FastAPI; the interface remains Next.js/React.
        '''),
        ('Dataset preparation and experimental history', '''
        Early experiments used GoEmotions and a six-label grouped taxonomy. The preserved balanced run produced approximately 65.91% test macro F1 with a global threshold. Fear and Disgust had fewer positive training examples than Joy, and manual review showed contextual and label-boundary errors. Lowering the number of rows alone would not establish better generalization.

        The current artifact instead comes from the project's SemEval-2018 English E-c transfer/selection experiment. It retains a common population of 6,837 training, 886 validation and 3,259 test examples after normalized duplicate removal with test > validation > training priority. One training duplicate was removed; official test rows were retained.

        Optimism replaced Neutral through a train/validation comparison of eligible candidate output heads. The final six-label population keeps examples without any selected emotion as valid all-negative targets, including source-neutral texts. It does not remove difficult test examples or relabel them to improve a score.

        The source test had been inspected during earlier development. The current test result is therefore a descriptive comparison on a previously inspected test, not a fresh blind benchmark. Dataset, label set and population changed from the earlier GoEmotions result; the difference cannot be attributed to a controlled model-only improvement.
        '''),
        ('Model training and output-head selection', '''
        **Multi-label formulation.** Original fine-tuning tools use independent binary targets rather than softmax classes. Binary cross-entropy supports co-occurring labels. Validation selects model/threshold choices; a held-out test is not used for repeated tuning.

        **Current exported artifact.** The selection procedure reuses the preceding validation-selected DistilBERT encoder and pre-classifier. It compares original or regularized logistic output heads on training/validation data; it does not perform new encoder training in this head-selection stage. The five common emotions are retained, and eligible sixth-label candidates are ranked on validation.

        **Threshold export.** Validation-selected thresholds are absorbed into the native classifier biases. Runtime uses the exported six-output DistilBERT with a scalar 0.5 threshold. This is part of the saved artifact's protocol; an old threshold file must not be applied again to the exported scores.

        **Provenance.** milestone2.json records taxonomy, label order, source and parent hashes, head selection and inherited training details. The weights SHA-256 is 7af8e4fbb7c0afae6ca1249d0d3acd18c2d18f0e5acc0b93175e7a2955bf3f6f. Keep config, tokenizer, metadata and weights together.
        '''),
        ('Code implementation and runtime flow', '''
        | Module | Responsibility |
        |---|---|
        | backend/ml/prepare.py | Historical dataset preparation entry point |
        | backend/ml/prepare_semeval_ec.py | SemEval E-c preparation and protocol |
        | backend/ml/select_sixth_emotion.py | Validation-based replacement/head selection |
        | backend/ml/metrics.py | Multi-label evaluation |
        | backend/app/nlp/taxonomy.py | Explicit label sets and artifact compatibility |
        | backend/app/nlp/emotion_engine.py | Local model loading and formatted predictions |
        | backend/app/nlp/inference_queue.py | Bounded inference batching |
        | frontend/src/components/ReflectionAnalyzer.jsx | Mode selection and current results |

        1. Validate/extract the reflection and preprocess readable text.
        2. Compute VADER sentiment separately.
        3. Load the local model and verify declared labels, taxonomy and multi-label configuration.
        4. Tokenize within the artifact's length limit and run model inference.
        5. Apply independent sigmoid scores and the artifact's selection threshold.
        6. Return all selected supported emotions, full scores and metadata; save only when requested.

        No selected label means no clear supported emotion. It does not automatically add Neutral. Uncalibrated scores can overlap and need not sum to 100%.
        '''),
        ('Measured evaluation and error interpretation', '''
        | Metric | Current six-label result |
        |---|---|
        | Validation macro F1 | 75.37% |
        | Descriptive test macro F1 | 74.10% |
        | Test micro F1 | 74.81% |
        | Test weighted F1 | 74.90% |
        | 85% macro-F1 target | Not achieved |

        | Emotion | Test F1 |
        |---|---|
        | Joy | 82.37% |
        | Sadness | 69.55% |
        | Anger | 76.99% |
        | Fear | 71.38% |
        | Disgust | 73.57% |
        | Optimism | 70.74% |

        Macro F1 averages the label F1 scores equally; weighted F1 depends on support, and micro F1 aggregates decisions. None is interchangeable with ordinary accuracy. The per-label values are rounded; calculate the aggregate from the original predictions, not the rounded table.

        Known errors include missed secondary emotions, anger/disgust overlap, sympathetic language, missing context, negation and sarcasm. A sentence explicitly mentioning two emotions can still receive only one selected prediction. This is a model error to review, not a reason to invent a second confidence value. Threshold changes need validation and a new frozen evaluation protocol.

        Source record: docs/SIXTH_EMOTION_SELECTION.md and the artifact metadata. This report reproduces saved measurements; it does not claim a new training or accuracy run was performed during documentation.
        '''),
        ('Integration, setup and demonstration', r'''
        Install the project's ML dependencies and configure the absolute local model path in backend/.env. Refer to docs/DEPLOYMENT.md for complete API/database/frontend setup.

        ```powershell
        .\backend\.venv\Scripts\python.exe -m pip install -e ".[api,ml,test]"
        .\backend\start.ps1
        ```

        Choose Mixed emotions on the reflection form. A useful illustrative input is: "I am pleased with our progress, but worried about the next deadline." Treat the result as an uncertain prediction, not a guaranteed pair of labels. Save, reopen the journal entry and confirm that original scores are retrieved rather than recomputed.

        ![Current mixed-analysis interface using the local model](../output/milestone4/screenshots/mixed-analysis.png)

        The emotion donut displays relative scores among selected labels. It is not a probability distribution over mutually exclusive emotions. The adjacent ranked list provides the actual individual model scores. VADER is labelled separately so contradictory sentiment does not become a misleading overall wellbeing statement.
        '''),
        ('Verification, recovery and limitations', '''
        The cumulative 124-test backend suite and frontend production build passed in the final local verification. The recorded real browser/API workflow used the trained model with PostgreSQL and verified mixed scoring, persistence and saved retrieval. These software checks are separate from the dataset F1 measurements above.

        Model loading rejects inconsistent taxonomy/label metadata. A missing or invalid artifact produces an explicit unavailable state; the user can correct dependencies/path, restart and retry. A VADER result may remain visible while mixed analysis is unavailable, but it is not presented as successful transformer analysis. Queue overload is retryable rather than silently dropping requests.

        Current scores are uncalibrated; high confidence does not prove correctness. English social-media training differs from workplace reflections, and long text may be truncated. Validation-based sixth-label selection does not establish an optimal universal emotion taxonomy. An independent, newly annotated evaluation is needed for a fresh blind performance claim.

        Milestone 2 provides operational multi-label DistilBERT integration with explicit provenance and honest evaluation. Future improvements should target representative mixed-emotion data and calibration while preserving a frozen evaluation set and reporting all supported labels.
        ''')
    )


def milestone3():
    return sections(
        ('Introduction and objectives', '''
        Milestone 3 connects sentiment/emotion outputs to optional contextual suggestions through authenticated REST services. Users can analyze a reflection, choose to save it, review suggestions, accept or reject them, leave written feedback and revisit personal trends.

        The core objectives are secure accounts, private persistence, understandable recommendation rules, feedback handling, API integration and recoverable errors. This retrospective report describes the current implementation as of 30 November 2026. Later journal search/export packaging is documented in Milestone 4.

        Suggestions are curated prompts selected by application rules. They are not generated by an LLM, treatment advice or a promise of improved health. Feedback records user preferences; it does not automatically change model weights or recommendation wording.
        '''),
        ('Technology stack and principal modules', '''
        | Layer / file | Responsibility |
        |---|---|
        | FastAPI and Uvicorn | Validated JSON/multipart REST services |
        | JWT and bcrypt | Account authentication and password hashes |
        | SQLAlchemy / PostgreSQL | Transactional saved records and owner queries |
        | backend/app/api/routes_recommendations.py | Analysis, recommendations, feedback and history |
        | backend/app/services/recommendations.py | Catalogue, selection, serialization and linked deletion |
        | backend/app/models/recommendation.py | Cards, decisions, comments and receipts |
        | backend/app/api/routes_dashboard.py | Personal emotion trends and aggregate admin metrics |
        | frontend/src/components/Recommendations.jsx | Cards and editable feedback |
        | frontend/src/components/EmotionAnalytics.jsx | Weekly/monthly emotion summaries |

        The frontend remains Next.js/React. The backend reuses VADER and the local six-label DistilBERT from Milestone 2. No external generative service is required to construct recommendation text.
        '''),
        ('How recommendation selection works', '''
        The curated-v1 catalogue contains stable keys, titles, bodies and emotion tags. The service reads the model's selected supported labels, removes duplicates and selects a dedicated catalogue card for each label in returned order. It caps the response at three cards.

        | Selected emotion | Dedicated suggestion title |
        |---|---|
        | Joy | Notice what went well |
        | Sadness | Make space for a difficult moment |
        | Anger | Give yourself room before responding |
        | Fear | Choose one manageable next step |
        | Disgust | Put the concern into words |
        | Optimism | Build on what feels possible |

        If fewer than three cards have been chosen and Sadness, Fear, Anger or Disgust is present, a shared "Consider a conversation" card may be added. One selected emotion therefore need not mean exactly one suggestion. Three or more selected labels still produce at most three cards, so the UI should not promise a card for every possible label.

        When no supported label is selected or analysis is VADER-only, polarity supplies a general fallback: Positive selects progress/check-in cards, Negative selects a manageable-step/conversation pair, and Neutral supplies a check-in. The reason explicitly states that the fallback is word-based and does not identify emotions. Legacy Neutral emotion records remain readable.

        Apparent variations arise from different selected labels, shared-card logic and fallback polarity. Catalogue bodies are fixed text for each key; the service does not write new prose for each user. A narrow safety-wording rule can prioritize a human-support notice independently of emotion inference. It is not a clinical detector and does not contact anyone.
        '''),
        ('API and data contracts', '''
        All paths below use the /api/v1 prefix. Protected routes require a Bearer token.

        | Endpoint | Purpose |
        |---|---|
        | POST /auth/register and /auth/login | Create account or obtain a token |
        | POST /analyze | Text, mode, save choice and optional notice version |
        | POST /emotions/upload | Supported file plus analysis options |
        | POST /recommend | Owned analysis ID or temporary text preview |
        | POST /recommendations/{id}/feedback | accepted, rejected or pending |
        | POST /recommendations/{id}/comment | Save, edit or clear private written feedback |
        | GET /recommendations/history | Paged owned saved cards |
        | GET /recommendations/analytics | Personal counts, rate and daily trend |
        | GET /history and /history/{id} | Owned journal summaries and saved detail |
        | DELETE /history | Remove the account's live history and linked records |

        ```json
        {
          "text": "I am worried about tomorrow and frustrated by the delay.",
          "mode": "mixed",
          "save": true,
          "notice_version": "wellness-v1"
        }
        ```

        A response separates baseline, transformer, recommendations, save state and canonical analysis_id. Temporary suggestions have no saved card ID and cannot collect persistent feedback. Saved cards expose catalogue key, title/body/reason, emotion tags, decision and current comment. docs/API_REFERENCE.md and /docs provide the full current contract.
        '''),
        ('Persistence, privacy and feedback behaviour', '''
        1. Authenticate the account and validate the analysis request.
        2. Run the chosen analysis and select catalogue suggestions.
        3. For successful saved analysis, persist the journal, linked model result, cards and applicable processing receipt.
        4. Render current analysis and optional cards; no persistence is performed for a temporary preview.
        5. Store accepted/rejected/pending decisions only for an owned saved card.
        6. Retrieve original saved results and current feedback from history without running the model again.

        Selecting an already-selected decision again clears it to pending. Repeating an identical backend decision is a no-op; changing it records a decision event. Written comments are separate, up to 1,000 characters; empty text clears the current comment without changing the decision. The application does not retain comment revisions.

        Saved-card generation is idempotent for the same owner, analysis and catalogue key. Deleting history removes linked suggestions, decisions, comments and receipts. Account deletion requires the current password, removes linked live data transactionally and invalidates old tokens through the database-backed authentication check. Backup retention remains an operational responsibility.

        Processing notices and explicit Analyze/Save actions explain the storage choice without introducing consent checkboxes. Authorization always uses the current account, not a user ID supplied by the browser. Administrator views contain aggregates and do not expose private journal or feedback text.
        '''),
        ('Interface, history and analytics', '''
        The same reflection form offers VADER-only and mixed analysis. Results show VADER sentiment separately from the emotion model, with ranked scores and a relative emotion mix. Recommendation cards keep a stable layout when feedback is selected and permit changing or clearing decisions.

        ![Current saved analysis showing original sentiment and emotion scores](../output/milestone4/screenshots/saved-analysis.png)

        Personal summaries include most frequent predicted emotions, label distribution, weekly/monthly trends, journal history and recommendation feedback. An entry can contribute to more than one label; distribution slices use total selected labels while summary percentages can use mixed-entry counts. Neither is model accuracy.

        Personal answered-only acceptance is accepted / (accepted + rejected); pending is excluded. Admin generated-card acceptance is accepted / all generated saved cards and includes pending in the denominator. The UI identifies each definition. These are feedback summaries, not evidence of health outcomes.
        '''),
        ('Setup and end-to-end demonstration', r'''
        Follow docs/DEPLOYMENT.md to configure PostgreSQL, persistent SECRET_KEY, frontend API URL, VADER data and the local emotion artifact. From the repository root:

        ```powershell
        .\backend\start.ps1
        ```

        In a second terminal, run npm ci and npm run dev from frontend. Sign in with a disposable demonstration account and explain whether the next request will be saved. Submit a mixed reflection, inspect scores and suggestion reasons, then save a valid entry.

        Accept one card, reject another, click a selected option again to clear it, and save a short written comment. Refresh and reopen history to show persistence. Compare the feedback totals before and after clearing a decision. Confirm another account cannot access the record. End by deleting the demonstration account or history.

        The Milestone 4 recording demonstrates the integrated real API/PostgreSQL workflow with synthetic text. It is current evidence for these shared services, not a reconstructed recording from an earlier milestone date.
        '''),
        ('Integration tests, error recovery and performance', '''
        The final cumulative regression suite contains 124 passing tests and the frontend production build passed. Eight dedicated Milestone 4 PostgreSQL tests and 28 real browser/API checks exercise the integrated application; these totals overlap with milestone features and must not be added as independent accuracy measurements. Earlier milestone-specific integration notes remain in docs/MILESTONE_3.md.

        | Scenario | Behaviour and recovery |
        |---|---|
        | Expired or missing token | 401; sign in again |
        | Another user's card or entry | Owner-scoped lookup denies disclosure |
        | Invalid feedback / malformed text | Validation error; correct the request |
        | Unavailable mixed model | Explicit unavailable result; fix artifact/dependencies and retry |
        | Inference queue at capacity | Retryable overload rather than false success |
        | Invalid upload | Explicit rejection; use supported readable input |

        The HTTP target is p95 below 500 ms at a defined load, not a mean response below 500 ms. Historical five-concurrent mixed measurements varied; later rechecks reached approximately 606-679 ms. Consistent sub-500 ms compliance is therefore not claimed. Route, model, warm-up, input length, concurrency and hardware must accompany each run.

        API dashboard response times are server measurements across observed routes and reset per process. A mixed batch completing 500 entries in 100.80 seconds is a separate Milestone 4 throughput measurement and does not establish HTTP p95. Test/demo traffic is not user satisfaction evidence.
        '''),
        ('Limitations, future scope and conclusion', '''
        Recommendation relevance depends on imperfect emotion predictions and a small fixed catalogue. Feedback is stored, not automatically learned. A support notice is narrow wording-based messaging rather than a risk assessment. The current six-emotion classifier's descriptive test macro F1 remains 74.10%, and model mistakes can affect card selection.

        Private data is stored in PostgreSQL without application-level field encryption. Production operation needs HTTPS, secret management, durable monitoring, tested backups and explicit schema migrations. Process-local telemetry is not shared across workers. Remote deployment and CI execution are not claimed by this local report.

        Milestone 3 delivers authenticated analysis-to-suggestion workflows, persistent editable feedback and personal trends. Future work can improve catalogue coverage through human review, test relevance on independently collected examples and address concurrent latency without weakening access controls or obscuring model uncertainty.
        ''')
    )


def main():
    titles = {1: 'Project Foundation, Preprocessing and Sentiment Baseline',
              2: 'Multi-label Emotion Identification and Model Evaluation',
              3: 'Recommendations, Feedback and Secure API Integration'}
    folder = ROOT/'output/documentation'
    folder.mkdir(parents=True, exist_ok=True)
    for number, builder in [(1, milestone1), (2, milestone2), (3, milestone3)]:
        content = [(title,body.replace('\\\\','\\')) for title,body in builder()]
        # Keep editable sources beside existing implementation notes.
        markdown = (f'# MoodMentor - Milestone {number} documentation\n\n'
                    f'AI-Based Employee Wellness Management Platform\n\n'
                    f'Prepared by: **{AUTHOR}** | 30 November 2026\n\n'
                    + '\n\n'.join('## '+title+'\n\n'+body for title, body in content)+'\n')
        (ROOT/f'docs/MILESTONE_{number}_DOCUMENTATION.md').write_text(markdown, encoding='utf-8')
        pdf(content, milestone=number, subtitle=titles[number],
            destination=folder/f'MoodMentor_Milestone_{number}_Documentation.pdf')
    # A small, portable documentation download independent of the large model bundle.
    with zipfile.ZipFile(folder/'MoodMentor_All_Milestones_Documentation.zip','w',zipfile.ZIP_DEFLATED) as archive:
        for number in range(1,5):
            report=(folder if number<4 else OUT)/f'MoodMentor_Milestone_{number}_Documentation.pdf'
            archive.write(report,report.name)
            source=ROOT/'docs'/('MILESTONE_4.md' if number==4 else f'MILESTONE_{number}_DOCUMENTATION.md')
            archive.writestr('docs/'+source.name,source.read_text(encoding='utf-8').replace('../output/milestone4/','../assets/'))
        for name in ['DEPLOYMENT.md','API_REFERENCE.md','ARCHITECTURE.md','LIMITATIONS.md','MILESTONE_4_REVIEW.md']:
            archive.write(ROOT/'docs'/name,'docs/'+name)
        for directory in ['screenshots','diagrams']:
            for image in (OUT/directory).glob('*.png'):
                archive.write(image,'assets/'+directory+'/'+image.name)
        archive.writestr('START_HERE.txt',
            'MoodMentor documentation - Hrishikesh D. Nayak\n'
            'Open the four milestone PDFs. Editable Markdown is in docs; assets contains the referenced figures.\n'
            'Prepared 30 November 2026 from the current repository and saved evidence.\n')
    print('Created Milestone 1, 2 and 3 PDF reports and editable Markdown sources.')


if __name__ == '__main__':
    main()
