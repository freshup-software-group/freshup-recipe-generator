# Freshup Recipe Generator

Find recipes you can cook from the ingredients you already have, see what you are
missing, and turn the missing items into a shopping list.

Built for CIS 553 (Software Engineering), Fall 2026 — University of Michigan-Dearborn.
**Freshup Software Group, Group 4.**

## Team

| Member | Module |
|---|---|
| Percy Fowler | Authentication (UC-01 – UC-03) |
| Hamza Massar (Team Lead) | Shopping lists and delivery (UC-11 – UC-12) |
| Fatima Saad | Pantry management (UC-04 – UC-06) |
| Roberto Parraguez Salamanca | Recipe search and ranking (UC-07 – UC-08) |
| Feride Skender | Recipe details and filtering (UC-09 – UC-10) |

## Technology

Python 3.12 · Flask · SQLAlchemy · PostgreSQL 16 · Flask-Login · Docker ·
pytest · Flake8 · GitHub Actions

## Running the application

The only prerequisite is Docker Desktop.

```bash
git clone https://github.com/freshup-software-group/freshup-recipe-generator.git
cd freshup-recipe-generator
cp .env.example .env
docker compose up --build
```

The application is then available at <http://localhost:5000>.

This installs the latest `main`. To install a specific release instead, clone
its Git tag (`git tag` lists them), then continue with the same commands. Git
warns about a "detached HEAD", which is expected:

```bash
git clone --branch v1.0.0 https://github.com/freshup-software-group/freshup-recipe-generator.git
```

To load the recipe dataset into the database, create the tables and then run the
loader:

```bash
docker compose exec web flask init-db
docker compose exec web flask load-recipes
```

The loader needs internet access to TheMealDB and imports about 790 recipes; it
prints how many were created, refreshed and skipped. Re-running it is safe: it
creates new recipes, refreshes existing ones, and never deletes any.

### Without Docker

You need Python 3.12 and a reachable PostgreSQL 16 server, for example the `db`
service started with `docker compose up -d db`, which listens on `localhost:5432`.
From the project folder:

macOS / Linux (bash):

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
export DATABASE_URL=postgresql://freshup:freshup@localhost:5432/freshup
export SECRET_KEY=change-me
flask --app wsgi.py init-db
flask --app wsgi.py load-recipes
flask --app wsgi.py run
```

Windows (PowerShell):

```powershell
py -3.12 -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
$env:DATABASE_URL = "postgresql://freshup:freshup@localhost:5432/freshup"
$env:SECRET_KEY = "change-me"
flask --app wsgi.py init-db
flask --app wsgi.py load-recipes
flask --app wsgi.py run
```

The application is then available at <http://localhost:5000>. `DATABASE_URL`
uses `localhost`, not `db`: the name `db` only exists inside the Docker network.
The variables last only for the current terminal. If PowerShell refuses to run
`Activate.ps1`, allow local scripts once with
`Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`.

## Data source

Recipes come from the free [TheMealDB](https://www.themealdb.com) API, using its
public test key `1`. It is used for educational and development purposes under
TheMealDB's terms, through the official API only (no scraping).

From each meal we use:

- **Title** and **instructions**
- **Category**, mapped to a meal type (Breakfast, Dessert, Starter, Side; "main" for
  Beef, Chicken, Seafood, Pork, Lamb, Goat and Pasta) or a diet tag (Vegetarian,
  Vegan; vegan recipes are also tagged vegetarian)
- Up to **20 ingredients** with their measures

Ingredient names are normalized (lowercase, trimmed, singular) so they match pantry
items. Text after a comma is kept in the quantity: "egg, beaten" with measure "1" is
stored as ingredient "egg", quantity "1, beaten".

Recipe data provided by TheMealDB.

## Running the tests

```bash
docker compose exec web pytest --cov=app --cov-report=term-missing
```

### Against PostgreSQL

When `TEST_DATABASE_URL` is not set, `docker compose exec web pytest` runs
against an in-memory SQLite database, so it needs no setup. CI runs the same
tests against PostgreSQL 16, the version used in development (see
`.github/workflows/ci.yml`).

To run them against PostgreSQL 16 locally with only Docker, start the stack,
create a dedicated test database in the `db` service, and point the tests at
it:

```bash
docker compose up -d
docker compose exec db createdb -U freshup freshup_test
docker compose exec -e TEST_DATABASE_URL=postgresql://freshup:freshup@db:5432/freshup_test web pytest --cov=app --cov-report=term-missing
```

The test database only needs to be created once; on later runs `createdb`
reports that it already exists, which is safe to ignore.

`TEST_DATABASE_URL` is deliberately separate from `DATABASE_URL`: the test
fixtures call `drop_all()` between runs, which would destroy the
development database if the two pointed at the same place.

## Running static analysis

```bash
docker compose exec web flake8 .
```

## Continuous integration

Every pull request to `main` runs the pipeline in `.github/workflows/ci.yml`:

1. Install dependencies
2. Flake8 static analysis — the build fails on any error
3. pytest with a coverage report
4. Docker image build

A pull request cannot be merged unless the pipeline passes and one other team
member has approved it.

## Deployment

Every push to `main` builds a container image and publishes it to the
GitHub Container Registry. Tagged releases publish a versioned image. Note that
the Git tag carries a leading `v` (`v1.0.0`) while the image tag does not
(`1.0.0`).

The image serves the application with gunicorn on port **5000**. On a machine
with only Docker, the following commands start a PostgreSQL 16 database and the
released image on a private Docker network, then create the tables and load the
recipes.

1. Create a network so the application can reach the database by the name `db`:

   ```bash
   docker network create freshup-net
   ```

2. Start PostgreSQL 16 and wait until it accepts connections:

   ```bash
   docker run -d --name db --network freshup-net \
     -e POSTGRES_USER=freshup \
     -e POSTGRES_PASSWORD=freshup \
     -e POSTGRES_DB=freshup \
     postgres:16
   until docker exec db pg_isready -h localhost -U freshup; do sleep 1; done
   ```

3. Start the application. Replace `change-me` with a long random secret:

   ```bash
   docker run -d --name freshup --network freshup-net -p 5000:5000 \
     -e DATABASE_URL=postgresql://freshup:freshup@db:5432/freshup \
     -e SECRET_KEY=change-me \
     ghcr.io/freshup-software-group/freshup-recipe-generator:1.0.0
   ```

4. Create the tables and load the recipes. The loader needs internet access to
   TheMealDB and imports about 790 recipes:

   ```bash
   docker exec freshup flask init-db
   docker exec freshup flask load-recipes
   ```

The application is then available at <http://localhost:5000>.

`DATABASE_URL` can also point at any existing PostgreSQL 16 server instead of
the `db` container, for example
`postgresql://USER:PASSWORD@HOST:5432/DBNAME`. The host must be reachable from
inside the container; there, `localhost` means the container itself, not your
machine.

To stop and remove everything (this deletes the database and its data):

```bash
docker rm -f freshup db
docker network rm freshup-net
```

## Troubleshooting

**Port 5000 or 5432 is already in use.** Docker then stops with an error such
as `Bind for 0.0.0.0:5000 failed: port is already allocated`. The application
uses port 5000 and the database port 5432 on your machine; another program, a
local PostgreSQL server or another copy of this project may already hold one of
them. `docker ps` shows which containers publish which ports. Stop the other
program, or run `docker compose down` in the other copy, and start again. On
macOS, the AirPlay Receiver also listens on port 5000; it can be turned off in
System Settings.

**Running a second copy of the project.** Docker Compose names the containers,
network and database volume after the project folder, so two clones in folders
with the same name share one database. Give the second copy its own name, either
for each command or once in its `.env` file:

```bash
COMPOSE_PROJECT_NAME=freshup2 docker compose up --build
```

The two copies still use the same ports, so only one of them can run at a time.

**Running the commands on Windows.** The `bash` blocks in this README use bash
syntax (`\` at the end of a line, `export`, `until`). On Windows, run them in Git
Bash (installed with Git for Windows) or WSL. The "Without Docker" section also
has PowerShell commands.

## Known limitations

Recipe search compares ingredient names exactly after normalizing them, so
`onion` does not match a recipe that lists `chopped onion`. See
[docs/known-limitations.md](docs/known-limitations.md) for details and the
analysis behind this choice.

## Contributing

1. Pick an issue from the project board and assign yourself.
2. Branch from `main` using `feature/<issue-number>-<short-name>`.
3. Commit in small, meaningful steps, referencing the issue number.
4. Open a pull request that closes the issue and describes the tests you added.
5. Request a review. Merge once CI is green and the review is approved.

## Project documentation

The Phase I and Phase II report, including requirements, use cases, and the
project plan, is submitted separately through Canvas.
