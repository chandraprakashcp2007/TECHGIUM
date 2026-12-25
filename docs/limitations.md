# Limitations and known issues

## Limits of the evidence

- The project was built without the official text of challenge TG0902122. It was not found publicly.
- 24 laboratory cells, one dataset, one chemistry (NMC/graphite), single cells, no packs or vehicles.
- Sensor faults are simulated. How real sensors fail has not been measured.
- A constant current error can pass every check. At a 20% gain error, 45% of the records were
  silently wrong. No default check fixes this; an independent current reference does.
- The 90% interval is an average over clean cells. The worst cell was covered 83% of the time.
- RUL is always withheld, and would mean laboratory cycling days, not vehicle life.
- Models do not transfer to any of the three external cells tried.
- The coherence audit misses nearly all silent errors.
- Two 2026 papers already show that battery intervals can lose coverage silently.
- The dataset has no temperature channel, so temperature plays no part in any health result.
- Evidence grades describe data quality. They did not track accuracy in the pilot.
- A flagged recording is not proof of tampering, fraud or a broken part.

## Not done or not tested

| Item | State |
|---|---|
| The selected 18650 battery | Not bought, not tested. Every estimate for it is withheld |
| Arduino, sensors, Raspberry Pi | Designed. The firmware compiles. Never connected or measured |
| Real SMS, phone calls, e-mail | Adapters tested with a stand-in. No provider account or DLT registration |
| Real language model | Adapter tested with a fake server |
| Docker | Built and tested in GitHub CI only. Never run on a real server |
| Public deployment | Prepared. Needs a paid hosting account and an SMS provider |
| Voice with real people | Only synthetic speech was tested |
| Tamil texts | Not reviewed by a native speaker |
| Browsers | Edge only. Phone layout tested by screen size, not on a phone |
| Independent security and accessibility audits | Not done |
| Literature and patent search | Open index and web search. 181 of 183 listed works known by title only |

## Known issues

| Issue | Effect | Way round |
|---|---|---|
| HALO misreads about 1 question in 8, and some unrelated questions | Answers another topic, never an invented number | Check the source line, or use a suggested question |
| The page is in English | Tamil covers alerts, speech and HALO | |
| Tanglish answers cannot be spoken | Listen is off for them | Ask in Tamil script |
| Speech voices are non-commercial | Cannot ship in a product | Replace the two models |
| Experiments ran before the first Git commit | That protocols came first is stated, not provable | Later runs will carry a commit number |
| Windows Application Control blocks some files on the development computer | The Arduino tool did not run there | Use the Arduino IDE on an allowed computer |
| Browser notifications appear only while the page is open | | Keep the tab open |
