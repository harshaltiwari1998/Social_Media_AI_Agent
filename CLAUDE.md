# CLAUDE.md - HarryBeast content pipeline

> **Keep this file current.** After every feature, workflow, schedule or rule change, update the
> matching section below (and "Change log" at the end) in the same commit.
>
> **New session? Read `PROJECT_OVERVIEW.md` first** - a short map of the project, its current status, the
> repo layout and how a video goes from spec to upload. Update its "Status right now" section when that changes.

## What this project is

An automated short- and long-video pipeline for the owner's social channels. It writes fact-checked
scripts, renders videos (images + TTS narration + captions, or cuts of the owner's own gameplay
streams) and uploads them on a schedule, mostly without the laptop being on.

| Channel | Content | Language |
|---|---|---|
| **HarryBeast Gaming** - YouTube | Gaming shorts + long videos | English |
| **Gaming Facebook Page** ("Harshal Tiwari") + **Instagram @harrybeastgaming** | Same gaming shorts (long videos: Facebook only) | English |
| **Name Writer / CineAI Hindi** - YouTube | Movie shorts + long movie videos | Hindi |
| **Main Facebook Page** ("AI Trend Poster") + its Instagram | Movie shorts, Hindi movie reels, Hindi comedy reels | Hindi |

## Stack

- **Python 3.12**, code in `backend/` (venv `backend/.venv` on F:). Original scaffold is a FastAPI
  "universal agent" (`backend/app/main.py`, `app/api`, `app/agent`, `app/tools`) - the video pipeline
  lives in `backend/scripts/` and `backend/app/{media,social,pipeline,trends,analysis}`.
- **Video**: moviepy 1.0.3 + ffmpeg (imageio-ffmpeg), Pillow, numpy; Hindi text shaped with uharfbuzz
  (`app/media/text_render.py`). Renderer: `app/media/video_gen.py`.
- **Voice**: edge-tts 7.3.1 (`en-US-GuyNeural` gaming, `hi-IN-SwaraNeural` movies). 7.2.8 got 403s on CI.
  **Owner's own voice** (owner 2026-11-23: "mera voice use karo ... youtube repetitive content use nahi karne deta"): with `OWNER_VOICE=true` (laptop `.env` only) English narration is spoken by `en-IN-PrabhatNeural` at -2% (`OWNER_VOICE_RATE`; -8% until 2026-12-23, owner: "thoda speed badhao ... english and hindi bhi ... thoda hi badhana jyada nahi") and then turned into the owner's voice by Chatterbox VC (`scripts/owner_voice.py`, MIT, own venv `F:/AI AGENT/tools/voice/venv` on the GPU, reference `F:/AI AGENT/voice/owner_ref18.wav`, ~30 s a call) - `video_gen._to_owner_voice`. VC keeps the length, so edge-tts word timings (captions, cinema cues) stay right. Owner picked this on 2026-11-24 ("1st voice best he"): the cloned voice from Chatterbox's own English TTS sounded "maxican" and too fast. Hindi (owner 2026-11-24: "1st voice for hindi") = Chatterbox multilingual TTS speaking the text itself (`video_gen._owner_voice_hindi`, `owner_voice.py --tts hi`, exaggeration 0.6 / cfg 0.5 like `voice/test_hindi.wav`): one sentence at a time with 0.3 s gaps, so sentence times are exact; words inside a sentence share its time by length (the model gives no word timings); since 2026-12-23 the Hindi voice is sped up 1.07x with atempo after the model (`OWNER_VOICE_HI_SPEED`, word times scaled); 1.03x since 2026-12-25 (owner on a Hindi short: "speed bohot bekar he thoda kam karo"). **Write Hindi narration fully in Devanagari** (owner 2026-12-25: "bhojpuri nahi bolna he"): the Chatterbox Hindi model mangles Latin words and digits ("2027" came out as "2007", "975 million" as "9,785,000,000", Narnia as "Narmia"), so `video_script` of a Hindi spec spells English names and numbers in Devanagari ("बारह फ़रवरी, दो हज़ार सत्ताईस", "नेटफ्लिक्स"). Check a new voice with faster-whisper before showing it. CI has no GPU, so CI-built videos keep the edge-tts voice. **One voice job on the GPU at a time** (2026-12-07: when the laptop woke up at 19:51, Windows started every missed task together - CineAI, daily + weekly rashifal, Yu-Gi-Oh re-voice - and four Chatterbox models on the 4 GB RTX 3050 made the laptop lag and crashed one run with 0xC0000005): `video_gen._GpuVoiceLock` (byte lock on `F:/AI AGENT/tools/voice/gpu.lock`, taken around the `owner_voice.py` call so the wait does not count in its timeout) makes the others wait their turn. Evolution / fusion / stone shorts narrate through `lucario_stone_video._tts` (not video_gen) - it uses the owner's voice too since 2026-11-24 evening (the 6 evolution shorts built at 20:15 that day still had the AI voice). The owner's voice is much slower than GuyNeural +8%, so `fal_video.build` now makes each clip last at least as long as its narration block (owner 2026-11-25: "aavaj scene se sync nahi he" - Growlithe's narration ran ~20 s behind): Wan / still clips loop back and forth, drawn transitions play slower. Shorts from `video_gen` / `cinema_video` already follow the audio.
  **NCS background music** (owner 2026-11-26: "sab shorts me pokemon ke to background me NCS music laga dena"): every
  `fal_video.build` (evolution / fusion / stone shorts) mixes an instrumental NoCopyrightSounds track under the voice
  (`scripts/ncs_music.py`: starts where the track gets going, ~-27 dB under narration, louder in the gaps, fades; track list
  `backend/assets/ncs_tracks.json`, mp3s only on the laptop in `F:/AI AGENT/music_ncs` - CI builds have none). The track is
  picked from the build folder name, and `pokemon_daily.post_text` / `fusion_post_text` / `stone_forms.post_text` add NCS's
  credit block ("Music: ... [NCS Release] / Music provided by NoCopyrightSounds / Free Download/Stream: ncs.io/...").
  `"music": false` in a storyboard turns it off.
  **Every short carries an NCS bed since 2027-01-01** (owner: "Jo bhi shorts banaoge usme aapko NCS songs laana he aur music ko thoda
  kam karna bas sab shorts me"; 22 review videos without music were declined): `ncs_music.wants` is True for every spec short
  (Aniimo, Palworld guides, movie shorts, deals, news; `"music": false` opts out), Palworld breeding shorts too
  (`palworld_breeding_videos._music_key`, credit in the post text), and the bed is ~3 dB lower (`UNDER_VOICE` 0.032, `ALONE` 0.07).
  Finished shorts without music: `.cache/ncs_remux.py "<run>" <trend ids>` (old file `.nomusic.mp4`, credit added to the
  review entry), then `.cache/review_replace.py`. GTA 6 gameplay shorts keep the game audio.
  edge-tts now and then answers "No audio was received" - `video_gen.generate_video` retries narration 4x, `lucario_stone_video._tts` (evolution / fusion / stone shorts) 5x since 2026-12-04 (Scorbunny + Sobble failed on it twice).
- **Images**: Wikipedia/Commons (`wiki:`, `wikifile:` - asked for at 1920 px; a download that times out is retried with the 960 px
  copy: one original that never finished downloading failed every movie long-video run 28 Oct - 11 Nov 2026), Steam screenshots (`steam:<appid>:<n>`), Palworld
  wiki art (`pal:<Name>`), official YouTube frames (`yt:`), official Pokemon artwork on a
  background photo for AI-motion storyboards (`{"poke": name, "background": ref}` in `fal_video.py`, PokeAPI). Local Stable Diffusion 1.5 + x4 upscaler
  (`app/media/image_gen.py`, laptop only). Pollinations balance is empty; Gemini image/Veo need billing.
- **LLM on laptop**: Ollama `gemma3:4b` (trend pipeline). Models live in `backend/.cache/ollama-models`.
- **Speech-to-text on laptop**: faster-whisper 1.2.1 (CTranslate2 4.9) on the RTX 3050 (4 GB): `medium`,
  `compute_type="int8_float16"`. CUDA libs come from the venv's `nvidia-cublas-cu12` + `nvidia-cudnn-cu12` wheels
  (installed 2026-11-19, no CUDA Toolkit) - add `site-packages/nvidia/*/bin` with `os.add_dll_directory` + PATH before
  loading the model (see `gameplay_out/gta6_day2/asr.py`), else "cublas64_12.dll is not found". CPU fallback: `small` int8.
- **Upload APIs**: YouTube Data API v3 (`app/social/youtube.py`), Meta Graph API for Facebook/Instagram
  (`app/social/facebook.py`, `instagram.py`; Instagram needs a public URL -> temporary cloudflared tunnel,
  `app/social/public_tunnel.py`). Facebook videos go to `graph-video.facebook.com`; files over 80 MB use the
  resumable upload (start / transfer chunks / finish) - a single request got HTTP 413, so no long video reached the
  gaming Page until 2026-11-10.
- **Scheduling**: GitHub Actions (`.github/workflows/`), Claude Code cloud routines (content writers),
  Windows scheduled task on the laptop (`backend/scripts/daily_job.cmd`).
- **State**: posting history lives on the **`gaming-state`** branch (`pipeline_store.sqlite3`,
  `game_videos.json`, `palworld_videos.json`). Every workflow restores it, runs, and pushes it back.

## How it works

### Specs (what to make)
- `backend/scripts/specs/games/<slot>_NN_<id>.json` - gaming shorts. Slots: `new`, `classic`, `aniimo`,
  `palguide`, `palbase`, `palchain`, `gamenews`, `gow`, `dml` (Dragon Mania Legends breeding, made on request -
  not in any daily workflow; post with `--extra-slot dml:N`).
- `backend/scripts/specs/movies/<slot>_NN_<id>.json` - movie shorts: `movie_new`, `movie_review`,
  `reel` (Facebook + Instagram only via `"platforms"`), `comedy`, `movie_news`, `tribute`.
- `backend/scripts/specs/long/{gaming,movies}_NN_<id>.json` - long videos (9-12 sections, >= 1200 words
  English / >= 900 Hindi). Optional `"series": "palworld" | "aniimo" | "dml"` reserves a spec for the
  Aniimo + Palworld workflow (`--long-series`); normal long runs skip series specs.
- `backend/scripts/specs/palworld_queue.json` - Palworld breeding shorts. Each entry has 3 verified
  `"combos"` for the same child; round 2 entries (`"key": "<Child> 5"`) bring a posted child back with 5 NEW combos
  (picked from PalCalc's 1.0 game-file data, `tylercamp/palcalc` `breeding.json`, and re-checked with the formula).
- **Store deals have no hand-written specs**: `scripts/store_deals.py` checks Epic (free now / next week) and
  Steam India (free-to-keep, Daily/Weekend/Midweek Deal, sale events, franchise sales, top discounted games)
  live each run and generates one-game shorts (id = store + game + offer, so each offer posts once) and up to
  2 long roundups (free + top deals; under Rs 500, else biggest discounts) into `specs/deals/` (gitignored);
  the manifest keeps a `"data"` copy so retries work on CI. Images use `url:<https url>` refs.
- `backend/scripts/specs/pokemon_queue.json` - Pokemon evolution lines (checked against PokeAPI evolution chains)
  for `pokemon_daily.py`; storyboards are generated from them. Style 2 (owner request 2026-11-04): a Wan clip per
  form joined by a locally drawn game-style evolution (`fal_video.evolve_clip`: glow, swapping white silhouettes,
  white screen; next clip fades in via `white_in`), then the line's Mega Evolutions (PokeAPI species varieties with
  `-mega`, or `"megas"` in the entry) with a rainbow aura. Lines cached in the old 4-clip style finish in that style.
  `charmander-mega` (Charmander -> Mega Charizard X and Y) was queued first on request.
  Owner 2026-11-17 ("jab bhi evolution aaye pokemon ka to mega, dynamax and gigantamax sab dal dena, agar nahi he tab bhi
  aap bana dena" - the Chimchar short had no Mega): every evolution short now ends with Mega -> Dynamax -> Gigantamax
  (`pokemon_daily.with_forms`). Official Megas / Gigantamax come from PokeAPI (`megas_of`, `gmax_of`); when a line has
  none, `fan_form` draws a FAN-MADE one from the official art (`fal-ai/qwen-image-edit-2509` via HF credits, ~$0.04, no
  ZeroGPU; cutout with rembg; cached `<run>/pokemon/art/fan_<mega|gmax>_<slug>.png`) and the narration, title ("What If")
  and description say it is fan-made / not in the games. Dynamax is drawn locally (`fal_video.dynamax_clip`: red
  energy, grows giant, red clouds, shake); the Gigantamax change is the evolve clip with a red `tint`, then a Wan clip.
  Each line now needs 1-2 more Wan clips (fan Mega + Gigantamax), so fewer lines fit in a ZeroGPU day.
  `"forms": false` in a queue entry turns it off; a failed fan drawing just leaves that form out.
  Fan art rules learned on Groudon (2026-11-17): fierce look (`FAN_FIERCE`, owner: "thoda aur khaarnaak banao"), but
  keep the reference colours (`FAN_KEEP` + `_main_colour` names them - "dark armour" turned Groudon black, "ground-type
  structures of sand" turned it beige), solid white background (no clouds / ground / checkerboard - the red clouds come
  from the Wan prompt), cutout with the white flood fill (`_key_flat`; rembg left grey patches). Check a sheet of the
  art BEFORE the Wan clips are made. Primal Reversion (Groudon / Kyogre, PokeAPI `-primal`) comes before the Mega;
  Pokemon that do not evolve get "<Name> Transforms" titles. `WAN_VIA_CREDITS=480p` makes the Wan clips through HF
  credits (~$0.20 a clip) instead of ZeroGPU - used for Groudon "abhi" on 2026-11-17, owner chose credits.
  Faces (owner 2026-11-17: "dragonite ka chehera bohot bekar he animation me bhi"): a "draw its Gigantamax form"
  prompt gave Dragonite a Charizard face three times, so the fan Gigantamax is an ADD-ONLY edit of the official art
  (keep the picture, only add red cracks / black spikes / red flames / glowing angry eyes); Mega and Gigantamax Wan
  prompts say "mouth closed, face keeps exactly the same shape" - "roars" made Wan open a huge toothed mouth.
  Dynamax vs Gigantamax (owner 2026-11-20: "Dynamax and Gigantamax me farak he to har videos me alag alag dikhana
  honga, jiske he uske same nahi to banao"): Dynamax = the same body, giant, RED aura + red clouds (local clip).
  Gigantamax = the official G-Max form when PokeAPI has one, else a fan form whose BODY changes (giant crown / mane /
  wings / tail of the type's energy, energy rings; face kept) in the TYPE colour (`TYPE_TINT`, never red) - the old
  add-only red-cracks edit looked like the Dynamax. Fan Mega = an edit too (armour, spikes, own colours; drawing a new
  picture lost Hydreigon's hand-heads and added dust). Cache `fan_gmax_v2_<slug>.png`. Fan art: HF credits first, the free
  ZeroGPU Space when they are gone (credits empty since 17 Nov - Axew/Bagon/Deino of 20 Nov had no fan forms); a cut
  that leaves the border solid falls back to rembg. A form that cannot be drawn now FAILS the line (retried next run)
  instead of posting it without. `PARTS` adds body-part notes per Pokemon. Mega Hydreigon failed 6 draws (4-5 heads,
  dust).
  Hydreigon (owner 2026-11-22: "evolution 3 bekar he, end me aate aate haath dikhte he, iska koi gigantamax nahi banaya"):
  Wan turned its hand-heads into human hands and its tail into ghost legs, so `hydreigon` is in `LOCAL_ANIM` (a slug there
  also covers its fan forms, `_local_anim`; the closing still is then drawn from the last local form). `PARTS` now places
  its three heads as in the official art and says it has no legs ("one main head on its neck" gave a 4th head on a long
  neck). Fan Gigantamax v3 drawn and checked (3 heads, flaming wings, glowing crown). Mega Hydreigon failed 9 draws with
  the generic Mega prompt (extra heads / clawed arm / legs / dust); owner: "where is its mega form" - so `MEGA_DESIGN` +
  `FAN_MEGA_ONE` give it an ADD-ONLY Mega edit like the Gigantamax (armour, sharper spikes, red chest gem, silver wing
  edges; cache `fan_mega_v3_<slug>.png`), and `_drop_dust` erases the dust cloud the edit model still draws under it.
  1 of 4 draws had exactly 3 heads - always count the heads. Queue entries can also carry `"skip_forms": ["mega"]` (form
  left out, title / narration / description drop the word Mega) for a fan form that cannot be drawn at all.
  Fan Mega v4 (owner 2026-11-27: "jo pokemon nahi he mega usme aap per aur haat laga dete ho ... jaise ex Zubat"): the
  generic Mega prompt ("bigger claws, more muscular build, menacing stance") had turned Crobat into a muscular biped,
  given Serperior legs + wings, Typhlosion three heads and stood Primarina / Flygon / Quaquaval up like people, all on dust.
  `FAN_PROMPT["mega"]` is now an ADD-ONLY edit: same pose, body shape and number of heads / arms / legs / wings / tails
  (no limbs = none added), only armour plates, spikes and glowing accents. Cache `fan_mega_v4_<slug>.png`; `_drop_ground`
  erases the dust cloud the ZeroGPU Space still draws (only grey / beige pixels connected to the outside, so a pale belly
  inside the outline stays - `_drop_dust` cut holes in Serperior). `PARTS` has body notes for Crobat / Serperior, `POSE`
  is also looked up by the Pokemon for a fan Mega (default "keeps its pose", not "stands tall"); never write "no arms"
  into a Wan prompt. Zubat + Snivy rebuilt with v4 Megas. Megas posted before this (Arcanine ... Typhlosion) keep the old art.
  Owner 2026-11-28 ("46, 42, 40 - is me mega bekar bana he"): the v4 Mega Crobat was a plain round blob with horns, and
  the old Mega Flygon (muscular biped) / Typhlosion (3 heads) broke the body - so these three got a `MEGA_DESIGN` (one
  signature change each: crimson blade wings + fangs, red crystal visor + sand-pattern wings, blue-tipped fire ring + navy
  armour; cache `fan_mega_v3_<slug>.png`). Add a `MEGA_DESIGN` before a fan Mega is drawn for a new line. `_drop_ground` now
  erases only grey / beige pixels (it erased Mega Flygon's pale green body); Mega Wan clips keep the camera still ("camera
  pushes in" filled the screen with Mega Crobat). Zubat, Cyndaquil and Trapinch rebuilt (Trapinch from scratch - its
  clips were gone).
  The same check applies to every form and every Wan clip: Wan turned Serperior's yellow body ring into two legs and its
  fan Gigantamax v3 had four legs, so `serperior` is in `LOCAL_ANIM` and its Gigantamax was redrawn with the `PARTS` note.
  A start frame is cached as `<line>/scene_NN.jpg` - delete it with the clip when the art of a form changes.
  Own Gigantamax per Pokemon (owner 2026-11-21 on Axew / Bagon / Trapinch: "kya sabhi ke gigantamax same rahenge",
  "Salamence ka gigantamax kaha he"): the one gmax prompt buried every Pokemon in the same mane of type-coloured flames
  (Haxorus and Salamence were the same blue blob, Salamence's red wings gone). Now `pokemon_daily.GMAX_DESIGN` gives each
  final stage ONE signature change like the official G-Max forms (Salamence: colossal red wings + cloud cyclone; Haxorus:
  golden axe-blade tusks, back plates, NO hand-held weapon - the first draw gave it two axes; Flygon: sand tornadoes at the
  wing tips) with its own tint colour and Wan motion; prompt `FAN_GMAX_ONE` says nothing may cover the body. Cache
  `fan_gmax_v3_<slug>.png`; Pokemon not in the dict keep the v2 prompt - add a design before their line is built (all queued
  lines up to Kommo-o have one). `POSE` pins the Wan pose: "stands tall" stood Mega Salamence up like a person. Wan broke Salamence and Mega Salamence
  again with the hover pose (humanoid body, ghost rings, a second face), so forms in `LOCAL_ANIM` get the local
  `fal_video.idle_clip` (breathing, aura, particles - the art never changes) instead of a Wan clip.
  2026-12-03 (owner: "pokemon evolution ka bhi to decide hua tha?", picked "Both"): the queue had run out (all 53 lines
  done since 30 Nov). The 6 waiting lines were checked on 30-frame strips: Chespin / Fennekin / Jangmo-o went to the review
  page (#61-63); Oshawott (fan Mega Samurott stood up on two legs), Goomy (fan Mega Goodra turned into a spiky lizard) and
  Vulpix (dust cloud under the old Mega Ninetales) got a `MEGA_DESIGN` + `POSE` and are redrawn by the 20:15 task (old
  videos in `run_evo/pokemon/_old_review/`). 10 new lines queued, each with one official form and one fan form that has its
  own design: official G-Max + `MEGA_DESIGN` (Grookey, Scorbunny, Sobble, Rookidee, Rolycoly), official Mega + `GMAX_DESIGN`
  (Mareep, Aron, Litwick, Bellsprout, Frigibax). `review_cloud.py push` now reads the run folder's storyboards
  (`pd.CACHE = run/pokemon`) - before, the fan-made forms fell out of the post text.
  **Art check before every build + local Megas** (owner 2026-12-06: "Pokemon evolution banane se pahile dekh lo ki kaisa
  he uska evolution and koi evolution nahi he to fan made aacha banao, mega bakwas ban raha he ... animation se pura bekar
  kar deta he uska attire"): Wan put a water dragon next to Mega Ampharos and reshaped its mane, distorted Mega Aggron's
  face and wiped the eyes off fan G-Max Aggron; the fan G-Max Chandelure had two legs and a dark body. Now EVERY Mega /
  Primal / Gigantamax form (official or fan) is animated locally (`_local_anim` -> `fal_video.idle_clip`, power mode, a
  rainbow aura for Megas) - Wan only moves the normal stages. And `--review` builds a line only when its id is in
  `pokemon/art_approved.json` (`pokemon_daily.py --art-ok <id>`); for the next unchecked lines the run only draws the forms
  and writes `pokemon/art_check/<id>.jpg` (all stages + Mega / Primal / G-Max with "official" / "FAN" labels). Claude
  looks at the sheet (body plan, face, colours), redraws bad fan art (delete the png + `--art-sheet <id>`, add a `PARTS` /
  design note first), then `--art-ok`. The 9 lines waiting for review were re-animated by `.cache/evo_local_forms.py`
  (edits the built storyboard, keeps each line's art; old video `final.wan.mp4`); Ampharos + Chandelure fan G-Max redrawn.
  The same check found broken cutouts in earlier fan Megas: the old `_drop_ground` (every beige pixel in the lower 55 %)
  had cut Mega Ninetales' cream body off flat, and the white-gap pass of `_key_flat` had erased Mega Cinderace's white
  body and punched holes in Mega Goodra / fan G-Max Ampharos. Fan art is now cut by `_fan_cut` (flood-fill cut OR rembg,
  small enclosed holes filled) and `_drop_ground` only peels grey / dusty-beige pixels in the lowest 22 %; the three were
  recut from their `_raw.png`. `FAN_GMAX_ONE` no longer says "the same ... legs" (Victreebel got legs from it 6 times);
  `PARTS` notes for Chandelure, Victreebel (no feet, no face in the mouth) and Coalossal (no tail).
  #68-73 (Goomy ... Sobble) were already approved on the review queue with the OLD files, waiting for the 1-a-day cap:
  `.cache/review_replace.py "<run>" <trend_id> ...` swaps an entry's files on `review-queue` in place (same number). A
  rebuilt video that is already on the queue must be swapped like this, or CI posts the old one. Owner approved all 9
  rebuilt lines (#68-73, #91-93) on 2026-12-06; they go out 1 a day.
  **Exact evolutions (2026-12-14)**, owner: "kabhi 2nd form ka evolution ka animation bakwas hota he to kabhi 3rd form ka"
  (Wan gave Rolycoly a cat face, turned Coalossal into a grey rock golem, put a see-through 2nd head on Mareep and took
  Corviknight's wings), then "animation hona ... per exact evolution hona" (an all-local version was too static). References:
  `F:/AI AGENT/references/pokemon_evolution/notes.md` (5 popular evolution videos - none lets the design change).
  Normal stages stay Wan clips but are judged by `scripts/wan_guard.py` (rembg cut-out + DINOv2-small similarity to the
  first frame every 0.25 s, plus the cut-out area; thresholds set on 9 clips judged by eye): the clip is cut 0.5 s before the
  creature starts to change, under 2 s left -> one more Wan try (seed 7919) -> else the local `idle_clip` from the clip's
  `"fallback"` (`fal_video.guarded_wan`, opt-in `"guard": true`, result in `clip_NN.guard.json`). A faint change can still
  slip through - strip-check every clip by eye too. First real test (Rolycoly, 6 tries): Wan changed the Pokemon in 4, and the
  guard PASSED a Coalossal clip that had lost its fire (the grey body kept the score high) and rejected good Carkol clips
  (flying rock debris counted as body) - so `pokemon_daily.ALL_LOCAL = True` (every stage local) until the owner decides.
  `fal_video.evolve_clip` now MORPHS the glowing outline of the old form into the new one (signed-distance blend, pulsing,
  then white; `"swap": true` = old flicker). Built lines: `.cache/evo_guard_rebuild.py <line> [--morph] [--tag x]` (new
  storyboard, redraws changed clips, old video `final.<tag>.mp4`). `build` reuses cached `clip_NN` files - move a
  half-built line's old clips aside first (Frigibax's are in `frigibax/_wan_old`).
  **November style again (owner 2026-12-14 on the Charizard Mega X/Y short of 4 Nov and the Tyranitar short of 14 Nov:
  "wo mast he, waise hi bane chahiye")**: their frame sheets are in `references/pokemon_evolution/own_good/`. The Pokemon holds
  its pose and the type effects move around it (flying rocks + dust for Larvitar, embers for Charmeleon), evolutions are the
  swapping white silhouettes + white screen, Megas burst in rainbow light. So `ALL_LOCAL = False`, the stage prompts ask
  for effects around a still Pokemon again (the "small natural movements" wording made Wan move and redraw the body),
  evolve clips carry `"swap": true`, and `wan_guard` only writes its score (`"guard": "report"`, nothing cut - flying debris
  fooled it). Megas / G-Max stay local (rainbow aura). Strip-check every Wan clip by eye; redo a broken one with seed 7919.
  Rolycoly test of this style: Wan gave Rolycoly two eyes facing the camera and put out Coalossal's fire (Carkol was fine),
  so `rolycoly` + `coalossal` are in `LOCAL_ANIM`; rebuilt `run_evo/pokemon/rolycoly/final.mp4` (older tries `final.<tag>.mp4`).
- `inbox/<pokemon1>+<pokemon2>[=<name>].mp4` - Pokemon fusion reveal clips the owner makes in the Gemini app
  (prompts: `F:/AI AGENT/pokemon_fusion_prompts.md`) and uploads on the GitHub website; names from
  `backend/scripts/specs/fusion_pairs.json`. The same pairs (with a `"look"` per pair) are also made automatically by
  `pokemon_daily.py`. Fused art (owner 2026-11-08, after a bad Lucarace: must mix BOTH parents part by part like the
  owner's reference - body/mask/appendages of one, ears/fur collar/flame legs of the other): pairs with a `"fuse"`
  text (part-by-part list, both names) go to the `linoyts/qwen-image-2-1-realtime` Space (Qwen-Image-2.1, 2 steps,
  ~13 s / ~20 s GPU): both parents' official art as reference images, prompt asks for ONE new standing creature
  with clear legs - owner approved the result on 2026-11-09 ("mast bane he"; matches the reference Lucarace).
  The prompt demands ONE face with exactly two eyes (owner 2026-11-09: fusions showed both parents' eyes, e.g. a
  Metagross X-face with eyes on Scizor's chest) - check every fused PNG for a second face/eye pair before showing it.
  **Every fusion is shown to the owner before upload, batches included** - the owner names which ones to post.
  Its plain white background is cut by `_key_flat` (border flood fill; enclosed gaps only when within `gap_tol`
  of the background - a looser pass punched a hole in white faces; PIL `fromarray` images must be `.copy()`-ed or
  floodfill does nothing). Tried and dropped: Qwen-2509 "Super-Fusion" LoRA (pasted both parents in their own
  poses - unreadable), official Qwen-2509 Space (TypeError / 10-min queues), FLUX.2-klein + Qwen-2511-Fast
  (RuntimeError). HF credits ($1 / 10 min) only cover over-quota ZeroGPU once the token has the "Make calls to
  Inference Providers" permission (added to the `Laptop` token 2026-11-09). **No Kontext fallback for `fuse` pairs** - a Kontext Darkceus (spider-like) got posted on
  2026-11-09. Pairs without `fuse` (older ones): FLUX.1 Kontext ZeroGPU Space edits the parent whose body the `look` keeps, on a chroma-key green background (magenta for green Pokemon; a white
  one was flood-filled and punched holes in white faces) (the other parent is
  NOT named in the prompt - naming it made Kontext just redraw that Pokemon), and the fusion itself is drawn locally
  (`fal_video.fuse_clip`: both parents' white silhouettes slide together, swap with the fused form, white screen).
  Style 8 since 2026-11-09: parent A still, parent B still, the drawn fusion, the fused creature holds still 3 s,
  then does TWO moves that fit it (owner: "not the same jump for everyone"): `fal_video.action_clip` modes leap,
  blast, powerup, beam, breath, lightning, swirl, teleport, fly, levitate - picked by `pokemon_daily.MOVES` from
  the first/second type; Dragon Ball pairs list their own `moves`. All drawn locally from the fused PNG. **No Wan on fusions**: it turned Darkceus into a different
  bearded character and broke its eyes (owner: "bakwas") - complex fused designs do not survive it. **Automatic fusions are paused** (`--max-fusions` default 0) until the owner approves
  the Qwen art; one-off fusions on request still work. Since 2026-12-10 one Infinite-Fusion-style fusion a day goes to the review page from the
  laptop task "Pokemon Fusion Daily (review)" (`.cache/fusion_daily.py`), not from `pokemon_daily.py`. Older-style clips in a pair's cache are thrown away
  (style-2/3 fused art is kept; shared `fusion-<a>+<b>` record).
- **Fusion "Ep" style** (owner 2026-12-15 dropped a reference reel - Imaginations Untold "Pokemon Fusion Ep 31" - and said
  "waise hi bana ke dikhao"; sample Zekrom + Groudon = Zekroudon: "mast he bhai"): `.cache/fusion_ep.py art` draws a white
  circular studio stage, a themed landscape, both parents as 3D renders of the official art (per-parent colour notes - the
  first Zekrom came out white) and the fusion (Qwen-2.1 Space), then the art sheet is checked; `video` = owner voice, Wan
  ZeroGPU clips (parents on the stage, fusion on the stage, fusion in the landscape x2), a local energy tornado + white flash,
  "POKEMON FUSION" header, yellow karaoke captions, NCS bed. Run folder `F:/AI AGENT/run_fusion/ep/<pair>/`, notes in
  `references/pokemon_fusion_ep31/notes.md`. Wan prompts keep the creature still ("roars with its mouth open" + "lightning
  crashes around it" redrew its face and dropped the wings and tail). Owner then chose (same day) to post Zekroudon
  (review #146, Instagram + gaming Facebook only), make ONE a day in this style and a ~90 s 3-fusion video like the reference.
  Pairs: `backend/scripts/specs/fusion_ep_pairs.json` (names, colour notes, part-by-part `fuse`, landscape, Wan effects, 6
  narration lines ending in the comment CTA, NCS key). `fusion_ep.py daily` (the 21:30 task since 2026-12-15, replaces
  `fusion_daily.py`) builds the first pair whose art is in `run_fusion/ep/art_approved.json` (`--art-ok <id>` after Claude
  looked at `art_sheet.jpg`), puts it in `run_fusion/review_queue.json` + `review_cloud.py push`, then draws the NEXT pair's
  art and stops - so a pair never animates before its art is checked. `fusion_ep.py long a+b,c+d,e+f` joins three built
  pairs into one video (hook over the parents' teasers, each fusion's lines + clips, one CTA).
  **Fused art = FLUX.2 [dev] since 2026-12-17** (owner: "charizard ki body he aur per se dusre pokemon ki body ka laga diya" +
  "ek mast model use karo"): `fusion_ep.flux2_draw` (HF Inference Providers, fal-ai `flux-2/edit`, both official arts as
  references, HF credits - owner added $10; the Qwen Space is only the fallback). Tested against Qwen-Image-Edit-2511 (flat 2D,
  legs on a serpent) and the Qwen-2.1 Space (patchwork, two heads). Every `fuse` text asks for a TRUE 50/50 blend (build halfway,
  colours of both over the whole body, shell / armour / wings grown out of it, mixed head); the body plan follows both parents
  (both with arms + legs -> arms + legs; a limbless parent -> its body type stays, e.g. Gyaranite = floating sea-dragon with
  Dragonite's 2 arms and no legs; two birds -> 2 legs, no arms). Owner kept the first Zapcuno art ("mast he").
  Pairs may use ANY stage or a Mega form (owner 2026-12-18: "1st ya 2nd ya mega bhi le sakte ho"), not only final forms /
  legendaries - mix them in when writing new pairs (Hoopakazam, Pikazard, Gengchomp, Umbrenja added that day).
  Cutouts: `fusion_daily.cutout` fills every enclosed hole, so Kyoquaza's coiled body and Kyogre's fins kept a solid white
  patch (2026-12-16); `fusion_ep.open_holes` re-opens big parts of the exact flat background colour with no shading (std < 3)
  - rembg itself had filled the coil, so its verdict is not used. A white belly / fin tip stays.
  **The owner sees every art sheet before `--art-ok`** (owner 2026-12-17: "kyogre and rayquaza ka per nahi hote he" +
  "mujhe art dikhaya karo pahile"): the parent renders had given Kyogre, Rayquaza and Darkrai legs (the render prompt said
  "powerful standing pose"; it now keeps the artwork's kind of pose and never adds legs) and Mewkrai had 4 legs. Claude counts
  legs / arms / fins / tails of EACH parent render and the fusion against the official art, then shows the sheet to the owner.
  Every pair's notes carry the body plan (counts) of each parent. Layout: the two parents stand apart on the stage (`on_stage`
  items take a max width - wide Kyogre had run over Rayquaza and off the frame), the s1 Wan prompt keeps mouths closed and the
  faces / eye colours unchanged (Wan gave Kyogre a toothed jaw and Darkrai two eyes), and the closing CTA shows only Ep-style
  fusions (`cta_pictures`). The four older 3D + aura fusions (Blastizard, Zapcuno, Gyaranite, Tyrizard) are remade in this
  style (owner 2026-12-17: "haan") as pairs in `fusion_ep_pairs.json`; their old review entries (#107, #124, #131, #139) stay
  held and are swapped in place once the owner has seen the new art and videos.
- Pokemon fusion art since 2026-11-09 (owner: "ek ke upar ek mat karo, bilkul fused lagna chahiye"): text-only
  `fal-ai/qwen-image` through HF credits - NO parent pictures (with them the edit models pasted one Pokemon's parts on
  the other; Sceptile + Salamence came out as two creatures). Prompt = seamless 50/50 blend + the pair's `fuse` text,
  flat 2D Sugimori style; the reference-image route is only the fallback.
- Pokemon fusion look since 2026-11-11 (owner picked "3D + aura" after rejecting text-only, fierce anime, reference-edit
  and plain HD redraws): the design comes from a Pokemon Infinite Fusion community sprite (fusioncalc.com,
  `/sprites/spritesheets_custom/<head>/<head>.png`, 96 px tiles, 20 a row, tile = body id; gen 1-2 ids = national dex),
  redrawn by the Qwen-Image-2.1 Space as a 3D render with a glowing aura (`.cache/if_hd.py <head.body> ...`, ZeroGPU -
  run it after the day's evolution run; a lighter-aura version was tried and dropped). Video (`.cache/if_video.py
  <head.body> <a> <b> <Name> "<aura colour>"`, preview only): parent stills, drawn fusion, 3 s still of the cut-out
  creature, then ONE Wan 2.2 clip of it through HF credits (480p + `hd_clip`, ~$0.20, ~7 min) - the owner wants the fused
  creature really animated ("uska animation nahi rakha"). The Wan prompt keeps the body in place and moves only the
  aura: "rears up and powers up" stood four-legged creatures upright or melted them (4 of 9). Check a frame strip of
  every clip. Pairs carry `"if_sprite": "<head.body>"` in `fusion_pairs.json`; their description credits the Infinite
  Fusion community. Sprites that are only a recolour (Suicune + Entei) or tangled (Kingdra + Gyarados) are skipped.
- `backend/scripts/specs/mewtwo_stones.json` + `scripts/stone_forms.py` (owner idea 2026-11-09): Mewtwo punches an
  evolution stone (`fal_video.punch_clip`), evolves into an elemental form, then a Mega form, each doing a type move.
  Fan-made "What If" (title + narration + description say not in the games). Stone + forms drawn text-only via HF
  credits, cached in `media_output/pokemon/stone-mewtwo-<key>/`. Build: `stone_forms.py fire`; post an approved one:
  `stone_forms.py fire --post` (MEDIA_OUTPUT_DIR = run folder, then merge_state). 8 stones queued; not scheduled.
  Owner rejected the first, locally animated sample ("animation kaha he, proper punch") - motion is now 5 Wan 2.2
  clips a short through HF credits (`fal_video.provider_i2v`, fal-ai, 720p 32 fps, ~2-3 min each; fal's end_image_url
  gave no morph, so each new form is revealed by a REVERSED "pillar swallows it" clip). HD (owner: "clarity HD
  bilkul"): `fal_video.hd_clip` = RIFE v4.6 to 30 fps + Real-ESRGAN animevideov3 x2 -> 1080x1920 CRF 16 (ncnn-vulkan
  tools in `F:/AI AGENT/tools`, laptop RTX 3050, ~2 min a clip; owner approved running them 2026-11-09).
  Final videos are written at CRF 17 (was x264's default 23).
  Stones (2026-11-10): AI-drawn stones came out with little bodies/legs or were cut away by rembg, so the 7 others use
  the OFFICIAL item art (PokeAPI `sprites/items/dream-world/<x>-stone.png`, ~90 px; Ice Stone only has the 30 px
  sprite) upscaled with Real-ESRGAN `realesrgan-x4plus-anime`, alpha taken from the sprite itself (rembg erases
  gems). Every first form wears armour (prompt text in `art()`); never put meta notes such as "looked naked" into a
  prompt - the provider's content check refused the Water form for it. Owner 2026-11-10: the forms looked cute -
  "rage dikhna chahiye": every form and Mega uses `stone_forms.FIERCE` (angry glaring eyes, battle stance, muscular,
  NOT cute); all 8 were redrawn and approved on a sheet before any Wan clip was made (art first, animation second -
  saves credits). Credits: a 720p stone short = 4-5 Wan clips x $0.40 ($0.08/video-second); `STONE_RES=480p` halves
  it (owner chose 480p for Ice/Moon/Dusk/Shiny on 2026-11-10 when credits ran low; hd_clip upscales to 1080p).
  `.cache/wan_fetch.py <request_id> <out>` saves a fal job whose process was stopped (it is billed anyway).
  All 8 approved and queued 2026-11-10 (post ids `custom:stone-mewtwo-<key>`, `.cache/post_one.py stone:<key>`), plus
  a 5:20 long compilation (`.cache/mewtwo_compilation.py` -> `stone-mewtwo-all`, intro of all 8 Megas + a title card
  per stone, chapters in the description; YouTube + gaming Facebook only, `post_one.py stone:all`). Playlist
  "Mewtwo What If - Stone Evolutions" (`youtube_playlists.py` key `mewtwo`).
- `backend/scripts/specs/pal_fusion_pairs.json` - Palworld Pal fusions (owner request 2026-11-09, 1 a day once the
  first sample is approved; `--max-pal-fusions`, default 0). Same pipeline as Pokemon fusions (`FAMILIES` in
  `pokemon_daily.py`): each pair has a part-by-part `fuse` text (checked against the art) and `types` = the parents'
  elements. Art: Pal wiki art (`fetch_pal_art`), cached as `media_output/pokemon/art/pal_<name>.png`. Records/post
  ids `palfusion-<a>+<b>`, playlist "Palworld Fusions", own joke pool. **2026-11-09 the owner called the Pal fusions
  "bohot bakwas"** (the last 6 of the batch were not posted) - make no more Pal fusions until the owner says what to change. Aniimo fusions were built and then dropped
  by the owner the same day.
- `backend/scripts/specs/dbz_fusion_pairs.json` - canon Dragon Ball fusions (owner request 2026-11-09, Toei claim
  risk accepted): Gogeta, Gotenks (Fusion Dance), Vegito, Kefla, Kibito Kai, Fused Zamasu (Potara) - who fuses
  and how checked on Wikipedia's "List of Dragon Ball characters". No free official art: the two characters
  (`art/dbz_<name>.png`) and the fusion are drawn by Qwen-Image-2.1 as fan art; the fusion prompt names the canon
  character. Narration says "Fu... sion... HA!" (dance) / "The Potara earrings are on!". `--max-dbz-fusions`
  (default 0), records `dbzfusion-<a>+<b>`, playlist "Dragon Ball Fusions", joke pool `dbzfusion`. Every Qwen
  draw uses a random seed (a fixed seed redrew the same failed Snorcanine).
  Parent art: drawn characters kept failing (owner 2026-11-09: Jiren purple, then a chibi alien - "bohot bakwas";
  Cell looked like Goku; Frieza pale green), so parents now come from the Dragon Ball Wiki's official renders
  (dragonball.fandom.com API, e.g. `File:Jiren.png` upscaled x4 with Real-ESRGAN `realesrgan-x4plus-anime`, `File:DBS
  Broly Frieza Render.png`) saved as `media_output/pokemon/art/dbz_<Name>.png` - Toei claim risk accepted by the
  owner. `DBZ_LOOK` descriptions are only the fallback when no render is saved. Gokiren's fused art = the official
  Jiren render edited with Goku's hair (`_provider_edit`). A re-made video whose first upload the owner deleted is
  posted as `<pair_id>@v2` by `.cache/post_one.py` (post id + "-v2"). Since 2026-11-09 the attack itself is a Wan 2.2 clip through HF credits
  (`dbz_attack_video`, `ATTACK_MOTION` per attack, HD via `fal_video.hd_clip`) - the drawn version below was "bohot
  bekar"; it stays only as the fallback.
  Each pair has an `"attack"` (`name`, `say` = what the narration shouts, `color`): style 9 makes it the last move -
  `signature` = ball charged in the hands, then the beam fires straight AT the camera (owner 2026-11-09: the old side
  `beam` went off to one side and looked wrong), or `blast` for ball attacks (Eraser Cannon); the joke moves to the closing line.
  Fan fusions on request (`"fan": true` - Gokkolo, Gokhan, Piccorus): titled "Fan Fusion | What If" and the
  description says it is NOT in the anime. Pair ids for Dragon Ball = the fusion's name (Goku + Vegeta is both
  Gogeta and Vegito), `pokemon_daily.pair_id`.
  Gogeta's first Qwen-2.1 draw had no Metamoran vest: its `fuse` text now spells out the Super: Broly design (open
  black vest, yellow padding, teal sash) and the approved art came from HF Inference Providers (`fal-ai/qwen-image`
  via router.huggingface.co, billed to the HF credits - these DO work with the token's Inference Providers
  permission, unlike ZeroGPU over-quota) when the ZeroGPU quota was gone.
- Fusion art when the ZeroGPU quota is used up (`_qwen_draw(provider_ok=...)`): HF Inference Providers billed to
  the HF credits - Pokemon / Pal fusions via `fal-ai/qwen-image-edit-2509` (both parents as `image_urls`, ~18 s,
  first test matched the owner's Lucarace reference), Dragon Ball via `fal-ai/qwen-image` text-to-image. 3 tries
  on provider errors (a transient 422 once). 2026-11-09: owner asked for 10 Pokemon + 10 Palworld + 10 DBZ fusions
  uploaded without asking - built by `backend/.cache/batch_build.py`, every one checked on a frame strip first.
- Fused art cutout: `pokemon_daily._cutout` = rembg 2.0.59 + onnxruntime with the "isnet-anime" model in
  `backend/.cache/u2net` (laptop venv only; the model came from huggingface.co/skytnt/anime-seg `isnetis.onnx`,
  same md5 as rembg's GitHub release, which 504'd). Falls back to `_key_flat` where rembg/model are missing (CI).
- `backend/scripts/specs/games/gta6_13..22_countdown-NN.json` - GTA 6 countdown (owner request 2026-11-09; GTA 6
  launches 19 Nov 2026 and the owner streams it that day): one English short a day 9-18 Nov, `"post_on"` = its IST
  date (daily_job skips a dated spec on any other day, so "5 days to go" never goes out late). Posted by
  `daily-content.yml` (`--extra-slot gta6:1`). Facts: Wikipedia "Grand Theft Auto VI"; the preload date is left
  out (sources disagree), the 3x-RDR2 map size is labelled reported. Older gta6_01-12 specs (Hindi, Oct 2026) are
  all posted. After the launch stream: clip it like the RDR2 streams (own stream; mute/skip licensed radio songs).
  Launch stream clipped 2026-11-19 (owner's OBS recording `VIDEOS GAMING/2026-11-19 00-00-08.mp4`, 58 min, facecam
  bottom right): plan `specs/gameplay/gta6_launch.json` = 41 shorts (story / action / NPC / graphics, picked from a
  faster-whisper transcript `gameplay_out/gta6_launch/asr.txt` + 10 s frame sheets; menus and crude sexual lines left
  out) + 2 long videos (Lucia's story, Jason's first mission). **NudeNet at 1 fps missed a beach shot (1257-1263 s: NPCs
  in thongs, a bare behind)** - a stricter 2 fps pass (`gameplay_out/gta6_launch/strict_scan.py`, exposed >= 0.25,
  covered buttocks/breasts >= 0.55) caught it; it is in the plan's `excluded` list and cut from short 14 and long 2.
  Run that strict pass + look at the hits for every new open-world recording. Posting: owner approved by judgement
  ("aapke hisab se dal do"), 10 at a time - `.cache/gta6_post.py 1-10` (Instagram light copy + gaming Facebook within
  the 2-a-day cap; YouTube gets `hold:review` during the strike - clear the hold before `gameplay_clips.py upload`),
  state in `run_gta6`, then `laptop_batch.py gta6 --merge-only`.
  GTA 6 day 2 (owner's 2.5 h recording `VIDEOS GAMING/2026-11-19 19-44-31.mp4`, free roam + missions): plan
  `specs/gameplay/gta6_day2.json` = 65 shorts + 5 long videos (free roam / cops, Joey's garage + Brian's rent, the
  impound / Phoenix mission, house repairs, hunting Arnold), picked from 10 s frame sheets (`gameplay_out/gta6_day2/scan.py`,
  one decode pass: 2 fps frames -> sheets + strict NudeNet) - the owner talks Hindi, so the transcript is only a helper.
  `excluded` in the plan: the shower (Jason's bare behind, 0-268 s), beating an NPC woman, Mandy in underwear
  (6540-6810), swimwear at the yacht / pools / neighbors, Arnold shot while kneeling, the drug lab ("collect the acid",
  2880+). `scan_plan.py` checks only the planned parts. Posted with `.cache/gta6_post.py <a>-<b> --plan gta6_day2`
  (same `run_gta6` state, so the gaming Page's GTA 6 cap - prefix `gameplay:gta6_`, 6 a day - counts both plans).
  Shorts 1-20 approved and posted to Instagram 2026-11-19 (Facebook via the 19:30 task after the launch shorts).
  This recording has the game audio TWICE (OBS: two game-audio sources; the copy is 195-265 ms late and ~20-55 %
  per band). A per-band echo filter (`gameplay_out/gta6_day2/fix_audio.py`) removed it, but the owner said "jane do echo
  hone do" - the clips keep the original audio. Tell the owner to mute one of Desktop Audio / Game Capture audio in OBS.
  GTA 6 day 3 (owner 2026-11-20, two recordings, no doubled audio this time): `gta6_day3a` (9:38, 3 shorts - mostly
  settings menus) and `gta6_day3b` (2:51, 72 shorts + 8 long: free roam + bridge jump, gun store + ambush, Cal's JoySystem
  games, the shipwreck dive, errands + haircut, Lucia out of prison, pool + bar fight, the mobility scooter job + Fleeca
  bank). Plan written by `gameplay_out/gta6_day3b/make_plan.py`; every in-plan strict-scan hit was looked at (false alarms:
  shorts, wetsuits, clothed NPCs). `excluded`: bedroom / underwear / shower / towel scenes, the dance party + dating app,
  phone feeds (bikini photos, an offensive meme), bodies after the back-room fight, Dobbs' bloody legs, a man in underwear.
  Not checked against HarryBeast streams yet; post with `.cache/gta6_post.py <a>-<b> --plan gta6_day3b` after approval.
  GTA 6 day 4 (owner 2026-11-21, `VIDEOS GAMING/2026-11-20 21-44-13.mp4`, 2:56, no doubled audio): plan `gta6_day4` = 102
  shorts + 10 long (plane-crash package, gator country, Brian's seaplane deal with Lucia, the parole officer, Pete's escort
  flight, biker hangar shootout, home life + car mods, pool at the Rusty Anchor, beach camp + swamp hideout, Alan and Janet),
  written by `gameplay_out/gta6_day4/make_plan.py`. All 78 in-plan strict-scan hits were false alarms (tank tops, the white
  cue ball, planes). `excluded` also: the coffee-table scene (low camera on Lucia kneeling in sleep shorts - suggestive), bed /
  kiss scenes, the night pool party, Jason shooting a downed biker in a blood pool (5405-5485), bloody bodies, a phone video of
  Janet partying, the owner asking for the strip club on the map, crude radio / subtitle lines. All rendered and strip-checked.
  **The owner found nudity I had not reported**: a topless woman dancing at the night pool party (2:51:30, 10270-10400 excluded) - NudeNet missed the small distant figure and its one hit there was outside the plan, so never opened. Rule since 2026-11-21: open EVERY scan hit of the whole recording and look at every party / pool / beach / bedroom scene on the sheets, then tell the owner each nudity timestamp (even when already cut).
  GTA 6 day 5 (owner 2026-11-21, `VIDEOS GAMING/2026-11-21 15-25-43.mp4`, 2:10, no doubled audio): plan `gta6_day5` = 89
  shorts + 7 long (storm drive + car thief mode, supercar spree + bear protesters, Donnie's lost packages in the swamp, bucket
  truck home, night + morning at home, Skunk Ape + Brian's hangar, the Kingfisher setup mission), written by
  `gameplay_out/gta6_day5/make_plan.py`. All 318 strict-scan hits of the whole file were opened. Nudity / adult spots (all
  excluded): bed + underwear at the start (0-122), the whole Rusty Anchor dock / yacht party / jet skis / nightclub / hotel
  part 4560-6235 (thong bikini ~1:31, nude statue in the club, bare-skin close-up in the club bathroom 1:38:15, sex on hotel
  beds 1:39:20 / 1:40:00 / 1:40:30, bikinis next morning); also cut: a body in the bait shop, a low rear camera on Lucia,
  the phone feed, blood on the airboat. Every short (8 frames) and long (16 frames) strip-checked. Shorts 66-69 + long 6 show
  an NPC knocked into Jason's truck bed and carried to the hangar (no blood) - owner decides. Not posted - waiting for approval.
  Long 3 (~15.5 min) and long 7 (~17.7 min) are over Instagram's 15 min. Approved 2026-11-22 and in the hourly queue.
  GTA 6 day 6 + day 7 (owner 2026-11-22, two recordings): `gta6_day6` (`2026-11-21 20-42-27.mp4`, 2:14 - Donnie's trailer,
  fishing with Cal, the shipwreck dive, the visitor-center setup, the house fire, the hospital escape, Chapter II) = 128
  shorts + 6 long; `gta6_day7` (`2026-11-22 16-03-26.mp4`, 1:28 - Lucia in Port Gellhorn: Vicki, Moses' car jobs, the
  ambulance, Caleb's tractor revenge) = 82 shorts + 4 long. Plans from `make_plan.py` (PARTS = a stretch cut into equal
  shorts). All 201 + 89 strict hits opened (`.cache`-free helper: scratchpad `hitsheet.py` -> `check/hits/hNN.jpg`).
  Excluded nudity: day 6 Jason in underwear (0-262), Lucia in underwear on Jason in bed (5283-5335), underwear in the motel
  bed (7945-7965), a small statue of a naked woman Jason holds (7832-7870, found only on the strip check of the renders); day 7 the Delights strip club with a fully nude dancer (455-750), Caleb's ex-boss naked on the tractor
  (4660-4690), a naked woman in the woods after the alien light (5150-5325). Also cut: blood-pool close-ups, a drugs talk,
  the "Delights Dancers" card menu, close-ups of Lucia's hips in the clothes shop. Both rendered + strip-checked 2026-11-23 (day 6 = 128 shorts + 6 long after the statue cut); every in-plan scan hit was already among the opened whole-file hits. Approved 2026-11-23 ("haan", subtitle swear word / Vicki close-up / pills line kept) and added to the hourly queue (only day6 long 5 and day7 long 1 are under 15 min).
  GTA 6 days 8-17 (owner 2026-12-02: "Clip it all" - every new recording, plus the YouTube Part 7 stream): plans `gta6_day8`,
  `day8b` (YouTube download), `day9` ... `day17` = 1,059 shorts + 42 long, each from `gameplay_out/<plan>/make_plan.py` after
  every 10 s sheet and every strict-scan hit was opened. Render queue: `gameplay_out/_run_build.sh <plans>` (log
  `_build_queue.log`), strip check `gameplay_out/_tools/strips.py <plan>` (+ `zoom.py` for close looks, `hitsheet.py` for
  hit sheets). Results of the strip checks are in `gameplay_out/_review_holds.json` (`hold` = never push for review,
  `ask` = owner decides, renames) - stricter than before: chest-framed bra / bandeau / tube-top shots, crouched or bent-over
  rear close-ups, bodies, drug scenes, strip clubs and slurs in the game subtitles are cut (`_tools/subs_scan.py <plan>`
  OCRs the subtitles of every planned range from the saved `_frames` and lists slurs / sexual / drug lines in
  `check/subs_flags.txt`). **Day 9 was first planned and rendered from the frames of the deleted day-7 recording** (its
  `_frames` folder was stale) - those renders are in `gta6_day9/_wrong_v1/` (never posted); rescanned and replanned
  2026-12-03 (93 shorts + 4 long; male strip show / Jason in a thong 1:24-1:42 cut). Before planning, check that
  `_frames` holds as many frames as the recording is long (2 a second). None of days 8-17 is posted - all wait for the
  owner's review. Day 9's long 2-4 were still the `_wrong_v1` files after the replan (`build` skips an existing
  `long_N.mp4`, so copying old renders aside is not enough - move or delete them); found 2026-12-06 and re-rendered.
  Strip checks of days 13-17 + 9 (2026-12-06) also cut crouched / bent-over rear close-ups in short dresses / shorts,
  chest-framed tube-top / open-jacket shots and Mia's low-cut top from the long videos (the builder ignores `excluded` -
  long segments that touch a cut are split by hand and re-rendered); the outfits themselves (crop tops, tube top under a
  shrug, short tight dress) are an `ask` for the owner in `_review_holds.json`.
  GTA 6 days 18-20 (owner 2026-12-10: "kal maine stream bhi kiya uska recording download kar lo and kaam shuru karo"):
  `gta6_day18` (Part 8, `2026-12-03 21-30-04.mp4`) = 117 shorts + 5 long, `gta6_day19` (Part 9, `2026-12-07 21-26-13.mp4`) =
  112 + 5, `gta6_day20` (Part 10, the 9 Dec YouTube stream downloaded with yt-dlp) = 171 + 7. Every sheet and every strict-scan
  hit opened: no exposed nudity in any of the three (day 18 has men in briefs / a thong - Halifax, cut). Cut lists are in each
  `make_plan.py` docstring (drug lines and map tooltips, the Real Dimez strip-club night, Tyrone's Kitty Litter synthetics,
  rear / chest close-ups, bodies). Rendered through the one-at-a-time lock; NOT posted - waiting for the owner's review.
  GTA 6 day 21 (owner 2026-12-14, the 13 Dec stream in two recordings): `gta6_day21a` (`2026-12-13 21-22-59.mp4`, 15 min) = 10
  shorts + 1 long, `gta6_day21b` (`2026-12-13 21-38-27.mp4`, 2:49 - Meet Mia, Mia's house, Randy's car jobs, Bud, Venture
  Apartments, the "Break the Bank" heist, Port Vice + the Tomas flashback) = 147 shorts + 7 long. All 44 + 571 strict-scan hits
  opened: no exposed nudity. Cut lists in the `make_plan.py` docstrings (whole impound stealth 3655-4255 for crouched rear shots,
  the drug lab with women in underwear, the vape shop, the whale carcass, bed / pool / bikini scenes). Lucia's black bandeau top
  (worn almost all stream) is an `ask`. Not posted.
  GTA 6 day 22 (owner 2026-12-16: "maine abhi ek stream kiya he to download kar lena"): `gta6_day22` = the Chapter 4 Part 1
  YouTube stream (hFnWp4rabTc, 15 Dec, 2:51, yt-dlp 1080p60; starts where day 21b ended) = 112 shorts + 9 long. Every sheet
  (`check/sheet_notes.md`) and all 233 strict hits opened: no exposed nudity. Subtitles of the WHOLE recording OCR'd before
  planning (`gta6_day22/subs_all.py` -> `check/subs_all_flags.txt`; subs_scan.py only reads planned ranges) and the flight's
  objective line too ("Deliver the cocaine to the buyers" 3293-3299 cut). Cut: the synthetics lab with the "Cook" prompt,
  the bikers' fryer threat, an addict knifed in a blood pool, sexual / anti-gay / "kill yourself" / drug lines
  (`SOUND_CUTS`); the plan now trims a short around a sound cut instead of holding it and splits long segments around
  every cut by itself (`minus`). Lucia's bandeau / leopard-shorts stretches and the bodies are region-blurred. Not posted.
  The strip check of the first render found close shots of Lucia WALKING / STANDING in leopard shorts that had no blur (the
  CLIP rear scan only catches crouched / bent-over shots): they are now `SHORT_BLUR` region ranges in `make_plan.py` (shorts
  may sit in them), and 12 shorts + longs 7-9 were re-rendered (old files in `gta6_day22/_old_lucia/`). Strip-check every
  stretch where she walks close to the camera, not only the CLIP hits. Owner 2026-12-17 ("haan"): day 22 is on the posting
  queue after days 8-21 (`gta6_youtube_cloud.LATER`).
  GTA 6 days 14b / 23 / 24 (owner 2026-12-18: "GTA 6 ke clips banao ... renderng bhi start kar dena aur jo ho gaya he ...
  delete kar do"): `gta6_day14b` (`2026-11-29 12-51-55.mp4`, the white-room dream sequence) = 13 shorts + 1 long; `gta6_day23a`
  / `23b` / `23c` (the three 16 Dec recordings: Guardia warehouse raid, Payday Loans + pawn shop, Kingfishers island) = 2 + 1,
  12 + 1, 17 + 1; `gta6_day24` (Chapter 4 Part 2 stream DWUE5314y0U: RV park raid, Sahara packages, Status Auto, Y Hotel
  apartment, meditation, AudaCity, Windsor job, Pete's flight, Yago + the Guardia brothers) = 114 shorts + 8 long. Every
  sheet, every strict hit and the whole-file subtitle OCR read; cut lists in each `make_plan.py` docstring (cocaine / narcotics
  map text, synthetics lab, Kitty Claps photoshoot, slur and sexual lines as `SOUND_CUTS`). All rendered + strip-checked;
  the five recordings were deleted after `gameplay_daily.rendered` said done. Owner 2026-12-19 ("haan kar"): on the
  posting queue (`LATER`, day 14b after day 14, days 23a-24 after day 22).
  **Day 25 (`2026-12-18 00-50-16.mp4`) is not clipped**: a naked man at 0:10-0:14 and a nude woman at 1:25-1:29. Recording deleted 2026-12-19 (owner).
  GTA 6 day 26 (owner 2026-12-20: "naya stream kiya he ... shorts and long videos banao ... location, mission, and looting ke bhi"):
  `gta6_day26` = the Chapter 4 Part 3 stream (PrOZvu6YOy4, 19 Dec, 2:00, yt-dlp) = 115 shorts + 7 long (AudaCity dirt-bike trial,
  Shorefront bank job, Yasmani's Gold Blammer necklace hunt, cafe + Y Hotel apartment, Lucia's escape + Raul's yacht, Ajax Gym +
  Kordell, Raul's plan + Randy's garage). All 305 strict hits opened: no exposed nudity. Cut: Kitty Litter lab, Felix's crack
  factory, the Cecilia mansion / webcam rooms, Yasmani's VAPE & SMOKE SHOP (cannabis poster + bongs, like day 24), the gym changing
  room (the OWL region blur MISSED a woman in a towel and Lucia in a sports bra - a long-video strip check at 3 s steps found it) and
  the tanning salon; map frames at short ends found on the strip check are taken out as `SOUND_CUTS` entries (the plan trims the
  short around them). Renders whose numbering shifted were renamed, not re-rendered (old files in `gta6_day26/_old_smoke/`).
  Loot short `gameplay_out/loot_shorts/loot-d26-blammer.json` (Gold Blammer, $15,000 from Yasmani, Vice City Gun & Pawn back room;
  `day26_loot.json` = OCR hits). Day 26 has no collectible-card short: Lucia only examined the card on
  the Y Hotel shelf (no value shown). Part 4 (qVbMqPWdvwA, 20 Dec, 2:41) = `gta6_day27`, downloaded by `gameplay_out/_dl_part4_wait.sh`
  once YouTube leaves post_live processing (a download during post_live skips 403 fragments and gives a broken file).
  GTA 6 day 27 = `gta6_day27` (Part 4, 2:41) = 166 shorts + 8 long. All 273 strict hits opened: no exposed nudity. Cut: the drug trip
  in the container (1018-1476), drug popups, Lucia in a bikini top (8394-8522), Tyrone + the Kitty Litter lab (8700-8970). Region blur:
  junkyard crouched rear shots, bodies, Lucia in the armour vest with NO shirt (6586-8394 - she puts it on at 6586; the first plan said
  6682 and the long-6 strip check caught it) and in tight leopard shorts (8522-9662, like day 22). That wide body blur also blurs Abe /
  Jason in the office scenes. Re-rendered clips' old files in `gta6_day27/_old_vest/`, `_old_vest2/`. Loot shorts from it:
  `loot-d27-safe-code` (note in the Kolt stash house -> Brooks Boatworks safe 6823, +$6,632), `loot-d27-card-panic` (graveyard) and
  `loot-d27-card-comic` (Millport trailer; the game's card name "Right Wing: America's Hero" - owner kept it). Owner 2026-12-23 ("haan
  sab daal do queue me"): days 26 + 27 on the posting queue after day 24 (`LATER`), and the 4 loot shorts (safe code, Blammer, 2 cards)
  at the front of `clips/gta6-youtube` (`.cache/gta6_front2.py`, ids `gameplay:gta6_loot:short04-07`; keeps every existing entry).
  GTA 6 day 28 = `gta6_day28` (Chapter 4 Part 5 stream bdlQnH8veQ4, 2:27; owner 2026-12-23: "haan dono kar do / location and loot
  wali videos bhi") = 143 shorts + 7 long (Saber Shipping, rooftop card + Saber Shipping Yard, night raid + lowrider to Port Gellhorn,
  Y Hotel + Zenith gym, M7 compound, Megamundo party, hostage rescue + helicopter). All 362 strict hits opened: no exposed nudity. Cut:
  bed scene (Lucia in a bra) + swimwear wardrobe + Jason in underwear (4655-4803), gym hip thrusts, the end pool with bikinis (8786+),
  Tyrone's Kitty Litter talk + the synthetics-lab search, the packaging room, cocaine / weed popups and map tooltips. Lucia's outfits
  (leopard shorts, then a backless halter + mini skirt) and the party dresses: NO blur at all (owner 2026-12-23: "Lucia ke body ke clothes ko blurr mat karo", then no body / blood blur either - the first plan had blurred the whole recording). Loot shorts:
  `loot-d28-safe-codes` (the office map board shows 1122 "Oficina" and 8046 "Botes": Saber Shipping safe +$9,957, Saber Shipping Yard
  safe +$5,398) and `loot-d28-card-manatees` (Manniken Stills, Vice City Manatees 3/24, rooftop pool deck by the dome). Owner 2026-12-23 ("haan"): day 28 on the posting queue after day 27 (`LATER`), the 2 loot shorts at the front (`.cache/gta6_front3.py`, ids `gameplay:gta6_loot:short08-09`).
  More loot / location shorts from days 24-28 (owner 2026-12-23: "loot, car locations, money loot ka video bhi bana bohot saare"):
  `loot-d26-shorefront-bank` (safe code 8012, $14,760), `loot-d26-28-best-robberies` (take values from the map), `loot-d24-26-supercars`
  (Sunrise Premium Autos, Status Auto Imports, Vice Decor District), `loot-d26-27-exclusive-shotguns`, `loot-d26-mod-shops`; approved
  2026-12-24 ("haan queue me daal do") and at the front as `gameplay:gta6_loot:short10-14` (`.cache/gta6_front4.py`). The older day 21b / 22
  samples (police car trunk, $900 Otis Adams card, Little Cuba Hind) followed the same day as `short15-17` (`.cache/gta6_front5.py`). edge-tts fails in
  bursts: `build_loot.py` retries a beat 8x with a backoff.
  A shot can carry `"blur": [[x0, y0, x1, y1], ...]` (source pixels, e.g. a fence's narcotics row). Day 29 (Chapter 4 Part 6
  stream HKYYY6KnC7I, owner live 2026-12-26): `loot-d29-loot-glitch` (refill the same stash) approved and at the queue front as
  `short18` (`.cache/gta6_front6.py`); `loot-d29-relationship` remade after the owner's note (go back into the back room and come
  out again -> a +heart pops up; heart times in its spec note). 2026-12-28 (owner: "aaise loot, marked bills aur bohot saare video
  banao"): 7 more how-to shorts from days 24-29 (sell cars, free gift vehicles, biggest banks, stash cars, fences, Scooter Bros,
  don't lose loot), shown on the review page. Gaps avoided in them: Lucia bent over a bike (day29 7056+), narcotics text.
  GTA 6 day 30 = `gta6_day30` (Chapter 4 Part 7 stream gXtoum0rzjg, 2:59; owner 2026-12-30: "maine live stream kiya he to aapna
  kaam karo") = 179 shorts + 7 long (Randy's Wish List: '64 Coquette, Benefactor Dubsta, Buckingham Jubilee, '64 Mamba GT from
  Leaf Links; Dre'Quan + the Crowex dealer; the airport baggage job with Omar; Chatfield Storage chop yard; the Purple Drank Emerus).
  All 131 strict hits + 30 sheets opened: no nudity. Cut (no blur): Kitty Litter talk, the peacock shot, Jason knocking down a woman
  at Leaf Links (4958-4998), KD's club / pool bikinis / Royce's cabana (5950-6240), the Rocky Chavez synthetics lab (6395-6995),
  bodies dumped in the water, menus (CLIP menu >= 0.5 + OCR), slur / sexual lines as `SOUND_CUTS`. Short titles are in
  `gta6_day30/titles.txt`, written from 4-frame sheets per short (`check/psheets/`), not from the story outline. Owner 2026-12-30 ("yes"): on the posting queue after day 28 (`LATER`; short 143 held - guard shot, too little left to trim). Day 29 has no plan (only loot shorts).
  Car-location shorts (owner 2026-12-30: "cars ke location ka bhi videos banao bohot"): `loot-cars-top-value`, `-not-worth`,
  `-trackers`, `loot-d29-dolos-exotic` from the car cards `car_scan.py` reads (`dayNN_cars.json`), on the review page.
  GTA 6 day 31 = `gta6_day31` (Chapter 4 Part 8 stream yaG6J6OXJVI, 1:51; owner 2027-01-02). YouTube AGE-RESTRICTED the stream
  (harmful & dangerous - drugs), so yt-dlp gets "Sign in to confirm your age" (cookies from the browser were refused): the owner
  puts a YouTube Studio download (720p30) in `VIDEOS GAMING`, renamed with `[<id>]` so the scan globs find it. Renders upscale it;
  `loot_shorts/build_loot.py` scales every source to 1920x1080 first, so `cx` / `ring` stay in 1080p pixels. 78 shorts + 5 long
  (Truffade Thrax from the Dalton Island Club, Lucia + Nate, Andres de Leon's security job, the helicopter rooftop battle, the
  Pay 'n' Spray). All 204 strict hits opened: no exposed nudity, BUT NudeNet missed an NPC woman at the Y Hotel front in a
  skin-tight nude-coloured outfit that looks naked (57:29-57:57, 3449-3477) - found on the long-3 strip check, cut, long 3 + shorts
  47-48 re-rendered (old files `_old_ytwoman/`). Look for skin-toned outfits on every strip, NudeNet does not flag them. Cut: beach swimwear, gym sports bras, the ice-cream close shots,
  2530-3300 (Lucia bent over, the "#loadoff" phone photo, the whole "Coochie Camper" adult-film shoot, Jason in underwear, the bed),
  Tyrone's place, The Vault nightclub 4080-5545 (molly / coke / drug dealer / dancers / the "hoes" song), the pause menu at the end, Y Hotel tourists in swimwear (3348-3358). Lucia's backless red sequined halter mini dress (shorts
  32-46, long 2) looks topless from behind at thumbnail size: an `ask` for the owner.
  Loot short `loot-d31-dalton-valet` (Thrax $21,250 / register $100,000 and 4 more cars in the club's valet lot, Carbonizzare sale
  +$8,950 at Pay 'n' Spray - Waxman Island, which then closes for a while) on the review page. Owner 2027-01-02 ("haan"): day 31
  on the posting queue after day 30 (`LATER`), the red-dress shorts 32-46 + long 2 included.
  **Days 8-21 approved for posting** (owner 2026-12-15: "review ke liye aapne saare videos dekhe kya ki nudity to nahi he,
  agar nahi he to sahi he phir jane do"): `gta6_youtube_cloud.LATER` puts their shorts and long videos on the GTA 6 queue
  AFTER the older plans (same pace on YouTube / Instagram / Facebook); everything under `hold` or `ask` in
  `gameplay_out/_review_holds.json` stays off (`review_blocked`). The numbered `ask` clips were split the same day (owner "haan" to Claude's advice): violence without blood
  (stun gun, car jacking, NPC on the ground - 20 clips) moved to `_cleared` and post; suggestive framing / sex-joke subtitles
  (15 keys) moved to `hold` for good (the 16 Nov strike is active until ~mid-Feb 2027). Plain outfit walking shots (`_outfit`) post. They are NOT in `gta6_hourly.SHORTS` - `gta6_relogo.py`
  reads that list and would re-render them from (deleted) recordings without the blur.
  **Blur instead of cut** (owner 2026-12-14 on that cut list: "in sabko blurr kar do"): a plan's `"blur": [{start, end, mode, why}]`
  ranges are blurred, not cut - `scripts/gameplay_blur.py` writes a blurred 1080p60 patch per range
  (`gameplay_out/<plan>/_blur/`, video only, NVENC) and `gameplay_clips._vin` splices the patches into every short / long segment
  that touches one (audio stays the recording's). Only menus / maps / blank screens and bad SOUND (crude lines) are still cut.
  Long videos run through the blurred parts; shorts stay out of the big hand-picked ranges (a fully blurred short is useless).
  **Only that part of the picture** (owner 2026-12-15 on a whole-frame sample: "pura screen nahi hona chahiye only that
  perticular section"; the owner also said this much game blood may show): mode `"region"` - OWLv2 zero-shot boxes
  (`google/owlv2-base-patch16-ensemble`, GPU, batch 2 - batch 8 spilled out of the 4 GB and ran 6x slower; the processor's own
  CPU resize took ~3 s a frame, so frames are padded + resized on the GPU) on the 2 fps `_frames`, cached in
  `<plan>/check/owl.json`. Suggestive ranges blur the chest-to-thigh band of every close person (box >= 22 % of the frame high,
  head and feet stay visible), swimwear ranges (pool / bikini / underwear) every person whole however small, gore ranges dead
  bodies / blood pools / carcasses; the owner's facecam is skipped, and where a blur still reaches the corner (and in `full`
  mode) the owner's cut-out is pasted back sharp (`_cam_mask`: u2net_human_seg per saved frame, cached in
  `<plan>/check/facecam/`); boxes held 0.75 s. `_tools/blurlist.py` gives every range
  `region` except `FULL_WORDS` (drug lab, smoke shop decor, strip-club stage / entrance - the place itself is the problem).
  NudeNet boxes ("boxes" mode) found nothing on clothed crouched rear shots. Extra rear shots come from `gameplay_out/_tools/clip_scan.py` (zero-shot CLIP ViT-L/14 on the 2 fps
  `_frames`, HF cache on F:) + `_tools/blurlist.py` (CLIP "rear" >= 0.45, 2-3 s each, may sit inside shorts); `clipsheet.py
  <plan> --rear 0.45` makes the sheets to look at. CLIP calls a bandeau "swimwear", so only its rear label is used, and it misses
  crouched shots in the dark - stealth stretches stay one long blur.
  Cuts found on the strip check go into `STRIP_CUTS` in the plan's `make_plan.py`: the shorts that contain them are held in
  `_review_holds.json`, and the long segments are split around them. `build` gives the pieces of a split segment one
  chapter. The old `_work/seg_*` files must be deleted first, because they are cached by index.
  **Recordings of days 9, 13-20 deleted by the owner 2026-12-12** (all clips rendered; ~208 GB): their rendered clips in
  `gameplay_out/<plan>/` are now the only local copy - a new cut is made in the rendered clip (Parts 5-10 can be re-downloaded).
  **Part 11 stream (VGqnPUqBIYc, 11 Dec) showed nudity** (owner 2026-12-12): a nude woman + sexual subtitle at 2:14:05-09
  and a thong close-up ~2:11:45, inside the porn-shoot mission (pool 2:09:10 - black screen - 2:14:48). The API cannot
  blur or trim; the owner's Studio cut shrank the video to 5:44, so `gameplay_out/part11_clean/` re-uploads the owner's
  download with 2:09:10-2:14:48 cut out (stream copy, keyframe at 8088.13; `upload.py`, same title / description / tags,
  thumbnail = YouTube's 480 px copy upscaled; new video `KmXK_ondQ_Q`, 13 Dec 00:07, public). Whole-stream strict scan in `gameplay_out/part11_check/` (543 hits, all
  opened): no other nudity; suggestive spots left in (Gil's office poster + sculptures, the night car-meet bikini party,
  the furry van). Age restriction and the old video's privacy are set by the owner in Studio (not in the API).
  Stream VODs are the owner's own uploads: check a new stream for nudity the same way when the owner asks.
  **GTA 6 "secret loot location" shorts** (owner 2026-12-13, reference + rules in `F:/AI AGENT/references/gta6_valuable_item_location/notes.md`): `gameplay_out/loot_shorts/loot_scan.py <frames> <out.json>` OCRs a recording's saved `_frames` for loot / safe / pickup / map text; a spec (`part11_spec.json`: beats = narration line + shots with source time, speed, crop centre, zoom, badges, place card, loot counter) is rendered by `build_loot.py <spec> [--calm]` (owner's voice via VC, 9:16 window of the top 878 rows - no game subtitles, facecam blurred - no game audio, synthesised SFX + NCS bed). First sample from Part 11 (alien bunker off Boundary Rd, jewelry safe code 4207 at Ocean Beach mall, Peacock Estates weapon wall), fast + calm cut, 65 s. Owner 2026-12-14: less zoom on the code keypad, show the map longer - a shot's `ring` [x, y] (source pixels) draws a pulsing red ring on the map marker, each map ~3.5-4.5 s (check the map frames are not the dark fade); calm cut preferred. If a place has no map in the recording, look for it in other recordings or draw our own map card - map pictures from other sites are someone else's work. Calm cuts of Part 11 + 2 framework samples ($20k safe, alien boost) approved ("sahi he") and put at the FRONT of `clips/gta6-youtube` by `.cache/gta6_front.py` (ids `gameplay:gta6_loot:shortNN`, queue entries with `"front": N` stay first in every re-sort). Places / values only from the game's own text.
  Running the render through the lock needs Git Bash by full path (`C:/Program Files/Git/bin/bash.exe`): a bare `bash` is
  WSL's and exits 1 at once.
  **GTA VI logo** (owner 2026-11-23: "simple GTA 6 ke text ke jagah ek mast logo", picked design A of two): `gameplay_clips.gta6_logo`
  (white "GTA" + "VI" in a Vice City sunset gradient with a pink glow - our own design, not Rockstar's trademarked logo)
  replaces the red text badge on every short whose plan game is in `LOGOS`. `.cache/gta6_relogo.py` re-renders the shorts not
  on Instagram yet in hourly order (427 on 2026-11-23; `--all` also does the posted ones for YouTube), swaps each file only
  while `hourly.lock` is absent, deletes its stale `.light.mp4` / NudeNet cache, logs to `gameplay_out/relogo.log`.
  **Official GTA VI logo since 2026-11-28** (owner: "GTA 6 wale shorts me na GTA 6 ka original logo lagao"): `LOGOS` now
  draws `gameplay_clips.gta6_logo_official` (Rockstar's logo from Wikimedia Commons "Grand Theft Auto VI logo (with gradient).svg",
  marked public domain there but still Rockstar's trademark - owner's choice; `backend/assets/gta6_logo_official.png`). The launch /
  day 2 / day 3 recordings are gone, so finished shorts are not re-cut: `gc.swap_gta6_logo` = ffmpeg `delogo` over the old badge
  (`OLD_GTA6_BOX`) + the logo on top, ~10 s a short, v2 hooks / captions kept. `.cache/gta6_logo_swap.py` did every short on
  disk (511; done list `<plan>/logo_official_done.txt`, log `gameplay_out/logo_swap.log`). `gc.has_official_logo` = in that list
  or written after `OFFICIAL_SINCE`. The 391 shorts already on `clips/gta6-youtube` were not re-pushed (12 GB): `post` swaps the
  logo on CI before the upload unless the queue entry has `"logo": "official"` (set by `push` / `v2-sync` from now on).
  Laptop tasks run through `conhost.exe --headless` since 2026-11-22 (owner: "ye kyu khul raha he" - the hourly task
  opened a cmd window every hour).
  **GTA 6 Chapter 1** (owner 2026-11-21: "kya aap editing kar sakte ho youtube ke liye ... ek chapter 1 banao", chose the
  launch stream, intro + chapter cards, zoom + text pop-ups, English subtitles): an EDITED 31:46 story video, not a clip cut.
  Folder `gameplay_out/gta6_launch/chapter1/`: `edl.json` (hook moments, title shot, 13 parts of source segments with
  `pops` = text pop-ups and `zooms` = punch-ins), `edit.py` (renders each piece with NVENC h264 - the RTX 3050 encodes 1080p60
  fast - then concat copy; writes `chapter1.mp4`, `chapters.txt`, `timeline.json`), `ocr_subs.py` (RapidOCR 1.4.4 in the
  venv reads the game's burnt-in subtitles at 2 fps -> `subs_raw.json`; the Whisper transcript of this stream is too poor for
  captions), `make_srt.py` (-> `chapter1.en.srt` for the YouTube caption upload, swear words masked as f*** etc.),
  `description.txt`, `thumb.jpg`. The whole launch recording was strict-scanned (`gta6_launch/full/`): 45 hits inside the
  edit, all false alarms. Not uploaded - YouTube strike; shown to the owner in VLC first.
  **GTA 6 Full Chapter 1** (owner 2026-11-26: "1st Story Missions only, 2nd Short Highlight, 3rd Free Roam", ONLY Chapter 1 =
  launch stream -> `gta6_day6` 7690 s, the "Chapter II" card): `gameplay_out/gta6_chapter1_full/` - `make_edls.py` builds
  `edl_story.json` (~4:48, the launch Chapter 1 edit + the story long videos), `edl_highlight.json` (~1:01, big story beats)
  and `edl_freeroam.json` (~3:46, free roam / side activities) from the plans' long videos (already cut around every excluded
  range; excluded ranges are subtracted again). `edit_full.py <name>` renders with the chapter1 `edit.py` functions, pieces
  cached by content in `_pieces/` (the highlight reuses the story's). Story vs free roam split per long video is a judgement
  call - the owner can move parts. Shown to the owner before any upload. The strip check of the finished videos found a
  gore close-up the day-5 plan had kept (pigs eating Donnie's bloody body, day5 7190.5-7198.5, in short 80 + long 7):
  added to `excluded`, short 80 / long 7 put in `hourly_held.json` (`push-long` now skips held ids too), Story +
  Highlight re-rendered. Strip-check every edit for gore too, not only nudity.
  **Name the right character** (owner 2026-11-28: "dekho us clip me konsa character he" - four day-3b shorts and two long
  videos said "Mandy" for Shirley, the scooter-mission neighbour): read the game's subtitles / objective text of each clip
  (RapidOCR) before naming anyone in a title, hook or chapter - never guess a name from the frame sheets. A wrong burned-in
  title is fixed without the recording by `.cache/gta6_retitle.py <plan>:<n> "<New Title>" [--hook ...]` (delogo + redraw,
  plan / best-100 / edits.json updated); YouTube titles via `videos().update`; Instagram captions cannot be edited.
  **Shorts edit v2** (owner 2026-11-26: "jyada se jyada views"; data: 12 shorts/day averaged 383 views, 50/day ~0, Lucia /
  story titles 330 vs 42): `scripts/gta6_shorts_v2.py` re-edits the 100 best (`specs/gameplay/gta6_best100.json`, hand-picked
  story / Lucia / action moments, each with a HOOK line): best 20-35 s window (game audio loudness + dialogue), hook text
  over the first 2.4 s, the game's own English subtitles (RapidOCR at 2 fps) as big captions under the video (swears
  masked), footer moved down; old cut kept in `<plan>/_v1/`, log `gameplay_out/_v2/edits.json`. `gta6_youtube_cloud.py
  v2-sync` takes not-yet-re-edited best shorts OFF the YouTube queue and puts re-edited ones at the FRONT (`"v2": true`).
  YouTube volume since 2026-11-27 (owner: "1 short every 2 hours and 1 long every 5 hours"): `PER_4H` = 1, `GAP_H` = 2,
  `LONG_GAP_H` = 5 in `gta6_youtube_cloud.py` (was 10 shorts + 1 mission every 4 h); Instagram task every 4 h.
  All 100 re-edited and strip-checked 2026-11-27 (no nudity / gore close-ups). The OCR glues words together, so the first
  swear mask (`` word match) missed "wearefucked" / "officerbullshit": the roots are now masked inside words too, and
  `gta6_shorts_v2.py --recheck` re-reads each done short's captions and re-renders (same window) only those the new mask
  changes (`file_rev` in `edits.json`; `v2-sync` re-copies a short whose `file_rev` went up). Shorts already on YouTube
  keep the old captions.
  **Chapter 1 mission videos** (owner 2026-11-26: "jitne bhi missions hue he chapter 1 me usko bhi banao and upload wali me
  dal do 4 ghante wale me"): `missions.py` joins the Story's own pieces into 25 videos (launch parts grouped into missions
  1-5, every story long video = one mission) -> `missions/mission_NN.mp4` + thumb + `missions.json` (title "GTA 6 Chapter 1
  Mission N - <name>", chapters, `replaces` = the 22 plan long videos with the same footage). `push-long` queues the
  missions first (ids `gameplay:gta6_ch1:missionNN`) and never the replaced plan longs; `post-long` uploads one mission
  every 5 h since 2026-11-27, then the other long videos at the same pace. The long branch holds 6 (~30 h); the laptop's
  4-hourly task refills it (`push-long 6 --if-low 4`), so with the laptop off long uploads stop after ~30 h (shorts go on).
  **11 missions sat unposted 29 Nov - 6 Dec**: NudeNet hits put them in `run_gta6/hourly_held.json` and `push-long` skips a
  held id that is not in `hourly_cleared.json` - nobody looked. On 2026-12-06 all 28 hits were opened: missions 1, 3, 5, 10,
  11, 17, 20, 21, 25 were false alarms (tank tops, bar scenes, a hand with a card) and went into `hourly_cleared.json`.
  Mission 22 (boat cutscene, chest-framed low-cut top, day6 2182-2262) and mission 24 (Kat in a swimsuit top in the car,
  day6 5374-5383 + 5398-5403) were cut (owner). The day-6 recording was gone, so the cut was made in the Story's rendered
  pieces: the EDL segment is split in `edl_story.json` (old copy `edl_story.before_cut_2026-12-06.json`) and the new pieces
  are trimmed from the old piece file with the same key scheme, then `missions.py --only N` + `edit_full.py story`.
  Check `hourly_held.json` for mission ids now and then - a held long video never posts by itself.
  **Chapter 2 + 3 missions and Full Story** (owner 2026-12-16: "jo chapter 1 pura video tha waisa chapter 2 ka bhi karna phir
  chapter 3 phir continue", picked "Mission videos" + "Full Story"): `gameplay_out/gta6_chapters/missions.py <ch> [--only N]
  [--story]` joins each plan's rendered long videos (recordings of days 6-20 are gone) into one video per mission with a title
  card -> `ch<N>/mission_MM.mp4` + thumb + `missions.json`; `--story` concat-copies them into `story[_partK].mp4` (parts
  under 11.5 h) + `story.json`. Chapter 2 = days 7-10 (16 missions + 19.8 GB story), Chapter 3 = days 11-21b (43 missions +
  story in 2 parts, 45 + 7 GB; day11 long 3 and day12 long 1 left out for content). Chapter 4 (built 2026-12-23, owner: "chapter 4 ke missions and full bana") = days 22-27: 33 missions + one 8.23 h / 29 GB story
  (day22 long 3 street races and day27 long 4 supercar drive left out); NOT approved yet. The
  long-video queue (`gta6_youtube_cloud.py push-long`) takes a chapter's missions only once its `missions.json` has
  `"approved": true` (ids `gameplay:gta6_ch<N>:missionMM`). Chapter 2 + 3 approved by the owner 2026-12-17 ("haan"); the Full Story files are for the
  owner to copy to the phone (too big for the GitHub queue). Rendering: long videos with blur patches (day 21+) carry
  another colour tag inside the patches, so ffmpeg rebuilt the filter graph there and trim restarted - renders stalled or
  lost video (mission 38: 7:20 video under 11:15 audio). `render` passes `-reinit_filter 0` on the inputs; check video vs
  audio length of every new mission (`-map 0:v -c copy -f null -`).
  **Full Chapter 1 videos to YouTube** (owner 2026-12-06 chose "All 4"): the 31-min edit (`gta6_launch/chapter1`, English
  SRT added as captions), Highlights, Story (4:48 h, 22 GB) and Free Roam (3:46 h) are too big for the GitHub queue, so the
  laptop uploads them itself: `.cache/gta6_full_upload.py` (resumable 64 MB chunks that pick up after network errors, one
  video a run, NudeNet hits block an item until its id is in `hourly_cleared.json`, records in `run_gta6`), laptop task
  **GTA 6 Full Chapter 1 Upload** daily 14:00 IST (`.cache/gta6_full_upload.cmd`, then `laptop_batch.py gta6 --merge-only`,
  log `backend/logs/gta6_full_upload.log`). **Task disabled 2026-12-07** (owner: "mission wala band kardo kyuki pahile se
  videos upload ho rahe the" - the mission videos already carry this footage); only the 31-min edit was uploaded
  (`Ruk44j9HVrQ`, 7 Dec 20:20, captions failed: the token lacks the caption scope) and set PRIVATE the same evening (owner).
- `backend/scripts/specs/gameplay/<plan>.json` - cut plans for the owner's own stream recordings.
- `backend/scripts/specs/games/yugioh_NN_<card>.json` - Yu-Gi-Oh card explainers (owner 2026-11-16: "har card ke bare me
  batao english me ki kya he kya karta he and kaise use karna he" + "players ke best cards" videos). Format: what it is
  (type / Level / ATK / DEF), what it does (official card text from the YGOPRODeck API, said simply), how to use it (real
  support cards, their official text). Story facts: Wikipedia + Yugipedia. Images = official card art from
  images.ygoprodeck.com (`url:` refs; Konami claim risk like the Pokemon art); NO anime clips. `"style": "cinema"` +
  `"tts_voice": "en-US-GuyNeural"` (game_videos routes any spec with style cinema to `cinema_video.py`). Built and posted
  only through the review queue: `laptop_batch.py ygo --extra-slot yugioh:N` then `post_reviewed.py`.
  50 specs written 2026-11-16 by `.cache/yugioh_write.py` (44 card explainers + 6 duelist best-card videos: Yugi, Kaiba,
  Joey, Jaden, Yusei, Zane). Egyptian God pairs (owner 2026-11-17: for each God a "deck" video = the support cards, and
  a "how to summon it" video): orders 51-56 (`slifer-deck`, `slifer-summon`, `obelisk-deck`, `obelisk-summon`, `ra-deck`,
  `ra-summon`) written by `.cache/yugioh_gods_write.py` from the official card text, TCG / Master Duel cards only (Holactie
  named as OCG only); built in their own run folder `run_ygo_gods` so the daily `ygo_post.py` drip (reads `run_ygo`) never
  posts them before the owner has watched them. Owner 2026-11-17: several of those cards are NOT in Duel Links (the
  owner plays Duel Links), so 51-56 are titled "Yu-Gi-Oh Master Duel and TCG" and Duel Links versions are orders 57-62
  (`yugioh-dl-*`, `.cache/yugioh_gods_dl_write.py`, run folder `run_ygo_gods_dl`): only cards / Skills Duel Links Meta
  lists (its card API has release + obtain data; YGOPRODeck's "Duel Links" format flag misses newer boxes), Speed Duel
  rules (4000 LP, 3 Monster Zones), and the Ra deck = Duel Links Meta's top deck of 2026-11-15. Always say which game a
  Yu-Gi-Oh deck video is for. All 12 approved 2026-11-17 and posted to Instagram with `.cache/ygo_post.py 6
  instagram_gaming --run ygo_gods_dl` / `--run ygo_gods` (makes the `.light.mp4` copy itself); their YouTube holds stay
  until the strike week ends (`ygo_post.py 6 youtube --run <tag>`); also on the gaming Facebook Page on the owner's request (`store.FB_GAMING_IDS`). Next ideas the owner liked: Duel Links / Master Duel "best deck" videos from the live
  top-deck APIs (duellinksmeta.com / masterduelmeta.com `/api/v1/top-decks?sort=-created`), Duel Links card explainers
  (8,270 cards - start with the ~300 used in top decks), and a deck plan from the owner's own Duel Links collection
  (owner will share a phone screen recording of the card list, Skills and gems).
  Batch 3 (owner 2026-11-19: "20 - 5 Trap cards, 5 Spell Cards, 5 Monster Cards, 5 Best Deck"): orders 63-82 by
  `.cache/yugioh_batch3_write.py` - 15 card explainers (cards not in 1-62) + 5 Duel Links deck guides (Memento,
  Centur-Ion, Dark Magician, Icejade, Stardust / Synchron; newest list of each from the top-deck API, Skill text from
  `/api/v1/skills?name=`; the deck-type filter in the top-decks query does not work - pick ids from the newest 60).
  Built in `run_ygo3` (`laptop_batch.py ygo3 --extra-slot yugioh:20 --skip-retry`); frame-checked by Claude and added to
  the daily drip 2026-12-06. **Yu-Gi-Oh needs no owner review** (owner 2026-12-06: "Yugioh ke liye review mat pucho"): Claude
  checks a new batch itself (NudeNet + a frame sheet of every video for suggestive card art) and adds its run to `RUNS` in
  `.cache/ygo_daily.py`.
  Voice / card sync (owner 2026-11-20: "the voice is telling about the card but at that time previous card is
  displayed"): cinema scenes used to get equal slices of the video. Now a scene's optional `"cue"` (the script words
  where it starts) makes it cut in on that spoken word (`cinema_video.scene_starts`, edge-tts word timings; scenes
  without a found cue are spread between the found ones; no cues = old equal split). `yugioh_batch3_write.py` writes
  the cues and orders explainer scenes the way the narration says them. Queued videos are re-rendered in place with
  `.cache/cinema_rebuild.py <run folder> [n,...]`. Specs 1-62 got their cues from `.cache/yugioh_cues.py` (card name /
  section question / "Number N" found in the script, `OVERRIDES` for the odd ones) and were re-rendered in run_ygo,
  run_ygo_gods, run_ygo_gods_dl before their held YouTube uploads (their Instagram posts were already out of sync).
  Batch 4 (owner 2026-12-18: "haan banao yugioh ke videos" - the drip had run out): orders 83-102 by
  `.cache/yugioh_batch4_write.py` - 15 card explainers (5 Traps, 5 Spells, 5 Monsters) + 4 Duel Links deck guides (HEROs,
  Snake-Eye, Rescue-ACE, Odd-Eyes; newest King of Games lists 17-18 Dec) + the Duel Links Meta tier list of 18 Dec; data in
  `F:/AI AGENT/tmp/ygo4`. Scripts follow HOOK -> VALUE (joke inside) -> SOLUTION -> save CTA. Built in `run_ygo4`.
  NCS background music on Yu-Gi-Oh (owner 2026-12-18: "yugioh ke videos me abhi se background music NO COPYRIGHT SONGS
  lagao"): `cinema_video.build_video` mixes the spec's NCS track under the narration (`ncs_music.wants` = ids starting
  `yugioh`, `"music": false` turns it off; `ncs_music.bed_file`) and `game_videos.post_text_and_tags` adds the NCS credit -
  laptop only (CI has no mp3s, then neither music nor credit). All 82 built videos were already on Instagram except
  run_ygo3 `dl-deck-stardust-synchron`, which got the music remuxed in (old file `.nomusic.mp4`) and the credit in its caption.
  Owner's voice on Yu-Gi-Oh (owner 2026-12-01: "har jagah me mera aavaj dalo"): every Yu-Gi-Oh video not on YouTube yet
  (run_ygo, run_ygo_gods_dl, run_ygo_gods) and batch 3 (run_ygo3) is re-rendered in place with the owner's voice by
  `.cache/ygo_revoice.py` (cinema_rebuild per video, pauses 04:40-06:40 / 20:05-21:30 for the other GPU voice tasks,
  done ids in `<run>/_revoiced.txt`, log `backend/logs/ygo_revoice.log`). It skips videos already on Instagram since
  2026-12-13: re-voicing posted ones used up the daily task's 40-min budget, so run_ygo3 #1-10 and run_ygo_gods went out
  with the AI voice (owner: "Yugioh me mera aavaj lagao"); run_ygo3 #11-20 were re-voiced by hand that day. Everything built on the laptop already speaks
  in the owner's voice (`OWNER_VOICE=true`); only CI builds and videos made before 2026-11-24 have the AI voice.
- Payana Museum shorts (owner's own phone videos of 14 Nov, `F:/AI AGENT/VID20261114*.mp4`): `.cache/carmuseum_specs.py` (25
  shorts, English text, original sound, facts from the museum boards / Wikipedia), `.cache/carmuseum_build.py`, approved by
  the owner 2026-11-16 (`carmuseum_out/approved.txt`), posted by `.cache/carmuseum_post.py <n>` to Instagram + gaming Facebook
  (2 a day there, `custom:carmuseum-` in `store.FB_GAMING_DAILY`) while YouTube is frozen by the strike. Round 2 (owner 2026-12-04: "Add it on a CineAI instead of HarryBeastGaming youtube channel and post in instagram and facebook also"): all 25 go to the CineAI YouTube channel + AI Trend Poster Instagram (Facebook too until 2026-12-06, when the Page became rashifal-only), 2 a day by the 18:00 task (`carmuseum_post.py 2`, log `logs/carmuseum_post.log` when run by hand); the round-1 gaming Facebook posts were deleted in the Page wipe.
- `daily_job.py` picks the lowest-`order` unposted, unexpired spec per slot (`--from-end` takes the
  highest, for manual batches that must not collide with scheduled runs).
  A failed build is not recorded, so the same spec comes back every run: a slot now tries up to 2 more specs (long
  videos: 1 more). Missing Wikipedia infobox images are the usual cause - no CineAI Hindi short went out 13-17 Nov
  2026 because Golmaal 5 and Jithu Madhavan had none (fixed with other `wiki:` refs).

### Main scripts
- `scripts/daily_job.py` - the one entry point: retries pending uploads, then builds + posts per
  slot (`--new-games`, `--classic-games`, `--new-palworld`, `--extra-slot slot:N`, `--long-videos`,
  `--long-category`, `--long-series`, `--deals-shorts`, `--deals-long`, `--skip-trends`, `--from-end`, `--skip-retry`). Exits 1 if every build or every
  upload failed (health check). Use `--skip-retry` for one-slot laptop batches: the retry step rebuilds old pending
  shorts, and on 2026-11-17 it rebuilt a Palworld breeding short with Wan motion, using the ZeroGPU quota.
- `scripts/game_videos.py` (shorts from specs; scenes with a `steam:` image play the game's official Steam trailer
  footage in the picture area - silent, 720p, cached in `game_art/trailers/` and in the workflows' actions/cache;
  owner found still-image shorts cheap, Nov 2026; `"footage": false` opts a spec out). Palworld slots never get
  trailer footage (it showed other Pals): their `pal:` scenes - and `steam:` scenes, with the spec's first Pal - play
  that Pal's art animated by Wan (`pal_motion`, HF_TOKEN, 5 s forward + back, cached per Pal in `game_art/pal_motion/`;
  quota used up -> still), `scripts/long_video.py` (long videos),
  `scripts/palworld_breeding_videos.py` (breeding cards: intro + one card per combo + child; every Pal on a card is
  animated by Wan in a soft oval spotlight under the text layer - `game_videos.spotlight_card`, up to 3 cached moves per Pal).
- `scripts/gameplay_clips.py` (`scan` / `build` / `upload`) - cut Shorts (9:16) and highlight videos from
  recordings in `F:/AI AGENT/VIDEOS GAMING`; `scripts/gameplay_daily.py` (laptop task) finishes pending
  plans, max 1 long + 8 shorts per run, with a lock file. Plans with `"cloud": true` are only rendered there and
  pushed by `scripts/gameplay_cloud.py push` to an orphan branch **`clips/<plan>`** (files > 45 MB split, plus
  `posted.json` = what the laptop already posted); `daily-gameplay.yml` posts them (`gameplay_cloud.py post`) and
  deletes the branch when the plan is done. `.pushed` in the plan's `gameplay_out` folder stops a re-push.
  Pushes go in ~300 MB steps (one 2 GB push got HTTP 500), `posted.json` last (CI skips a branch without it), and
  at most `MAX_ON_CLOUD` = 2 plans sit on GitHub at once (2-3 GB each) - the laptop task pushes the next later.
  The RDR2 recordings were deleted on 2026-11-12 (owner request, 49.6 GB) after every clip of all 15 plans was
  checked as rendered (592 shorts + 41 long in `gameplay_out/<plan>/`): `gameplay_daily.rendered(plan)` lets a
  fully rendered plan be pushed / posted without its recording. The rendered clips are now the only copy -
  never delete a `gameplay_out/<plan>` folder before its plan is fully posted (the streams can be re-downloaded).
- **RASHIFAL STOPPED 2026-12-17** (owner: "rashifal band kar do"): laptop tasks Rashifal Daily + Weekly disabled, and `backend/scripts/rashifal_off` makes `rashifal_due.py` list nothing, so `daily-rashifal.yml` and the gta6-youtube chain post nothing. To restart: delete that file and enable the two tasks.
- `scripts/rashifal.py` - Hindi daily rashifal (owner request Nov 2026; main FB Page "AI Trend Poster" only, no new
  channel). Since 2026-11-11 ONE video a day with all 12 rashis (~3.5 min: intro card with the 12 symbols, ~13 s per
  rashi, chapters in the description, post id `custom:rashifal-<date>-all`); `--separate` = the old 12 shorts. Each
  rashi shows its symbol picture (ram, bull, twins, crab... `backend/assets/rashi/NN.jpg`, drawn once with
  `.cache/rashi_art.py` through HF credits - owner: "proper symbols, jaise kark ka crab"). Moon rashi/nakshatra/tithi computed with skyfield + JPL DE421 (`.cache/skyfield`,
  Lahiri ayanamsa); reading = traditional Chandra gochar house from each rashi; says "for entertainment", no fear,
  health, money advice or religious messaging. `daily-rashifal.yml` (20:00 IST) makes the next day's 12 and
  schedules them 06:00-06:55 IST; `FESTIVALS` = only panchang-confirmed dates. The CI run failed every day 7-11 Nov
  (no rashifal from CI after 6 Nov; 11 + 12 Nov were made on the laptop): it died 2 s into rashifal.py - the workflow
  never downloaded the Hindi fonts (added 2026-11-11, plus a retried ephemeris download); the edge-tts retry alone
  did not fix it. CI logs need a login, so check step timings through the public jobs API. **Owner rule 2026-11-10: rashifal is posted directly,
  never shown/asked first** (unlike fusions). 2026-11-25 (owner chose "AI Trend Poster Instagram + AI Trend Poster FB Page"): rashifal is the one thing that
  still goes to the paused main Page, AND to its Instagram; built on the laptop for review (owner's Hindi voice,
  `MEDIA_OUTPUT_DIR=F:/AI AGENT/run_rashifal`, no `--post`), then `rashifal.py --date <day> --post-approved` posts the
  watched `made_all.json` video (refresh the run folder's store from gaming-state first, merge_state.py after).
  **2026-12-06 (owner): rashifal-only Page, no review, daily + weekly + monthly.** The AI Trend Poster Facebook Page is
  renamed by the owner to "Aaj Ka Rashifal" and takes ONLY rashifal (`store.FB_MAIN_ALLOWED`; the 33 movie / museum
  videos on it were deleted, `fb_main_backup/delete_non_rashifal.py`). Rashifal posts WITHOUT asking (owner: "Post without
  asking") - `rashifal.py ... --auto` = NudeNet scan (fails closed) then Facebook + Instagram at once (`post_auto`).
  Weekly (`--week next`, Monday-Sunday) and monthly (`--month this`) videos: all 12 rashis in one video, from the
  traditional gochar table of favourable houses for the Sun, Mars, Mercury, Venus, Jupiter and Saturn (`PLANETS`) +
  the Moon's path through the week (`week_reading`, lucky day) or the Sun / Venus / Saturn lines and the month's
  sankranti date (`month_reading`, `sun_ingress`); post ids `custom:rashifal-week-<monday>` / `custom:rashifal-month-<YYYY-MM>`.
  Laptop tasks: **Rashifal Daily** 04:00 (today's + the monthly on the 1st) and **Rashifal Weekly** Sunday 18:30 (`--week next` = the coming Monday, or today when it IS Monday - the Sunday task ran late on Monday 7 Dec and was making the following week), both
  `.cache/rashifal_daily.py` (log `backend/logs/rashifal_daily.log`, run folder `run_rashifal`, merged into gaming-state).
  **GitHub posts the rashifal too since 2026-12-13** (owner: "rashifal ka Github workflow bana do to us time pe chal jana
  chahiye" - the laptop slept at 04:00: 9-11 Dec went up at 22:14 / 13:29 / 20:32 IST, 12 Dec not at all):
  `scripts/rashifal_due.py <store>` lists what is not yet on BOTH the Facebook Page and its Instagram (daily + monthly from
  05:30 IST, weekly from Sunday 20:00 and on Monday). `daily-rashifal.yml` (crons 05:35-10:35 IST + Sunday 20:10 / 22:10,
  and the gta6-youtube chain starts it from any 30-min round when something is due, at most every 2 h) builds it with the
  edge-tts voice (no GPU on CI), re-reads gaming-state right before posting, then `rashifal.py ... --auto`. The laptop task
  keeps the owner's voice when it gets there first: it builds, merges + re-reads gaming-state, and posts only what is still due.
- `scripts/youtube_playlists.py` - puts every upload made BY THIS PIPELINE (a record in the posting store) into its
  category playlist on both channels (Pokemon Fusions, Pokemon Evolutions, RDR2 Shorts / Story Highlights, Palworld
  Breeding / Guides, Aniimo, Deals, DML, Classic, New Games, Gaming History; movie slots + Safar / Explained on the
  Hindi channel), creating missing playlists, newest on top. The owner's own older uploads and streams (no record)
  are never touched (owner rule 2026-11-08). Every posting workflow runs it after its uploads (`continue-on-error`).
  Needs the full `youtube` scope - `youtube_login.py <channel> --force` once, then update the GitHub token secret.
  Early RDR2 clips are only in the laptop's store: backfill with `--extra-store media_output/pipeline_store.sqlite3`.
  **Quota**: the Google project has only ~10,000 units/day (resets 13:30 IST) for BOTH channels and all uploads; a
  playlist item costs 50, so each run adds max 8 (newest first). Never backfill in bulk - 160 adds on 2026-11-08
  used the whole day and the day's YouTube uploads failed (retried next day). Daily playlist creation is capped too.
- `scripts/reddit_post.py` + `reddit-post.yml` (owner 2026-12-13: "Github me videos dal ek reddit me dalna"): posts
  videos listed in `review/reddit.json` on main (`{"posts": [{"n": <review-queue number>, "subreddit", "title",
  "flair_text"}]}`) as native Reddit videos (PRAW, installed only on CI): max 1 a run (push of the list + daily 19:10 IST),
  the same subreddit at most once in 7 days, store platform `reddit`. Does nothing until the secrets `REDDIT_CLIENT_ID` /
  `_SECRET` / `_USERNAME` / `_PASSWORD` exist (a "script" app of the channel's own NEW Reddit account - not the owner's
  personal one). Reddit bans accounts that only post their own videos: 2-3 hand-picked posts a week, owner comments too.
- `scripts/ops_report.py` - token check + weekly report. `scripts/meta_gaming_login.py` - sets up the
  gaming page token. `scripts/youtube_login.py` - YouTube OAuth.
- `scripts/fal_video.py`, `motion_daily.py`, `lucario_*.py` - AI-motion experiments (Wan/Kling/Flow).
- `scripts/fusion_inbox.py` - inbox clip -> 9:16 short (blurred fill, names, fusion name + PokeAPI type, outro),
  posts to the gaming platforms, lists fully posted clips so `fusion-inbox.yml` deletes them from `inbox/`.
- `scripts/laptop_batch.py <tag> <daily_job options>` - laptop batch of spec shorts (owner asks "10 Aniimo + 10 Palworld"): fresh run
  folder `F:/AI AGENT/run_<tag>` from the latest `gaming-state`, `daily_job.py --skip-trends --from-end` with every default slot 0,
  then `merge_state.py` + push (5 tries; a failed merge leaves `.unmerged` and the next run merges it first).
  `laptop_batch.py evo --evolution --max-shorts 3` runs `pokemon_daily.py` the same way (takes over `motion-cache` clips, keeps
  `run_evo` so a half-made line continues). **ZeroGPU quota**: the PRO quota resets at ~19:57 IST; `daily-pokemon.yml` usually
  starts ~19:30 IST, when the day's quota is already gone (12 Nov log: "105s requested vs. 50s left, try again in 0:27") - so the
  evolution shorts are made by the laptop task at 20:15 and the CI run is only the backup (it skips posted lines). Keep every
  other laptop ZeroGPU use (Qwen Space fusion art) for after that task.
  **Every evolution short is shown to the owner before upload** (owner 2026-11-14: "kabhi kabhi pokemon evolution bohot
  bakwas hote he, mujhe puch ke hi karna"): `pokemon_daily.py --review` builds without posting and lists the line in
  `run_evo/pokemon/review_pending.json` (held lines are not rebuilt); after the owner names the good ones:
  `laptop_batch.py evo --evolution --max-shorts 0 --post-approved <id,id>` (posts the exact file shown) and
  `--reject <id>` for the rest (`review_rejected.json`, never posted).
- `scripts/pokemon_daily.py` - free Pokemon evolution shorts on CI: official artwork start frames + free Wan 2.2
  (HF ZeroGPU on an HF PRO account, `HF_TOKEN` secret, 4 clips per short, max 3 new shorts a run - `--max-shorts`). Clips persist on the **`motion-cache`**
  branch between runs; finished shorts post to the gaming platforms (`kind: "motion"` in game_videos.json,
  retried by pokemon_daily.py itself, not by daily_job).

### Schedules (IST) - GitHub Actions run ~6-7 h late in practice (Nov 2026)
| When | What |
|---|---|
| 07:00 | Routine **Daily Aniimo + Palworld writer** (`trig_013wepkkQJoFvhUYENfH3qro`) writes specs |
| 07:30 | `token-check.yml` - YouTube + Meta login check |
| Mon/Thu 08:00 | Routine **Weekly content refill** (`trig_01LRixiDvLT8uP4GPUjYnDcy`) tops up all other queues |
| 10:00 | `daily-content.yml` - 1 new game, 3 classic, 1 breeding, 1 Aniimo, 1 movie new, 1 review, 1 reel |
| 10:00 | Laptop task `daily_job.cmd --skip-gaming` (trends) + `motion_daily.py` + `gameplay_daily.py` |
| 11:15 | `daily-pokemon.yml` - only retries unfinished uploads (`--max-shorts 0` since 2026-11-14: new evolutions are reviewed on the laptop first) |
| on push + 12:15 | `fusion-inbox.yml` - fusion clips uploaded to `inbox/` (daily run = retries) |
| 13:45 | `daily-anipal.yml` 1st half - 5 Aniimo + 2 Palworld guide + 3 breeding + 1 long (palworld) |
| 14:00 | `daily-palguide.yml` - 1 Palworld guide |
| 16:00 | `daily-deals.yml` - up to 10 free-game / deal shorts + 2 long deal roundups (Epic + Steam, live; no adult games) |
| 18:00 | `daily-long.yml` - 2 long gaming + 1 long movie |
| 19:00 | `daily-gameplay.yml` - 1 long + 8 shorts of own-stream clips from `clips/*` branches (laptop renders + pushes) |
| 20:15 | **(DISABLED 2026-12-16 - owner: "abhi ke liye evolution ko hold pe rakho and fusion ka kaam pe rakho"; approved evolution shorts are held too, see `"hold"` in `review/approved.json`)** Laptop task **Pokemon Evolution Daily** (`scripts/evolution_job.cmd` -> `laptop_batch.py evo --evolution --max-shorts 3 --review`) - builds up to 3 evolution shorts right after the ZeroGPU quota reset, posts NOTHING, opens them in VLC (`evolution_review.py`; `review_cloud.py sync` runs first, so lines already posted from the phone page are not shown again; since 2026-12-02 only shorts built in the last 6 h open - owner: "VLC me kyu dikh raha he purane", `--all` opens every waiting line); log `backend/logs/evolution_laptop.log` |
| 21:30 | Laptop task **Pokemon Fusion Daily (review)** (since 2026-12-10, owner: fusions back, 1 a day, after review) - **since 2026-12-15 `.cache/fusion_ep.py daily --log`** (the "Ep" style, see Specs; art checked first). Before: `.cache/fusion_daily.py --count 1` through the one-at-a-time lock (so after the 20:15 evolution task): the next `fusion_pairs.json` pair with `"daily": true` (Infinite Fusion sprite + `aura`, 19 queued) -> 3D + aura art (`.cache/if_hd_lib.py`, Qwen-2.1 ZeroGPU Space), ONE Wan clip from the free ZeroGPU Space (HF credits empty since 17 Nov; `WAN_VIA_CREDITS=480p` uses credits), `run_fusion/review_queue.json` + `review_cloud.py push`; posts NOTHING. Cutout = `fusion_daily.cutout`: the larger alpha of rembg `isnet-anime` + `isnet-general-use` (isnet-anime alone cut Blastizard's leg away where it stood in the fire aura - owner 2026-12-11: "Leg nahi he"; general-use alone lost a wing), solid above 140, biggest piece, holes filled. Frame sheet `run_fusion/check/<pair>.jpg` (look for a second face / extra or MISSING limbs); Zapcuno (#124, owner 2026-12-13: "fusion me third leg kaisa aa raha he") got a third leg from the art's "battle stance" - the art prompt (`.cache/if_hd_lib.py`) now demands the sprite's number of legs / arms / wings / heads / tails, a pair can add an `"art_note"` (body description) and `"cutout": "anime"` (isnet-anime only - the two-model union left a dark aura blob by Zapcuno's wing); `run_fusion/rejected.json` = pair ids the owner turned down; the new video opens in VLC (owner 2026-12-10: "mujhe VLC me dikhao"; `--no-vlc`), output goes to the log with `--log` (the task passes it); quota used up = next night. Instagram + gaming Facebook only (YouTube gaming = GTA 6); log `backend/logs/fusion_daily.log` |
| 05:35-10:35 + Sun 20:10 / 22:10 | `daily-rashifal.yml` (since 2026-12-13) - posts the daily / monthly / weekly rashifal that `rashifal_due.py` lists as not yet up (edge-tts voice); also started by the gta6-youtube chain when one is due |
| 21:00 | `daily-anipal.yml` 2nd half - 5 Aniimo + 3 Palworld guide + 2 breeding + 1 long (aniimo) |
| 18:00 | Laptop task **Car Museum Daily (approved shorts)** - `.cache/carmuseum_post.py 2`: since 2026-12-04 2 of the 25 owner-approved Payana Museum shorts a day to CineAI YouTube + AI Trend Poster Instagram + Facebook (round 1, 16-23 Nov: 3 a day to gaming Instagram + Facebook) (light ~5 Mbps copies in `carmuseum_out/light`; 12 Mbps originals timed out in Instagram processing); does nothing once all are posted |
| (DISABLED 2026-12-08 - Facebook GTA 6 posts from `gta6-youtube.yml` now) 19:30 | Laptop task **GTA 6 FB Daily (approved shorts)** - `.cache/gta6_fb_daily.cmd`: next 6 of the 41 GTA 6 launch shorts to the gaming Facebook Page (`gta6_post.py 1-41 facebook_gaming`, cap reached = waits for the next day, no skip marker), then `laptop_batch.py gta6 --merge-only`; log `backend/logs/gta6_fb.log` |
| every hour (since 2026-11-29; 4 h from 26 Nov, 2 h from 23 Nov, hourly before) | Laptop task **GTA 6 Instagram Hourly** - **since 2026-12-08 it posts NOTHING** (Instagram + Facebook moved to `gta6-youtube.yml`, see below); it only runs `gta6_relogo.py` and `push-long 4 --if-low 2`. Before: **since 2026-11-29 the same pace as YouTube** (owner: "Convert Instagram uploadings same as youtube uploadings"): `gta6_hourly.cmd` passes `--youtube-pace` = per hourly run 1 short to Instagram when the last GTA 6 short there is >= 2 h old and 1 long video (<= 15 min, Chapter 1 missions first) when the last long is >= 5 h old, both in YouTube's order (`short_order` = re-edited best-100 then story order, `long_items` = missions then the plan longs they do not replace); Facebook keeps 1 short per 4 h (`hours_since`) + 1 long a day. OLD text: owner 2026-11-23: "har 2 ghante me 10 shorts ... youtube and instagram dono me"; `gta6_hourly.cmd` passes `--youtube 10`: up to 10 shorts that already have the GTA VI logo (`relogo_done.txt`) go to YouTube per run, but the Google project's ~10,000 units a day (1,600 an upload) stop it after ~5-6 a day - `run_gta6/youtube_quota_hit.txt` holds the Pacific date the quota ran out (no more tries that day). The rest as before: - `.cache/gta6_hourly.cmd` -> `.cache/gta6_hourly.py`: next 10 GTA 6 shorts (day2 21-65, day3a, day3b incl. short 11 since the owner allowed NPC-killing clips 2026-11-21, day4) + 1 long video of at most 15 min (Instagram's Reel limit; 720p30 ~2.2 Mbps `.ig.mp4` copy) to Instagram, owner 2026-11-21 ("har ghante me 10 shorts and 1 long video", "15 min tak wale instagram pe"). Stops at 95 of Instagram's 100 API posts per 24 h and goes on next hour; NudeNet hits go to `run_gta6/hourly_held.json` (ids the owner looked at and allowed go in `hourly_cleared.json` - shirtless Jason false alarms, 2026-11-22); `hourly.lock` makes the Facebook delete scripts wait (same Graph app quota). YouTube (all shorts + the longer longs) after the strike week - its quota allows only ~6 uploads a day; log `backend/logs/gta6_hourly.log` |
| (DISABLED 2026-11-25 - `gta6-youtube.yml` does it, laptop off) | Laptop task **GTA 6 YouTube 4h** (owner 2026-11-25: "youtube gaming ke liye 4 ghante me 10 shorts") - `.cache/gta6_youtube4h.cmd` -> `gta6_hourly.py --shorts 0 --longs 0 --youtube 10 --wait-lock` (waits up to 90 min for a running Instagram run's `hourly.lock`): 10 GTA 6 shorts to YouTube; the 2-hourly Instagram task now passes `--youtube 0`. Same task settings (WakeToRun, StartWhenAvailable, battery). YouTube's channel limit is ~14-15 uploads in a rolling 24 h, counting the owner's own manual uploads (24 Nov: 15 in 24 h, 3 of them the owner's), so a run gets what the window has left. |
| always running (chain of ~5.5 h runs since 2026-11-25) | `gta6-youtube.yml` **since 2026-12-08 also Instagram + gaming Facebook** (owner: "GTA 6 Instagram + Facebook ... iska workflow bana do", so the laptop can stay off): each 30-min round runs `gta6_youtube_cloud.py social` after the YouTube steps - the same files (`clips/gta6-youtube` shorts, `clips/gta6-youtube-long` longs) at the laptop's old pace: Instagram 1 short every 2 h + 1 long (<= 15 min; longer ones get `skip:ig-too-long`) every 5 h, Facebook 1 short every 4 h (max 5 a day IST) + 1 long a day - since 2026-12-14 the same as Instagram / YouTube (owner: "facebook pe bhi same kar do": 1 short every 2 h, 1 long every 5 h, no day cap). **Since 2026-12-18 Facebook = 2 Reels a day** (owner: "FACEBOOK me kuch bhi views nahi aa rahe" - 157 videos in 3 weeks had 109 views, Page status clean, Recommendations active): slots 13:00 + 18:00 IST (`FB_SLOTS_IST`; owner the same day: "7 baje baad kuch bhi nahi ... subha 10 ke pahile kuch bhi upload mat karna" - nothing goes to Facebook outside 10:00-19:00 IST: a missed slot is dropped after 18:55, and `review_cloud._fb_closed` keeps approved videos waiting for Facebook until a run inside the window; the same for the AI Trend Poster / Aaj Ka Rashifal Page - `_fb_closed` covers both Facebook platforms and `rashifal.post_auto` leaves Facebook due outside the window), owner-picked `front` + best-100 shorts first, then (owner 2026-12-23, "2" - the best-only pool was empty, so no GTA 6 Reel went up 20-22 Dec) the other queued shorts in queue order, uploaded through the Reels API (`FacebookPoster.post_reel`: start -> rupload -> finish, category GAMING, falls back to /videos), caption = best-100 hook + title + one comment question + 4 hashtags (`_fb_caption`, no "full stream" line), NO long videos on Facebook (`FB_LONGS = False`). The owner shares each Reel to 1-2 GTA 6 groups and answers the first comments; compare views after a week; queue order (best-100 re-edits, then story; missions first). Instagram gets a ~3 Mbps / 720p copy made on CI and a cloudflared tunnel; it stops at 95 API posts in 24 h. The hourly laptop task tops up the short queue (`push 24 --if-low 12`, per platform: a platform with < 12 queued shorts left gets the next ones open for it). `push-long` now keeps each platform's NEXT long videos on the branch (YouTube N, Facebook 2, Instagram 2, story order; rebuilt when YouTube runs low or a platform's next one is missing; entries carry `dur`). Facebook can now post shorts whose local file was deleted (the branch has them). **since 2026-12-23: 1 GTA 6 short every 3 hours on YouTube + Instagram** (owner: "3 ghante wala karo 2 ke jagah"; `GAP_H`, `IG_SHORT_GAP_H`; Facebook stays at its 2 Reels a day) **+ 1 long video every 5 hours** (YouTube: every 8 h = 3 a day since 2026-12-28, owner: "long ka 3 har din" - `LONG_GAP_H`; Instagram keeps 5 h); from 2026-11-27 it was 1 short every 2 hours; before that: GitHub started only 2 scheduled runs a day (hourly cron; the 07:30 login check ran 9 h late), so each run keeps going ~5.5 h, tries every 30 min (a batch of up to 10 GTA 6 shorts, then a full 4 h gap after the batch's last short - `PER_4H`, `GAP_H`; owner 2026-11-26: "4 ghante ka gap rakhne bola tha to 2 ghante kyu" - the old rolling "10 in any 4 h", with long videos counted, let 1-2 shorts go up every ~2 h in between), re-reads + saves gaming-state each round, then starts the next run itself (`gh workflow run` with the GITHUB_TOKEN, `actions: write`); cron every 3 h and a push to the workflow file restart a broken chain; own concurrency group `gta6-youtube`. OLD text: `gta6-youtube.yml` (owner 2026-11-23: "office me laptop open nahi kar sakta ... har 2 ghante me youtube me shorts jaye GTA 6 ke") - uploads the next GTA 6 short from the branch `clips/gta6-youtube` (`queue.json` + `shorts/*.mp4`, downloaded one file at a time from raw.githubusercontent.com - the repo is public) to YouTube; ~5-6 a day get through the API quota, a quota error ends the run. The laptop fills the queue with `scripts/gta6_youtube_cloud.py push N` (logo shorts, NudeNet-clean, not on YouTube, in the hourly posting order; 40 pushed 2026-11-23 = about a week). GitHub had not started a single scheduled run of it by 24 Nov 00:10 IST (schedules here run hours late), so the laptop task posts YouTube again (`--youtube 10`) and skips every short on the GitHub queue (`wt_gta6yt/queue.json`), so nothing goes up twice. YouTube goes in story order (`YT_ORDER`: launch 1-41, day2 1-20, then the hourly order); the 184 old shorts posted to Instagram before the logo get it via `gta6_relogo.py --all` (40 a run, added to `gta6_hourly.cmd`, owner 2026-11-24: "purane wale shorts bhi dalna padenga"). The `.env` `GITHUB_TOKEN` is expired (401) - a manual "Run workflow" needs the website. Laptop task settings (owner 2026-11-24: "agar wo sleep me chala jaye tab bhi chalu rahna chahiye"; nothing ran after 23:00 on 23 Nov): WakeToRun + StartWhenAvailable on, runs on battery (DisallowStartIfOnBatteries / StopIfGoingOnBatteries off), wake timers on (powercfg RTCWAKE AC/DC 1; Modern Standby has no network while asleep, battery idle sleep after 4 min), and `gta6_hourly.cmd` waits up to ~3 min for the internet before posting. First GTA 6 shorts on YouTube 24 Nov 10:06-10:27 IST (launch 1-5, day4 32-37 minus held 33); the 11th got `uploadLimitExceeded` - the CHANNEL's own daily upload limit (rolling 24 h, ~10 a day for this channel), hit before the API quota. Still refused at 22:21 the same day. `gta6_hourly.py` now just stops YouTube for that run (`run_gta6/youtube_limit_until.txt`, epoch, 90 min) and tries again on the next 2-hour run, so the first run after the limit opens uploads (a 22 h pause had skipped every afternoon run). When Instagram's 95-a-day cap is reached the run still goes on to YouTube (before 24 Nov 21:00 it returned early and skipped it). So YouTube gets ~10 GTA 6 shorts a DAY, not 10 every 2 hours. `tools/keep_awake.py` (SetThreadExecutionState, owner 2026-11-24: "screen ko idle mat jane dena") keeps the laptop and screen awake while it runs. |
| (DISABLED 2026-12-07 - owner: the Chapter 1 mission videos already carry the same footage) 14:00 | Laptop task **GTA 6 Full Chapter 1 Upload** (since 2026-12-06; only the 31-min edit went up, `Ruk44j9HVrQ`, 7 Dec 20:20) - `.cache/gta6_full_upload.cmd`: the next of the 4 long Chapter 1 videos (31-min edit, Highlights, Story, Free Roam) to HarryBeast Gaming YouTube, one a day right after the API quota reset; does nothing once all 4 are up; log `backend/logs/gta6_full_upload.log` |
| every 4 h from 11:00 (19:00 daily until 2026-12-28) | Laptop task **Yu-Gi-Oh Daily (approved explainers)** - since 2026-12-28 (owner: "har 4 ghante 1 video") `ygo_daily.py --count 1` = 1 Yu-Gi-Oh video to Instagram + 1 to YouTube per run; before: since 2026-11-29 (owner: "YuGiOh 2 videos per day for youtube and instagram") `.cache/ygo_daily.py --count 2` -> `ygo_post.py` (log `backend/logs/ygo_daily.log` since 2026-12-04 - before, the headless task kept no output): the next 2 owner-approved Yu-Gi-Oh videos to Instagram (`.light.mp4` ~5 Mbps copies - cinema-style originals are 100+ MB and time out) and the next 2 to the HarryBeast Gaming YouTube channel (original file) - YouTube part OFF since 2026-12-08 (gaming channel = GTA 6 only), runs `run_ygo` -> `run_ygo_gods_dl` -> `run_ygo_gods` -> `run_ygo3` (batch 3, added 2026-12-06 - Yu-Gi-Oh needs no owner review) |
| 04:00 | Laptop task **Rashifal Daily** (since 2026-12-06) - `.cache/rashifal_daily.py`: today's combined rashifal (+ the monthly rashifal on the 1st), NudeNet-checked and posted at once - no review (owner) - to the "Aaj Ka Rashifal" Facebook Page (was AI Trend Poster) + its Instagram; log `backend/logs/rashifal_daily.log` |
| Sun 18:30 | Laptop task **Rashifal Weekly** (since 2026-12-06) - `.cache/rashifal_daily.py --weekly`: the weekly rashifal for the next Monday-Sunday, posted the same way |
| 05:00 | Laptop task **CineAI + Rashifal Daily** (owner 2026-11-28: "Youtube CineAI channel pe videos banao aur dalo and same in Instagram and facebook and one rashifal video, har din") - `.cache/cineai_daily.cmd` -> `.cache/cineai_daily.py`: 5 Hindi movie shorts (`laptop_batch.py cine_<date> --new-movies 3 --movie-reviews 2`, POST_MODE=review; no reel since 2026-11-29 so all 5 go to CineAI YouTube + AI Trend Poster Instagram + Facebook), since 2026-12-10 also 2 Aniimo + 1 Palworld guide + 1 Palworld breeding short (since 2026-12-28 also 1 new-game news + 1 classic-games short, `run_newgames_<date>`, owner "haan" after the Analytics audit) (`run_anipal_<date>`, owner: "Palworld and Aniimo ka bhi" - none had been made since 26 Nov; Instagram only, `review_cloud.DAILY_CAPS` 4 a day there), then `review_cloud.py push` (the rashifal moved to its own 04:00 task on 2026-12-06) - posts NOTHING; the owner approves on the phone review page and `review-post.yml` posts at once to CineAI YouTube + AI Trend Poster Instagram + Facebook. Specs come from the Mon/Thu refill routine; log `backend/logs/cineai_daily.log`. It first waits up to 10 min for the internet and tries a failed batch 2 more times (30 Nov the laptop woke at 20:03 with no network and the movie batch died on its first git fetch) |
| Sun 19:30 | `weekly-report.yml` - stats issue |

All gaming workflows share the `daily-gaming` concurrency group (never two writers of `gaming-state`).

**Laptop tasks run one at a time** (owner 2026-12-08: "1 kaam ek baar and khatam ho jaye to dusra kaam" - on 7 Dec the
laptop woke at 19:51 and every missed task started together, the laptop froze): every pipeline task's action is
`conhost --headless <venv python> .cache/one_at_a_time.py <original command>`. The wrapper takes a byte lock on
`F:/AI AGENT/tools/pipeline.lock` (waits while another job holds it, freed if the holder dies) and runs the job at
BELOW_NORMAL CPU priority (children inherit it). Log `backend/logs/one_at_a_time.log` (WAIT / START / END per job). The
wait counts against the task's time limit, so the limits are 12 h (hourly GTA 6: 72 h). Original actions:
`F:/AI AGENT/pc_cleanup/task_actions_before_one_at_a_time.json`. A new laptop task must be wrapped the same way, and a
manual heavy job (render, OCR scan) should go through the wrapper too.

## Decisions and owner rules (do not break)

- **GTA-6-only rule OFF again since 2027-01-01** (owner: "abhi sab chalu kar do uploading youtube me"): `store.YT_GTA6_ONLY_ON = False` -
  every gaming upload goes to HarryBeast Gaming YouTube again (after review, `review_cloud.DAILY_CAPS` / `GAP_CAPS`), the Yu-Gi-Oh drip posts
  YouTube too, the private new-game shorts come back 1 per 4 h, and the approved Aniimo / Palworld videos skipped 30 Dec - 1 Jan are backfilled (`YT_BACKFILL`).
  Same day (owner: "abhi se sab jane do channel pe palworld, aniimo, games news and videos, pokemon and all"): the evolution hold in
  `review/approved.json` is lifted and `YT_BACKFILL` also takes approved evolutions (`custom:motion-poke-`) + the skipped Wo Long 2 news short
  (Pokemon still 1 a day per platform). The 20:15 evolution build task stays disabled.
- **GTA-6-only rule was ON 2026-12-30 - 2027-01-01** (owner: "Abhi sab GTA 6 aur Chess hi Jane do youtube pe baki pause"):
  `store.YT_GTA6_ONLY_ON = True` - HarryBeast Gaming YouTube takes only GTA 6 + chess (`store.YT_GAMING_ONLY`); everything else
  gets `skip:yt-gta6-only` there (Instagram / Facebook unchanged), the Yu-Gi-Oh drip (`.cache/ygo_daily.py`) is Instagram-only,
  the YouTube backfill stops and the private new-game shorts (`review/yt_game_private.json`) stay private. To resume: set it
  False (skipped videos can be backfilled with `store.clear_yt_gta6_skip`, like on 2026-12-28).
- **GTA-6-only rule was OFF 2026-12-28 - 2026-12-30** (owner: "Abhi Youtube me shorts only GTA 6 the na usme abhi sab dalo jo dal rahe the
  pahile"): `store.YT_GTA6_ONLY_ON = False` - every gaming upload (Pokemon fusions, Yu-Gi-Oh drip 2 a day, Aniimo / Palworld,
  deals, chess) goes to HarryBeast Gaming YouTube again, still after review and within `review_cloud.DAILY_CAPS`; `fusion_ep.py`
  queues fusions for YouTube too. Backfill (owner the same day: "purane 82 videos bhi YouTube pe daal do"): approved Aniimo /
  Palworld videos with `skip:yt-gta6-only` (36) go up through `review_cloud.py post` (`YT_BACKFILL`, `store.clear_yt_gta6_skip`,
  paced by `GAP_CAPS`; merge_state lets a real post replace that skip). The 28 deal shorts (offers expired) and 18 evolutions
  (on hold) stay off. Old rule below:
- **HarryBeast Gaming YouTube = GTA 6 only** (owner 2026-12-08: "abhi se mere youtube harrybeast gaming channel pe GTA 6 pe hi
  focus karo koi aur video nahi jana chahiye"): `store.youtube_gaming_allowed` lets only `gameplay:gta6_*` onto the `youtube`
  platform; everything else (Pokemon, Yu-Gi-Oh, deals, other games) gets `skip:yt-gta6-only` there and still goes to Instagram /
  Facebook as before. Called in `daily_job.Poster.post` / `post_long`, `gameplay_clips.upload` and `review_cloud.post`; the
  Yu-Gi-Oh drip is Instagram-only, the private Pokemon shorts stay private. CineAI (`youtube_movies`) is not affected.
  Exception since 2026-12-27: chess shorts (`custom:chess-`, owner approved the samples for "YouTube + Instagram") -
  `store.YT_GAMING_ONLY` holds both prefixes.
- **NOTHING IS POSTED WITHOUT THE OWNER'S APPROVAL** (owner 2026-11-16; exceptions since 2026-12-06: Yu-Gi-Oh, which Claude checks itself, and the rashifal, NudeNet-checked). The YouTube channel was TERMINATED over an
  adult game in a deal video (appealed back), then got a community-guideline strike (no YouTube uploads for a week from
  ~2026-11-16) - over: the first upload after it (Deino evolution, `ZTwLTNT76YU`) went through on 2026-11-23 (last one before it: 15 Nov 17:52 IST) for the "GRAND TIDDY ADVENTURES" deal short of 14 Nov: its Steam screenshot showed sexual content. It was
  posted at 22:29 IST by a deals run that started before the adult filter was pushed (22:45). Since then:
  every workflow's `schedule` is removed (manual `workflow_dispatch` only, run only after the owner approved the videos),
  the laptop task "AI Trend Poster Daily" is disabled, and every laptop batch runs with `POST_MODE=review`:
  `daily_job.Poster.post` / `post_long` only queue the finished video in `<run folder>/review_queue.json` and put a
  `hold:review` marker on each platform (so no retry, CI included, posts it). `scripts/post_reviewed.py <run> show`
  opens them in VLC; `approve 1,3` posts exactly those files, `reject 2` marks `skip:rejected`; then
  `laptop_batch.py <tag> --merge-only`. Shorts send Instagram a ~3 Mbps `<video>.light.mp4` copy made at approve time (Instagram pulls the
  file through the laptop tunnel; 45 MB reels timed out in its processing on 2026-11-17); other platforms get the original. Evolutions keep their own review (`--review`). Rashifal needed approval 2026-11-25 - 2026-12-06; since then it posts without review (owner).
- **Approve from the phone, laptop closed** (owner 2026-11-25): `scripts/review_cloud.py push "<run folder>" ...` puts
  every video waiting for review (`review_queue.json` entries, evolution shorts in `pokemon/review_pending.json`,
  rashifal `made_all.json`) on the orphan branch `review-queue` (`queue.json`, `videos/<n>.mp4` + `<n>.light.mp4` for
  Instagram, split into 45 MB parts, `previews/<n>.mp4` 720p). Each video keeps its number `<n>`. The owner watches the
  previews (private claude.ai review page) and approves by editing **`review/approved.json` on main**
  (`{"approve": [n, ...], "reject": [n, ...]}`) - a Claude cloud session from the phone does that commit + push.
  The push starts `review-post.yml` (`review_cloud.py post`: downloads only the approved files, posts them like
  `post_reviewed.py approve`, rejected ones get `skip:rejected`, evolution shorts also get their `game_videos.json`
  record; every 6 h it retries failed uploads). On the laptop, `review_cloud.py sync` drops what CI handled from the
  local review queues before anything is approved there. The branch is public: push only finished, checked videos.
  **Approve / Decline buttons** (owner 2026-12-17): the private review page (claude.ai artifact, built by
  `F:/AI AGENT/review_page/_tools/build_buttons.py` from `review_page/items.json`) saves each tap in the artifact's db
  (`decisions/<key>`, `n<num>` = video, `art-<pair>` = fusion art, decline carries a note). Claude reads them with ArtifactData:
  approve -> `review/approved.json`, decline -> remake with the note and show it again; handled docs get `done: true`.
  **Hold by prefix** (owner 2026-12-16, evolutions on hold so the 1-a-day Pokemon slot goes to fusions): `"hold": ["custom:motion-poke-"]`
  in `review/approved.json` keeps approved videos with that trend-id prefix unposted until the prefix is removed.
  **1 Pokemon short a day on YouTube** (owner 2026-11-28: "pokemon ke abhi 1 hi dalna ek din me youtube HarryBeast Gaming
  channel pe" - 7 went up in one approval run): `review_cloud.POKE_YT_PER_DAY` = 1 (IST day; evolution / fusion / stone ids).
  A later approved one keeps YouTube open and goes up on a later 6-hourly run; Instagram / Facebook are not capped. The 6
  extra of 28 Nov were set PRIVATE (YouTube cannot schedule an already published video) and are listed in
  `review/yt_poke_private.json`; `release_private` makes the next one public first (row `youtube_release`), 1 a day.
  **Daily caps on every platform** (owner 2026-11-29: "In all the channels like Instagram and Facebook - HarryBeast Gaming
  same as per youtube, AI Trend Poster 5 per day, CineAI youtube 5 per day"): `review_cloud.DAILY_CAPS` (IST day, per
  platform) = Pokemon 1 a day on YouTube + `instagram_gaming` + `facebook_gaming`; Hindi movie shorts (`custom:movie-`)
  5 a day on `youtube_movies` (CineAI) and 5 a day each on `instagram` + `facebook` (AI Trend Poster); the rashifal is not
  counted. An approved video over a cap stays open there and goes up on a later 6-hourly run (approval order). GTA 6 posting
  (`gta6_hourly.py`, `gta6-youtube.yml`) is not touched by these caps.
  `store.FB_MAIN_ALLOWED` = only the rashifal prefix since 2026-12-06 (owner: "AI Trends wala usme mujhe only Rashifal and
  faladesh ke videos hi upload hona chahiye, ye movies and other chize nahi"): the AI Trend Poster Facebook Page is a
  rashifal-only Page; Hindi movie and museum shorts still go to CineAI YouTube + the AI Trend Poster Instagram.
  Evolution text on the queue comes from `pokemon_daily.built_forms` (forms read from the line's storyboard, nothing
  drawn). Before 2026-11-28 the push used the bare queue entry: #1-9 of 26 Nov (Fuecoco ... Turtwig) went up titled
  "Pokemon Evolution Animation" with no Mega / Gigantamax and no fan-made note.
- **Automatic nudity check before every post / review** (owner 2026-11-16: "jo bhi videos aap banaoge kisi games clips
  se to waha check kar lena ki koi nudity to nahi he"): `app/media/safety.scan_video` runs NudeNet (local onnx) on one
  frame a second; any exposed breast / genitalia / buttocks / anus hit holds the video for the owner (flagged frames in
  `<video>.nsfw/`, result cached in `<video>.safety.json`). It fails CLOSED (no NudeNet = unsafe). Called by
  `daily_job.Poster.post`, `post_long` and `gameplay_clips.upload`; `post_reviewed.py approve` skips it because the owner
  watched the video. Shirtless wrestlers/fighters are sometimes flagged as "breast" - a human look decides.
  2026-11-16 channel scan (`.cache/channel_scan.py`): all 3,912 thumbnails clean (10 false alarms: WWE, Mortal Kombat).
- **Community guidelines (YouTube / Instagram / Facebook)**: zero adult or sexual content anywhere - no nudity, no
  suggestive images, no adult games (any Steam content descriptor 1/3/4), no sexual-violence themes. Look at EVERY
  picture/clip that goes into a video before showing it to the owner. Also no gore close-ups, hate symbols, slurs,
  real-person insults, misleading claims or copyrighted film/TV clips.
- **Routing**: gaming never goes to the movie channel/page and vice versa. Gaming = English, movies = Hindi.
- **No adult games in deal videos** (owner 2026-11-14, after a platform warning for "Kiss Me on the Oligarch's Dime"
  in a 25 Oct roundup and the "Evenicle" short: "adult wale games mat dalna"): `store_deals._adult` skips Steam
  content descriptors 1/3/4 (any nudity / sexual content - this also drops Cyberpunk, GTA V, Skyrim) and adult words
  in the name / description / genres. Old deal uploads are not retried (`daily_job.retry_pending` skips them - offers expire).
- **Deal videos are back, 2 a day, after review** (owner 2026-11-29, Black Friday / Steam sale: "Steam and Epic games ke bhi
  videos ko banao and nudity and gore wale videos mat banana ... agar ye he kahi pe to image mat dalna kisi bhi gandi chiz
  ka"): the 05:00 laptop task (`.cache/cineai_daily.py`) runs `laptop_batch.py deals_<date> --deals-shorts 2` and pushes them
  to the phone review page (HarryBeast Gaming YouTube + Instagram; gaming Facebook gets `skip:fb-volume`). Extra filters in
  `store_deals`: `_mature` also skips Steam descriptors 2 (frequent violence / gore) and 5 (general mature), age gate 17+ and
  gore words; Epic games are looked up on Steam by exact name (`_epic_mature`); every picture goes through NudeNet
  (`image_ok`: exposed >= 0.25, covered breasts / buttocks >= 0.55, fails closed) and a game with fewer than 2 clean pictures
  is left out (`safe_game`, called by `short_specs(limit=...)`). Epic's plain image links get the `url:` prefix there (Epic
  shorts could not build before). Still look at every frame before pushing them for review.
- **Store deals** (when running): the store APIs are the source (no two-source check), prices are Steam India INR, and
  every description says when it was checked. Deals under 30% off are skipped unless the store features them.
- **Copyright**: never clip third-party films, TV shows or other people's videos (refused: Haunted 3D, TMKOC).
  Offer Wikipedia-verified facts reels instead. Gameplay cuts only from the owner's own streams
  (check the title exists on HarryBeast first).
- **Fact-checking**: every fact needs two independent sources (or the subject's Wikipedia article for
  evergreen facts). Palworld facts must be 1.0-specific. No politics, religion messaging, adult content.
- **Dragon Mania Legends breeding**: no combination is guaranteed in DML, so shorts give the elements the parents
  must carry together (checked on the DML wiki + TouchTapPlay; Cyberly copies TouchTapPlay and does not count).
  Breeding times/prices are wiki-only and stay out. Both wikis sit behind Cloudflare - use web search snippets.
- **Palworld breeding**: every short shows **3 verified combos** (round 2: **5 new combos**) for the same child (checked on
  PalBreedCalc + pindrop / the breeding formula). Child must differ from all parents, no variants,
  no legendary/crossover parents, no gender-dependent results.
- **Humour** (owner request 2026-11-08): every video has ONE light, on-topic joke (`scripts/humor.py`). Spec writers
  add a `"joke"` field to each new short / long spec: one short sentence in the video's language about its own topic
  (the game, the Pal, the deal, the movie-going experience), never about a real person, group, body, religion or
  politics, nothing adult, no insults, no fear/money/health advice, never a fact claim. `"joke": ""` = none. Specs
  without one get a line from the slot's pool; tributes and `movie_news` get none. The joke goes just before the
  closing question (`humor.insert`); fusion/evolution shorts say it over the last clip / a free closing still,
  rashifal after the tip, long videos in the last section.
- **Script structure** (owner 2026-12-13, reference + per-channel audience lists in
  `F:/AI AGENT/references/reel_script_framework/notes.md`): every new script answers ONE target-audience item (a searched
  question, mistake, fear...) as HOOK (first 1.5 s) -> VALUE -> SOLUTION (steps on screen) -> ONE CTA chosen by the video's
  goal: guides = save, funny = share, opinion / box office = comment, series = follow. The joke goes in VALUE, not instead of the CTA.
- **Tags**: YouTube tags are filled up to the 500-character limit (`fill_tags` in `app/social/youtube.py`).
- **Instagram cover**: Reels use `thumb_offset` 2000 ms (`INSTAGRAM_THUMB_OFFSET_MS`) - frame 0 is the
  black fade-in.
- **Titles**: no `.` or `?` (YouTube title is cut there), no `<` or `>` anywhere (YouTube 400).
- **AI Trend Poster Page volume** (2026-11-11): the Page had 0 followers and 0 views on its last 100 videos with ~19
  uploads a day (12 rashifal + 3 movie + laptop trend-news). Owner chose: max ~4 a day - 3 movie shorts + ONE combined
  rashifal; the laptop trend-news videos are off (`daily_job.cmd` passes `--skip-trends`). The token has no
  `read_insights`, so only the Graph `views` field is available. The gaming Page (790 followers) also shows ~0 views.
- **Movie shorts look** (owner approved 2026-11-11): full-screen "cinema" style, `scripts/cinema_video.py` (big framed
  picture that slides in and zooms, hook line over the first 1.7 s, white flash on cuts, big fact text, grain +
  vignette). `game_videos.build_video` routes every `category: movies` spec there; `"style": "card"` keeps the old look.
  Opt-in spec keys (2026-12-20, Avengers: Doomsday short - owner: "maja nahi aa raha", "thoda slow", "koi animation nahi"):
  `"music": true` + `"ncs": "<slug>"` = NCS bed + credit (`ncs_music.wants` / `key_of`), `"voice_speed": 1.15` = atempo on the
  narration (word times scaled), `"fx": "action"` = drifting background, punch-in + floating picture, rising embers, bouncing text
  (`GLITCH` RGB-split + shake exists but is off - owner: "camera shake aur wo nahi"), and a scene `"video"` (+ `"still"`) plays a
  local clip full screen. Those clips are OUR OWN AI fan-art scenes (free Qwen Space art shown to the owner first, free ZeroGPU Wan,
  `hd_clip`; `.cache/avengers_art.py`, `.cache/avengers_wan.py`) - never film / trailer / interview footage (owner asked for a clip
  from a pirated cam rip, then Endgame / interview clips: refused, Disney claims them on every platform). No actor faces in the art
  (masks, backs, silhouettes); the description says the hero scenes are AI fan art.
- **Gaming Facebook Page PAUSED + wiped** (owner 2026-11-20: "sala facebook me kuch bhi views nahi aa rahe"): views per
  video went from ~180 avg (Jun-Aug 2026, the owner's own clips: GTA 6 PC joke 1,023, Shiny Articuno 865) to 0.2 once
  the pipeline posted ~1,070 videos (Oct-Nov), and even the owner's own GTA 6 launch clips got 0-3 - Page-wide reach
  loss, not a publishing error (all videos were published, ready, in the Reels list). Owner chose to delete EVERY video
  on the Page and start fresh. Backup first: `F:/AI AGENT/fb_gaming_backup/` (`videos_list.json` = all 1,173 with views
  and links, `videos/` = the owner's 103 pre-21-Oct clips as Facebook serves them, `delete_all.py` + `deleted.txt`).
  `store.FB_GAMING_PAUSED = True`: nothing goes to `facebook_gaming` automatically (uploads get `skip:fb-paused`,
  capped prefixes have 0 left). Restart plan proposed: 1 Reel a day, the owner's own best clip with a hook title,
  posted from the Facebook app (trending audio), 19:00-22:00 IST.
  Main Page "AI Trend Poster" the same day ("Delete kro"): 0 followers, 341 pipeline videos, 38 views in total since
  Sep 2026 - all deleted (`F:/AI AGENT/fb_main_backup/`: list + `delete_all.py`), `store.FB_MAIN_PAUSED = True`
  (`store.fb_main_allowed` in `daily_job.Poster`, `rashifal.py` posts nothing). Restart idea: rename it after the Hindi
  YouTube channel, first ~100 followers by the owner's own invites / shares, then 1 Hindi movie Reel a day.
  **Restart 2026-11-26** (owner: "jaise delete ho jaye to HarryBeast Gaming facebook me ... dalte rahna and AI trends wale
  me bhi dalo", then "GTA 6 shorts, long videos and pokemon bhi but kam volumn me" / "Hindi movies and rashifal"):
  gaming Page = 1 GTA 6 short per 4-hour run (5 a day IST) + 1 long video a day (Chapter 1 missions first), posted by
  `gta6_hourly.py --facebook` only once `fb_gaming_backup/deleted.txt` holds every id of `videos_list.json`; shorts in
  best-100 (re-edited) order, then story order, only files still on disk; ids with an old real Facebook id are skipped.
  Pokemon (approved) go through `FB_GAMING_ALWAYS`. Wipe finished 2026-11-28 (all 1,173 deleted) and
  `FB_GAMING_PAUSED` set to False the same day. Main Page: `FB_MAIN_ALLOWED` also had `custom:movie-` (Hindi movie shorts after review, `run_cine4`) until 2026-12-06 - now rashifal only.
- **Gaming Facebook Page volume** (owner 2026-11-14): only Pokemon evolutions, fusions (Pokemon / Dragon Ball / Mewtwo
  stones / compilations) and at most 2 own-stream clips a day (IST) go to `facebook_gaming` (GTA 6 launch shorts: 6 a day,
  owner 2026-11-19 - `"gameplay:gta6_"` (all GTA 6 plans together) comes first in `store.FB_GAMING_DAILY`; `merge_state.py` lets a real post
  replace an old `skip:fb-volume` marker); every other gaming upload
  (Aniimo, Palworld, deals, classic, new, GTA 6, long videos) gets a `skip:fb-volume` marker there and stays on YouTube +
  Instagram. Single exceptions the owner asks for go in `store.FB_GAMING_IDS` (exact ids): the 12 Yu-Gi-Oh Egyptian God
  videos (2026-11-17, "Facebook gaming me bhi dal do"). Gate: `store.fb_gaming_allowed` (called by `daily_job.Poster.post`, `post_long`, `gameplay_clips.upload`).
  Why: Jun-Aug 2026 the owner's own clips got 100-340 views each (Shiny Articuno 864, GTA 6 joke 1,023); reach already
  fell to ~13 in Sep; since 21 Oct ~1,000 pipeline videos at 50-90 a day got 0.2 views each. Page status: no
  restrictions, Recommendations active - it is distribution, not a penalty. Compare views again early Dec.
- **Volume**: owner wants 20 Aniimo/Palworld shorts + 2 long a day on top of the regular schedule.
  Reach data (Oct 2026): classic games ~207 avg views, Aniimo ~193, Palworld ~97, long videos 40-80;
  a 60-upload day gave 2-5 views each, so gameplay uploads are capped per day.
- **Gaming page back catalogue**: videos made before 2026-10-21 have `skip:before-gaming-page` markers
  for `facebook_gaming`/`instagram_gaming` - do not remove them (would dump hundreds of old videos).
- **Machine**: keep every install/cache on **F:** (C: is nearly full). `ollama.exe list` with no server
  running starts the Ollama app on C: - start `ollama.exe serve` with `OLLAMA_MODELS` set instead.
- **Secrets**: only in `backend/.env` (gitignored) and GitHub secrets. Never print or commit tokens.
- **The repo is PUBLIC** (since 2026-11-09): as a private repo it used up the 2,000 free GitHub Actions minutes a
  month and every run failed in 3 s from 2026-11-07 ("recent account payments have failed or your spending limit
  needs to be increased") - public repos get Actions free. History was scanned clean before. So: code, specs,
  `gaming-state`, `clips/*` and Actions logs are world-readable - never commit a token, cookie or private file,
  and never add a `pull_request`/`pull_request_target` trigger (outsiders could run workflows).
- **Process**: confirm before running tests. Posting state is only ever merged into the latest `gaming-state`
  with `scripts/merge_state.py` (every workflow's save step does fetch + merge + retry; laptop batches too) -
  never copy a state file over it: a copy + push from a stale base once lost a whole day's records.
  Laptop batches use `--from-end` order so they don't pick the specs a scheduled run is about to take.
- **YouTube quota** resets at midnight Pacific (~12:30 IST); morning IST uploads count to the previous day.

## What is built

- Daily gaming + movie shorts, reels, long videos, Palworld guides, Aniimo, breeding (3-combo) - all
  on GitHub Actions, posting to YouTube (2 channels), 2 Facebook Pages, 2 Instagram accounts.
- Daily Aniimo + Palworld pipeline (writer routine + `daily-anipal.yml`).
- Daily free games + store deals (`daily-deals.yml`, `scripts/store_deals.py`) - 10 shorts + 2 long a day.
- Pokemon evolution shorts (`daily-pokemon.yml`, `scripts/pokemon_daily.py`) - up to 3 a day (HF PRO), 50 lines queued;
  plus up to 2 automatic fusion shorts a day (`--max-fusions`, Qwen-Image-2.1 art, parent stills + drawn fusion, fused creature animated locally).
  Charmander evolution got strong views (Nov 2026) - owner bought HF PRO to scale it.
- Pokemon fusion shorts from Gemini clips (`fusion-inbox.yml`, `scripts/fusion_inbox.py`) - the clip itself is made by hand.
- Weekly refill routine, login check, weekly stats report, health-check exit codes.
- Gameplay clipper for own RDR2 streams (done: Ch1 P1, Ch2 P1-P3; ~220 clips posted; Ch2 P4
  2026-11-02 - 50 shorts + 3 long, first plan posted from CI via `clips/rdr2_ch2_p4`). Before planning a recording, match its duration to the stream on
  HarryBeast - the owner once re-added an already-clipped part. Plans written 2026-11-03: Ch2 P5, Ch3 P1-P3;
  2026-11-08: Ch3 P4, Ch4 P1-P3, Ch5 P1, Ch6 P1-P4 + P6 (400 shorts, 25 long; every stream downloaded is now planned).
  Titles come from the scan grids (`gameplay_out/<plan>/scan/grid*.jpg`); scenes with hate-group imagery and slur or
  profanity quotes are left out of titles/clips. Streams were fetched with yt-dlp (in the venv, laptop only, their own
  HarryBeast streams, 1080p60, `-f 299+140`, ffmpeg from imageio-ffmpeg) into `VIDEOS GAMING`.
- Laptop trend pipeline (Ollama + SD) and free AI-motion queue (`motion_queue/` -> `motion_videos/`).

## Known limits / not done

- Cloud cannot read the laptop's `VIDEOS GAMING` folder; YouTube blocks yt-dlp from GitHub runners.
  A Google Drive route was offered and declined - scanning, planning and rendering stay on the laptop; only the
  posting of rendered clips moved to CI (`clips/*` branches).
- **Posted clips are deleted** (owner 2026-11-26: "jo upload ho gaye he proper sab jagah phir usko directory me se delete
  kar dena, pahile check karna"): `gameplay_out/_cleanup/inventory.py` lists clips posted on every platform they are meant
  for (YouTube always, Instagram for shorts and GTA 6 longs <= 15 min, gaming Facebook paused so not needed, a `skip:` marker =
  not wanted), `verify.py` checks each one on YouTube (processed, public/unlisted) and Instagram (media exists); only those are
  deleted with their `.light` / `.ig` / safety files. Names go in `<plan>/deleted_posted.txt` (`gameplay_clips.build`,
  `gameplay_daily.rendered` and `gta6_relogo.py` treat them as done - never re-rendered), links in `_cleanup/deleted_log.json`.
  First run: 86 clips, 4.8 GB; second (same day) 38 more. Run folders too: `_cleanup/runs_inventory.py [--delete]` maps
  every `run_*` video (review queues, game/palworld_videos.json, evolution `final.mp4`, rashifal `made_all.json`) to its
  post, keeps anything with a hold / failed / rejected row, checks YouTube (both channels) + Instagram (both accounts) and
  deletes the rest (a posted evolution line = its whole folder) - 38 videos, 2.1 GB on 2026-11-26.
  2026-12-02 (owner: "jitne shorts upload ho gaye he saare channels me ... delete kar do"): 89 GTA 6 clips (16.9 GB) +
  20 run-folder videos (movies, deals, rashifal, 4 Yu-Gi-Oh; 1.4 GB).
  2026-12-18 (owner: "konse GTA 6 ke clips upload ho chuke he sab me ... delete kar do"): the gaming Facebook Page takes every
  GTA 6 clip again, so `inventory.py` now needs `facebook_gaming` for GTA 6 too (`--no-fb` = old rule). A clip that is on YouTube
  + Instagram and only waits for Facebook may still go when it sits on `clips/gta6-youtube` (CI posts Facebook from the branch;
  `push` never drops entries) - long videos waiting for Facebook stay, because `push-long` rebuilds its branch from local files.
  121 shorts deleted (7.1 GB): 4 on all three, 117 on the branch for Facebook; day3b short 68 (private on YouTube) kept. Kept: anything private / held / not on YouTube yet
  (Yu-Gi-Oh YouTube queue, 8 YouTube-held evolution shorts, day3b short 68 is PRIVATE on YouTube) and the Chapter 1 mission
  videos (the gaming Facebook Page still takes 1 a day). `gta6_hourly.py --facebook` only posts shorts still on disk, so
  deleted shorts never reach Facebook. Kept: Yu-Gi-Oh (82 YouTube
  holds, 35 not on Instagram), `run_evo/pokemon/scyther` (6.6 GB, never posted).
  2026-12-20 (owner "aap karo", F: had 31 GB free, now 158): deleted the Full Chapter 1 render pieces (`gta6_chapter1_full/_pieces`,
  48.6 GB - `edit_full.py` cannot rebuild Story / Highlights / Free Roam any more), the `_blur` + `_work` folders of days 21a-23c,
  the race comedy video's big media (`gta6_race_1212`, posted), the Part 11 re-upload source (`part11_clean`), Chapter 1 missions
  1-6 + 8-25 (each checked public + processed on YouTube; mission 7 kept - not on Instagram yet) and the `_frames` of days 2-20
  (subs_scan / clip_scan / OWL need them - those plans can no longer be re-scanned). Day 24 + 26 files, Ch2/Ch3 missions and the
  owner's `VIDEOS GAMING/chapter 3 story_part1/part2.mp4` (owner: never delete) stay.
- No working paid image/video model (Pollinations empty, Gemini Veo/image need billing).
- Instagram API cannot change the cover of already-posted Reels.
- Twitter trend source has no token (skipped).
- Pokemon shorts use official artwork (Nintendo / The Pokemon Company IP) - claim risk accepted by the owner.
  Free Wan output is 480p (upscaled) and cannot morph one form into the next - the morph is the drawn evolve clip.

## Change log
- 2027-01-02 - GTA 6 day 31 (Chapter 4 Part 8, age-restricted stream, owner's 720p Studio download) planned: 78 shorts + 5 long, a nude-looking NPC outfit NudeNet missed cut, drug nightclub + adult-film mission cut; on the posting queue after day 30 (owner). Loot short builder takes sub-1080p sources.
- 2027-01-01 - NCS music under every short, ~3 dB quieter (owner); 22 declined review shorts (#350-361, #373, #375-383) remuxed with NCS and swapped in place; GTA 6 long videos unblocked (360 NudeNet frames of 96 held videos checked, all false alarms, ids in `run_gta6/hourly_cleared.json`; day 7 short 24 stays held).
- 2027-01-01 - HarryBeast Gaming YouTube takes every gaming video again (owner): `store.YT_GTA6_ONLY_ON = False`, evolution hold lifted, approved evolutions backfilled to YouTube. F: was full (7 GB free): expired the repo's reflogs + `git prune` (95 GB of old pushed-video objects from rebuilt orphan branches - run `git reflog expire --expire=now --all && git prune --expire=1.hour.ago` when `.git` grows again).
- 2026-12-30 - GTA 6 day 30 on the posting queue after day 28 (owner); CineAI stays on (owner: no pause).
- 2026-12-30 - Chess openings ~1 min (owner: "Chess ke 1 min ka videos banao 30 sec nahi"): every move spoken on its own with one reason read from the position (`chess_shorts.why`: castling = king safety, recapture, what the piece now attacks - only f2/f7/h2/h7 and centre pawns, centre pawn, develops), then the opening's IDEAS line + CTA; title "Every Move Explained". Caro-Kann sample 67 s on the review page; Ruy Lopez / Sicilian / French went up in the 30 s format.
- 2026-12-30 - HarryBeast Gaming YouTube back to GTA 6 + chess only (owner: "baki pause"): `store.YT_GTA6_ONLY_ON = True`, Yu-Gi-Oh drip Instagram-only, private new-game releases stopped.
- 2026-12-30 - GTA 6 day 30 (Chapter 4 Part 7) planned: 179 shorts + 7 long, no nudity, cuts listed in its make_plan.py; rendering, not posted. Car-location shorts (top value, not worth it, trackers, Dolos exotic) and battle #315 Charizard vs Blastoise on the review page.
- 2026-12-29 - Battle shorts v4, one continuous fight (owner on v3 #289: "bich bich me scene change ho raha he ye nahi hona chahiye ... aura sphere ... aage jate hue"): `.cache/battle_fight.py art|video <id>` - one Qwen arena painting + 3D-render cut-outs of each pose / forme (free Qwen Space, official art as reference, body plan checked on `fight/sheet.jpg`; `looks_left.json` says which drawn poses face left), animated locally in `.cache/battle_fight_anim.py` (charge-ups, projectiles with trails that travel across, shield, knock-back, dash after-images, forme / Mega swap in a white flash, beam clash, camera pans / push-ins, no cuts). Lucario vs Deoxys rebuilt and swapped as #289. Chess openings are now the FULL setup in ~30 s (`chess_shorts.SETUPS` = textbook main lines checked with Stockfish, played until that side's minor pieces are out and the king castled, moves read in pairs, no eval / joke; owner on #288); #272 Ruy Lopez and #307 French rebuilt the same way.
- 2026-12-29 - New / classic game shorts carry an NCS bed + credit (owner: "haan NCS sab new game shorts me lagao"): `ncs_music.wants` covers slots `new` / `classic`, `video_gen.generate_video(music_key=...)` mixes it (laptop only - CI has no mp3s).
- 2026-12-29 - Thumbnails (owner checked them in vidIQ: "kuch kuch bakwas"): the 15 GTA 6 long videos posted since 23 Dec get v3 thumbnails (`gameplay_out/gta6_thumbs_v3/make_thumbs.py` HOOKS, `compose()`), and every new GTA 6 long video gets one by itself - `gameplay_out/gta6_thumbs_v3/auto.py` (end of `.cache/gta6_hourly.cmd`: long videos posted in the last 4 days without a v3 thumbnail, hook from `hooks.json` or the mission name, 12 frames from the local file or YouTube's stills, title-card and NudeNet frames skipped, done list `set_done.txt`, sheet `auto_sheet.jpg`). Card-style shorts (Aniimo / Palworld / new / classic): screenshots fill the whole card (creature art stays whole), headline 66 -> 80 px, the label is dropped when it repeats the headline. The 6 new-game shorts that went up together on 29 Dec were set private and come back 1 per 4 h (`review_cloud.release_private_games`, `review/yt_game_private.json`).
- 2026-12-29 - New-game / classic shorts after review: max 1 per platform (YouTube, gaming Instagram) in any 4 hours (`review_cloud.OTHER_GAME`; owner: "Ek saath 5 kyu Dale youtube me" - #280-287 had no cap and 7 went up within 30 min).
- 2026-12-29 - Battle shorts v3 cinematic (owner on #289 v2: "Bakwas bana he, waise banao jaise wo video me bana he"): `.cache/battle_cine.py art|video <id>` - 8 shots, each a 16:9 keyframe drawn by the free Qwen-2.1 Space with the official art as reference pictures (body plan checked on `cine/sheet.jpg` before `video`), one free ZeroGPU Wan clip per shot (Real-ESRGAN x2 -> 1080x608), shots with an `fx` entry are drawn locally (glow, sparks, rings, shockwave) when the quota runs out; no voice (like the reference), shot labels, flashes / shake, SFX + NCS, end card asks the comment question. Lucario vs Deoxys rebuilt and swapped as #289 (Wan ate the ZeroGPU day after 5 clips - shots 6-8 local). Chess openings played by Black are shown from Black's side (owner on #288).
- 2026-12-28 - Pokemon "X vs Y" battle shorts (owner sent a reel of someone's fan-made Mewtwo vs Shiny Mega Rayquaza animation - not reused, only its layout): `.cache/battle_short.py <id>` (`BATTLES` dict, run folder `F:/AI AGENT/run_battle/<id>`): 16:9 battle box in a 9:16 frame under a "WHO WINS?" pill + big title, owner-voice captions below; official art on a Qwen-Space background, 2 free ZeroGPU Wan intro clips (quota gone -> slow zoom), every attack drawn locally (energy balls, beams, shields, forme / Mega swaps, explosions, smoke, shake), SFX + NCS. Sample Lucario vs Deoxys = review #289 (`custom:battle-`, YouTube + gaming Instagram). edge-tts en-IN-PrabhatNeural dropped out in bursts that evening - the battle narration retries 8x a minute apart.
- 2026-12-28 - Chess shorts look like the chess.com reel the owner sent ("aaise chess ke pieces use karo"): flat cream / green board, yellow last-move squares, flat cburnett pieces (Colin M.L. Burnett, CC BY-SA 3.0, credited in the description; PNGs from Wikimedia Commons in `F:/AI AGENT/tools/chess_pieces/cburnett`, `chess_shorts.FLAT`); the glossy ivory / ebony set stays as the fallback.
- 2026-12-28 - YouTube Analytics API enabled by the owner (project ai-trend-poster); audit: views fell from 35k to 9k a week while YouTube was GTA-6-only, 49% of views come from search (Aniimo / Palworld / new-game news / Steam sale terms), mission longs ~10% retention. GTA 6 long videos on YouTube now 3 a day (`LONG_GAP_H` 8); the 05:00 task builds 1 new-game + 1 classic short a day for review; sample batch `run_newgames_20261228` (5 + 3).
- 2026-12-28 - Posted videos deleted after a check on YouTube + Instagram (owner: "jo ja chuke he har jagah usko delete kar dena"): 30 GTA 6 clips, 12 run-folder videos, loot shorts 4-15 and 29 Chapter 2-4 mission videos (~34 GB); day3b short 68 (private) kept. Evolutions stay on hold (owner).
- 2026-12-28 - Backfill of the approved Aniimo / Palworld videos skipped on YouTube 8-27 Dec (36), 1 Aniimo + 1 Palworld per 4 h; deals and evolutions left out.
- 2026-12-28 - 1 video every 4 hours for Yu-Gi-Oh (laptop task every 4 h, `--count 1`), Aniimo and Palworld (`review_cloud.GAP_CAPS`: max 1 per platform in 4 h, replaces the 4-a-day Aniimo/Palworld cap; the gta6-youtube chain starts `review-post.yml` every hour). The 05:00 task now builds 6 Aniimo + 2 Palworld guides + 4 breeding a day for review (writer routine already tops up to 24 / 14 / 14 unposted). GTA 6 pace unchanged.
- 2026-12-28 - 8 loot how-to shorts (days 24-29) approved by the owner and at the GTA 6 queue front as short19-26 (`.cache/gta6_front7.py`).
- 2026-12-28 - HarryBeast Gaming YouTube takes every gaming video again (owner): `store.YT_GTA6_ONLY_ON = False`, Yu-Gi-Oh daily drip posts YouTube too, Ep fusions queued for YouTube.
- 2026-12-28 - Chess (3 a day, HarryBeast YouTube + Instagram) and Hindi jokes (5 a day, AI Trend Poster Instagram + Facebook) daily: laptop task **Chess + Jokes Daily (review)** 06:30 -> `.cache/chess_jokes_daily.py` (run folder `run_chessjokes_<date>`, used ids `run_chess/used.json`, then `review_cloud.py push`; `--samples` posted the 6 approved samples); caps in `review_cloud.DAILY_CAPS`. Follow reel / Subscribe short v4 posted (`.cache/follow_promo_post.py`; Facebook by the one-shot task 28 Dec 13:15). Best moments day 27 v5 uploaded (`skgYcBT4eBA`, old `GEGFU-V7DYg` private). GTA 6 loot glitch short at the queue front (short18); 8 new / remade loot how-to shorts on the review page (`build_loot` shot `blur`).
- 2026-12-26 - Review fixes: cinema shorts snap scenes without a found cue to the nearest sentence start (`cinema_video.scene_starts`, owner: "text and aavaz concurrent nahi ... sab ke liye fix karo"); Hindi jokes are dialogues now (`specs/hindi_jokes.json` `lines` = [speaker, text], chat bubbles, one edge-tts voice per speaker, the name is not spoken; 29 new clean jokes, j018 dropped); chess pieces glossy ivory / ebony with a gold rim on a maple / walnut board (owner: "pieces ko ... kuch mast"); Follow / Subscribe samples use a day-27 comedy clip + facecam PIP.
- 2026-12-26 - Chess shorts (`scripts/chess_shorts.py`: own puzzles from Stockfish 19 self-play in `F:/AI AGENT/run_chess/puzzles.json`, brilliant = sacrifice, Lichess CC0 openings, owner's English voice, NCS) and Hindi lame-joke shorts (`scripts/hindi_jokes.py`, `specs/hindi_jokes.json`, edge-tts MadhurNeural - NOT the owner's voice) on the review page as samples; owner picked chess 3 a day (HarryBeast YouTube + Instagram - needs a chess exception in `store.youtube_gaming_allowed`) and jokes 5 a day (AI Trend Poster Instagram + Facebook - needs the prefix in `store.FB_MAIN_ALLOWED`), daily runs only after the samples are approved.
- 2026-12-26 - Daily FOLLOW KARO image (owner approved the card): laptop task **GTA 6 Follow Post Daily** 12:00 -> `gameplay_out/follow_posts/follow_daily.cmd` -> `follow_daily.py post` (gaming Instagram + gaming Facebook, 10:00-19:00 IST, next card of `daily/queue.json` - 56 cards from best-moments moments, checked on `daily/sheet.jpg`; log `backend/logs/follow_daily.log`). Follow reel / Subscribe short lines rewritten in Devanagari (Roman Hindi through Chatterbox sounded "chinese ya nepali"). Best-moments transitions can use a synthesized duck quack (`TRANSITION = "duck"` in a day's edit.py; day 27 v3). #239 / #241 rebuilt with NCS music; best26 v2 uploaded (`HjNTP0Hk8Fc`, old `gLpSWcP3PCk` private).
- 2026-12-25 - Review #242-247 approved; #239-241 rebuilt (Devanagari scripts for the Hindi voice, speed 1.03, NCS music on #240) and swapped in place on the review queue.
- 2026-12-25 - Best-moments edit v2 (`gameplay_out/best_moments/_tools/fx_render.py`: re-timed pop-ups, slow-mo replays + shake, game zoom, own synth sounds; softer whoosh after the owner's "transition ka aavaj bohot bekar he") and louder audio (`_tools/loud.py`: measured gain + limiter to ~-13 LUFS - one-pass loudnorm barely moved it). Day 28 v2 uploaded (`4szefOlRe-k`, old `kIxQ41n3tXs` private; chapters moved to the v2 timeline by `_tools/meta_v2.py` -> `upload_meta_v2.json`). Days 26 / 27 v3 + Follow / Subscribe samples (`gameplay_out/follow_posts/make_follow.py`) back on the review page.
- 2026-12-25 - Hindi GTA 6 best-moments videos uploaded (owner "haan"): day 24 `KPXUEqI6lHg`, day 26 `gLpSWcP3PCk`, day 27 `GEGFU-V7DYg`, day 28 `kIxQ41n3tXs` (ids `gameplay:gta6_best:dayNN`, `.cache/gta6_full_upload.py --only bestNN` reads each day's `upload_meta.json`). Built per day in `gameplay_out/best_moments/gta6_dayNN/` (`edit.py` = segments + pops, `mk_moments.py` ranks ASR lines by loudness, `stripv.py` strip sheets, `thumb_gen.py` v3 thumbnail); segments avoid the plan's `excluded` AND `blur` ranges (the raw recording is used).
- 2026-12-24 - Steam Winter Sale: 8 deal shorts on the review page (#231-238, Instagram only; `DEALS_SEARCH_PAGES=4`); Yu-Gi-Oh Rescue-ACE rebuilt (`run_ygo4e`, in the drip); first Hindi best-moments video built (day 24, `gameplay_out/best_moments/gta6_day24/edit.py`, race-video style, not uploaded - waits for the owner).
- 2026-12-24 - GTA 6 mission videos get first-person CAPS YouTube titles like the big GTA 6 channels (owner: yes) - `specs/gameplay/gta6_yt_caps_titles.json` (hand-written per mission id, names only from the mission title), read by `gta6_youtube_cloud.yt_long_meta`; missing ids fall back to the mission name in CAPS. Loot shorts 15-17 queued; Yu-Gi-Oh batch 4 fully frame-checked (`run_ygo4d` joins the drip; Rescue-ACE deck failed its owner-voice step and is rebuilt).
- 2026-12-24 - 5 more GTA 6 loot / location shorts (bank, robberies, supercars, shotguns, mod shops) approved and at the front of the GTA 6 queue (short10-14).
- 2026-12-23 - Gaming Facebook: after the front + best-100 Reels, the other GTA 6 shorts follow in queue order (the best-only pool had run dry - no GTA 6 Reel 20-22 Dec); Reels since 19 Dec still get 1-4 views each.
- 2026-12-23 - Owner voice faster (owner): English edge-tts rate -8% -> -2% before the VC, Hindi Chatterbox voice 1.07x atempo (a little only); videos built before keep the old speed.
- 2026-12-23 - GTA 6 day 28 (Chapter 4 Part 5): 143 shorts + 7 long (no blur, owner) + 2 loot shorts (safe codes 1122 + 8046, Vice City Manatees card), checked and approved: on the posting queue, loot shorts at its front.
- 2026-12-23 - GTA 6 shorts: 1 every 3 hours on YouTube + Instagram (was 2 h); Chapter 4 missions approved for the long queue.
- 2026-12-23 - GTA 6 Chapter 4 mission videos (33) + Full Story built (not approved); new v3 thumbnails with the owner's reaction photo set on all 76 GTA 6 long videos (`gameplay_out/gta6_thumbs_v3/make_thumbs.py`, `set_thumbs.py`, old ones in `backup/`); 62 posted GTA 6 clips (18.5 GB) + 33 run-folder videos deleted.
- 2026-12-23 - GTA 6 day 27 (Part 4) clipped: 166 shorts + 8 long, strip-checked (vest / leopard-shorts stretches region-blurred); days 26 + 27 on the posting queue, 4 loot shorts (safe code 6823, Gold Blammer, 2 collectible cards) at its front.
- 2026-12-21 - GTA 6 day 26 (Chapter 4 Part 3) clipped: 115 shorts + 7 long, strip-checked (smoke shop, changing room, tanning salon cut), not posted; Gold Blammer loot short built.
- 2026-12-20 - Avengers: Doomsday Hindi facts short (#194) with AI hero clips, NCS music, faster voice (cinema `fx` / `video` / `voice_speed` / `music`); GTA 6 Chapter 3 story as ONE 9:58 h file (`VIDEOS GAMING/chapter 3 story.mp4`, `gameplay_out/gta6_chapters/ch3/story10/make.py`: drive / walk / repeated car-job sections + mission 26 cut, NVENC re-encode - a copy concat left a 2-frame flicker at every join).
- 2026-12-20 - Disk cleanup (owner): Full Chapter 1 pieces, days 21-23 blur/work, race + Part 11 sources, 24 posted Chapter 1 missions, days 2-20 `_frames` deleted (~127 GB).
- 2026-12-19 - GTA 6 days 14b, 23a-c and 24 on the posting queue (owner); day 25 recording deleted (nudity, not clipped); 7 duplicate shorts set private and same-title streams renamed (Part 12, Day 1-3; list `gameplay_out/_cleanup/yt_dupes_2026-12-19.json`).
- 2026-12-19 - HarryBeast long videos ~0 views (December missions avg 3, the owner's Hindi streams ~40, the Hindi race rage video 1,520). Owner: keep the mission / chapter uploads, ADD Hindi best-moments videos. `gta6_youtube_cloud.yt_long_meta` makes YouTube long titles hook-first + "(Hindi)" with a hook / comment question in the description and Hindi tags; new mission thumbnails (`gameplay_out/gta6_chapters/thumbs_v2.py <ch> cands` -> pick frames by eye -> `make n:k,...`; never a map, "wasted" screen or rear close-up); best-moments step 1 `gameplay_out/best_moments/prep.py <plan>` (Demucs voice + whisper, GPU, through the lock); YouTube token has `yt-analytics.readonly`.
- 2026-12-19 - Yu-Gi-Oh batch 4: run folders `run_ygo4*` post only ids Claude frame-checked (`_checked.txt`, `ygo_post.py`); the ygo4b build stopped when the laptop went off, rest rebuilding as `ygo4c`.
- 2026-12-18 - Yu-Gi-Oh batch 4 (orders 83-102: 15 cards, 4 Duel Links decks, December tier list) written and building in `run_ygo4`.
- 2026-12-18 - Yu-Gi-Oh videos carry NCS background music + credit (`ncs_music.wants` / `bed_file`, cinema_video).
- 2026-12-18 - Facebook posts only 10:00-19:00 IST on both Pages (owner): GTA 6 Reels at 13:00 + 18:00, review posts and the rashifal (`rashifal.post_auto`, if restarted) wait for the window.
- 2026-12-18 - Gaming Facebook: GTA 6 as 2 Reels a day (first planned 19:00 + 21:30 IST, best clips, Reels API, hook caption), no long videos there.
- 2026-12-18 - 121 posted GTA 6 shorts deleted (YouTube + Instagram checked, Facebook done or on the GitHub branch); 3-fusion long video (#184) and Hoopakazam (#183) on the review page.
- 2026-12-18 - Wan clips only through the free ZeroGPU Space again (owner, after the $10 HF credits went in 2 days: 48 paid 480p Wan clips ~$9.6 + ~35 FLUX.2 draws); never set `WAN_VIA_CREDITS` without asking, credits are kept for fusion art.
- 2026-12-18 - GTA 6 days 14b, 23a-c and 24 (Ch4 Part 2) clipped: 158 shorts + 12 long, rendered and strip-checked, recordings deleted, not posted; day 25 skipped (nudity).
- 2026-12-18 - Review page Approve / Decline handled (#107 #124 #131 #139 #161-168 approved, old-fusion holds lifted); 4 new fusion pairs; fusion pairs may use any stage or a Mega; `fal_video` joins Wan parts re-timed by frame count (a 31 + 32 fps join made a 2:53 h clip that filled the disk).
- 2026-12-17 - Rashifal stopped (owner): laptop tasks disabled, `scripts/rashifal_off` switch in `rashifal_due.py`.
- 2026-12-17 - Fusion art drawn with FLUX.2 [dev] through HF credits (`fusion_ep.flux2_draw`), true-blend `fuse` texts with mixed body plans; Blastizard / Gyaranite / Tyrizard redrawn; review page shows only waiting items, #132-160 approved.
- 2026-12-17 - GTA 6 Chapter 2 + 3 missions approved for the long queue, day 22 on the posting queue; old 3D + aura fusions remade as Ep pairs; Ep layout keeps the parents apart, CTA shows Ep fusions only; loot short bodies blurred with a 10 fps OWL pass (`loot_shorts/cruiser_patch2.py`).
- 2026-12-17 - Fusion Ep art: no legs added to legless Pokemon (render prompt + notes); every art sheet goes to the owner before `--art-ok`; Kyoquaza (#153) parents + Mewkrai redrawn.
- 2026-12-17 - GTA 6 Chapter 2 + 3 mission videos (16 + 43) and Full Story files (`gameplay_out/gta6_chapters/missions.py`, `-reinit_filter 0` for blur-patched longs); push-long takes a chapter only when its missions.json is approved. 3 GTA 6 loot samples from days 21b/22 built (card, Little Cuba Hind, police car trunk).
- 2026-12-16 - Every Pokemon fusion in the Zekroudon "Ep" style from now on (owner: "jaise Zekroudon bana ... waisa hi bana na abhi se sabka"); the approved old 3D + aura fusions (Blastizard #107, Zapcuno #124, Gyaradonite #131, Tyrizard #139) are held in `review/approved.json` `"hold"`.
- 2026-12-16 - Evolution shorts on hold (owner): the 20:15 evolution task is disabled and `review/approved.json` `"hold"` keeps approved evolutions unposted, so the daily Pokemon slot goes to the fusions (Blastizard, Zapcuno, Zekroudon).
- 2026-12-16 - GTA 6 day 22 (Chapter 4 Part 1 stream): 112 shorts + 9 long rendered and strip-checked (missed Lucia close shots blurred, 14 clips re-rendered), not posted.
- 2026-12-16 - Disk cleanup (owner "yes"): every GTA 6 `_work` video piece, `_old*` / `_v1` folder, the Part 11 download and the race source deleted (~158 GB, F: 54 -> 212 GB free); Kyoquaza fusion art approved after `open_holes` cutout fix.
- 2026-12-15 - Pokemon fusion shorts in the reference "Ep" style (`.cache/fusion_ep.py`); Zekroudon sample approved by the owner as a style.
- 2026-12-15 - Fusion Daily task builds the Ep style (`fusion_ep.py daily`, `specs/fusion_ep_pairs.json`, art check before Wan); Zekroudon approved for Instagram + gaming Facebook (#146); 3-fusion long mode.
- 2026-12-15 - GTA 6 days 8-21 go on the posting queue after the older plans (owner approved; `hold` / `ask` clips stay off).
- 2026-12-15 - GTA 6 `ask` clips split: 20 no-blood violence clips cleared to post, 15 suggestive / sex-subtitle clips held for good.
- 2026-12-15 - Gameplay blur only covers the person / body / blood (`"region"` mode, OWLv2 boxes) instead of the whole frame; GTA 6 day 21 re-rendered with it. Frigibax evolution: a frame cache left empty by a crash is made again (`fal_video._clip_frames`). the owner's facecam stays sharp inside a blur; 43 NudeNet-held GTA 6 clips (false alarms) cleared (day 7 short 24 + long 4 stay held: strip-club map tooltip); days 8-17 subtitle flags read (slur / crude-line shorts + longs held in `_review_holds.json`).
- 2026-12-15 - Gameplay cut plans can BLUR ranges instead of cutting them (`gameplay_blur.py`, plan `"blur"`, CLIP rear-shot scan `_tools/clip_scan.py`); GTA 6 day 21 replanned with blur (153 shorts + 8 long), rendering.
- 2026-12-14 - GTA 6 day 21 planned (`gta6_day21a` / `day21b`: 157 shorts + 8 long), rendering, not posted; Rolycoly + Coalossal animated locally.
- 2026-12-14 - Evolution shorts back to the November style the owner liked (Charizard / Tyranitar): Wan stages with type effects around a still Pokemon, swapping-silhouette evolutions, guard report-only.
- 2026-12-14 - Evolution shorts: Wan stages checked by `wan_guard.py` (cut / retry / local fallback when the Pokemon changes) and evolutions drawn as a smooth outline morph, after studying 5 popular evolution videos (`references/pokemon_evolution`).
- 2026-12-14 - GTA 6 loot shorts: map ring + longer map shots, less zoom; 3 calm cuts approved and first in the GTA 6 queue (`front` entries, `.cache/gta6_front.py`).
- 2026-12-14 - GTA 6 on the gaming Facebook Page at the YouTube / Instagram pace (1 short / 2 h, 1 long / 5 h; was 5 shorts + 1 long a day); framework sample shorts (`gameplay_out/loot_shorts/fw-*.json`).
- 2026-12-13 - `review_cloud.py sync` keeps an approved evolution line in review_pending until it is really posted (the 1-a-day cap left only a YouTube skip, so the 20:15 task rebuilt Mareep / Rookidee / Bellsprout every night instead of new lines).
- 2026-12-13 - Reddit posting workflow (`reddit_post.py`, `reddit-post.yml`, `review/reddit.json`), idle until the Reddit app secrets are added.
- 2026-12-13 - Script rule HOOK -> VALUE -> SOLUTION -> CTA with per-channel target audiences (`references/reel_script_framework`); race comedy video also on gaming Instagram.
- 2026-12-13 - Yu-Gi-Oh re-voice skips videos already on Instagram (batch 3 had been posting in the AI voice); run_ygo3's last 10 re-voiced.
- 2026-12-13 - GTA 6 secret-loot shorts: `loot_scan.py` + `build_loot.py` in `gameplay_out/loot_shorts`, first Part 11 sample (fast + calm) for review.
- 2026-12-13 - Fusion art keeps the sprite's limb count (Zapcuno had 3 legs); per-pair `art_note` + `cutout` in `fusion_pairs.json`; #124 rebuilt and swapped.
- 2026-12-13 - Rashifal from GitHub when the laptop is late (`daily-rashifal.yml` + `scripts/rashifal_due.py`, started by the gta6-youtube chain too); the laptop task posts only what is still due; review #107-117 approved.
- 2026-12-12 - Part 11 stream re-uploaded without the nude part (2:09:10-2:14:48, `gameplay_out/part11_clean/`); recordings of GTA 6 days 9 + 13-20 deleted by the owner.
- 2026-12-11 - Fusion cutout: union of two rembg models (`fusion_daily.cutout`) - Blastizard (#107) had lost a leg; rebuilt and swapped on the review page.
- 2026-12-10 - Pokemon fusions back, 1 a day for review (`.cache/fusion_daily.py`, task 21:30, 19 new Infinite Fusion pairs, free ZeroGPU Wan); Aniimo + Palworld back, 4 a day for review in the 05:00 task (Instagram only, cap 4).
- 2026-12-10 - GTA 6 Parts 8-10 planned (`gta6_day18` / `day19` / `day20`: 400 shorts + 17 long), rendering, not posted.
- 2026-12-08 - HarryBeast Gaming YouTube takes only GTA 6 (owner): `store.youtube_gaming_allowed`, `skip:yt-gta6-only` (merge_state lets it replace a hold); Yu-Gi-Oh daily drip Instagram only.
- 2026-12-08 - GTA 6 short queue refills itself: the hourly laptop task runs `gta6_youtube_cloud.py push 24 --if-low 12` (pushes the next shorts for whichever of YouTube / Instagram has < 12 left on `clips/gta6-youtube`, counted from gaming-state); Instagram had run dry at 15:20.
- 2026-12-08 - Weepinbell + Victreebel animated locally (`LOCAL_ANIM`: Wan gave them legs and turned Weepinbell to the camera); Bellsprout rebuilt, Bellsprout + Rookidee approved (#101-102).
- 2026-12-08 - GTA 6 Instagram + gaming Facebook post from GitHub (`gta6-youtube.yml` -> `gta6_youtube_cloud.py social`), same pace as before; laptop GTA 6 posting off (hourly task only relogo + push-long, FB Daily task disabled); long branch keeps each platform's next videos.
- 2026-12-08 - Deleted (owner): the full Chapter 1 Story / Free Roam / Highlights renders (41 GB, upload disabled), the pre-cut Story + missions 22/24 (`_old_before_cut`, 23 GB), day 9 `_wrong_v1` (7.3 GB) + 76 posted GTA 6 clips and 29 posted run-folder videos (checked on YouTube + Instagram, 5.2 GB); review #94-100 approved.
- 2026-12-08 - All laptop pipeline tasks run one at a time through `.cache/one_at_a_time.py` (shared lock, low CPU priority); tasks were paused 7 Dec evening and re-enabled with it.
- 2026-12-07 - Laptop task "GTA 6 Full Chapter 1 Upload" disabled (owner: duplicates the mission videos); only the 31-min edit went up.
- 2026-12-07 - Owner-voice jobs take turns on the GPU (`video_gen._GpuVoiceLock`); weekly rashifal run late on a Monday makes that week, not the next.
- 2026-12-06 - Evolution shorts: every Mega / Primal / G-Max animated locally (no Wan); a line is built only after its art sheet is checked (`--art-ok`, `art_check/`); 9 waiting lines re-animated, Ampharos / Chandelure fan G-Max redrawn.
- 2026-12-06 - Rashifal: weekly + monthly videos (`rashifal.py --week / --month`), posted without review (`--auto`) by the new 04:00 / Sunday 18:30 laptop tasks; the main Facebook Page is rashifal-only ("Aaj Ka Rashifal"), its 33 movie / museum videos deleted (all 33 done).
- 2026-12-06 - AI Trend Poster Facebook Page: rashifal only (owner) - movie and museum shorts no longer go there (`store.FB_MAIN_ALLOWED`).
- 2026-12-06 - GTA 6 Chapter 1: 9 NudeNet-held missions cleared (false alarms), missions 22 + 24 cut and rebuilt; the 4 full-length Chapter 1 videos upload from the laptop, one a day (`.cache/gta6_full_upload.py`, task 14:00); Day 17 long 4 cut again (bent-over rear shot).
- 2026-12-06 - GTA 6 days 9 + 13-17 strip-checked: more cuts (rear close-ups, chest framing), affected long videos re-rendered; Day 9 long 2-4 were stale wrong renders.
- 2026-12-06 - Yu-Gi-Oh needs no owner review (owner); batch 3 (`run_ygo3`, 20 videos) frame-checked and added to the 2-a-day drip.
- 2026-12-04 - Official G-Max forms are animated locally (`_local_anim`: any `-gmax` slug): Wan turned G-Max Cinderace into a horned demon and G-Max Inteleon into a Godzilla. Grookey / Scorbunny / Sobble approved by Claude (owner: no approval needed for evolutions + CineAI on 4 Dec), #71-73.
- 2026-12-04 - Payana Museum shorts round 2: CineAI YouTube + AI Trend Poster Instagram + Facebook, 2 a day (owner).
- 2026-12-04 - Evolution / fusion narration retries edge-tts "No audio was received" (`lucario_stone_video._tts`).
- 2026-12-04 - Owner approved review #34-39, 41, 43, 61-66, 68-70 in chat (rejected #67; #64's NudeNet hit was a blurred flower print - false alarm); Yu-Gi-Oh daily task writes `logs/ygo_daily.log`; recordings of fully rendered GTA 6 days 8-12 + the 1 Dec duplicate of Part 7 deleted (F: was full).
- 2026-12-03 - GTA 6 days 8-17 planned and rendering (1,059 shorts + 42 long, `_review_holds.json`, subtitle OCR check `subs_scan.py`); day 9 replanned from its real recording.
- 2026-12-03 - Evolution queue refilled (10 lines with own fan Mega / Gigantamax designs); Oshawott / Goomy / Vulpix Megas redrawn; review push keeps the fan-made forms in the text.
- 2026-12-02 - Evolution task opens only that evening's new shorts in VLC (it replayed the 6 old waiting lines every night).
- 2026-12-02 - Posted clips deleted again (89 GTA 6 + 20 run-folder videos, 18.3 GB); Chapter 3 Part 7 stream downloaded.
- 2026-12-01 - Queued Yu-Gi-Oh videos re-voiced in the owner's voice (`.cache/ygo_revoice.py`); chapter 3 part 5 + 6 streams downloaded from YouTube (no local recording).
- 2026-11-30 - CineAI daily task waits for the internet and retries a failed batch; 3 movie specs got Wikipedia pictures that exist (Force 3, Aadarsha Kutumbam, Drummer Boy).
- 2026-11-29 - Evolution task runs `review_cloud.py sync` before building and before VLC (it showed Scyther / Snivy / Tepig / Zubat, already posted from the phone page).
- 2026-11-29 - Deal shorts again, 2 a day for review: stricter store_deals filter (no gore / mature ratings, Epic games checked on Steam, NudeNet on every picture).
- 2026-11-29 - Instagram GTA 6 at YouTube's pace (1 short / 2 h, 1 long / 5 h, YouTube's order; hourly task, `gta6_hourly.py --youtube-pace`); Yu-Gi-Oh 2 a day to Instagram + 2 a day to YouTube (`.cache/ygo_daily.py`).
- 2026-11-29 - Daily caps per platform after review (`review_cloud.DAILY_CAPS`): Pokemon 1 a day on gaming YouTube / Instagram / Facebook, Hindi movie shorts 5 a day on CineAI YouTube and on AI Trend Poster Instagram + Facebook; CineAI daily task builds 3 new + 2 review (no reel).
- 2026-11-28 - Max 1 Pokemon short a day on YouTube (`review_cloud.POKE_YT_PER_DAY`); 6 extras private, released 1 a day (`release_private`).
- 2026-11-28 - Daily laptop task "CineAI + Rashifal Daily" (05:00): 5 Hindi movie shorts + today's rashifal to the phone review page; GTA 6 day-3b "Mandy" clips renamed Shirley (`.cache/gta6_retitle.py`).
- 2026-11-28 - GTA 6 shorts carry the official GTA VI logo (`gta6_logo_official`, `swap_gta6_logo`, `.cache/gta6_logo_swap.py`; CI swaps queued YouTube shorts before upload); gaming Facebook Page posting started (launch short 10 + Chapter 1 Mission 2 first).
- 2026-11-28 - Gaming Facebook Page wipe finished (1,173 deleted); `FB_GAMING_PAUSED = False` - approved Pokemon + 5 GTA 6 shorts and 1 long a day go there again.
- 2026-11-28 - Review push: evolution title / description include the forms and the fan-made note (`built_forms`).
- 2026-11-28 - Own Mega designs for Crobat / Flygon / Typhlosion (`MEGA_DESIGN`), dust cut keeps pale green bodies, still camera on Mega clips; Zubat, Cyndaquil, Trapinch rebuilt.
- 2026-11-27 - Fan Mega v4: add-only edit that keeps the Pokemon's body plan (no added arms / legs / wings), dust removed by `_drop_ground`; Zubat + Snivy rebuilt.
- 2026-11-27 - GTA 6 on YouTube: 1 short every 2 hours + 1 long video every 5 hours (owner), was 10 shorts + 1 mission every 4 h; `gta6_hourly.py` skips missing long files (it crashed every run since 26 Nov 21:00).
- 2026-11-27 - GTA 6 best-100 re-edits done; swear mask also inside OCR-glued words (`gta6_shorts_v2.py --recheck`, `file_rev`); Chapter 1 missions 24-25 built (all 25), 6 Hindi movie shorts (`run_cine4`) on the review page #24-29.
- 2026-11-26 - Facebook restart: gaming Page gets 5 GTA 6 shorts + 1 long a day after the wipe (`gta6_hourly.py --facebook`); AI Trend Poster takes reviewed Hindi movie shorts again.
- 2026-11-26 - Pokemon shorts get NCS background music + credit (`ncs_music.py`); GTA 6 best-100 shorts re-edited (hook, 20-35 s, OCR captions; `gta6_shorts_v2.py`, `v2-sync`); Instagram GTA 6 task every 4 h.
- 2026-11-26 - GTA 6 Chapter 1: one video per mission (25, `gta6_chapter1_full/missions.py`), one to YouTube every 4 h from the long queue; the plan long videos they replace are left out.
- 2026-11-26 - GTA 6 YouTube shorts: batches of 10 with a full 4 h gap (was a rolling 10-in-4-h window that posted stragglers every ~2 h); long videos no longer count.
- 2026-11-26 - Clips posted on every platform (checked on YouTube + Instagram) are deleted from `gameplay_out`; `deleted_posted.txt` stops re-renders.
- 2026-11-26 - GTA 6 day 5: gore close-up (pigs + Donnie's body) excluded, short 80 / long 7 held; `push-long` skips held long videos.
- 2026-11-26 - Cinema shorts: a 2-line fact + sub moves up and the picture shrinks (the sub ran into the caption on Beparwah / Ramayana); `review_cloud.py push` skips ids in `REVIEW_SKIP`.
- 2026-11-26 - GTA 6 long videos to YouTube, 2 in any 24 h (owner: "2 long a day"): `gta6_youtube_cloud.py push-long 6 --if-low 2` (laptop 2-hourly task) rebuilds the orphan branch `clips/gta6-youtube-long` with the next 6 (45 MB parts, story order launch -> day7; the 42 longs are 39 GB), `post-long` in `gta6-youtube.yml` uploads them with chapters + thumbnail. GTA 6 Full Chapter 1 videos (story / highlight / free roam) in `gameplay_out/gta6_chapter1_full/`.
- 2026-11-25 - Evolution / fusion shorts: clips are held as long as their narration (own voice is slower; the audio drifted up to 20 s behind the scenes).
- 2026-11-25 - Phone approvals with the laptop closed: `review_cloud.py` (push / post / sync), branch `review-queue`, `review/approved.json` on main, `review-post.yml`.
- 2026-11-25 - Rashifal back on the AI Trend Poster FB Page + Instagram after review (`rashifal.py --post-approved`); own-voice review batches (`.cache/review_chain.sh`, `.cache/revoice_evo.py` re-voices built evolution shorts from cached clips).
- 2026-11-25 - `gta6-youtube.yml` runs as a self-restarting chain (~5.5 h runs, a try every 30 min) because GitHub started only 2 scheduled runs a day; 30 GTA 6 shorts went to YouTube 24 Nov 00:55 - 25 Nov 18:56.
- 2026-11-25 - Owner verified the YouTube channel (phone / advanced features): 10 uploads went through at 00:55 while the old ~12-15 a day limit was full. Laptop "GTA 6 YouTube 4h" task disabled; GitHub alone posts 10 in 4 hours.
- 2026-11-25 - `gta6-youtube.yml` now tries hourly and uploads up to 10 GTA 6 shorts in any 4 hours (counts laptop uploads too; stops on the channel upload limit); queue in story order (launch 6-41, day 2 first), 96 shorts (owner: "bina laptop on kiye karo").
- 2026-11-25 - GTA 6 YouTube moved to its own laptop task: 10 shorts every 4 hours from 04:30 (`gta6_youtube4h.cmd`); the 2-hourly task is Instagram only.
- 2026-11-24 - Pokemon evolution / fusion / stone shorts also narrated in the owner's voice (`lucario_stone_video._tts`).
- 2026-11-24 - GTA 6 laptop task: YouTube is tried on every 2-hour run after the channel upload limit (no 22 h pause) and also when Instagram's daily cap is full.
- 2026-11-24 - First 10 GTA 6 shorts on YouTube; the channel's daily upload limit (`uploadLimitExceeded`, ~10 a day) now pauses YouTube for ~22 h.
- 2026-11-24 - GTA 6 laptop task wakes the laptop from sleep, runs on battery and catches up missed runs; waits for the internet first.
- 2026-11-24 - Narration in the owner's own voice on the laptop (`OWNER_VOICE`, `scripts/owner_voice.py`): English = Indian English edge-tts + Chatterbox VC, Hindi = Chatterbox multilingual TTS; laptop GTA 6 task posts YouTube again next to the GitHub queue.
- 2026-11-23 - `gta6-youtube.yml` + `scripts/gta6_youtube_cloud.py`: GTA 6 shorts go to YouTube every 2 hours from GitHub Actions (queue on `clips/gta6-youtube`), so the laptop can stay closed.
- 2026-11-23 - GTA 6 shorts get our own "GTA VI" sunset logo (`gameplay_clips.gta6_logo`, re-render `.cache/gta6_relogo.py`); day 6 + 7 in the hourly Instagram queue; YouTube strike over (first upload 23 Nov).
- 2026-11-22 - `pokemon_daily.py` no longer deletes a line's folder while it waits in review_pending.json or review_queue.json (a `hold:review` marker counted as posted: Deino's final.mp4 and the 11 strike-held YouTube evolution shorts were deleted; the 11 were re-downloaded at 720p from their Instagram posts via the Graph `media_url`, Deino rebuilt).
- 2026-11-22 - Evolution shorts: Hydreigon animated locally (Wan gave it hands), fan Gigantamax v3 with 3 heads, add-only fan Mega (`MEGA_DESIGN`), `skip_forms`; Deino rebuilt.
- 2026-11-21 - Evolution shorts: own fan Gigantamax design per Pokemon (`GMAX_DESIGN`, v3 art) and Wan poses (`POSE`); Axew, Bagon, Trapinch rebuilt.
- 2026-11-21 - GTA 6 day-5 recording: plan `gta6_day5` (89 shorts + 7 long), rendered and checked, waiting for the owner.
- 2026-11-21 - GTA 6 hourly Instagram posting (10 shorts + 1 long up to 15 min an hour, laptop task `gta6_hourly.py`) after the owner's go-ahead for all GTA 6 clips.
- 2026-11-21 - GTA 6 day-4 recording: plan `gta6_day4` (102 shorts + 10 long); first edited YouTube video - "GTA 6 Chapter 1" (31:46, hook + chapter cards + text pop-ups + zooms, English SRT from OCR of the game subtitles).
- 2026-11-20 - Evolution shorts: Gigantamax clearly different from Dynamax (changed body, type colour), fan Mega as an edit, free ZeroGPU fallback, no short without its forms; GTA 6 day-3b plan grown to 102 shorts.
- 2026-11-20 - GTA 6 day-3 recordings: plans `gta6_day3a` (3 shorts) + `gta6_day3b` (72 shorts + 8 long).
- 2026-11-20 - Both Facebook Pages wiped on the owner's request (lists in `fb_gaming_backup/`, `fb_main_backup/`; the owner's 103 own gaming clips downloaded first); automatic posting to both paused (`store.FB_GAMING_PAUSED`, `FB_MAIN_PAUSED`).
- 2026-11-20 - Cinema videos: scenes cut on the narration word of their `cue` (Yu-Gi-Oh cards were shown one scene late); batch 3 re-rendered.
- 2026-11-19 - Yu-Gi-Oh batch 3 (orders 63-82: 15 card explainers + 5 Duel Links deck guides).
- 2026-11-19 - GTA 6 day-2 recording: plan `gta6_day2` (65 shorts + 5 long); `gta6_post.py --plan`; FB cap prefix `gameplay:gta6_` covers all GTA 6 plans; faster-whisper on the GPU (cuBLAS/cuDNN wheels in the venv).
- 2026-11-19 - Gaming Facebook Page: GTA 6 launch shorts 6 a day (were capped at 2, shorts 3-9 had got permanent skip markers); laptop task "GTA 6 FB Daily" 19:30; `store.fb_gaming_left_today`.
- 2026-11-19 - GTA 6 launch stream: 41 shorts + 2 long videos (`gta6_launch` plan), strict 2 fps nudity pass after NudeNet missed a beach shot; posting 10 at a time (`.cache/gta6_post.py`).
- 2026-11-17 - `laptop_batch.py evo` no longer stops on the strike-time YouTube holds in `run_evo/review_queue.json` (the 20:15 evolution task built nothing on 17 Nov). ElevenLabs Image & Video API needs a Pro plan (Starter: 402); HF credits ran out the same evening.
- 2026-11-17 - Evolution shorts: Mega + Dynamax + Gigantamax for every line, fan-made art when the games have none (`with_forms`, `fan_form`, `fal_video.dynamax_clip`).
- 2026-11-17 - `post_reviewed.py approve`: Instagram gets a light copy; 12 Yu-Gi-Oh God videos + 5 CineAI Hindi videos posted after the owner's approval.
- 2026-11-17 - daily_job: a failed spec build no longer blocks its slot (tries the next specs); 3 movie specs with missing Wikipedia images fixed.
- 2026-11-17 - Yu-Gi-Oh Egyptian God videos: deck + how-to-summon for Slifer, Obelisk and Ra (specs 51-56 Master Duel / TCG, 57-62 Duel Links); `daily_job.py --skip-retry`.
- 2026-11-17 - `PROJECT_OVERVIEW.md`: one-page map of the project for new sessions (status, flow, repo map, rules).
- 2026-11-16 - Yu-Gi-Oh explainer slot (`yugioh`, cinema style for gaming specs); Payana Museum shorts approved and posting to Instagram/Facebook.
- 2026-11-16 - NudeNet check (`app/media/safety.py`) on every video before posting or review; flagged videos are held for the owner.
- 2026-11-16 - All scheduled uploads stopped after a YouTube strike (adult deal short); review queue for every laptop batch (`POST_MODE=review`, `post_reviewed.py`, `hold:review` markers).
- 2026-11-14 - Deal videos: no adult games (`store_deals._adult`: Steam descriptors 1/3/4 + adult words) after a platform warning; old deal uploads are not retried.
- 2026-11-14 - Evolution shorts need the owner's OK: the laptop task builds + opens them in VLC (`--review`, `evolution_review.py`), posts only `--post-approved` lines; CI builds no new ones.
- 2026-11-14 - Gaming Facebook Page gets only evolutions, fusions and 2 own-stream clips a day (`store.fb_gaming_allowed`): ~1,000 pipeline videos there averaged 0.2 views.
- 2026-11-12 - Evolution shorts move to a laptop task at 20:15 IST (`evolution_job.cmd`, `laptop_batch.py`): the CI run comes just before the ZeroGPU quota reset and found it empty; Magikarp, Froakie, Gible posted from the laptop.
- 2026-11-12 - RDR2 stream recordings deleted after all 15 plans were rendered; `gameplay_daily.py` posts rendered plans without the recording; fusion pairs can override shown names (`names`).
- 2026-11-12 - Wikipedia images: 1920 px copy, 960 px retry on a timed-out download (`game_videos.fetch_image`) - no movie long video had been built since 27 Oct; gaming long specs are used up (0 of 56 left).
- 2026-11-11 - Pokemon fusions from Infinite Fusion sprites redrawn as "3D + aura" + one Wan clip of the fused creature (`.cache/if_hd.py`, `if_video.py`, `if_sprite` pairs with credit); 6 approved and queued.
- 2026-11-11 - AI Trend Poster: cinema-style movie shorts (`cinema_video.py`), ONE combined rashifal a day with symbol pictures, trend-news off; fusion compilations (`.cache/fusion_compilation.py`, `post_one.py comp:<family>:<tag>`); Pokemon fusion text-only art only for `text_only` pairs.
- 2026-11-11 - `daily-rashifal.yml` downloads the Hindi fonts + ephemeris with retries (it had failed in 2 s every day).
- 2026-11-10 - Facebook resumable upload for big videos (long videos 413'd); edge-tts retries (rashifal CI failed 7-10 Nov); laptop queue (`.cache/post_queue.py`) also posts `rdr:<plan>:<n>` own-stream shorts and `pal:<key>` breeding shorts built by `.cache/build_breeding.py`.
- 2026-11-09 - Pokemon fusion art is text-only (`fal-ai/qwen-image`, no parent pictures) - a real blend, owner approved; Mewtwo + stones shorts (`stone_forms.py`), Fire sample built.
- 2026-11-09 - Fusion art drawn through HF Inference Providers (credits) FIRST, ZeroGPU only as fallback: laptop fusion art had used up the shared ZeroGPU day, so no Wan evolution short was posted 5-9 Nov.
- 2026-11-09 - Fusion style 9: Dragon Ball pairs fire their signature `attack` (Kamehameha, Final Flash...) at the camera; Pal fusion batch rejected by the owner.
- 2026-11-09 - Fusion prompt: one face, exactly two eyes (no second eye pair / face); every fusion shown before upload.
- 2026-11-09 - `fal_video.build` deletes its raw RGB frame caches (~1 GB a clip) after writing final.mp4 - 42 fusion folders had filled F: (204 GB).
- 2026-11-09 - GTA 6 countdown shorts (10, dated with `post_on`, daily-content posts 1 a day).
- 2026-11-09 - Fusion style 8: two type/character-based moves per fusion (10 local moves); DBZ fan fusions; Gogeta posted.
- 2026-11-09 - rembg isnet-anime cutout for fused art; Gogeta drawn via HF Inference Providers (credits); jump height capped for tall characters.
- 2026-11-09 - Fusion style 7: 3 s still, then local leap-and-slam + energy-blast actions; Gogeta/Gotenks vest described (open vest, yellow padding).
- 2026-11-09 - Canon Dragon Ball fusion shorts (6 pairs, Qwen fan art), random Qwen seeds.
- 2026-11-09 - Fused art from Qwen-Image-2.1 (realtime Space): new standing character per pair, approved by the owner.
- 2026-11-09 - Actions on Node 24 (checkout@v5, setup-python@v6, cache@v5, upload-artifact@v6); runners pinned to ubuntu-24.04.
- 2026-11-09 - Workflow downloads (Hindi fonts, cloudflared) retry 5x; fonts fall back to jsDelivr; a cloudflared failure only warns.
- 2026-11-09 - Fusion style 6: 2 s still of the fused creature, then local idle/power-up animation (no Wan).
- 2026-11-09 - Fused art from the Qwen Super-Fusion LoRA Space + flat-background cutout; no Kontext fallback for `fuse` pairs.
- 2026-11-09 - Palworld fusion shorts (12 pairs, official Pal art), generic fusion families in `pokemon_daily.py` (Aniimo dropped).
- 2026-11-09 - Repo made public: private Actions minutes ran out on 2026-11-07 (no CI run worked 7-8 Nov).
- 2026-11-08 - YouTube playlists per category (`youtube_playlists.py`, run by every posting workflow); `youtube` OAuth scope added.
- 2026-11-08 - Fusion art from Qwen-Image-Edit-2509 with both parents + part-by-part `fuse` text (23 pairs); livelier Wan prompts; auto fusions paused until approved.
- 2026-11-08 - Fusion style 4: the two parents as stills, drawn fusion, only the fused Pokemon animated by Wan (owner request).
- 2026-11-08 - RDR2 plans for all remaining streams (Ch3 P4 - Ch6 P6, 400 shorts + 25 long), rendering on the laptop.
- 2026-11-08 - Humour: one on-topic joke per video (`humor.py`, spec `"joke"` field, slot pools); Dialkia + Lucarace fusions.
- 2026-11-06 - Fusion style 2: one-parent Kontext edit, locally drawn fusion transition, body-motion Wan prompts (owner: animation looked bad).
- 2026-11-06 - `daily-rashifal.yml`: 12 rashifal shorts every day on the AI Trend Poster FB Page, scheduled for 06:00 IST.
- 2026-11-06 - `rashifal.py`: 12 Hindi rashifal shorts (Dhanteras, 6 Nov) posted to the AI Trend Poster Facebook Page.
- 2026-11-04 - Breeding cards with animated Pals (oval spotlights); 3 Wan moves per Pal so scenes do not repeat.
- 2026-11-04 - Palworld shorts: the short's own Pal animated by Wan (cached per Pal) instead of generic trailer footage.
- 2026-11-04 - Shorts play official Steam trailer footage instead of still screenshots (Aniimo, Palworld guide, new games).
- 2026-11-04 - Pokemon evolution style 2: game-style evolve transitions + white flash, Mega Evolutions; Charmander -> Mega Charizard X/Y first.
- 2026-11-03 - `daily-gameplay.yml` + `gameplay_cloud.py`: rendered own-stream clips go to `clips/<plan>` branches and post from CI (8 + 1 a day).
- 2026-11-02 - Palworld breeding round 2: 168 children queued again with 5 new combos each (`key` in the queue); 10 Aniimo specs.
- 2026-11-02 - Automatic Pokemon fusion shorts in `pokemon_daily.py` (FLUX.1 Kontext fused art + Wan), 2 a day, `look` per pair.
- 2026-11-02 - HF PRO for Pokemon evolution shorts: max 3 a day (`--max-shorts`), queue 20 -> 50 lines (PokeAPI-checked).
- 2026-10-30 - Dragon Mania Legends breeding: 10 shorts (`dml` slot) + 2 long (`series: dml`), official Play Store art.
- 2026-10-29 - `fusion-inbox.yml` + `fusion_inbox.py`: Gemini fusion clips in `inbox/` become posted 9:16 shorts.
- 2026-10-29 - `daily-pokemon.yml` + `pokemon_daily.py`: free Pokemon evolution shorts posted from CI (motion-cache branch).
- 2026-10-29 - `fal_video.py`: free Pokemon start frames (`poke`); first free Wan evolution short queued (Charmander line).
- 2026-10-25 - Workflows save state via `merge_state.py` (fetch + merge + retry); classic 3/day; MW4, Aion 2, GTA 6, Minecraft + 6 classic specs.
- 2026-10-24 - Daily free games + Epic/Steam deals: `store_deals.py`, `daily-deals.yml`, `url:` image refs.
- 2026-10-24 - CLAUDE.md created; Aniimo + Palworld daily pipeline (writer routine, `daily-anipal.yml`, `--long-series`).
- 2026-10-22 - Instagram Reel cover offset; 10 classic + 10 breeding batch.
- 2026-10-21 - Gaming Facebook Page + Instagram; daily long = 2 gaming + 1 movie; tags to 500 chars.
- 2026-10-20 - Palworld breeding shows 3 combos; Aniimo back (1/day); classic 2/day; gameplay daily caps.
