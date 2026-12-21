# openGRC Infrastructure

## PostgreSQL Database

The project uses PostgreSQL 17 with the pgvector extension.

### Configuration

- Image: `pgvector/pgvector:pg17`
- Database: `opengrc_db`
- User: `opengrc_user`
- Host port: `55432`
- Container port: `5432`
- Extension: `vector` (version `1.0.0`)
- Persistent volume: `infrastructure_opengrc_postgres_data`

### Start the database

Run this command from the project root:

```bash
docker compose --env-file .env -f infrastructure/docker-compose.yml up -d
```

### Check database status

```bash
docker ps
```

### Verify PostgreSQL readiness

```bash
docker exec opengrc-db pg_isready -U opengrc_user -d opengrc_db
```

Expected result:

```text
/var/run/postgresql:5432 - accepting connections
```

### Verify pgvector

```bash
docker exec -it opengrc-db psql -U opengrc_user -d opengrc_db -c "SELECT extname, extversion FROM pg_extension WHERE extname = 'vector';"
```

Verified result:

```text
 extname | extversion
---------+------------
 vector  | 1.0.0
(1 row)
```

### Connect from the host

Use the following connection details with the credentials stored in your local `.env` file:

- Host: `localhost`
- Port: `55432`
- Database: `opengrc_db`
- Username: `opengrc_user`
- Password: the local `POSTGRES_PASSWORD` value in `.env`

Do not commit `.env` or share its password.

### Connect from other Compose services

Use the Docker Compose service hostname `db` and container port `5432`. Other containers on the same Compose network should not use the host-published port `55432`.

### Persistent storage

Database files are stored in the named Docker volume:

```text
infrastructure_opengrc_postgres_data
```

The volume is mounted at:

```text
/var/lib/postgresql/data
```

The pgvector initialization script is mounted read-only at:

```text
/docker-entrypoint-initdb.d/01-enable-pgvector.sql
```

The initialization script enables the pgvector extension when the database is first initialized.

**Important:** Do not remove the persistent volume when stopping or recreating the container. Removing it can permanently delete the local database data.

### Verification summary

The following checks have been completed:

- PostgreSQL 17 container is running and healthy.
- PostgreSQL accepts connections.
- The `vector` extension is installed (version `1.0.0`).
- The named persistent volume is mounted at the PostgreSQL data directory.
- The pgvector initialization SQL file is mounted in the container.
- The existing `classroom-postgres` container remains running and unaffected.
