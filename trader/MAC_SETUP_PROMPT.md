Set up the StratLab trader bot to run on this Mac, so Zerodha orders go out from this Mac's home IP.

Context: the bot lives in GitHub repo prakul1982/stratlab, branch `claude/live-trader`, folder `trader/`
(see trader/README.md). It already runs on Railway (project StratLab, service `trader`), but Zerodha refuses
Railway's shared IPs. It must run here instead.

Do this:
1. Print this Mac's public IPv4: `curl -s https://api.ipify.org`. If it is 208.77.246.240/241/242, stop and say so.
2. Clone the repo branch into ~/stratlab-trader (`git clone -b claude/live-trader --depth 1 https://github.com/prakul1982/stratlab ~/stratlab-trader`).
   Make a venv in ~/stratlab-trader/trader/.venv with Python 3.11+ and `pip install -r requirements.txt pytest`;
   run `python -m pytest -q tests` (all must pass).
3. Write ~/stratlab-trader/trader/.env (chmod 600), never printing values in chat:
   - TRADER_MODE=live
   - KITE_API_KEY = the `stratlab` Railway service's KITE_API_KEY
   - DATABASE_URL = the PUBLIC connection URL of the Railway `Postgres` service (DATABASE_PUBLIC_URL; the
     internal *.railway.internal host does not work off Railway)
   - SUPABASE_URL, SUPABASE_SERVICE_KEY = the `stratlab` service's values
   - TRADER_TEST_ORDER=1
   Use the Railway connector or `railway` CLI to read them.
4. Make a launchd agent ~/Library/LaunchAgents/studio.stratlab.trader.plist that runs
   `caffeinate -i ~/stratlab-trader/trader/.venv/bin/python -m trader.main` in ~/stratlab-trader/trader with the
   .env loaded (a small wrapper script that `set -a; source .env` is fine), RunAtLoad + KeepAlive, logs to
   ~/stratlab-trader/trader.log. Load it with `launchctl load -w`.
5. Turn the Railway `trader` service off so two bots never trade one account: set its variable
   TRADER_STRATEGIES to `none` (it then runs no strategy). Do not touch any other Railway service.
6. Tell me the IP from step 1 to put in the Kite developer profile (developers.kite.trade → Profile → IP whitelist).
   After I confirm it's saved, restart the agent and check trader.log for the `test_order` event: success
   is an order that is OPEN/REJECTED for price (not a "not allowed IP" PermissionException). Then set
   TRADER_TEST_ORDER=0 in .env and restart.
Never log in or out of Kite or invalidate its token: StratLab's 08:00 auto-login owns the token.
