# Personalized AI creator and automated production studio

**Research decision for Reel Studio on an Apple M3 Pro with 18 GB of unified memory**

Build a creator workflow around an editable script, recorded performances and graphics timed to speech. Start with a Technology explainer. The first useful result is an accurate, well-paced video in the creator's own style. A synthetic presenter earns screen time only when it performs well against real footage.

This is a research proposal. No new models were run, creator profiles enrolled or footage uploaded. Published numbers below belong to their authors. The acceptance criteria are proposed targets.

## What to borrow from existing products

| Product | Evidence | Decision for Reel Studio |
| --- | --- | --- |
| [HeyGen Video Agent](https://help.heygen.com/en/articles/12402907-how-to-get-started-with-video-agent) | A prompt becomes a plan, script, voice, presenter and edited visuals. A new Video Agent render can incur full-duration charges even for a single changed scene. | Use a similarly short creation flow. Save completed shots so changing one diagram only requires rendering the affected visuals and reassembling the master. |
| [HeyGen Digital Twin](https://help.heygen.com/en/articles/18966997-create-your-best-digital-twin-avatar-6-filming-guide-tips) | Recommends separate voice capture and representative performances for each delivery style. | Record a short technical explanation, an energetic opener and a calm conclusion separately. Keep the camera and lighting fixed within a set. |
| [Synthesia Personal Avatars](https://docs.synthesia.io/docs/personal-avatars) | Its legacy recorded-video avatar repeats real movements. Its photo avatar generates movement from speech. | Let the creator see which shots use real performance, modified lips, a generated portrait or graphics. Preview the weakest transition before a long render. |

## What personalization should mean

| Layer | Inputs that the creator chooses | How to verify |
| --- | --- | --- |
| Editorial voice | Three to five example explanations, preferred openings, terms, rejected phrases, technical depth | Compare two blind scripts on a new topic. Check examples, unsupported claims and whether the creator would say it. |
| Speaking voice | A clean reference, exact transcript, pronunciation dictionary and an unused test recording per language | Listen to unfamiliar text, numbers, names, code and language switches. Compare against the unused recording. |
| Appearance | One neutral front photo for portrait tests and a few short waist-up takes with hands visible | Inspect teeth, jaw, blinking, glasses, facial hair and head turns at normal playback and in close-up. |
| Body language | Natural pauses, a comparison, counting, pointing to each side, neutral resting poses | Check that the gesture peaks on the intended word and points at the correct object. Reject loops and abrupt resets. |
| Studio style | Approved background, colors, type, diagram conventions, screen layout and pacing | Check readability on a phone and a laptop. Recompose graphics for vertical exports. |

Start with reference conditioning and approved writing examples. Fine-tuning is unnecessary for the first decision. Save explicit edits such as “define acronyms before using them” as reviewable preferences. Keep personal memories, opinions, endorsements and first-person claims out unless supplied or approved by the creator.

## Local model choices and caveats

**Voice.** [Qwen3-TTS Base](https://huggingface.co/Qwen/Qwen3-TTS-12Hz-0.6B-Base) is an English candidate. Its ten listed languages exclude Hindi and Urdu. [OmniVoice](https://huggingface.co/k2-fsa/OmniVoice) supports reference-based speech and [lists Hindi, Panjabi and Urdu](https://github.com/k2-fsa/OmniVoice/blob/master/docs/languages.md). Include [Chatterbox Multilingual](https://huggingface.co/ResembleAI/chatterbox) as a Hindi challenger. Neither a language listing nor a short clone demo establishes natural Hinglish. Compare different spellings of technical terms and preserve the approved spoken version.

**Timing.** The [Qwen3 ForcedAligner](https://huggingface.co/Qwen/Qwen3-ForcedAligner-0.6B) lists fewer languages than Qwen3-ASR. Use it on supported speech. For Hinglish, render one phrase at a time with known boundaries, compare the local transcription with the script, then check key word timings against labeled audio. Use whole-phrase animation when word timing is uncertain.

**Face.** [Ampixa](https://github.com/Ampixa/talkinghead) reports an earlier M3 Pro render loop of 39.9 ms per frame at 25 fps. Its documentation also notes an M3 Pro Neural Engine decoder issue. Verify the selected compute path and resulting images. Nods and tilts do not animate hands. Its [model card](https://huggingface.co/ampixa/talkinghead) describes English and Nepali testing, frontal pose constraints and appropriate use. Test with the creator's own recorded words and consent.

**Recorded performance.** [MuseTalk on Mac](https://github.com/barnent1/musetalk-mac) publishes M3 Ultra figures. A separate [MLX implementation](https://github.com/xocialize/musetalk-mlx) is worth benchmarking on the actual machine. The [upstream model card](https://huggingface.co/TMElyralab/MuseTalk) allows commercial model use but directs commercial users to the HDTF owner. Resolve this before selecting it for monetized production. The [LatentSync MLX port](https://github.com/sb1992/latentsync-mlx) documents 512-pixel mask artifacts and uses InsightFace. Check individual [face model rights](https://github.com/deepinsight/insightface/blob/master/python-package/docs/model_zoo.md) before use. Keep an export path that uses real presenter takes and narration over graphics.

**Gestures.** [MediaPipe Pose](https://developers.google.com/edge/mediapipe/solutions/vision/pose_landmarker) and [Hands](https://developers.google.com/edge/mediapipe/solutions/vision/hand_landmarker) can index recorded gestures by hand position, direction and timing. Find matching takes, start from neutral poses and cut to a graphic when the gesture would repeat. [PersonaGesture](https://arxiv.org/abs/2605.06064), [PersonaGest](https://arxiv.org/abs/2605.07252) and [EMAGE](https://arxiv.org/abs/2401.00374) explore generating motion. They do not establish that new photorealistic footage of this creator can be rendered reliably on an 18 GB Mac.

**Graphics.** Benchmark [HyperFrames](https://github.com/heygen-com/hyperframes) against our existing Three.js and FFmpeg approach using the same diagram. Disable [optional telemetry](https://github.com/heygen-com/hyperframes/blob/main/docs/faq.mdx), bundle fonts and scripts, and block network access during rendering. Use approved templates with validated data. Never execute arbitrary model-generated JavaScript or shell commands. Reserve Blender for spatial explanations that benefit from depth.

## First pilot — how two AI agents exchange a task

Use an illustrative request, response and timeout. Explain that this is one design. Keep every displayed identifier and status consistent with the example. Generate the following from a reusable template rather than a hand-edited timeline.

| Time | What the viewer sees | What determines the cut |
| --- | --- | --- |
| 0–6 s | Real presenter asks how an agent knows whether a task succeeded | End of the question |
| 6–17 s | A request moves from agent A to agent B with a task ID | Spoken word “request” |
| 17–27 s | Acknowledgment appears before the actual result | Narration distinguishes acceptance from completion |
| 27–34 s | Creator makes a comparison gesture beside the two states | Gesture aligns with the labels |
| 34–47 s | A timeout triggers a status check using the same ID | Emphasize how to avoid duplicate work |
| 47–55 s | A worked example resolves to one result | Result is visible before the takeaway |
| 55–60 s | Presenter delivers the final distinction | Leave time to absorb it |

Make three versions with the same wording, diagrams and audio. A uses the real recorded performance. B replaces the close-ups with a portrait avatar. C uses recorded body footage with lip synchronization. Use a consented alternate take for C. Evaluate voice cloning separately first, then test it with the winning visual treatment. Include a fourth graphics-only control if the presenter distracts from comprehension.

## Production flow and ownership

1. Choose the current niche and creator. Enter a topic, script or approved source documents. Flag unsupported claims and mark any required research before writing a first-person script.
2. Show a single editable plan with sample voice, scene thumbnails, supporting evidence, approximate time and processing location. Offer one primary action, **Generate preview**.
3. Record or synthesize spoken phrases. Use the actual audio durations to time graphics, cuts and subtitles. Each shot stores the approved script revision, audio, presenter take, layout, visual cues and source references.
4. Render previews and finals in separate stages. Give Temporal stable shot identifiers and resumable activities. Run one heavy model at a time. Store revisions in PostgreSQL and media in niche-specific directories. Pass opaque IDs to jobs and keep voice samples and face data out of workflow history and logs.
5. On a correction, replace the affected audio and visuals, shift downstream timing and reuse unrelated footage. Provide a side-by-side preview and undo. A changed voice, identity or final timeline invalidates any previous publishing approval.
6. Save the master into Reel Studio as a versioned source. Hand off to the editor, clipping and publishing only on request. Keep a link back to the editable production.

Start with one local owner. Scope profiles, embeddings, rejected takes, preferences, caches and exports to a niche. Require deliberate enrollment for another niche. Protect profile keys with Keychain. Support revocation, cancellation of queued uses, deletion of derived assets and an explanation of what remains in exported or published videos. Test cross-niche reads, retries, cached previews and deleted profiles. A separate authentication design is necessary before allowing independent users.

Keep synthetic media status attached through export and clipping. [YouTube](https://support.google.com/youtube/answer/14328491?hl=en) distinguishes cloning one's own voice for narration from realistic simulated performances. Reel Studio already sets the YouTube disclosure field from a publishing option. Default it from the approved production and verify the result. [Meta](https://about.fb.com/news/2024/04/metas-approach-to-labeling-ai-generated-content-and-manipulated-media/) also labels realistic AI content. Confirm the Instagram publishing path can carry the required disclosure or route to manual publishing.

## Decision before the eight-minute episode

- Run at least three trials per candidate on the same clips. Include a cold start and repeat runs. Record model revision, hardware, language, duration, resolution, total elapsed time through encoding, memory pressure, swap growth, peak disk use, failures and manual fixes. Keep all attempts.
- Ask the creator and independent reviewers to score naturalness, resemblance, gesture relevance, visual clarity and comprehension without knowing the model. Use an independent language reviewer for mixed speech. Compare audio alone before showing the face.
- Proposed gates for the 60-second pilot are zero incorrect technical claims or critical name and number substitutions, no obvious face or gesture glitches, at least 4/5 median naturalness, and successful regeneration of one diagram without repeating speech synthesis. Record whether viewers can explain the difference between acceptance and completion.
- Require a successful restart after interruption, rejection of every attempted cross-niche read or write, and a generation run with network access disabled after model setup. Verify disclosure without publishing a public post.
- Proceed to two minutes and then eight minutes only after checking repetition, long-form voice drift and sustained memory pressure. If the digital presenter fails, continue with real openings, narrated visuals and recorded closes.
