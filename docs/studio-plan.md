# Local video studio plan

**First release** — Find promising footage, turn the strongest moments into Shorts and Reels on the M3 Pro, then review and export. AI Wizard is on hold. See [the tested implementation and open issues](release-checks.md) and [Phase 5](phase-5.md).

See the [Phases 1–4 delivery plan](phases-1-4.md) for the monorepo, screens, work packages, dependencies and acceptance tests.

**Architecture** — Use [self-hosted Temporal and PostgreSQL](decisions/0001-temporal-and-postgresql.md) from Phase 1. A local FastAPI server accepts work and a native Python worker executes it. Store video, model weights and intermediate files on the Mac. Use a dark interface with restrained violet and cyan highlights for primary actions, selection and progress.

## What the user sees

**Explore → Clip → Review & Edit → Export**. My Projects keeps the source, candidate cuts, changes and exports together. Users with a recording can start directly in Clip.

The signed-in [Kixy dashboard](https://kixy.ai/dashboard) puts a link field and file upload above recent projects and a trending pick. [Explore](https://kixy.ai/explore) says it updates hourly and shows topic filters, duration, creator, age, views and views per hour. The Interviews filter also returned a fictional job-interview story. A saved list of trusted interview channels would help narrow the search. Selecting a video opened a plan screen. The workflow below is our design.

## Build order

1. **Studio Foundation.** Save projects, source permissions, attribution, transcripts, edit decisions and export records in PostgreSQL. Use Temporal to coordinate the processing steps. Start with one memory-intensive operation at a time. Test cancellation, retry and recovery after a worker restart using the existing interview footage.
2. **Clipping Engine.** Transcribe speech with timestamps. Use the transcript, audio and picture together to find complete moments. Start with interviews and podcasts, then test comedy, demonstrations and sports separately. Return up to three distinct drafts with a reason for each choice and the original time range. Return fewer when the footage is weak.
3. **Explore.** Start with YouTube, saved channels and source links. Offer topic searches, region, language where available, duration and recency. Include a preview, Save, Already used and a path to Clip. Let users browse popular videos for ideas and attach their own or licensed footage for editing. Store permission and attribution with the source.
4. **Lightweight Video Editor.** Open from each draft. Play the surrounding source, trim by transcript or time, change the crop, correct captions, adjust audio and compare versions. Default to original speech, a clean picture and optional subtitles. Preview in 9:16 and export an MP4 plus optional subtitle file. Keep the original untouched.
5. **External model connections.** Add opt-in connections for Seedance, Gemini and other providers as access is verified. Show what will leave the Mac and the expected cost before submission. Keep local execution as the default. Reconcile uncertain paid requests before retrying.

Fresh discovery needs an online source. The [YouTube Data API](https://developers.google.com/youtube/v3/docs/videos/list) supports popular charts by region and category. Use provider-supplied metrics and categories. Show views per hour only when a source supplies it and permits its use, following [YouTube’s developer guidance](https://developers.google.com/youtube/terms/developer-policies-guide). Keep editorial judgments about local footage separate from platform statistics.

## How we judge the first release

| Pilot | What an editor should look for |
| --- | --- |
| *Mera Dance Dekh Lo* | Does a top-three draft preserve the rejection, audition and callback in Hindi? |
| *Let Them Guess* | Can a viewer understand the point about storytelling without the full interview? |
| *One More Spin* | Can viewers still see the physical demonstration as they hear the explanation? |
| *Red or Black?* | Does the crop keep both cars and the result visible at the decisive moment? |

Compare against Kixy’s public examples and features. Use the pilot recordings as inputs. Track how often the top three include a usable draft, hands-on minutes per accepted clip, caption corrections and framing errors. After publication, compare [stayed to watch and average percentage viewed](https://support.google.com/youtube/answer/12220281?hl=en) for similar Shorts. Popularity of the source and quality of an individual cut are separate questions.

## Later capabilities

- **Automation Studio** saves a repeatable workflow. A schedule or new file triggers local processing of approved sources. Skip duplicates, cap the queue, log failures and send drafts to review. Publishing stays a separate decision. Add scheduling after the manual workflow reliably produces good cuts.
- **Animation Studio** creates original scenes from a reusable cast, locations, voices, camera moves and character actions. For Furri and Peepu, change a gesture or retime a Hindi line within one shot, then send approved scenes to the same editor. Keep cinematic generation as a related future workflow with its own continuity tests.
- **Advanced editing** can later add a multitrack timeline, shot replacement, dialogue tracks, effects and recorded commentary. Build these when real projects need them.
- **AI Wizard** remains deferred. Every core action should be available through the interface without a chat session.
