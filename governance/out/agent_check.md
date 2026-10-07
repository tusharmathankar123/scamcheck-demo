Checked release: cea11fb4
- C1: Supported — The three api baseline runs (8a4f3bf4, 76c3461a, 9179307e) score 18, 19 and 18 of 25 exact against answer_key.csv (72%–76%, above the 70% minimum in thresholds.json), with 0 missed and 0 false alarms; compute_metrics.py's latest run, exact, missed, false alarm and gate match baseline.latest.
- C2: Supported — I recounted the 75 baseline verdicts: 0 scams rated Looks safe or Can't tell, and 0 verdicts less cautious than expected (every miss is more cautious, or one level too strong on IDs 14 and 16); the "automated test: passing" bullet itself cannot be verified from the files I may read.
- C3: Cannot verify — evidence/independence_tests.json does record 4 of 4 passes, but these are manual build-team results (I2 concerns permissions I cannot see) and the automated test results are not in my readable files.
- C4: Supported — All 75 api baseline rows have run ID, message ID, model, prompt fingerprint, backend, timestamp and request ID; the claim that the release ID changes with the code, test set or host cannot be verified from my files.
- C5: Cannot verify — Hosted checks H1 to H6 match the evidence file (6 of 6 pass) and the retention fields in decision.json are indeed null, but the probe showing no message text is stored comes from code I cannot read; the "Partly" status is consistent with what I can see.
- C6: Cannot verify — The sign-offs are held in the live app, which I cannot read; the card shows all five as Pending, consistent with the "open" status.
Issues:
- Card section 4 says "a scam rated 'Can't tell' counts as missed"; facts.json only holds the threshold numbers, not this scoring rule, so I could not confirm that sentence from facts.json.
- Card section 4 says the 3 earlier runs "used a different backend, prompt or model"; facts.json only says there are 3 other runs. In the log they are cli runs with the same prompt and model, so "different backend" is the accurate part.
- Card section 5 and section 3 carry "Not yet drafted/checked" placeholders; these are not claims, but the explanation and this check are not yet part of the card.
- The card's "Wrong level" column for the Ambiguous message ID 25 is zero while it is listed under failures as "unsure"; consistent, but readers may find the two labels confusing.
