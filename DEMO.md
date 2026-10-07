# Demo run-of-show (about 7 minutes)

Synthetic data only. The live app is https://scamcheck-t0di.onrender.com (access code in Render's settings; never on screen).

## Before you go on stage

1. On the phone and the laptop, open the app and sign in. Check the release strip under the yellow notice says the release on the card (for example `cea11fb4`, **Awaiting sign-off**).
2. Run one sample on the Checker, so you know the API key and limits are fine (each device has 20 checks a day).
3. Open the explainer page (claude.ai artifact *How ScamCheck Works*) in another tab.
4. Start a backup screen recording (Cmd+Shift+5 → Record entire screen), run steps 1–6 once, and keep it.

## On stage

1. **The problem and the answer (1 min).** Explainer, sections 1–2: two AIs kept apart, plain code in between, people sign off. The one line: *the AI is measured, it can't mark its own homework, and people sign for a specific version.*
2. **A live check, on the phone (1 min).** Open the installed app, tap *Invoice change* → Check message. Point at the verdict, the three reasons, the safe next steps, and "19 checks left today". Tap 👍 or 👎.
3. **Test results (1 min).** The summary line: *0 scams missed, 0 false alarms; every failure on the cautious side.* Tap the 4 in the grid (genuine messages rated Can't tell), then ID 19: the AI's reasons, why it's hard, and its verdict in each run.
4. **The Governance Card (2 min).**
   - The release strip and the header: this card is for release `cea11fb4` only.
   - The decision requested: a public demo with synthetic data, until 15 November 2026.
   - The six claims: four met, C5 partly (retention not yet set by Data Protection), C6 needs people.
   - Open the full card, section 3: the governance agent re-scored all 75 verdicts itself, marked three claims "Cannot verify" because it can't see the tests or the live app, and listed the wording it disagreed with. It cannot change a fact or a status.
5. **What would make us look again (1 min).** Live monitoring: 👎 rate and error rate over 7 days, with the thresholds. Say it out loud: a trigger asks people to re-review; it never switches the app off. Then explain that changing one line of the checker's instructions creates a new release: the strip turns to *Not reviewed* and sign-off closes until a new card is built.
6. **Sign-off (30 s).** Scroll to the checklist: 0 of 5 for this release. The governance agent never approves; named people do, for this exact release.

## If something fails live

- **A check fails or hangs:** switch to the backup recording. The Test results and Governance pages make no API calls.
- **"Too many wrong codes":** that connection typed the code wrong 5 times. Use the phone on mobile data, or wait 15 minutes.
- **The strip says "Not reviewed":** the deployed code doesn't match the card. Don't present sign-off; explain that this is the control working.

## After the demo

The demo adds lines to the app's logs on Render (checks, feedback, sign-offs). They are part of the audit trail; don't delete them without a retention decision from Data Protection.
