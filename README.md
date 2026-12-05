# Football Alert Centre — private alpha

Python worker for API-Football (API-Sports v3), Telegram, and Supabase. Intended for a private test channel; no betting execution, odds, affiliate marketing or public distribution. Do not publish until data rights and other requirements have been checked.

## 1. Telegram
Create a bot with @BotFather (`/newbot`), create a private channel, and add the bot as admin with permission to post. Post a message in the channel **after** adding the bot. Keep your token private. To discover the private channel ID, use the local setup below; the bot must not have an active webhook or another consumer of getUpdates.

## 2. Supabase
Create a project, open SQL Editor, paste `schema.sql` and run it. Copy the Project URL and a server-side secret key (or legacy service_role key) from the project settings/API Keys area. Never use a secret key in a browser frontend or commit it to Git. The database table has RLS enabled and no public access policies.

## 3. Local setup on Mac
Unzip this folder, open Terminal and `cd` into the extracted football-alert-centre directory (drag the folder into Terminal after typing `cd ` if helpful). Install Python 3.11+ if needed. Run:

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp .env.example .env
open -e .env
```

In the local .env file, enter your API-Football key (from dashboard.api-football.com), Telegram bot token, Supabase project URL and secret key. Leave APP_MODE=test. Do not share your .env file. Save and close the editor. Then run:

```sh
python main.py chats
```

Identify your private test channel in the output (usually a negative numeric ID), and put that value in TELEGRAM_CHAT_ID in .env. If nothing appears, send a new channel message, ensure the bot has admin posting permission and run the command again. Then:

```sh
python -m unittest -v
python main.py test
```

A successful connection test sends an explicitly labelled test message to Telegram and checks the API and database. This consumes one football API request. It works even with no live games. A plan restriction on the live endpoint may prevent the test.

## 4. Confirm exact player IDs
In the same terminal run:

```sh
python main.py lookup Santos
python main.py lookup Brooks
python main.py lookup Lerma
python main.py lookup Alcaraz
python main.py lookup Gnonto
```

Check full names and birth dates against the intended players. Search results may be paginated or restricted by plan; try a more specific search or use the provider dashboard if necessary. Replace WATCHLIST_JSON in .env with a single-line JSON object mapping the exact five names to verified numeric player IDs: Andrey Santos, David Brooks, Jefferson Lerma, Carlos Alcaraz, Wilfried Gnonto. Example syntax only: `{"Andrey Santos":123,"David Brooks":456,"Jefferson Lerma":789,"Carlos Alcaraz":1011,"Wilfried Gnonto":1213}`. **These numbers are invented placeholders and must not be used.**

`python main.py once` executes a single live check and may send a real event notice to your test channel. It never places bets.

## 5. GitHub and Railway
Create a private GitHub repository, e.g. football-alert-centre. Upload the project source files (including railway.toml and .gitignore) via GitHub's Add file > Upload files. Do NOT upload .env or .venv. Verify that no credentials are present. In Railway choose New Project > Deploy from GitHub repo and select the repository. Set the start command to `python main.py` if not detected automatically. Configure the environment variables from .env directly in Railway Variables (not in GitHub). Use a single worker replica. Set APP_MODE=live only after the local test passes, IDs are confirmed, and you have enough API quota. Set POLL_SECONDS=30 on a suitable paid plan, or leave 900 for limited free-plan experimentation (not suitable for timely alerts). No public domain or inbound port is required. Review and deploy staged changes. See logs for the count of live fixtures and new alerts.

At 30s polling around the clock the worker uses about 2,880 football requests/day, excluding manual calls and retries. At 900s it uses about 96/day, leaving little margin on a 100/day allowance. Stop the service when not needed; Railway and API usage may cost money. Polling and feed delays mean alerts are not instantaneous. Check current plan coverage and licensing directly.

## Strategy and limitations
The API-Football live fixture endpoint with live=39 supplies Premier League live events. Incoming players are in the assist object of a substitution event. The worker reconstructs the score at entry from goal events, compares the reconstructed total to the current score, and suppresses candidates with ambiguous same-minute goals, prior cards, subsequent substitutions out, or stale events (more than five match-clock minutes since entry). Goals whose classification is unknown cause the fixture to be skipped. Feed ordering/corrections, stoppage-time fields, own-goal attribution, missing card events and changing scores still require live verification. It does not promise that a player has not received an unreported booking. It uses the original losing-at-entry rule, not necessarily losing at alert time. No historic booking probability is included until historical data is validated.

The database primary key is fixture/player/strategy based. The worker claims an alert before sending. If delivery fails or is uncertain it does not blindly retry (this reduces duplicate notifications but may lose alerts); review statuses `claimed` and `delivery_uncertain` manually. The database records sent alerts, not subsequent card outcomes; settlement/backtesting, strategy builder, quota-aware scheduling, monitoring/health checks and public access are later milestones. Do not operate this on a public channel until the live behavior and commercial permissions have been verified.

## References
- https://www.api-football.com/documentation-v3
- https://core.telegram.org/bots/api
- https://supabase.com/docs/reference/python/initializing
- https://docs.railway.com/quick-start
