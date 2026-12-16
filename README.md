# Job Hunter

A small personal tool that collects remote and tech job listings from public feeds, scores them against your profile, drafts cover letters for the best matches, and shows everything on a static dashboard you can host on GitHub Pages.

You apply yourself. The tool never logs in to a site or applies for you.

## How it works

1. `hunter/sources.py` reads public APIs and RSS/Atom feeds (Remotive, RemoteOK, We Work Remotely, plus any feed URLs you add, such as Google Alerts).
2. `hunter/run.py` drops duplicates, old postings and non-matching jobs, then keeps a rolling history in `site/jobs.json`.
3. `hunter/scoring.py` scores each job 0–100 from your keywords (title matches count more than description matches), bonus keywords and preferred locations.
4. `hunter/letters.py` drafts a cover letter for jobs at or above `letter_min_score`. It uses a local template, or an OpenAI-compatible API (Groq by default) if `GROQ_API_KEY` or `LLM_API_KEY` is set.
5. `site/` is the dashboard. Statuses (applied, interview, offer, rejected), edited messages and job details live in your browser's local storage. Backup/Restore moves them between devices; for each item the newer change wins.

## Quick start

```
python -m unittest discover -s tests -t .     # run tests
python -m hunter.run                          # fetch and write site/jobs.json
python -m http.server -d site 8000            # open http://localhost:8000
```

Only Python 3.10+ and its standard library are needed.

## Configure

Edit `profile.json`: your name and email, `keywords`, `bonus_keywords`, `exclude_keywords`, `locations`, score thresholds, age limits and `sources`. Add feed URLs under `sources.feeds`.

## Publish with GitHub Pages

1. Push this repo to your own GitHub account.
2. Settings → Pages → Source: **GitHub Actions**.
3. Optional: add a repository secret `GROQ_API_KEY` for AI-written letters.
4. Actions → **Hunt and publish** → Run workflow. It then runs four times a day.

## Extra features

**Follow-up reminders.** A job marked *applied* for `follow_up_days` (default 6) with no reply gets an orange **Follow up** button and appears in the *follow up* tab. It opens a ready-to-edit email. **Mark followed up** restarts the timer.

**Messages.** Every job has a message window. Pick the **Message**: cover letter / application email, LinkedIn note to the recruiter (with a 300-character counter), referral request, or follow-up email. Fill in **To** with the recruiter's email if you have one. **Open in email** then opens your email app with the recipient, subject and text filled in. The templates describe you with `pitch` in `profile.json` (it follows "I'm ...", e.g. `"a full stack developer with 4 years of React"`). Without it, the first sentence of `summary` is used. Edits are saved per job and message type; **Reset text** brings back the original.

**Details.** Each job has a **Details** button for interview date and time, round, salary / CTC, notice period, contact person and notes. They show on the card, in the *Upcoming interviews* count, and in Export CSV. **Add to calendar** downloads a calendar invite (.ics) with a reminder an hour before.

**Tracked jobs stay.** Jobs are removed from `jobs.json` after `keep_days`, but anything you marked applied, interview, offer or rejected stays in its tab. The dashboard keeps a copy of the job in your browser and marks it "No longer in the latest job list".

**Interview prep sheets.** Add a job URL or company name to `interview_prep` in `profile.json`. The next run writes a sheet (research, likely technical and behavioural questions, talking points, questions to ask) using the LLM if a key is set, or a local template. Listed jobs stay on the dashboard past the normal expiry. `max_preps_per_run` caps how many are written per run.

**Telegram digest (optional).** Create a bot with @BotFather, send it a message, and read your chat id from `https://api.telegram.org/bot<TOKEN>/getUpdates`. Add the repository secrets `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID`. By default the run at `digest.daily_hour_utc` sends the top `digest.top` new jobs; set `digest.every_run` to `true` for every run. Without the secrets nothing is sent.

**AI News.** The *AI News* view lists headlines from Google News RSS for each country and company under `news` in `profile.json`, tagged by company, country and type (Upcoming, Launch & update, Funding & deals, Policy & rules, Jobs & skills, Research). Filters are remembered per device. A five-point briefing is written from the headlines only (LLM if a key is set, otherwise the top headlines). Set `news.enabled` to `false` to turn it off. Stories older than 7 days are dropped.

**LinkedIn searches.** LinkedIn forbids automated scraping and hides most job pages without a login, so this tool never requests anything from LinkedIn. `linkedin_searches` in `profile.json` become links on the dashboard that open LinkedIn's own job search (last 24 hours) or a Google search of public LinkedIn hiring posts, in your own signed-in browser. For hands-free results, create Google Alerts with the RSS delivery option and add each feed under `sources.feeds`.

**Install as an app.** The dashboard is a PWA: use the *Install app* button, or Share → Add to Home Screen on iPhone. The app shell and the last `jobs.json` work offline. Regenerate the icons with `python tools/make_icons.py`.

## Privacy

- `site/jobs.json` and the dashboard are public once published, including cover letters. Don't put a phone number or home address in `profile.json`; phone-like numbers are also stripped from AI-written letters.
- The Telegram digest sends job titles and links to your own bot chat. Keep the bot token in secrets only.
- When an API key is set, job text and your profile summary, name and email are sent to that API provider.
- Keep API keys in repository secrets, never in files.

## Limits

- Listings come from third parties and can be stale or filled. Check the original posting before applying. Follow each feed provider's terms and keep the link back to the source.
- Scoring is simple keyword matching, so tune your keywords.

## License

MIT. See [LICENSE](LICENSE). This code was written from scratch for this project.
