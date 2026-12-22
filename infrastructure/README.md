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

---

## PostgreSQL Backup and Recovery

### Backup strategy

PostgreSQL backups use `pg_dump` in custom archive format.

The reusable script is:

`infrastructure/scripts/backup-postgres.sh`

The script:

- Checks that the PostgreSQL container exists and is running.
- Creates a timestamped backup.
- Checks that the backup is not empty.
- Validates the archive using `pg_restore --list`.
- Saves the completed backup under `infrastructure/backups/`.

### Create a backup

Run from the project root:

```bash
./infrastructure/scripts/backup-postgres.sh
```

Backups are saved in:

`infrastructure/backups/`

### Verify a backup

List available backups:

```bash
ls -lh infrastructure/backups/
```

Inspect an archive:

```bash
docker exec -i opengrc-db pg_restore --list < infrastructure/backups/opengrc_db_backup.dump
```

### Restore a backup

For testing, restore into a separate database. Do not overwrite the existing `opengrc_db`.

Create a temporary recovery database:

```bash
docker exec opengrc-db createdb -U opengrc_user opengrc_restore_test
```

Restore the backup:

```bash
docker exec -i opengrc-db pg_restore -U opengrc_user -d opengrc_restore_test --exit-on-error < infrastructure/backups/opengrc_db_backup.dump
```

Verify the restored database:

```bash
docker exec opengrc-db psql -U opengrc_user -d opengrc_restore_test -c "\dt"
```

Remove the temporary database after testing:

```bash
docker exec opengrc-db dropdb -U opengrc_user opengrc_restore_test
```

### Backup and recovery test evidence

On 22 December 2026:

- Created and inspected a backup of `opengrc_db`.
- Restored it into a separate temporary database.
- Verified that pgvector was restored.
- Created a separate test database containing three generated audit records.
- Backed up and restored the generated audit data.
- Verified that all three records were recovered successfully.
- Removed the temporary test databases.
- Confirmed that the original `opengrc_db` remained intact.

The original application database had no application tables at the time of testing. Generated audit records were used to demonstrate data recovery.

### Backup security

- Backup files are excluded from Git through `.gitignore`.
- Never commit database backups or credentials.
- Restrict access to backup files.
- Store production backups in an approved, separate and access-controlled location.
- Consider encryption and a retention policy before production use.

**Limitations:** The current script creates local backups. Automated scheduling, encryption, off-site storage and backup retention are not yet implemented.
