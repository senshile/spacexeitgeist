# SpaceXeitgeist

A space news page that writes its own daily update of up to five short stories.

Every morning at about 6:17 Eastern, GitHub runs `agent/update.py`. It:

1. collects the last 48 hours of headlines from the Spaceflight News API
2. has a low-cost Claude model (Haiku) pick a story, read several reports and write 3 to 5 original sentences
3. checks length, sources and copied wording
4. has a stronger Claude model (Sonnet) fact-check every sentence against the text of those reports
5. repeats this for each story, leaving out any that fail
6. opens the stories for your approval, or publishes them

If no story passes, the current page stays up and GitHub marks the run as failed.

## Set it up

1. **Create the repository.** On GitHub, make a new public repository with no README.
2. **Upload these files.** Choose "uploading an existing file" and drag in everything from this folder, including `.github`. That folder is hidden on a Mac until you press Cmd + Shift + . (period) in Finder. Commit to the `main` branch.
3. **Turn on the website.** Settings > Pages > Source: **GitHub Actions**.
4. **Let the job ask for approval.** Settings > Actions > General > Workflow permissions: tick **Allow GitHub Actions to create and approve pull requests**, then save.
5. **Add your Claude API key.** Create a key at platform.claude.com, add credit and set a monthly spending limit. Claude Max, Ultra and Team plans include monthly API credit: claim it on claude.ai under Settings > Billing, and link the Console organization that owns your key. Then in GitHub: Settings > Secrets and variables > Actions > New repository secret, named `ANTHROPIC_API_KEY`. Never put the key in a file.
6. **Put the page online.** Actions > Publish site > Run workflow.
7. **Try it.** Actions > Daily story > Run workflow. When it finishes, open the Pull requests tab, read the stories and merge to publish.

## Connect a GoDaddy domain

1. In GitHub, go to Settings > Pages and enter your domain under Custom domain. Do this before changing GoDaddy.
2. In GoDaddy, open the domain's DNS page. Remove the default "Parked" A record and any forwarding, then add:

   | Type | Name | Value |
   |---|---|---|
   | A | @ | 185.199.108.153 |
   | A | @ | 185.199.109.153 |
   | A | @ | 185.199.110.153 |
   | A | @ | 185.199.111.153 |
   | CNAME | www | YOUR-GITHUB-USERNAME.github.io |

   Leave MX and TXT records alone.
3. When GitHub shows the domain as ready (up to a day), tick **Enforce HTTPS**.

## Settings

Edit `settings.json`:

| Setting | What it does |
|---|---|
| `publish_mode` | `approve` waits for you to merge each day's stories. `auto` publishes without asking. |
| `stories_per_day` | The most stories to publish. Slow news days may have fewer. The first one leads the page. |
| `max_cost_per_run` | In US dollars. Once a run has spent this much, no new story is started, so it can go slightly over. |
| `hours_of_news` | How far back to look |
| `max_words` | Longest story allowed |
| `avoid_repeating_days` | How many days of past stories to avoid repeating |
| `blocked_sites` | Websites never to read or cite, such as `["example.com"]` |
| `writer_model`, `checker_model` | Which Claude models do the work. The checker accounts for most of the cost. |
| `timezone` | Time zone for the date on the page |

The run time is in `.github/workflows/daily-story.yml`. To change how stories are chosen or worded, edit `WRITER` in `agent/update.py`.

## Changing the design

Edit anything in `site/`. Keep the four pairs of markers in `index.html` (`<!--story-->`, `<!--date-->`, `<!--sources-->`, `<!--more-->`), because the job writes between them.

## Test it without a key

    python -m unittest discover -s tests
