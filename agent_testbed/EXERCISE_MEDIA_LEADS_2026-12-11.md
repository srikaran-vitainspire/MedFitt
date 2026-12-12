# Exercise media leads, 11 December 2026

Where we could get a video, animation or picture for each of our 33 exercises
(`backend/data/activity_taxonomy.csv`). Nothing is built yet: this file only
records the research so far. **No licence below is confirmed** unless it says so.

## Where we are today

- **No videos.** 10 of 33 exercises have still pictures (start and end pose)
  in the `images` column, linked from free-exercise-db (yuhonas) on GitHub.
- **No page shows them.** The pictures are loaded into the database at startup,
  but the frontend never uses them: patients see text steps only.
- **Recording our own videos is ruled out** (decided 11 Dec).

## Our current 10 pictures: not safe to use (checked 11 Dec)

The links in `images` point to free-exercise-db (yuhonas). The repo is
"Unlicense" (public domain), but that covers the exercise text, **not the
pictures**:

1. free-exercise-db's maintainer, issue #2: "I actually have no idea where the
   images are from or if they are royalty free so usage would be at your own risk."
2. It is a copy of wrkout/exercises.json, whose CONTRIBUTING file says the images
   "have been scraped off the internet, therefore I do not own the copyright …
   and would advise against using them in commercial projects."
3. A reverse image search (exercises.json issue #305) points to bodybuilding.com
   as one source, whose terms allow personal viewing only.

**Decision needed:** treat all 10 as copyrighted. Don't show them to patients;
remove the links from `activity_taxonomy.csv` or leave them unused.

## The plan in short

Cover the 33 exercises in layers. No single library has all of them, because
most libraries are gym exercises and ours are gentle rehab ones.

| Layer | Exercises | Source |
|---|---|---|
| 1. Gym visual animations | 18 (11 close, 7 near) | Paid or permitted licence, email drafted |
| 2. No visual needed | Walking, Running | Text is enough |
| 3. Built in our app | Slow Breathing, Belly Breathing, Pursed-lip Breathing | An animated breathing pacer in code (a circle that grows on "breathe in", shrinks on "breathe out"): no licence needed |
| 4. US government material | Sit to Stand, Standing on One Leg, Heel-to-Toe Walk; maybe Marching, Shoulder Circles | NIA Go4Life, CDC STEADI |
| 5. Free pictures | Shoulder Circles and others | wger, Wikimedia Commons (free-exercise-db ruled out, see above) |
| Still open | Chin Tuck, Seated Marching, Make a Fist, Finger Spread, Thumb to Fingertips, Towel Squeeze | Ask Gym visual to make them, or keep searching |

## Lead 1: Gym visual (the imported repo)

The repo `exercise_videos/exercises-dataset` (GitHub: hasaneyldrm/exercises-dataset)
has 1,324 exercises, each with a 180×180 animated GIF and a picture.

- **Licence:** the GIFs and pictures belong to Gym visual (gymvisual.com).
  The repo owner got written permission for that repo only; its NOTICE.md
  says cloning it is not a licence. **We need our own licence for production.**
  The exercise names and instructions are MIT-licensed and free to use.
- **The repo's LICENSE file** (checked 11 Dec) says the same: MIT covers only
  the code, data structure and instruction text and translations (keep the
  notice "© 2026 Hasan Emir Yıldırım"). A "media exception" excludes
  `images/` and `videos/`: "Cloning this repository does not grant you any
  license to the media; obtain your own from Gym visual."
- **Their terms** (if granted, as in the repo): 180×180 only, and the credit
  "© Gym visual — https://gymvisual.com/" wherever shown.
- **Their free section** (gymvisual.com/14-free): only 5 exercises, none of ours
  (checked by hand, 11 Dec). The site blocks automated access.
- **Email:** drafted (`exercise_videos/exercises-dataset/mail.txt`), not sent yet.
  It asks for a licence for the 18 below and whether they can make the missing ones.

**Close matches (11):**

| Ours | Gym visual ID and name |
|---|---|
| Glute Bridge | 3013 low glute bridge on floor |
| Dead Bug | 0276 dead bug |
| Ankle Circles | 1368 ankle circles |
| Wrist Circles | 1428 wrist circles |
| Wall Calf Stretch | 1377 calf stretch with hands against wall |
| Side-Lying Thigh Stretch | 0613 lying (side) quads stretch |
| Calf Raise | 1373 bodyweight standing calf raise (hands on wall) |
| Side Leg Raise | 0710 side hip abduction |
| Wall Push-up | 0493 incline push-up (hands on a bench, not a wall) |
| Mini Squat (holding a chair) | 3132 potty squat with support (deeper than ours) |
| Wall Pelvic Tilt | 1364 standing pelvic tilt (3147 is the lying version) |

**Near, not the same (7):**

| Ours | Gym visual | Difference |
|---|---|---|
| Seated Hamstring Stretch | 1511 hamstring stretch | Standing, not seated |
| Chair Hamstring Stretch | 1390 seated calf stretch | Calf, not hamstring |
| Seated Side Stretch | 0002 45° side bend, 0794 standing lateral stretch | Standing, not seated |
| Wall Sit | 0624 march sit (wall) | Adds knee lifts |
| Neck Hold | 0716 side push neck stretch | Tilts the head; ours holds it still |
| Seated Knee Straightening | 0689 seated leg raise | Both legs, not one knee |
| Running | 3666 walking on incline treadmill | A machine |

**Not in Gym visual (15):** Walking, Shoulder Circles, Sit to Stand, Marching
on the Spot, Seated Marching, Standing on One Leg, Heel-to-Toe Walk, Chin Tuck,
the 3 breathing exercises, the 4 hand exercises.

## Lead 2: US government material (likely free)

US federal government work is generally not under copyright, but a document
can still contain third-party pictures, so each item needs checking.

- **CDC STEADI "Chair Rise" handout:** listed as **public domain** (2017) in
  the CDC's library. Covers Sit to Stand. Printed steps with pictures, not a video.
- **NIA Go4Life** (US National Institute on Aging): exercise videos on NIA's
  YouTube channel and handouts ("Improve Your Balance", "Workout to Go") with
  stand on one foot, heel-to-toe walk, chair stand and others. **Reuse terms
  not confirmed.** "Go4Life" is a registered trademark, so we would not use
  the name.
- **IHS "Improving balance for elders"** (US Indian Health Service): balance
  and chair-rise material, terms not checked.

## Lead 3: free picture and data libraries

| Source | What | Licence | Note |
|---|---|---|---|
| free-exercise-db (yuhonas) | Still pictures, 2 per exercise | **Not usable** (checked 11 Dec): see "Our current 10 pictures" below | Our 10 current pictures come from here |
| wrkout.xyz (by the author of exercises.json) | 2,500+ exercises, images and 3,500+ videos, made by the author in 3D | **Paid**, cleared for commercial use; watermarked on the lower tiers, the whole dataset a "substantial one-off payment" | A second paid option next to Gym visual; coverage of our exercises not checked |
| wger (wger.de) | Open exercise database, images, a few videos | Creative Commons, set per exercise (often CC-BY-SA): credit the author | Mostly gym exercises |
| exercemus/exercises | wger data merged, licence per exercise | As wger | Shows how to keep the credit per exercise |
| Wikimedia Commons, "Fitness animations" | 57 GIFs | Set per file | A few may match |
| WHO mYoga app (with India's AYUSH ministry) | Yoga and breathing videos, English and Hindi | Free to use; reuse terms not checked | Could help with breathing (pranayama) |
| Coverr, Pixabay | Free stock videos | Coverr: commercial use, no credit needed | People exercising in general, not step-by-step |

## Lead 4: generate the animations with AI (being tested, 11 Dec)

For the exercises no library has. From reviews and licence summaries, not
each vendor's own terms: read those before paying.

| Tool | Human movement | Licence for production | Verdict |
|---|---|---|---|
| Google Veo 3.1 (Vertex AI, paid Google Cloud) | Very good, top overall in reviews | Google doesn't claim the output; paid Vertex customers are indemnified | Best for production |
| Runway | Good, most editing control | Doesn't claim ownership; commercial use allowed | Second choice |
| Kling | Best human motion in reviews | Unclear: some terms say no commercial use without written permission, and a "Kling AI" label | Testing only, unless confirmed |
| OpenAI Sora | Good | Reported shutting down (API ends Sept 2026) | Avoid |

- **Ownership:** in the US purely AI-made video can't be copyrighted. In India
  the Copyright Office (31 Aug 2026) treated the human who started the process
  as the author, but the law isn't settled. We can use it; we may not be able
  to stop others copying it.
- **Watch for:** no real person's face, no brands or logos, and possibly an
  "AI-generated" label (ask legal whether India requires it).
- **Main risk is wrong form:** AI often bends joints wrongly or adds fingers,
  hand exercises worst. **A physio or doctor must check every clip.**
- **Style:** short looping 3D figure on a white background, like Gym visual,
  made as a 5-second square clip and converted to a GIF with ffmpeg
  (e.g. 360×360).
- **Testing for free (login only, no card):** Kling (free daily credits;
  the free queue takes about an hour), Hailuo / MiniMax (hailuoai.video),
  PixVerse, Vidu, Meta AI. Runway's free credits asked for an upgrade.
  Veo needs a card (Google Cloud trial) or a Google AI Pro plan (possibly free
  through Jio). Free-plan output is for testing only.
- **First test cases:** Standing on One Leg and Thumb to Fingertips (the
  hardest: balance and fingers). Prompts follow our steps in
  `activity_taxonomy.csv`, same figure and camera for every clip.

## Avoid

- **ExerciseDB API** (AscendAPI): the same Gym visual GIFs, and its terms
  forbid saving any media.
- **UNC Otago videos** (University of North Carolina): non-profit use only,
  one copy.
- **Wellcome Collection:** CC BY-NC (no commercial use).
- **NHS, University of Melbourne, Patient Physio, Physitrack, Medbridge:**
  good physio videos, but no reuse licence stated (or paid subscriptions);
  would need their permission.

## Next steps

1. Confirm two licences: NIA Go4Life (videos and pictures) and the CDC Chair
   Rise handout. (free-exercise-db: done, not usable.)
2. Send the Gym visual email (`mail.txt`; find their contact on the site,
   which blocks automated access); compare with wrkout.xyz's price and coverage.
3. Test AI generation on the two hardest exercises; if the form is right,
   plan a paid Veo run for the gaps, each clip checked by a physio.
4. Decide on the breathing pacer (frontend only).
5. Decide what to do with the 10 current picture links (remove or leave unused).

## Sources

- [exercises-dataset NOTICE (Gym visual media)](https://raw.githubusercontent.com/hasaneyldrm/exercises-dataset/main/NOTICE.md)
- [Gym visual homepage](https://gymvisual.com)
- [Everypixel: AI video commercial use, 10 licences compared](https://journal.everypixel.com/ai-video-commercial-use)
- [Ulric: the fine print on AI video in 2026](https://ulric.studio/insights/ai-video-fine-print-2026)
- [AIMLAPI: Veo 3.1, Kling, Sora 2 compared](https://aimlapi.com/blog/best-ai-video-generators)
- [The Post Flow: Sora API sunset](https://thepostflow.com/ai/where-sora-users-go-now/)
- [WTR: Indian Copyright Office on AI authorship](https://www.worldtrademarkreview.com/article/indian-copyright-office-finds-ai-generated-work-original-rejects-ai-authorship)
- [ExerciseDB API Terms of Use](https://exercisedb.notion.site/ExerciseDB-API-Terms-of-Use-226983b728ca8090bf7be79564e4b356)
- [free-exercise-db issue #2 (image licence, maintainer's answer)](https://github.com/yuhonas/free-exercise-db/issues/2)
- [free-exercise-db issue #12 (image licence)](https://github.com/yuhonas/free-exercise-db/issues/12)
- [exercises.json CONTRIBUTING: exercise images](https://github.com/wrkout/exercises.json/blob/master/CONTRIBUTING.md#exercise-images)
- [exercises.json issue #305 (images not royalty free)](https://github.com/wrkout/exercises.json/issues/305)
- [wrkout.xyz](https://wrkout.xyz/)
- [wger README (data licences)](https://cdn.jsdelivr.net/gh/wger-project/wger@master/README.md)
- [exercemus/exercises](https://github.com/exercemus/exercises)
- [Wikimedia Commons: Fitness animations](https://c.enwp.org/wiki/Category:Fitness_animations)
- [CDC Chair-rise exercise (public domain)](https://stacks.cdc.gov/view/cdc/59195)
- [CDC STEADI chair rise brochure](https://www.cdc.gov/steadi/pdf/steadi-brochure-chairriseex-508.pdf)
- [NIA Go4Life "Improve Your Balance" (archived)](https://webarchive.library.unt.edu/web/20130214144246/http://go4life.nia.nih.gov/sites/default/files/Improve_Your_Balance.pdf)
- [NIA Workout to Go](https://www.ksre.ksu.edu/humannutrition/nutrition-topics/older-adults/olderadults-documents/workout-to-go.pdf)
- [IHS Improving balance for elders](https://www.ihs.gov/diabetes/education-materials-and-resources/diabetes-topics/physical-activity/improving-balance-for-elders/)
- [UNC Otago balance videos](https://www.med.unc.edu/aging/cgwep/courses/otago-exercise-program/otago-videos/balance-exercises/)
- [WHO mYoga app](https://www.who.int/initiatives/behealthy/who-myoga-app)
- [Coverr free exercise videos](https://coverr.co/stock-video-footage/exercise)
- [Pixabay exercise videos](https://pixabay.com/videos/search/exercise/)
- [NHS Strength and Flex videos](https://www.nhs.uk/live-well/exercise/strength-and-flex-exercise-plan-how-to-videos/)
- [Univ. of Melbourne CHESM video library](https://healthsciences.unimelb.edu.au/departments/physiotherapy/chesm/video-library)
- [Patient Physio](https://patient.info/video/patient-physio)
