# Simulation Page — Architecture, Roadmap & Branch Handoff Guide

> **Project Root:** `F:\Simulation Page`  
> **Python Environment (Windows):** `F:\Trading Agent\.venv\Scripts\python.exe` *(Python 3.10 + `numpy`, `scipy`, `Pillow`, `imageio_ffmpeg`, `playwright`, `edge_tts`)*  
> **Reference Projects (Read-Only, Do Not Modify):** `F:\Positive Daily` (SQLite WAL state machine, Meta Graph API `v21.0`, Telegram audit, QA patterns) & `F:\Trading Agent` (deterministic render -> publish loop)  
> **Branching Policy:** Every feature/engine is built on a dedicated branch (`feat/...`) off `main`. Whenever a branch is verified and locked, **this document is updated** with exact file paths, contracts, verified outputs, and next priorities.

---

## 1. Core Product Vision & Platform Strategy

- **Page Concept:** 100% automated, deterministic **Physics, Logic & Spatial Simulation Studio**.
- **Daily Target (Once 5+ Engines / ~12–15 Sub-Ideas Are Ready):** **5 Puzzle Question Images (`4:5`, `1080×1350`) + 5 Solution Proof Reels (`9:16`, `1080×1920` @ `60 FPS`) = 10 posts/day**.
- **Platform-Neutral Assets:** Video `.mp4` files contain **zero Facebook-specific CTAs** (*"Link in comments"*), making every rendered Reel immediately reusable for **Facebook Reels**, **YouTube Shorts**, **Instagram Reels**, **10–15 min long-form YouTube compilations**, and organic **game-marketing funnels**.
- **Strict Anti-Bait & Zero-Copyright Rules:**
  - Zero copyrighted footage, stock photos, or external RSS scraping.
  - Zero engagement-bait copy (*"ONLY GENIUSES"*, *"COMMENT YOUR ANSWER!"*, *"Tag a friend!"*).
  - Zero outbound URLs inside feed post captions (Reel permalink goes into the **first comment** of the paired Question Image).

---

## 2. The 7-Step Daily Publication Flow

1. **Generate & Verify (`--seed`):** Engine produces a unique topology, proves **1 unambiguous answer**, and passes the **Trap-Score (`Naive Solver`)** check.
2. **Render Question Image (`1080×1350` `4:5`):** Exported directly from Frame 0 geometry with an automated high-contrast question banner and `A / B / C / D` badges (100% pixel-aligned with the Reel).
3. **Render Solution Proof Reel (`1080×1920` `9:16`, `60 FPS`):** 13–17s 4-Act video with Hook-only Neural TTS (`0–2.5s`), animated pointer hand hint, event-locked procedural `.wav` foley/chimes, and crisp final verdict.
4. **Publish Reel First (Scheduled / Live):** Meta Graph API `v21.0` publishes the Solution Reel and returns its live permalink/ID.
5. **Publish Question Image + Immediate Comment Link:** Question Image posts right after, and the pipeline immediately posts the live Reel URL in the Image's comment (zero delayed-comment cron needed, zero caption URLs).
6. **Automated QA Gate:** Non-blank variance, dimensions, bounding-box label overlap check, WCAG contrast, and exact solver-to-final-frame sync.
7. **24h / 72h Metrics Sync:** Track reach, comments, shares, and Reel plays per engine/sub-idea in SQLite WAL.

---

## 3. Core Engineering Architecture

### A. Never Design Levels Manually & Never Ask LLMs for Physics Geometry
- **LLMs** may only polish natural, non-bait captions (optional; Python templates also work offline). LLMs **never** choose coordinates, angles, or answers.
- Every engine uses one of two deterministic level-generation patterns:
  1. **Generate -> Brute-Force Simulate -> Filter (`Trap Score`):** Simulate 50–100 candidate seeds headlessly in memory, reject ties/near-ties, and keep **only** seeds where exactly 1 option wins and the **Naive Solver** (what a rushing human guesses) gets fooled.
  2. **Reverse Construction:** Construct the guaranteed winning path first, attach deceptive dead-ends/traps (blocked pipes, air-locks, locked doors), and verify uniqueness.

### B. 3 Reusable Reel Pacing Archetypes (`13–17s` Natural Sweet Spot)
Even when raw physics resolves in `1–2s`, every Reel earns 13–17 seconds without fake filler:

1. **Archetype A — "Wrong Choice -> Rewind -> `0.35×` Slow-Mo Winner" (`~15–17s`):**
   - `0.0–3.5s`: Question + Hook-only TTS + animated Hand Pointer teasing `A / B / C`.
   - `3.5–8.0s`: Execute the **Naive Wrong Guess** first -> fails visibly (`Red X`) -> quick rewind *whoosh*.
   - `8.0–14.5s`: Execute the **True Solution** with `0.35×` slow-motion at impact/snap.
   - `14.5–16.5s`: Verdict badge + 4-word physical takeaway + seamless loop cut.
   - *Engines:* Chains/Truss Cuts, Voxel Demolition Cuts, Firebreak/Pull-the-Pin, CoM Stacking, Gear/Mirror/Maze fixes.

2. **Archetype B — "Simultaneous Race / Flow Trap -> Plot-Twist Overtake" (`~14–16s`):**
   - `0.0–3.5s`: Question + Hook-only TTS + Hand Pointer setup.
   - `3.5–8.0s`: Run simultaneously -> naive favorite leads early or hits hidden trap (blocked pipe / air pocket / loud wrong cork).
   - `8.0–13.5s`: Plot-twist overtake / real winner fills in `0.35×` photo-finish.
   - `13.5–15.5s`: Verdict badge + 4-word physical takeaway.
   - *Engines:* Water Pipe Trees, Slide/Loop Races, Pendulums, Wave Interference Corks.

3. **Archetype C — "Progressive Step / Chime Sweep" (`~13–16s`):**
   - `0.0–3.5s`: Question + Hook-only TTS + Hand Pointer showing options/rules.
   - `3.5–12.0s`: Progressive step-by-step trace/sweep with ascending musical chimes or speed-pitched audio (wrong candidate ghosts fade out as the true geometry locks in).
   - `12.0–15.0s`: Final reveal + verdict badge.
   - *Engines:* Rolling Curves (`Tusi Couple`), Shape-Count Sweeps, Toggle-Gate Marbles, Gear Parity Trace, Laser Multi-Bounce, Mastermind Vault.

### C. Audio & Hook TTS Policy
- **Hook-Only Neural TTS (`0.0s – ~2.5s`):** Uses `edge-tts` (cached locally) to speak *only* the short question hook while the Hand Pointer animates on Frame 0. Voice stops before the simulation begins so it **never** clashes with ASMR foley, and big on-screen text keeps muted scrollers 100% informed.
- **Event-Locked Procedural Audio (`2.5s – end`):** `numpy` stereo `.wav` synthesis locked to exact simulation timestamps (`-14 LUFS`, `-1.0 dBTP` via `ffmpeg`):
  - **Tactile Foley:** Snaps, wood creaks, pouring water + rising fill pitch, brick thuds, glass pings, fire crackles.
  - **Per-Hit Melodies:** Strictly on rhythmic engines (Shape-Count chimes, Collision Clacks, Toggle-Gate hits, Rolling Curve speed-pitch).

### D. Generator Diversity Guardrails (Once Scheduling Is Wired)
- **Question Type Rotation:** `"Which one?"` / `"Will it?"` (`Yes/No`) / `"How many?"`
- **Answer Balance:** Uniform randomization across `A / B / C / D`.
- **60-Day Cooldown:** Topology fingerprint stored in SQLite (`posts`) so near-identical layouts never repeat within 60 days.
- **Pacing Rule:** Never run the same engine twice in 1 day. Launch live `5/day` posting only after **5+ engines (~12–15 sub-ideas)** are verified.

---

## 4. Full 33-Sub-Engine Roadmap (Easy -> Complex)

Status legend: `[ ]` Planned | `[~]` In Progress (Demo/Dev) | `[x]` Locked & Verified

### Phase A: Pure Math, Grids & Vector Geometry (`#1–#10`)
- [x] **1. Rolling Curves: Hypocycloid / Tusi Couple** *(Locked in `feat/demo-rolling-curves`: `engines/rolling_curves.py`, `core/canvas.py`, `core/tts.py`, `core/audio.py`, `core/reel_builder.py`)*
- [ ] **2. Rolling Curves: Backward Wheel-Rim Paradox**
- [ ] **3. Subdivided Shape-Count Chime Sweep**
- [ ] **4. Missing Pattern Tile Matrix**
- [ ] **5. Mastermind Code Vault**
- [ ] **6. Unique-Solution Matchstick Morph**
- [ ] **7. Laser & 45° Mirror Bounce Maze**
- [ ] **8. Optics Upgrade: Beam Splitters, Rotating Mirrors (`2θ`) & RGB Prisms**
- [ ] **9. Spur Gear Train & Odd-Loop Jam**
- [ ] **10. Clockwork Upgrade: Crossed/Open Belts, One-Way Ratchets & Planetary Gears**

### Phase B: Graph Pathfinding, Waves & Exact 1D/ODE Physics (`#11–#18`)
- [ ] **11. Ladder & Room Grid Shortest Path (`BFS`)**
- [ ] **12. Key & Locked-Door State Maze (`BFS`)**
- [ ] **13. 1D Elastic Collision Counting (`Clacks`)**
- [ ] **14. Random-Walk Markov Maze Exits (`B = (I - Q)⁻¹R`)**
- [ ] **15. Wave Interference Ripple Tank (Silent Cork Node)**
- [ ] **16. Simple vs. Peg-Shortened / Compound Pendulum Race (`solve_ivp`)**
- [ ] **17. Forest Firebreak Cellular Automaton (`NumPy`)**
- [ ] **18. Acid / Water / Lava Cellular Gate Routing (`NumPy`)**

### Phase C: Connected Fluid Vessels & Hydrostatics (`#19–#22`)
- [ ] **19. Glass & Pipe Height-Split Tree (with Blocked Pipes)**
- [ ] **20. Sealed Air-Lock & Siphon Break Traps**
- [ ] **21. Tipping Counterweight Cups & Narrow-vs-Wide Vessels**
- [ ] **22. Archimedes Boat-Anchor & Two-Liquid U-Tube (`ρ₁h₁ = ρ₂h₂`)**

### Phase D: Rigid-Body Dynamics & Races (`#23–#27`)
- [ ] **23. Slide & Brachistochrone Ramp Race**
- [ ] **24. Solid vs. Hollow Rolling Inertia & Step-Climber**
- [ ] **25. Vertical Loop-the-Loop & Recoil-Cart Ramp**
- [ ] **26. Toggle-Gate / Flip-Flop Marble Sorter**
- [ ] **27. Compound Pulley & Counterweight Lifts**

### Phase E: Structural Fracture, Statics, Voxel Demolition & Pin Traps (`#28–#33`)
- [ ] **28. Chains vs. Rigid Struts Equilibrium**
- [ ] **29. Truss Bridge Stress Heatmap & Moving Load (`Green -> Red -> SNAP`)**
- [ ] **30. Center-of-Mass Harmonic Overhang & Counterweight Tipping**
- [ ] **31. 2D *Teardown* Voxel Cut & Collapse (`scipy.ndimage.label()`)**
- [ ] **32. Pull-the-Pin Chamber Puzzles (Lava / Water / Gold / Spikes)**
- [ ] **33. Orbital Rendezvous / Hohmann Intercept (`scipy` DOP853)**

---

## 5. Git Branch Log & Current State

| Branch | Status | Scope & Key Files |
| :--- | :--- | :--- |
| `main` | Active Baseline | Brand (`PuzzleSimulatorLogo.png`, `PuzzleSimulatorCover.png`), `core/`, `engines/`, `orchestrator/`, `dashboard/`, `Launch_Studio.bat`, `publisher/`, `shared/`, `db.py` |
| `feat/demo-rolling-curves` | Locked & Merged | Shared Render/Audio/TTS Demo Kit (`core/`) + Sub-Engine #1 (`engines/rolling_curves.py`) verified `4:5` PNG + `9:16` 60 FPS MP4 |
| `feat/meta-publisher` | Locked & Merged | Stdlib-first Meta Graph API (`v21.0`) FB+IG client (w/ temp-FB-photo IG fallback), `token_helper.py` (verified live on Page `1466338963233223` & `@puzzlesimulator`), `shared/compliance.py`, `db.py`, `telegram_client.py`, `ci_gate.py`, 7/7 unit tests |
| `feat/github-ci` | Locked & Merged | Private repo `Poi7ioN/Puzzle-Simulator`, quota-safe `.github/workflows/ci_tests.yml` (paths-ignore docs/state/Brand/output), `publish_slots.yml` (`workflow_dispatch` stdlib paired runner), `publisher/pair_runner.py`, 8/8 unit tests |
| `feat/studio-launcher` | Locked & Merged | Standalone Studio (`Launch_Studio.bat`, `dashboard/server.py` `:8767` w/ Range MP4 + hot-reload, `dashboard/index.html`), canonical 33-engine registry (`engines/registry.py` creating `output/daily/<YYYY-MM-DD>/<01..33>/`), `orchestrator/daily_orchestrator.py`, multi-ratio `rolling_curves.py` (`R/r in {2,3,4}`) w/ brand watermark, 12/12 unit tests |

### Verified Meta Graph API & Platform Decisions
- **`POST /v21.0/{post-id}/comments`:** Confirmed via Meta Graph API docs that `attachment_id` supports uploaded photos and `attachment_url` / `message` supports URLs (not direct `.mp4` video uploads). Solution delivery uses **live Reel permalink in Comment #1** of the paired Question Image.
- **Live Permission Verification (`token_helper.py`):** Verified `Puzzle Simulator` (`1466338963233223`) draft/comment/read/delete and `@puzzlesimulator` (`17841429953934963`) test-publish/comment/hide/delete (`ig_test_deleted: true`).
- **IG Image Staging Resilience:** `MetaClient.create_ig_image_container()` uses ImgBB (`expiration=600`) primary and automatically falls back to an ephemeral unpublished Facebook Page Photo (`published=false`, deleted immediately once IG container reaches `FINISHED`) if ImgBB is unavailable.
- **Live End-to-End Pair Test Passed (`2026-12-18`):** `publisher/pair_runner.py` scheduled Demo #1 (`output/demo_01_rolling_curves_*`) on Facebook (`reel/4942122969339669` + `photo` `122109359373575859` + Comment #1 `122109359373575859_1144964391743026`) and staged/published on Instagram (`reel/DhGCx38tKNr` + `p/DhGC0ziDsQW` + Comment #1 `18121933586606645`), tracked in `state/queues/queue_2026-12-18.json`.

---

## 6. Brand, Repo & Accounts Reference (Ready for Next Session)

- **GitHub Repo (Private):** `https://github.com/Poi7ioN/Puzzle-Simulator` (`origin/main`, Secrets configured, `vars.PUBLISH_ENABLED=false` while building Wave-1 engines)
- **Facebook Page:** `Puzzle Simulator` (`@PuzzleSimulator`, Page ID `1466338963233223`, own Business Portfolio)
- **Instagram Business:** `@puzzlesimulator` (`17841429953934963`)
- **Meta Developer App:** `Puzzle Simulator Publisher` (Live mode; Privacy `https://poi7ion.github.io/docs/puzzle-privacy.html`, Deletion `https://poi7ion.github.io/docs/puzzle-data-deletion.html`)
- **Brand Assets (`F:\Simulation Page\Brand\`):** `PuzzleSimulatorLogo.png`, `PuzzleSimulatorCover.png`, `PuzzleSimulator_Logo.svg`, `build_logo.py`
- **Local Studio:** `Launch_Studio.bat` (`http://127.0.0.1:8767`) — Daily Queue tab + 33-Engine Arsenal tab + `output/daily/<YYYY-MM-DD>/<01..33>/` child folders
- **Next Branch (`feat/engines-wave-1`):**
  1. Build Wave-1 engines from Section 4 (`#03 Shape-Count Chime Sweep`, `#07 Laser & 45° Mirror Maze`, `#09 Spur Gear Train`, `#19 Water Pipe Tree`) and mark each `implemented=True` in `engines/registry.py`.
  2. Once 5+ engines (~12–15 sub-ideas) are ready: wire `publish_slots.yml` schedule + `cron-job.org` 9 AM / 11 AM IST combined reminder, optionally mount Studio `:8767` inside a unified launcher shell, and set `PUBLISH_ENABLED=true`.
