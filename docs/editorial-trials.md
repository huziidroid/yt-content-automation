# Editorial iteration on M3 Pro

The test Mac has 18 GB of unified memory. All processing used local recordings, local models and FFmpeg. The direct comparisons used the same public playback samples as the [previous trial](audio-and-visual-trials.md). No test clips were sent to a provider.

## Gaming and editing

The rejected cut began at 2650 seconds. It ended with an inventory screen and an unresolved title card. The Studio pass now compares the peak subject with three distinct later pictures spanning up to nine seconds. It can return fewer suggestions when the alternatives show routine play or menus. This filter applies to unprompted gameplay without dialogue. A text search or a spoken story keeps its own ranking.

In a six-event check, the model identified the 599-second encounter as action with a visible result and the old 2654-second pick as leading into a menu. It called the flowers a menu, which still suppressed a false highlight. It missed the jump scare near 2227 seconds. A reviewer found that alternative independently.

The model selected one 15-second candidate beginning at 595 seconds. The three playable openings begin at 595, 597 and 598.4 seconds. The suggested 597-second start leaves two seconds before the encounter. The editor accepts a selected opening only if it belongs to the draft. Other clips use complete sentence boundaries when possible. The app renders up to three versions and keeps removed intervals out of playback.

| Result | First edit | Reviewed edit | Reviewer changes |
| --- | ---: | ---: | --- |
| Two encounters | 11.7 s | 10.0 s | Chose the recommended opening, took out 1.7 s of traversal, lowered repeated footsteps and kept the second hit and aftermath |
| Jump scare | 9.0 s | 5.2 s | Shortened the reaction and kept the abrupt reveal. This clip contains a jump scare. |

Both final edits use manually timed synthetic sound effects and a short headline. They contain no downloaded soundtrack, narration or music. They are saved as separate revisions on the local trial project. Automatic Get clips does not author those effects or headlines. The low-light layout enlarges the action to about 69% of portrait height and lifts shadows. The two trial exports measured 5.00 and 2.51 seconds respectively for render plus verification and were also exported through Temporal. Both decoded in full. Their audio and video length differences were 23 and 28 ms. These measurements do not assess lip sync.

The new camera plan eases moderate continuous subject changes over 380 ms. A source cut or a large speaker change still switches directly. A 30-second interview preview starting at 156 seconds had four camera changes. The automatic review checks dark or static openings, audio presence, fast captions, caption edges and nearly static endings. It sampled 22 and 12 frames from the two finished gaming clips, with audible sound and no warnings. The 31.84-second podcast export had one fast caption. These checks cannot predict retention.

Compared with the [Kixy examples](https://kixy.ai/tools/kick-clip-maker), the source remains dark and the active picture occupies less space. The [AI Minecraft example](https://www.youtube.com/watch?v=74YJekhNqxI) exposes its creature clearly in daylight at 2.5 s. Our first encounter reaches the player at about two seconds in low light. The [AI podcast reference](https://www.youtube.com/watch?v=erdlNQHO3Ew) places speakers in a small landscape band. The local screen-share export uses two larger camera tiles above a legible headline and a complete chart, with fine print still hard to read. This is a visual comparison across different sources. No direct quality or audience win has been established.

## Independent speech references

Two independent reviewers each transcribed three excerpts by ear before seeing recognizer results. All came from the local Hindi interview with Akshay Kumar. Group A contains 12-second excerpts at 557.1, 1464.3 and 2902 seconds. Group B contains 14-second excerpts at 841, 1726 and 3035 seconds. The latter set was held back while spelling rules were adjusted. Identical audio was used for all decoders. No reference words were supplied as hints.

| Local configuration | A, 89 words | B, 104 words | Total edits / 193 words |
| --- | ---: | ---: | ---: |
| Whisper large-v3 Turbo | 29 | 48 | 77 (39.9%) |
| Qwen3-ASR | 16 | 31 | 47 (24.4%) |
| Qwen3-ASR, sustained pauses and cleanup | 10 | 30 | 40 (20.7%) |

The initial pause-split system had 11 edits on group A. The final spelling change accounted for one fewer error. A Hindi-only instruction gave 15 and 31 edits. Removing the language hint gave 22 and 30. We kept explicit Hindi decoding. The final path took 4.45 and 4.50 seconds after model load for the two groups. These are short tests from one recording. Strict word distance counts alternate scripts, compound spelling, clipped boundaries and faint acknowledgments. There are also genuine wrong words and missed phrases. Review important names, numbers and quotes before publishing.

## Music

The built-in library now offers four arrangements from three public-domain works. In addition to Bach, there are short synthesized themes from the [1888 Grieg manuscript](https://imslp.org/wiki/Peer_Gynt_Suite_No.1,_Op.46_(Grieg,_Edvard)) and [Beethoven’s Ninth, Schott 1867](https://imslp.org/wiki/Symphony_No.9,_Op.125_(Beethoven,_Ludwig_van)). These are local performances of older scores.

The installed MLX Audio package did not include the proposed ACE-Step 1.5 loader. The alternative ACE Music V1 Flash package required about 10.5 GB of model files. Its transfer was stopped and the partial files removed. The measured alternative is [Magenta DrumsRNN](https://magenta.tensorflow.org/js-announce), a symbolic percussion model. No complete song or vocals were generated. The model and browser runtime occupy about 15 MB. Inference used Chrome CPU with every request routed to local files.

At 120 BPM, a 128-step continuation represents 16 seconds. A four-hit seed produced only one distinct bar at two of three temperatures. A syncopated seed produced 92, 84 and 110 events in 1.283, 1.228 and 1.240 s. There were two, two and seven distinct bars respectively. These are single stochastic runs. Keep music optional. Speed alone does not justify applying a beat to every clip.

## Performance and verification

| Recording | Input | Cached job | Drafts | Opening previews |
| --- | ---: | ---: | ---: | ---: |
| Minecraft | 44m 26s | 7.10 s | 1 | 3 |
| Business podcast | 39m 56s | 13.44 s | 3 | 5 |
| Celebrity interview | 46m 32s | 4.93 s | 3 | 0 |

All seven drafts decoded. Job times include queue overhead and use existing analysis. They exclude download and first-run inference. The PostgreSQL benchmark used 10,000 jobs and drafts each, with 250 projects. Queue, project and pending query p95 times were 0.719, 0.374 and 0.402 ms. The queue history records both final export jobs. The change adds no tables or per-frame database writes.

Two independent reviews led to fixes for repeated outcome frames, cuts across openings, overlapping playback, export and preview color differences, and preserving the chosen starting point. The final run passed 118 automated tests, lint, production build and four targeted browser checks.

### Reproduction

Run with local media and installed models. The reference file is a JSON array of independently written transcripts in the same order as the 16 kHz mono WAVs. The drum model directory contains the local Magenta 1.23.1 browser bundle as magenta.js and the drum_kit_rnn checkpoint. No benchmark contacts a hosted inference service.

```sh
STUDIO_TEST_POSTGRES=1 make check
make benchmark
node tests/benchmarks/drums.cjs "$HOME/Library/Application Support/ReelStudio/models/drum-kit-rnn"
cd backend
PYTHONPATH=. HF_HUB_OFFLINE=1 .venv/bin/python ../tests/benchmarks/natural_speech.py "$REFERENCE_JSON" "$WAV_DIR"/*.wav
PYTHONPATH=. .venv/bin/python ../tests/benchmarks/clip_batch.py --decode "$JOB_ID"
cd ../clients/web
STUDIO_OPENING_PROJECT="$GAME_PROJECT" STUDIO_SOUND_PROJECT="$GAME_PROJECT" pnpm test --grep 'Compare rendered|Preview a public|Quick settings|Studio options'
```
