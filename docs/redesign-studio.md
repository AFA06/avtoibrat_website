# Public website redesign — «Licence & signage»

Branch `redesign/studio`. Not merged, not pushed, not deployed.

## Creative direction

AvtoIbrat teaches people to read the road, so the site borrows its visual language from the road and the driving licence itself, not from luxury car advertising.

- **Concrete, asphalt, sign blue, lane yellow.** Cool concrete page (`#eef0ef`), asphalt text (`#18222b`), road-sign blue for every action (`#1557b0`), lane-marking yellow only as a small signal (selected category, focus ring, the lane line under the car). All values are tokens in `core/static/site/studio/chrome.css`, so the brand can change in one place.
- **One typeface: Golos Text.** A grotesk drawn for city transport wayfinding, with full Uzbek Latin (o‘, g‘), Uzbek Cyrillic (ў, қ, ғ, ҳ) and Russian. Self-hosted, OFL licence alongside the files.
- **One bold element: the category plates.** The course chooser is built like the category grid on a driving licence: the letter, a pictogram and the vehicle name. Everything else stays quiet.
- **The opening driving film is kept exactly as it was** (owner's decision). It is wrapped in `.s-drive` and styled by `site/atlas/drive-hero.css`, which `frontend/drive/extract-hero-css.py` generates from the old stylesheets. That keeps the old site-wide CSS off the new sections. The header carries the `top` class on the homepage because the film measures it.
- **The real school car in the course chooser.** The B course shows the school's own Chevrolet Gentra with the AvtoIbrat livery, rendered to a still image from the existing 3D model (`frontend/drive/render-stills.*`).

Concepts considered:

1. **Licence & signage** (chosen): light, calm, legible, specific to a driving school.
2. **Asphalt night**: dark asphalt with lane-yellow accents and the 3D film. Rejected: it repeats the current darkness, and dark-with-one-bright-accent is a generic look.
3. **Daylight editorial**: photo-led, Aesop-like restraint. Rejected for now: there is no real school photography yet, and with stock photos it would look staged. Its restraint and whitespace were carried into concept 1.

## Root cause of the empty scroll areas

Two scroll-driven scenes inflated the page:

- the hero `drive` ScrollTrigger pinned the hero for 2,970 px of scrolling (3.3 screens);
- the 3D course «universe» used a sticky stage with its own scroll track.

The 3D course universe was removed, with the course chooser replacing it. The hero film was restored at the owner's request, so its pinned scroll remains on purpose. After the film ends, the next section starts straight away, with no empty space.

## Page structure

| # | Section | Anchor | Content source |
|---|---|---|---|
| 1 | Header | `#top` | static; language, theme, cabinet kept |
| 2 | Original driving film (unchanged) | — | `SchoolProfile` headline, hero photo |
| 3 | About the school: how learning works | `#experience`, `#about` | `SchoolProfile.intro`, about/teacher images |
| 4 | Category plates and course details | `#courses` | `Course` (active only) |
| 5 | Instructors and teachers | `#team` | `TeamMember` (active only) |
| 6 | Wall of fame «Ular uddalashdi» | `#results` | `GraduateAchievement` (published only) |
| 7 | Student reviews | `#reviews` | `Testimonial` |
| 8 | Videos | `#videos` | `Video` (active only); hidden when empty |
| 9 | From sign-up to licence | `#journey` | static, real process, links the official procedure |
| 10 | Online practice and sample quiz | `#online` | static sample of 3 signs; real tests stay behind login |
| 11 | FAQ | `#faq` | `FAQ` |
| 12 | Location | `#location` | `SchoolProfile` address, hours, coordinates |
| 13 | Sign-up form | `#apply` | existing `handle_consult_form` |
| 14 | Footer | — | static links and school details |

Old anchors still work: `#teachers`, `#instructors`, `#graduates`, `#roadmap`, `#platform` and `#signs` point to the new sections.

## Findings that need an owner decision

- **School figures** (12 years, 3,000+ graduates, 92%) come from the editable «Natijalar va raqamlar» settings, and `SchoolProfile.is_demo` is on, so they are not verified. The homepage no longer shows them (the stats row went with the replaced hero). They remain editable and appear on the team page.
- **Category mismatch.** The course chooser lists the active courses (A, B, BC, C). The sign-up form offers `CATEGORIES = A, B, BC, C, D` from `public_site.py`, which also accepts D. Nothing was added or removed. Decide whether D is taught; if not, remove it from `CATEGORIES`.
- **Category A image** is a sports motorcycle (the only motorcycle asset). Replace it with a photo of the school's real training motorcycle.

## Database changes (additive, local only)

Migration `0048_public_stories`:

- `GraduateAchievement.quote`: optional short quotation, shown only when filled in, with the graduate's permission.
- `Testimonial.category`: optional course category for a review.

Both are blank by default and do not touch existing rows. Both are editable in the website editor. The migration was applied only to the local SQLite database.

## Real content still needed from the school

1. Hero photo: the school car or a lesson in Tashkent, landscape, at least 2000 px wide. Upload it in «Sayt rasmlari → Bosh sahifa foni».
2. «Maktab haqida» photo: a real lesson in the car. Upload it as «Maktab haqida — rasm».
3. Classroom photo of a theory lesson. Upload it as «Nazariya bo‘limi — rasm».
4. Portraits of every instructor and teacher, vertical 4:5, plain background, with name, role and specialty.
5. Graduate photos for the wall of fame: certificate moments, with an instructor or beside the car, with **written consent**. Never show passport numbers, certificate serial numbers or QR codes.
6. Real reviews, with the student's consent, and photos where allowed.
7. Fleet photos for each category (car, motorcycle, truck) to replace the illustrations.
8. Exact office location: paste the Google Maps link in «Manzil va xarita».
9. YouTube lesson links, if any.
10. Confirmed school figures, after which «namuna» can be unticked.

All of these are editable in `/admin/website/` without code changes.

## Verification

- Browser checks in `frontend/drive/check-studio.cjs`: category keyboard navigation, course-to-form preselection, the comparison table, the team filter, the lightbox (open, Esc, focus return), review navigation, the quiz, server-side form errors with no false success, double-submit protection (1 request), the phone menu, the theme toggle, the touch map guard, language switching, and the no-JavaScript fallback. All pass.
- Screenshots at 360, 390, 430, 768, 1024, 1440 and 1920 px: no horizontal overflow.
- Contrast: captions 4.97:1, body text 6.65:1, buttons 6.95:1 (WCAG AA).
- Django tests: see the commit message for the latest run.

## Rollback

All changes are on the `redesign/studio` branch. To discard it:

```
git switch main
git branch -D redesign/studio
```

If the migration was applied anywhere, reverse it first with `python manage.py migrate avto 0047`.
The previous homepage templates (`templates/site/atlas/*`), the 3D bundles and the GLB files were not deleted.

---

# Phase 2 — visual refinement (hero protected)

## Hero protection

The driving film is a protected component. Its files were never edited, and their SHA-256 hashes match before and after:
`templates/site/atlas/hero.html`, `drive-hud.html`, `static/site/atlas/drive-hero.css`, `static/site/drive/{drive.css,experience.js,gentra.glb,decal.png}`, `static/site/atlas/{gsap.min.js,ScrollTrigger.min.js,summit*.webp}`.

`frontend/drive/hero-fingerprint.cjs` records the computed styles of all 74 elements inside `.s-drive`, the ScrollTrigger distances and screenshots, at 1440/768/390 px in both themes. Result after phase 2:

- computed-style differences: **0** in all 6 views;
- ScrollTrigger start/end: identical (2970 / 3379 / 2785 px);
- opening frames: pixel-identical in all 6 views. End-of-drive frames vary between runs of the same code (WebGL frame timing), which was confirmed by comparing two runs with no code change.

Two leaks were found and closed during the work: the hero inherits `color` and (on phones) `font-size` from `<body>`. The «Hero guard» block at the top of `studio.css` pins the approved values, and the «Frozen base» block above it must not be edited. A regression test checks both.

## Design decisions

- **Tokens.** Light: refined neutral paper `#f4f4f1`, white surfaces, warm-grey rules, asphalt ink. Dark: charcoal `#121518` with raised surfaces `#191d21` / `#20252a`, off-white text and a lighter blue. Each course category has its own quiet stage tint (`--s-tint-A…D`) in both themes.
- **Rhythm.** Light editorial (experience) → tinted showroom (courses) → paper portraits (team) → dark photographic band (wall of fame) → white (reviews) → dark cinema (videos) → paper road (journey) → white product (quiz) → compact FAQ → map → stone sign-up → footer. Section introductions differ: stacked, split, oversized and centred.
- **Courses.** A full-width showroom stage per category: a large vehicle, a watermark letter and a lane line, with a sliding underline on the category tabs and a direction-aware vehicle entrance. A four-part spec strip (title · price · inclusions · actions) sits below. The comparison table is kept.
- **Instructors.** 4:5 portraits, three or four per row depending on the count (CSS `:has`), with role, specialty, branch and contact actions always visible. Missing photos get a designed neutral fallback («Surat tez orada»). Hover zoom only on hover-capable devices.
- **Wall of fame.** A count-aware grid: one featured photo plus a 2×2 block, then rows that always fill (1–8 items are all handled). More than 8 are behind «Barcha natijalar». The lightbox supports previous/next, arrow keys and Esc, returns focus and keeps the scroll position.
- **Reviews.** One featured voice (large quote, 4:5 portrait, category, date, rating), switched by reviewer buttons or arrows with a short directional crossfade and smooth height.
- **Videos.** A 16:9 featured player (click-to-load, no autoplay) with a numbered lesson playlist on a dark band.
- **Journey.** A central road with six stops; the road fills as the section scrolls past (no pinning, no hijacking). On phones it becomes a vertical line at the left.
- **Quiz.** Theme-aware card. ✓ / ✕ marks, so feedback does not depend on colour alone. Animated question change and a final score. Answers and scoring are unchanged.
- **FAQ.** Smooth height animation on top of native `<details>`, so the keyboard and no-JS behaviour stay native.
- **Location.** The map fills the frame, with the contact panel on the right (clear of Google's own place card). On touch screens a tap is needed before the map takes gestures.
- **Sign-up.** A «what happens next» list, a spinner loading state, an error mark next to each message and a single submission.
- **Motion.** Reveals are switched on by `studio.js` only (`.lx-on`), so content stays visible if scripts fail. Masked image reveals, short staggers (70 ms) and 180–650 ms easings; hover effects only under `(hover:hover)`; everything is off under `prefers-reduced-motion`.

## Verification (phase 2)

- Browser checks (`check-studio.cjs`): 31 checks pass, including lightbox navigation, keyboard FAQ, quiz ✓/✕ marks and final score, reviewer switching, single form submission and the no-JS fallback.
- 360/390/430/768/1024/1440/1920 px × light/dark: no horizontal overflow, no page errors, no failed local requests.
- Reduced motion: no content left hidden. Switching theme keeps the selected course, quiz answer and typed form values.
- Anonymous `/uz/dashboard/` and `/admin/` redirect to login.
- Django: 483 tests, the only failures are the 13 admin-panel tests that also fail on `main`.

Development data: local records whose names start with «NAMUNA», and the sample YouTube links, exist only in the local SQLite database for layout review. They are not in the repository or production.

Screenshots: `design-review/studio/phase2-before/` and `phase2-after/` (1440 and 390 px, light and dark, per section, plus hero baselines).
