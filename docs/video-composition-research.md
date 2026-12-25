# How to compose videos locally from a niche

**Production research for yt-content-automation · 24 December 2026**  
Target machine checked locally · Apple M3 Pro · 14 GPU cores · 18 GB unified memory

## Recommendation

Use **four ways to plan a video and one way to finish it**. A niche identifies the audience and subject. The format determines what sets the timing. Each path produces an editable list of shots with exact cues for picture, speech, graphics and sound. A local renderer assembles those decisions into a movie.

| Format | What determines the cut | What a local model contributes | What must stay under editorial control |
| --- | --- | --- | --- |
| Narrated Short | A phrase, pause or reveal in the recorded voice | Topic selection, script, narration, illustrations and selected moving shots | Factual claims, demonstrations and when the answer appears |
| Cinematic story | A change in action or emotion | Storyboards, reference images and moving takes | Shot order, geography, props, performance and continuity |
| Footage highlights or commentary | An event in the source recording | Transcription, finding possible highlights, commentary and crop suggestions | Original timing, evidence, attribution and the result |
| AI cartoon | The pose that makes an action or joke readable, plus any dialogue | Character design, backgrounds, expressions, key poses and animated takes | Character identity, timing, contact between objects and the punchline |

**Scope.** The proposals below assume local inference and rendering after setup. Discovery can use an approved offline collection or fresh public research, depending on the niche. An offline run cannot establish a current trend without fresh input. The proposed output is a reviewable video. No software installation, benchmark run, scheduled task or upload is part of this research.

## What working creators and tools teach us

| Observed practice | Production decision |
| --- | --- |
| [Phil Edwards](https://theexplainers.substack.com/p/making-the-trivialnontrivial-how) collects the documents and visuals that make a story worth telling as he researches it. [Jenny Hoyos](https://blog.youtube/creator-and-artist-stories/youtube-shorts-deep-dive/) designs the first second of a Short to earn attention. | Select a question, its opening image and its payoff together. Reject a topic if we cannot show the answer. |
| [Kurzgesagt](https://kurzgesagt.org/what-we-do?visit=videos) researches claims, drafts the script, sketches visuals and times animation to the voice. [Animate Your Science](https://www.animateyour.science/post/how-to-create-a-science-animation-behind-the-scenes-at-animate-your-science) previews storyboard panels against narration. | Make a cheap, timed storyboard called an **animatic** before spending time on polished motion. |
| [Stanford QuickCut](https://graphics.stanford.edu/projects/quickcut/) matches narrated events to raw footage. [Adobe B-Script](https://research.adobe.com/publication/b-script-transcript-based-b-roll-video-editing-with-recommendations/) studied transcript-based editing with 110 participants. | Record what the viewer must see and the corresponding phrase or event. The editor can choose where a shot starts and ends around that anchor. |
| [Short Video Maker](https://github.com/gyoridavid/short-video-maker) connects speech, captions, stock footage and Remotion. A [MoneyPrinterTurbo issue](https://github.com/harry0703/MoneyPrinterTurbo/issues/1019) documents a render where visual topics appeared out of order. Ordering the search terms improved the edit but left exact synchronization unresolved. | Assign media to specific passages. If footage is missing, use a purposeful diagram, rewrite the line or flag it. Unrelated filler fails the edit. |
| The [ANCESTRA production team](https://blog.google/innovation-and-ai/models-and-research/google-deepmind/ancestra-behind-the-scenes/) used references, generated candidate shots and conventional compositing. [Roger Wong](https://rogerwong.me/2026/01/directing-ai-how-i-made-an-animated-holiday-short) reports averaging four takes per shot on one animated short. | Keep approved images, generate alternatives only for difficult shots and budget for rejected takes. Measure our own acceptance rate before setting a schedule. |
| A [cartoon production breakdown](https://magazine.reallusion.com/2025/07/03/using-ai-tools-to-speed-up-cartoon-animator-workflow/264/?noamp=mobile) describes preparing reusable face parts, rigs and props. [FairyGen](https://arxiv.org/abs/2506.21272) treats character appearance and motion as separate problems. | Compare fully generated animation with a reusable character rig. Test the same character in a second story before committing to a series. |

## From a niche to a rough cut

1. **Set the brief.** Define the intended viewer, language, subject boundaries, recurring characters or voice, available footage, permitted sources, length range, orientation and time budget. Keep the format selectable. A car channel can use all four formats below.
2. **Find a story.** Collect questions, unusual moments, opposing explanations or a character's problem. Sources can include viewer comments, a saved topic list, recent recordings and [YouTube Studio search gaps](https://support.google.com/youtubecreatorstudio/answer/11962757?hl=en) where available. Review similar videos for unanswered questions. Keep a history of stories, openings, payoffs and assets already used.
3. **Prove the idea is filmable.** For each candidate, specify a first image, what changes and the last image. Check evidence, access to media, originality and feasibility. Choose the strongest idea with a visible payoff. Skip the run if all candidates repeat older work or lack support.
4. **Prepare the source material.** For factual work, pair claims with passages, dates and links. For footage, identify the original file, in/out times and context. For fiction, define the world, cast and what can change. Save permission or license details separately from factual sources.
5. **Write in two columns.** Put the words or action beside what the viewer sees. Each beat should reveal evidence, clarify cause, change the stakes or deliver a reaction. A beat may need several shots. A single shot may span several sentences.
6. **Fix the timing for this format.** Measure the voice, mark the source event, or time the key poses and camera moves. Use the appropriate recipe below. Decide which moments must coincide exactly and which can overlap.
7. **Play a rough version.** Use panels, low-resolution clips, draft graphics and any timed speech. Watch once muted for visual clarity and once with sound for pacing. Revise until a new viewer can follow the setup and payoff. Replace only the shots that need final generation.

## Four example edits in the same niche

These original examples use cars and racing to isolate the difference between formats. All times are illustrative editorial targets in seconds. Actual timing will depend on the chosen recording and generated assets.

### 1. Narrated Short · Why wheels turn backward on camera

**Method.** Research the answer. Record or synthesize connected phrases with the chosen local voice. Measure the waveform and map the approved script to the words. Align reveals to those cues. A voice change should move the corresponding captions and graphics together.

| Time | Narration draft | Picture and cut |
| --- | --- | --- |
| 0–3 | “The car moves forward. Why do the wheels turn backward?” | Open on an illustrative side view. Show travel direction and a wheel apparently reversing. |
| 3–7 | “A camera only catches the wheel one frame at a time.” | Cut to two adjacent snapshots. Give the viewer time to compare them. |
| 7–12 | “These six spokes look identical. They're sixty degrees apart.” | Enlarge the wheel. Highlight one gap, then clear the highlight. |
| 12–18 | “Between frames, the wheel turns fifty-four degrees forward.” | Temporarily mark one spoke. Trace the real movement clockwise. |
| 18–24 | “Take the mark away. The nearest spoke is six degrees behind.” | Remove the mark. Overlay the two positions and draw the shorter reverse arc. |
| 24–28 | “Now watch the wheel again.” | Return to the opening shot. Let the viewer see the illusion unassisted. |

**Why this edit works.** Generate the setting locally and draw the six identical spokes, labels and angles precisely. In this simplified example, 360° ÷ 6 = 60° and 54° − 60° = −6°. The apparent direction follows the repeated pattern. A persistent mark would spoil the illusion. See [UC Davis on temporal aliasing](https://web.cs.ucdavis.edu/~koehl/Teaching/ECS17/Chapters/Chapter1/wagon.html).

### 2. Cinematic story · The last fare

**Method.** Write a silent scene with a change of expectation. Establish a reference for a yellow cab, wet curb, red umbrella and small brown dog. Create the opening frame of each shot from these references. Review the four frames together, then animate one action per shot. Give each take a little extra time at the ends for trimming.

| Time | Shot | Direction and edit |
| --- | --- | --- |
| 0–4 | Wide, low camera | A yellow cab stops by an apparently empty curb in the rain. Leave a red umbrella at the right edge. |
| 4–7 | Ground-level insert | The umbrella shifts. Cut when its rim lifts. Keep the same curb and direction of light. |
| 7–11 | Close-up | A wet brown dog peeks out and looks left toward the cab. Hold the glance. |
| 11–16 | Interior | Cut directly to the same dog on the back seat watching streetlights slide past. Let the viewer infer the pickup. |

**Motion test.** For the third shot, start with the approved dog under the umbrella. Ask for a fixed low camera, one small head lift, a glance left and a pause. Reject a change of breed, a second dog or a drifting camera. If the entrance into the cab would be hard to animate, the cut already tells the story. Keep this film understandable without dialogue.

### 3. Existing footage · Where the overtake happened

**Method.** Start with an authorized race recording. Mark likely events from commentary, replay markers, changes in position or a visible gap. Use scene detection for possible cuts. A decisive overtake can happen inside a single continuous shot. Check the source before writing commentary. [Aditor](https://github.com/ao-zero/Aditor-ApexLegends-YT-Clip) illustrates event markers in other games, and [PySceneDetect](https://www.scenedetect.com/docs/latest/api/detectors.html) identifies visual boundaries.

| Edit time | Source seconds in a hypothetical recording | Picture and commentary |
| --- | --- | --- |
| 0–2 | Hold frame at 45 | Ask “Would you take this gap?” Keep both cars visible. |
| 2–5 | 39–42 | Establish the approach and relative positions. |
| 5–11 | 42–48 | Play the maneuver uninterrupted at real speed. Preserve the input and position displays if present. |
| 11–15 | 44–46 at half speed | Label the replay. Draw a line showing when the inside lane opens. |
| 15–18 | 48–51 | Return to real time and show the result. State only what the recording establishes. |

**Evidence test.** Two seconds at half speed occupy four seconds. Keep source time separate from edit time. If vertical cropping loses either car, fit the wider shot and use the spare space for commentary. Do not fabricate telemetry, outcomes or a replacement maneuver. If there is no usable recording, skip this format.

### 4. AI cartoon · The wheel wins

**Method.** Design an original mint-green wind-up racer with a brass roof key and a yellow hub on the visible front wheel. Save front, side and three-quarter views, scale, colors, expressions and a track layout. Build the poses first. [Animation Mentor](https://www.animationmentor.com/blog/5-key-steps-for-effective-blocking/) explains how to test the major poses before refining the action and face.

| Time | Action | What must remain consistent |
| --- | --- | --- |
| 0–3 | At the starting line, the racer squints. One wheel wobbles. | Show the yellow hub clearly enough to recognize later. |
| 3–6 | The roof key winds back. The racer crouches on its springs. | Briefly hold the compressed pose just before the light changes. |
| 6–8 | Green light. Only the yellow-hub wheel shoots forward. | The front corner drops. The wheel must disappear from the axle at the same instant. |
| 8–12 | The wheel rolls across the finish line on its own. | Keep it moving left to right. Let the finish ribbon break on contact. |
| 12–16 | Cut back to the stranded racer. It blinks, then cheers for its wheel. | Keep the empty axle visible. Hold the reaction long enough to land the joke. |

**Two production methods worth testing**

- **Fully generated shots.** Generate key poses from the same character sheet, then animate between approved states using local image-to-video. Compare the start, middle and end of each take with the references. Recreate a failing shot from its approved pose to limit accumulated changes.
- **Reusable character animation.** Prepare the body, wheels, eyes and key as separate parts with pivots or bones. Animate spring compression, wheel rotation and contact with the ribbon explicitly. Use generated artwork and motion for sets and secondary action. This takes more setup and gives tighter control over repeat appearances. For dialogue, time each speaker separately and map [Rhubarb mouth cues](https://github.com/DanielSWolf/rhubarb-lip-sync) to the character's mouth shapes.

**Continuity test.** Check that exactly one yellow-hub wheel exists before and after the release. If the generator invents another one, split the action across a close-up and a reaction, or animate that contact using the rig. A wordless first episode tests whether the character can carry a story visually.

## How the four edits become finished videos

Each shot needs a short record of **why it exists, what must happen on screen, what triggers the action, which media supplies it and what the viewer should see at the end**. Store the source range separately from the destination frames. Keep the crop, playback rate, captions, audio cues, continuity notes, origin and selected take with the shot.

For example, the cartoon's release shot occupies frames 144 through 191 at 24 fps. When the light turns green at frame 144, detach the wheel, start the body dropping and start the wheel moving. At frame 192 the next shot should inherit the same wheel, speed and direction. Replacing the background should leave those decisions intact.

| Editing pass | Concrete actions | Reason to revise |
| --- | --- | --- |
| Select takes | Compare takes at playback speed. Match subject, action, framing and exit pose to the next shot. Keep the best usable range. | A beautiful shot fails if it hides the event, changes the character or breaks the story. |
| Cut picture | Set one frame rate. Trim to whole frames. Preserve important motion. Start with straight cuts and overlap audio where it helps the transition. | If a dissolve overlaps two clips by ten frames, account for that overlap once. Check the final frame count against the planned duration. |
| Compose layers | Place base footage or background, foreground subject, masks, diagrams, titles and captions on separate tracks. Match color and lighting across cuts. | Important text, eyes, action or score indicators sit under the platform controls. Check a phone-sized preview. |
| Finish speech and sound | Preserve deliberate pauses. Align caption phrases to spoken audio. Bring down competing sound under speech. Use cleared effects at the action cue. Check levels and listen on a small speaker. | A caption reveals a twist too soon, a name is mispronounced, dialogue clips or a replay repeats the same audio awkwardly. |
| Export and check | Render a small preview first. For a vertical pilot, propose 1080 × 1920 MP4, progressive H.264, AAC-LC at 48 kHz when audio is present. Keep a caption file and source record. | Decode the full export. Flag unexpected silence, black frames, frozen motion, missing assets and audio drift. Whitelist intentional holds. Inspect the actual result on a phone. |

Use measured time for speech and calculate frame boundaries from absolute cue times. Rounding each clip duration separately can shift a later cut. Check the final export visually against the script or event. A technical scan cannot tell whether a scene proves a claim or lands a joke.

References for these passes include [Adobe on overlapping audio](https://www.adobe.com/creativecloud/video/discover/j-cut-and-l-cut.html), [FFmpeg filters](https://ffmpeg.org/ffmpeg-filters.html), [ffprobe](https://ffmpeg.org/ffprobe.html), [YouTube encoding guidance](https://support.google.com/youtube/answer/1722171?hl=en) and [VBench](https://arxiv.org/abs/2311.17982) on dimensions of video quality such as identity, motion and flicker.

## Local candidates for the M3 Pro

These are candidates for a controlled comparison. Availability of a port or checkpoint alone gives no guarantee of runtime, quality or fit on an 18 GB Mac. Test one large model at a time and release it before loading the next. Cache accepted media so small edits do not repeat model inference.

| Job | First option to test | Key question |
| --- | --- | --- |
| Write and inspect | [Qwen3.5-4B, 4-bit MLX](https://huggingface.co/mlx-community/Qwen3.5-4B-MLX-4bit) with [MLX-VLM](https://github.com/Neywa-Labs/mlx-vlm) | Can it turn evidence into a concise script and flag obvious mismatches in sampled frames? Validate every number against its source. |
| English narration and timing | [Kokoro-82M](https://huggingface.co/hexgrad/Kokoro-82M) with [token timing](https://github.com/hexgrad/kokoro/blob/main/kokoro/pipeline.py) where available. [whisper.cpp](https://github.com/ggml-org/whisper.cpp) for transcription and a cross-check. | Does the delivery work at natural speed? Listen for proper names and check cue boundaries. Whisper's word timing is experimental. Evaluate other languages separately. |
| Still artwork and references | [FLUX.2 Klein 4B](https://huggingface.co/black-forest-labs/FLUX.2-klein-4B) via [MFLUX](https://github.com/mflux-community/mflux/blob/main/src/mflux/models/flux2/README.md) | Can reference editing preserve the same dog, racer, color palette and scene geography across angles? Start with quantized weights. |
| Moving shots | [LTX-2.5](https://huggingface.co/Lightricks/LTX-2.5) via [Phosphene's local interface](https://phosphene.video/docs/api/) or the [low-memory MLX port](https://github.com/dgrauet/ltx-2-mlx) | Compare a short text-only prompt with an image-guided take of the same action. Verify portrait support, offline operation, actual resolution, memory pressure and repeatability for the chosen runtime. |
| Repeatable cartoon action | [Blender Grease Pencil](https://docs.blender.org/manual/en/4.2/grease_pencil/animation/introduction.html) with reusable parts, poses and optional mouth cues | Does setup pay off on a second episode? Compare hours of preparation, retakes and hands-on fixes. |
| Assemble and inspect | [Remotion sequences](https://www.remotion.dev/docs/sequence) for frame-based graphics and captions, FFmpeg for trims, mixing, encoding and scans | Can the same approved assets reproduce the intended timing with no new inference? Check the [Remotion license](https://github.com/remotion-dev/remotion/blob/main/LICENSE.md) and model terms for the intended use. |

### What a local generation budget could look like

[Phosphene's published M3 Pro 18 GB measurements](https://phosphene.video/benchmarks/18gb/) give the following medians for LTX-2.5 Balanced. The totals multiply the median by the number of serial attempts. They are planning examples, excluding setup, storyboards, narration, editing, rendering and review. They do not predict the speed of another runtime or a particular portrait shot.

| Five-second take | Reported median | Six shots, one take each | Six shots, two takes each |
| --- | ---: | ---: | ---: |
| 480p | 4 min 25 s | 26 min 30 s | 53 min |
| 576p | 7 min 40 s | 46 min | 1 h 32 min |

The 1080 × 1920 delivery canvas can contain lower-resolution source clips. Upscaling cannot restore missing detail. Measure how the footage looks at delivery size. Runtime choice also matters for privacy and cost. [Lightricks' own desktop app](https://github.com/Lightricks/LTX-Desktop/blob/main/docs/hardware-compatibility.md) documents an API fallback below 24 GB on Macs. Verify the selected runner with the network disabled after downloading its assets.

## What to validate before scheduling

1. **Prove the edit.** Make one rough example per format. Use the same niche to compare them. The narration should match every reveal, the silent film should read without explanation, the highlight should preserve the result and the cartoon should keep the detached wheel consistent.
2. **Test the hardest two shots early.** Try the dog's glance and the wheel release at draft resolution, each with an approved reference. Allow up to three takes per shot in this pilot. If the shot fails repeatedly, simplify the staging or use controlled animation. Log the failure reason. Never silently substitute unrelated imagery.
3. **Compare economics.** Record generation time for accepted and discarded takes, peak memory, swap growth, disk used, hands-on correction time and seconds retained in the edit. Divide total generation minutes by usable seconds. Compare the recurring cartoon's first and second episodes separately.
4. **Test repeatability.** Change one voice line and replace one visual. Only the affected assets and dependent timing should change. Interrupt a run and resume. A duplicate trigger for the same niche, format and scheduled slot should return the existing result.
5. **Decide readiness.** Keep a review package with the MP4, captions when relevant, editable shot list, selected media, sources, model versions and checks. Hold unresolved issues for review. Choose cadence from repeated complete runs including retakes and headroom. [Apple documents](https://developer.apple.com/library/archive/documentation/MacOSX/Conceptual/BPSystemStartup/Chapters/ScheduledJobs.html) that cron skips times when the Mac is asleep or off. A later trigger should detect missed work without creating a backlog of duplicates.

### YouTube checks before any publication

- **Originality.** Vary the actual question, commentary, evidence or story. Compare with recent episodes. YouTube distinguishes [monetization eligibility](https://support.google.com/youtube/answer/1311392?hl=en) from its [spam rules](https://support.google.com/youtube/answer/2801973?hl=en) on flooding the platform with repetitive automated uploads.
- **Media and audience.** Verify rights to footage, voices, sound, models and graphics, including [game publisher permissions](https://support.google.com/youtube/answer/138161?hl=en) where applicable. Evaluate [realistic AI disclosure](https://support.google.com/youtube/answer/14328491?hl=en) and [the intended audience](https://support.google.com/youtube/answer/9528076?hl=en) separately. Cartoon styling alone does not determine whether a video is child-directed.
- **Learning from results.** Once published, compare [stayed to watch and average percentage viewed](https://support.google.com/youtube/answer/12220281?hl=en) across comparable Shorts. Match [retention dips and replays](https://support.google.com/youtube/answer/9314415?hl=en) to the shot list where data is available. Test one change at a time. A replay can signal either delight or confusion.
