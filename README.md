# Magisterial Python SDK

The official Python library for the [Magisterial](https://magisterial.ai) developer API —
college sports data across NCAA D1/D2/D3, NAIA, and NJCAA: players, teams, rosters,
cross-program careers, games, rankings, transfers, and an agent-backed
natural-language query endpoint.

- Interactive API reference: https://api.magisterial.ai/v1/docs
- OpenAPI spec: https://api.magisterial.ai/v1/openapi.json
- Agent-ready one-file reference: https://api.magisterial.ai/v1/llms.txt

## Installation

```bash
pip install magisterial
```

Requires Python 3.10+.

## Usage

Create an API key at [magisterial.ai/console/api-keys](https://magisterial.ai/console/api-keys)
and set `MAGISTERIAL_API_KEY` (or pass `api_key=` to the client).

```python
from magisterial import Magisterial

client = Magisterial()

# Search players (auto-pagination follows the cursor for you)
page = client.players.search(
    sport="soccer", division="D1,NAIA,NJCAA-D1", gender="women",
    position="Forward", sort_by="g",
)
for player in page.auto_paging_iter():
    print(player.name, player.team, player.stats["g"])

# One player's full profile
player = client.players.get(184223, sport="soccer", division="D3")

# Games, then one game's box score, play by play and shot chart
games = client.games.list(sport="basketball", gender="men", division="D1", status="final")
detail = client.games.get(games.data[0].id).detail
threes = [s for s in detail.shots or [] if s.is_three and s.made]

# A national ranking's latest release
net = client.rankings.get(sport="basketball", gender="men", division="D1", ranking_system="NET")

# Schools (cross-sport, cross-division institution identity), each with its
# College Scorecard profile: admissions, SAT/ACT ranges, enrollment, cost
schools = client.schools.list(state="MA", admission_rate_max=0.3)
school = client.schools.get(schools.data[0].id)
print(school.profile.admission_rate if school.profile else "no federal profile")

# College commitments and their change log (Developer Pro and up)
commits = client.commitments.list(sport="volleyball", gender="women", grad_year="2027")
changes = client.commitments.changes(since="2026-11-01T00:00:00Z")

# Portal supply: counts per program and position group, no one named
# (Developer Ultra and up); keep a copy current with the change log
supply = client.portal_supply.list(sport="soccer", gender="women", division="D1")
supply_changes = client.portal_supply.changes(since="2026-11-01T00:00:00Z")

# Recruit fit: score an athlete against every program in their sport (Developer Pro and up)
fit = client.recruit_fit.score(
    sport_path="womens-soccer", grad_year=2028, position="CM",
    home_state="MN", club_league="ECNL", target_divisions=["D1", "D2"],
)
print(fit.data[0].team, fit.data[0].fit)

# Natural-language query (usage-billed): submit and wait for the answer
run = client.query.create_and_poll(
    prompt="Who led the NESCAC in assists this season?",
    sport="soccer", division="D3", gender="men",
)
print(run.answer)
```

### Sport-specific events

Golf, swimming & diving and tennis have their own event shapes:
`client.golf.list_tournaments()` / `.get_tournament()` / `.list_ratings()`,
`client.swim.list_meets()` / `.get_meet()` / `.list_meet_results()` and
`client.players.times()`, and `client.tennis.list_matches()` /
`.list_ita_rankings()`. A team's postseason history and national rankings are
`client.teams.postseason()` and `client.teams.rankings()`;
`client.reference.regions()` lists the values `region` filters take, and
`client.reference.eligibility_rules()` the rules behind every `eligibility`
reading. `client.movements.changes()` is the movement feed's change log, and
with a test key `client.sandbox.create_event()` makes a sandbox event happen.

### Stats

A stat has one name everywhere: the field names `client.reference.filter_catalog()`
lists for a sport (`stats_by_sport`) are what you sort by and what every
`stats` object holds. Every stat field of the sport is present on every row;
`None` means the source did not publish it.

```python
from magisterial.types import SoccerStats

player = page.data[0]
player.stats["g"], player.stats["sh_pct"], player.stats["yc"]   # plain dict
SoccerStats.model_validate(player.stats).pk_made                # or typed

detail = client.players.get(player.id, sport="soccer", division="D1", gender="women")
for season in detail.stats_by_season:        # newest first
    print(season.season, season.team_id, season.stats["g"])
print(detail.stats_totals["g"])
```

There is one stat model per sport: `SoccerStats`, `BasketballStats`,
`BaseballSoftballStats`, `VolleyballStats`, `FootballStats`, `LacrosseStats`.
Track and field has no season stats: a search row reports the athlete's best
mark in `player.track`, and `detail.track_bests` lists the best per event.

A player row carries its profile at the top level (`team_id`, `person_id`,
`sport`, `gender`, `jersey_number`, `home_state`, `height_inches`, ...).
Until 2027-01-12 the API also returns the keys it returned before 2026-10-09
(copies of those fields and the soccer keys `sh%`, `sog%`, `sv%`, `yc-rc`,
`pg-pa` inside `stats`, and `season_stats` on a player); read the fields
above instead.

### Async

Every method is mirrored on `AsyncMagisterial`:

```python
import asyncio
from magisterial import AsyncMagisterial

async def main():
    async with AsyncMagisterial() as client:
        page = await client.players.search(sport="soccer", division="D1")
        async for player in page.auto_paging_iter():
            print(player.name)

asyncio.run(main())
```

### Errors

Non-2xx responses raise typed exceptions carrying the API's error envelope:

```python
from magisterial import Magisterial, NotFoundError, RateLimitError

client = Magisterial()
try:
    client.players.get(1, sport="soccer", division="D1")
except NotFoundError as e:
    print(e.error_code)   # "player_not_found"
except RateLimitError as e:
    print(e.retry_after)  # seconds, from the Retry-After header
```

`BillingError` (402) means API billing is not enabled or the monthly budget is
exhausted — manage both in the [developer console](https://magisterial.ai/console).

### Retries

Idempotent requests (and `players.search`) are retried automatically on 429s,
5xx and connection failures — up to `max_retries` (default 2), honoring the
server's `Retry-After`. Billable creates (`query.create`, `alerts.create`)
are never retried automatically.

### Managed athletes (Enterprise)

Invite an athlete to authorize your platform, then pass their player id as
`on_behalf_of` to `teams.coaches` for delegated coach-contact reads:

```python
grant = client.athletes.create(184223, sport_path="mens-soccer")
# ... athlete accepts the invitation ...
staff = client.teams.coaches(
    1873, sport="soccer", division="D3", on_behalf_of=184223,
)
```

`client.athletes.list()`, `.get()`, `.resend_invite()`, `.revoke()`, and
`.list_access()` manage the grant lifecycle and its audit log.

## Sync: the dataset in your own Postgres

One command copies the dataset into your database and keeps it current, in a
schema of its own next to your tables:

```bash
pip install "magisterial[sync]"
export MAGISTERIAL_API_KEY=...
magisterial sync --to "$DATABASE_URL" --sports mens-soccer,womens-soccer
```

The first run loads everything; after that, run it from a schedule, or leave it
running with `--watch` (every 5 minutes; `--every 1h` for something else). A
check that finds nothing new is one request. Game results and box scores are
published within minutes of a change, the rest nightly. A stopped load carries
on where it was, and the command remembers its settings, so later runs only
need `--to` (or set `MAGISTERIAL_SYNC_DATABASE_URL`). Your database address
stays on your machine.

```sql
SELECT p.name, s.goals
FROM   magisterial.player_game_stats_soccer s
JOIN   magisterial.players p USING (player_id)
JOIN   my_app.watchlist w    USING (player_id);   -- your own table
```

- **Any plan can try it**: a test key copies the sandbox. Live data is part of
  every paid plan: one sport on Plus, three on Premium, every sport from
  Developer Pro up. Men's and women's count as one each. A chosen sport can be
  replaced once a calendar month (`--replace-sports`).
- **Choose what you keep** with `--sports`, `--divisions`, `--seasons`,
  `--tables` and `--skip-columns players.high_school`. `--plan` shows the size
  before anything is loaded; `--list-tables` shows what there is.
- **Play-by-play** and individual **results** (track, swimming, golf, tennis)
  are opt-in. Use `--add play-by-play` or `--add results` to include them
  alongside the usual tables, including tables added later.
- **Your tables are yours.** Only the `magisterial` schema is written to
  (`--schema` renames it). Reference our ids from your own tables; edits made
  inside ours are overwritten. Views and foreign keys onto it are left alone.
- **Deletions**: a player, person, coach, team, school, conference or game
  that is removed stays, with `deleted_at` set, so your references hold.
  `id_redirects` says which id took its place. Rows of other tables go.
- **New columns** are added for you; a column is never dropped.
- `magisterial sync verify` checks row counts and recomputes checksums from
  the values. Tables with skipped columns use stored checksums, as does
  `--quick`. Stored checksums cannot detect manual edits to the values.
  Use `--repair` to reload parts that differ.

To put the rows somewhere other than Postgres, use the same feed directly:

```python
from magisterial import Magisterial
from magisterial.sync import Feed

with Feed(Magisterial(), sports=["mens-soccer"], tables=["players", "games"]) as feed:
    version, parts = feed.parts()
    for part in parts:
        for row in feed.rows(part):
            ...                                   # the first load

    for step in feed.changes(after=version):      # later: what changed since
        for change in step.changes:
            if change.kind != "delta":
                ...                               # remove the old part by change.part.id
            for op, row in feed.operations(change):
                ...                               # upsert, delete, replace, clear
        version = step.version                    # keep it for the next time
```

`Dockerfile` in this repository runs the command as a container.

## Keeping a coach directory in sync

`client.coaches.changes()` is the coaching staffs of a sport and division
scope as a change log: one entry per program, with the program (`team`, its
`school` and `status`) and its current `staff`. Read every page for the
initial load, then poll with the last page's `checkpoint` as `since`:

```python
checkpoint = None  # stored between runs
page = client.coaches.changes(sport="soccer", division="D1,D2,D3", since=checkpoint)
for p in page.iter_pages():           # follows the cursor
    for entry in p:
        if entry.team.status == "discontinued":
            directory.remove_program(entry.team.id)
        else:
            directory.replace_staff(entry.team.id, entry.staff)
    checkpoint = p.checkpoint or checkpoint  # save the last page's
```

`since` is inclusive, so the entry carrying the checkpoint can come back once
more; never pass your own clock. A teams or coaches export records
`changes_checkpoint` on its job: start polling from it and the feed picks up
where the file ends. Exports also take `school_id` (and carry it on every
row), and `teams.roster()` / `teams.coaches()` report `program_status`.

## Following changes

`client.events.list()` is one change log of everything your plan includes, and
each entry is exactly what the webhook for it delivers. Read every page, store
the last `next_cursor`, and send it as `after` next time; `wait` holds the
request open until something happens.

```python
cursor = load_cursor()  # None on the first run
while True:
    for page in client.events.list(after=cursor, sport="basketball", wait=20).iter_pages():
        for event in page:
            handle(event.type, event.data)
        cursor = page.next_cursor or cursor
        save_cursor(cursor)
```

`client.webhook_endpoints` registers and manages the URLs events are pushed to:
`create` (returns the signing secret once), `update`, `test`,
`list_deliveries`, `replay` and `rotate_secret`.

## Listing by place

Every school carries `country` (`US`, territories included, or `CA`), `state`
(USPS or Canadian province code) and `city`, including schools with no federal
record. Filter lists by them:

```python
us_programs = client.teams.list(
    sport="soccer", gender="women", division="D1,D2,D3,NAIA,NJCAA-D1",
    status="active", country="US",
)
```

`teams.list`, `schools.list`, `movements.list` and `commitments.list` take
`country`, `country_not`, `state`, `state_not` (and `city` on teams and
schools); `coaches.changes` takes `country` and `state`.

## School discovery

```python
scope = dict(sport="soccer", gender="women", division="D2")
found = client.schools.resolve(query="Lock Haven University", **scope)
if found.selected and found.selected.in_scope_team_ids:
    players = client.players.search(team_id=found.selected.in_scope_team_ids, **scope)
else:
    print(found.candidates)
```

Use candidate location and program details to choose an identity. For secondary
schools, use `kind="high_school"` and an optional state or city, then pass the
returned `high_school_id` or NCES ID to player search. Name-based player and team
searches return evidence on `page.school_resolutions`.

## High schools and transfers

`client.high_schools` is the secondary-school registry behind
`secondary_school` on players and commitments (NCES public and private schools,
and Statistics Canada), closed schools included. Map your records onto it by
NCES id, then find the school's athletes:

```python
hs = client.high_schools.list(nces_id="390437603297").data[0]
alumni = client.players.search(sport="soccer", division="D1,D2,D3", high_school_id=[hs.id])
commits = client.commitments.list(high_school_nces_id=hs.nces_id)
```

`client.transfers.list()` is every recorded school change across the platform,
newest first, with both schools named. A transfer is not edited once recorded,
so poll it with `since` (the newest `created_at` you hold) and drop ids you
already have:

```python
moves = client.transfers.list(sport_path="womens-volleyball", division="D1", since=last_seen)
```

## Types

All request/response models live in `magisterial.types` and are generated from
the published OpenAPI spec (`scripts/sync-types.sh`), so they cannot drift
from the live API contract. `tests/test_spec_coverage.py` holds the methods to
the same spec: every operation has a method, and every query parameter and
body field is a keyword argument that reaches the request.

## License

MIT
