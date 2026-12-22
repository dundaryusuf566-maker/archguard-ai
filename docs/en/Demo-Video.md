# Demo video

About two and a half minutes, 1920×1080, 30 fps. The voice is English and synthetic (Kokoro TTS, voice `af_heart`); the captions are English and Turkish. Everything on screen comes from a real run of the storefront demo (`archguard demo --storefront`), except the phone scene. Those screens are not a device recording: they are rebuilt from the Android app's own strings, colours, sizes and sample report (`tools/demo_video/viewer.js`), and the scene says so on screen.

## Accessibility

- **Captions:** two caption tracks in the MP4 (English, Turkish), plus `.vtt` and `.srt` files for web pages and players.
- **Narration:** the voice says what the screen shows, so the video can be followed without watching. The full text and a description of each scene are below.
- **Pace:** slow, with a pause after each sentence. No music under the voice.
- **Motion:** no flashing or blinking. Scenes fade in and out over 0.35 seconds; zooms are slow.
- **Readability:** text at least 19 px at 1080p, and light text on a dark background (above WCAG AA contrast). Captions have room at the bottom of the frame.

## Making it again

```
python tools/demo_video/render.py --voice-dir VOICE --out OUT [--fonts FONTS] [--preview]
```

- `VOICE` is the Kokoro model (`kokoro-v1.0.int8.onnx`, `voices-v1.0.bin`, Apache-2.0), downloaded by hand.
- `FONTS` is optional and holds the JetBrains Mono, Roboto and Roboto Mono `woff2` files.
- It needs `kokoro-onnx`, `soundfile`, Playwright with Chromium, and ffmpeg.
- `--preview` saves stills of every scene instead of rendering.
- The video itself is not kept in the repository.

## Transcript and scenes

### 1. Opening

*On screen:* The ArchGuard AI shield and name; the supported languages as small labels.

> This is ArchGuard AI. It catches breaking contract and architecture changes before they are merged.

### 2. The system

*On screen:* A diagram: checkout (Go) on the left publishes to the Kafka topic orders.placed in the middle; billing (Python), shipping (TypeScript) and loyalty (Kotlin) on the right read it. Under each reader, the fields it reads.

> Here is a small storefront. Four services, written in Go, Python, TypeScript and Kotlin, share one Kafka topic: orders.placed.
>
> Checkout publishes the event. Billing, shipping and loyalty read it.

### 3. The change

*On screen:* The pull request's diff of contracts/asyncapi.yaml. Each change is outlined as the voice names it: totalAmount from number to string with a pattern, TRY removed from currency, postalCode removed from required. Beside it the pull request card, where build, unit tests and review turn green.

> A developer on the checkout team opens a pull request. The total amount becomes text, Turkish lira leaves the currency list, and the postal code is no longer required.
>
> The code compiles. Every team's own tests pass. Nothing looks wrong.

### 4. The check

*On screen:* A terminal. `archguard scan --base main` is typed and its real output appears: the publisher line, three findings in red, the line in each service that reads the field, then the review priority by team. A red label: exit code 1, pull request blocked.

> ArchGuard runs in the pipeline with one command: archguard scan, against the main branch.
>
> It reads the contract and the source code of all four services. The check fails.

### 5. Findings

*On screen:* Three cards, one per finding, each with the rule, the change, the side it breaks and the reading lines (file and line). At the end, a green "What to do" line appears on each card.

> First: totalAmount changed from a number to a string. Billing reads it in its Python invoice handler, and loyalty in its Kotlin listener. Both lines are shown.
>
> Second: removing a currency means that events already stored can no longer be read.
>
> Third: shipping still reads the postal code, which may now be missing.
>
> Every finding says which side breaks, and what to do instead, such as publishing a new version of the event.

### 6. Dashboard

*On screen:* The HTML dashboard of the same run: service map, findings, team impact. The view zooms into Team impact and outlines Finance, P1, 100.

> The dashboard shows the service map, the findings, and which teams to tell first.
>
> Finance comes first, because billing is critical and reads the field directly.

### 7. Impact map

*On screen:* The impact map for the totalAmount finding: billing and loyalty under checkout, then a zoom into Source code evidence: the read line, the publication and the subscription.

> The impact map ties each finding to exact lines of code: who publishes, who subscribes, and who reads the field.

### 8. Android viewer

*On screen:* Someone uses the app on a phone; an amber circle marks each tap. The sample reports open, then Contract findings, a scroll to the totalAmount finding, and Teams (Finance, Fulfillment, Growth). The same three steps are written on the left. Then the phone joins three others: dark theme, Turkish, and 1.5× text. A note says the screens are rebuilt from the app's code and are not a device recording.

> Reviewers can open the same report on their phone. The Android viewer is read-only, works offline, and asks for no network permission.
>
> It follows the phone's language and theme, and it scales with large text.

### 9. Where it runs

*On screen:* Six tiles: GitHub Action, command line (Windows, macOS, Linux), container, seven languages, four contract formats, reports.

> ArchGuard runs as a GitHub Action, on the command line on Windows, macOS and Linux, or in a container. It reads seven languages and four contract formats.

### 10. Limits

*On screen:* Left: an unresolved dynamic topic with its reason and line. Right: 99 of 121 links found in 15 open-source repositories (81.8%), and "Nothing is sent anywhere without your approval".

> It is honest about its limits. A topic built at run time is reported as unresolved, never guessed.
>
> On fifteen real open-source repositories, it found about 82% of the known links. And nothing is sent anywhere unless you approve it.

### 11. Closing

*On screen:* The ArchGuard AI shield, the repository address github.com/dundaryusuf566-maker/archguard-ai, the command `archguard demo --storefront`, Apache-2.0, and a note that the voice is synthetic.

> ArchGuard AI is open source, under the Apache 2.0 license. Try the storefront demo yourself.
