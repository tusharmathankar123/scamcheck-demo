# Demo run-of-show (about 8 minutes)

Synthetic data only. The live app is https://scamcheck-t0di.onrender.com (access code in Render's settings; never on screen).

## Before you go on stage

1. On the phone and the laptop, open the app and sign in. Check the release strip under the yellow notice says the release on the card (`d70bdf1a`, **Awaiting sign-off**, 0 of 5 until people sign). If it says **Not reviewed**, the deployed code isn't the code the card was built for: deploy the committed release before going on.
2. Run one sample on the Checker, so you know the API key and limits are fine (each device has 20 checks a day).
3. Open the explainer page (claude.ai artifact *How ScamCheck Works*, private until shared from its Share menu) and the public walkthrough (https://scamcheck-t0di.onrender.com/walkthrough) in other tabs.
4. Start a backup screen recording (Cmd+Shift+5 → Record entire screen), run steps 1–7 once, and keep it.

## On stage

1. **The problem and the answer (1 min).** Explainer, sections 1–2: two AIs kept apart, plain code in between, people sign off. The one line: *the AI is measured, it can't mark its own homework, and people sign for a specific version.*
2. **Who it's for (45 s).** Deck slide 2, or the public walkthrough page (https://scamcheck-t0di.onrender.com/walkthrough, no access code needed): two customers, one product. The person with a doubtful text or email, and the bank team that has to approve the AI. The line: *a bank has many AI agents waiting to go live; each gets a release ID, a card and named sign-offs, and nothing ships unsigned.*
3. **Live checks, on the phone (1 min 30 s).** Open the installed app, tap *Invoice change* → Check message. Point at the verdict, the three reasons, the safe next steps, and "19 checks left today". Then switch to **Email**, tap *Urgent CEO request* → Check email, and point at the reason about the CEO's name on a free-mail address. Tap 👍 or 👎.
4. **Test results (1 min).** The summary line: *40 test items (25 texts, 15 emails); 0 scams missed, 0 false alarms; 32 of 40 exact in every run.* Tap the 3 in the grid (genuine messages rated Can't tell), then ID 19: the AI's reasons, why it's hard, and its verdict in each run. Then ID 40, the one mistake on the less cautious side: a password-reset email the key rates Can't tell and the AI rated Looks safe.
5. **The Governance Card (2 min).**
   - The release strip and the header: this card is for release `d70bdf1a` only.
   - The decision requested: a public demo with synthetic data, until 15 November 2026.
   - The six claims: C1, C3 and C4 met; C2 partly (ID 40 leaned less cautious in all three runs; Fraud decides whether to relabel it or accept it); C5 partly (retention not yet set by Data Protection); C6 needs people.
   - Section 4, results by channel: texts 72%, emails 93%. The gate applies to every item, whatever its channel.
   - Open the full card, section 3: the governance agent re-scored all 120 verdicts itself, marked "Cannot verify" wherever it can't see the evidence (the tests, the live app), and listed the wording it disagreed with. It cannot change a fact or a status.
   - Section 5: the email limitation, written by code. Pasted email text can't show sender authentication, where links lead or what an attachment holds.
6. **What would make us look again (1 min).** Live monitoring: 👎 rate and error rate over 7 days, with the thresholds. Say it out loud: a trigger asks people to re-review; it never switches the app off. Then explain that changing one line of the checker's instructions creates a new release: the strip turns to *Not reviewed* and sign-off closes until a new card is built. Real example: adding emails changed the instructions and the test set, which made a new release, needed three new baseline runs, and reset every sign-off. Publishing the customer walkthrough as a public page did it again: the live release is now `d70bdf1a`.
7. **Sign-off (30 s).** Scroll to the checklist: 0 of 5 for this release. The governance agent never approves; named people do, for this exact release.

## If something fails live

- **A check fails or hangs:** switch to the backup recording. The Test results and Governance pages make no API calls.
- **"Too many wrong codes":** that connection typed the code wrong 5 times. Use the phone on mobile data, or wait 15 minutes.
- **The strip says "Not reviewed":** the deployed code doesn't match the card. Don't present sign-off; explain that this is the control working.

## After the demo

The demo adds lines to the app's logs on Render (checks, feedback, sign-offs). They are part of the audit trail; don't delete them without a retention decision from Data Protection.
