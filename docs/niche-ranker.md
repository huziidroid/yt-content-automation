# Local clip ranking

## Use it

1. Open a niche and choose **Get Clips**. Under **Clip settings → Learning**, both **Your reviews** and **Watch data** start on for new clips. Your choices guide the model. Consistent eligible watch history can move a clip ahead of the review model’s choice. See [how these signals combine](local-feedback.md). A single account is selected automatically. Existing projects keep saved settings.
2. Pick **Niche only** or one account. These are separate histories. Request at least two clips. Keep a clip you like and reject another from that same generation. Leaving a clip unreviewed is neutral.
3. Under **Suggested clips**, see how many matching recordings were available before that run. Use the same audience and content settings on later runs. If automatic language detection is uncertain, choose a spoken language. A specific prompt takes priority.
4. Turn off Your reviews to skip this model. Turn off both switches for standard ranking. Reset local learning in **Settings → Niche** to begin a new period. Past edits stay unchanged.

## What learns

The [local ranker](../backend/app/modules/clipping/ranker.py) fits a regularized pairwise logistic regression on this Mac. It rebuilds weights from current eligible editorial decisions in the existing worker. There is no shared checkpoint, permanent model file, network call, separate training queue or new database table. YouTube and Instagram measurements are excluded from model training. The existing manual rules and three-recording hook votes remain independent of this model.

The model uses opening type, story structure, layout, speaker tracking, duration, timing of the strongest visual or audio moment and fraction cut. Titles, transcripts, account identifiers, editorial score and previous rank are excluded from the feature vector. Scores and original order are used to enforce quality limits and evaluate the baseline.

- Only completed clip generations with Your reviews enabled in the current niche, learning period and exact destination can contribute. Matching uses content setting, detected genre, language, ratio and framing. Auto and explicit content settings stay separate. Deleted projects, manual revisions, warned clips and the current recording are excluded. Shared database connections use transaction-local ownership and forced row security.
- Read at most 400 candidate decisions. Take one pair per recording from a single generation, using the earliest-ranked eligible Keep and Reject. Match source identity by asset, source record or link hash. A re-encoded upload with a different digest and no shared source identifier may count separately.
- At 12 independent pairs, fit on the older examples, reserving the latest four. Require at least three correct preferences out of four and a strict improvement over original ordering. Four pairs provide a small safety check. They cannot establish audience impact.
- The review model can consider one extra candidate. It moves at most one clear preference among checked candidates within five points of each clip it passes. Preserve original quality scores. A tie, uncertain model, missing language or stale scope leaves the standard order in place or stops a stale preview.
- A submission cutoff excludes future reviews and late changes. Recheck scope and the active model before committing the preview. Release database locks during rendering. A new retry after account removal or a reset uses the original settings without old ranking inputs. It cannot reuse a personalized shortlist from the invalidated scope.

## Verification on the M3 Pro

Apple M3 Pro, 18 GiB, local PostgreSQL. The two live niches had zero Keep or Reject decisions. Disposable review labels were used for all training. No benchmark examples were added to live projects. The independent reviews covered ownership, concurrent updates, retry behavior, account removal, language handling, resource use and benchmark interpretation.

### Full worker comparison

Two local, previously unseen 1280 × 720 Hindi pilot videos used corresponding SRT files. A separate Comedy test niche had 20 simulated reviewed recordings favoring earlier peaks. Both arms used the same local source, Fast mode, three 24-second targets, existing preference logic and cached signals. The baseline replayed the worker branch before the ranker. Times include subtitle handling, semantic ranking, rendering and preview checks. Uncached signal analysis is listed separately. These timings exclude speech recognition, queue wait and process startup.

| Recording | Uncached analysis | Existing engine | With model | Selection |
| --- | ---: | ---: | ---: | --- |
| Cloud Mail, 600 s | 20.102 s | 4.375 s | 4.176 s | Same three starts and order |
| A Blender, 120 s | 5.796 s | 4.206 s | 4.357 s | Same three starts and order |

All twelve previews passed the worker checks and had a positive probed duration. No skipped clips. OpenCV logged backend target warnings and completed. One measured pass per arm, baseline first, so there is no speedup claim. A stripped-down timing loop without semantic ranking reordered Cloud Mail. The full worker result above is the relevant comparison.

### Controlled sensitivity and database cost

Each of two independent temporary niches used 200 simulated recording pairs. Gaming favored earlier action and Technology favored later peaks. Tests used 100 unseen motion traces per niche with a shuffled fixed script. These are simulations, not 200 real videos. All 21 Gaming changes and 17 Technology changes moved toward the assigned preference. The other 162 orders stayed unchanged. The simulated goal is directly related to a model feature. This checks direction and isolation, not editorial quality or retention.

| Measure | Gaming | Technology |
| --- | ---: | ---: |
| Warm read and fit median / p95, 60 runs | 19.69 / 21.33 ms | 19.24 / 20.99 ms |
| Existing cached ranking median | 1.124 ms | 0.894 ms |
| Cached ranking with fitted model median | 1.157 ms | 0.910 ms |

Fit time is per lookup. The worker can fit at ranking, preview selection and final validation. PostgreSQL EXPLAIN ANALYZE took 11.13 ms for the Gaming lookup with 400 decisions. It used draft, event history, job and project indexes. The sort used 228 KiB. The limit bounds rows returned, not the total work on a larger library.

### Reproduce

Run `make types` and `STUDIO_TEST_POSTGRES=1 STUDIO_TEST_TEMPORAL=1 STUDIO_TEST_INSTAGRAM_LOOPBACK=1 make check`. From backend run `STUDIO_TEST_POSTGRES=1 PYTHONPATH=. .venv/bin/python ../tests/benchmarks/niche_ranker.py`. The [benchmark](../tests/benchmarks/niche_ranker.py) removes its disposable schema and temporary media. Local pilots are optional. Missing media is reported and skipped. See [browser setup](analytics-release.md) for the isolated test server.

269 backend and architecture tests passed, along with 15 selected browser cases. Tests cover conflicting niche and account preferences, concurrent reads on reused connections, opt-out, deduplication, reset, late votes, changed recordings, language, account removal, stale attempts and the user-facing result. These tests found no cross-niche influence. This local workspace assumes a trusted operator with access to the Mac.
