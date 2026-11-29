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
