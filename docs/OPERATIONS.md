# Production operations

[Back to the README](../README.md)

## Deployment model

The production site runs Django through Gunicorn, behind Nginx, with PostgreSQL. Releases are uploaded from a committed Git snapshot and selected through `/srv/avtoibrat/current`. Uploaded media must persist outside release directories.

Server administration uses the `avtoadmin` account with an authorized SSH key and `sudo`. Direct root SSH and password authentication are disabled on the current server. Keep verified administrator access and provider recovery access available when changing SSH settings.

## Environment

The systemd service reads `/srv/avtoibrat/.env`. Keep it private and readable only by root and the application’s designated group. Never commit its contents.

| Variable | Purpose |
| --- | --- |
| `DJANGO_SETTINGS_MODULE` | `core.settings_prod` |
| `SECRET_KEY` | Private production signing key; never use the development value |
| `DATABASE_URL` | Private production PostgreSQL connection URL |
| `DJANGO_ALLOWED_HOSTS` | Approved hostnames, comma separated |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | Approved HTTPS origins, comma separated |
| `AVTO_MEDIA_ROOT` | Persistent public upload directory |
| `AVTO_PRIVATE_MEDIA_ROOT` | Persistent private upload directory, outside public media |

The production service supplies environment variables; a local `.env` file is not automatically loaded by Django. See `core/core/settings_prod.py` for the complete configuration.

## Deployment

From the repository root, with the correct SSH key available:

```bash
bash deploy/deploy.sh
```

The script deploys **committed HEAD only**. Uncommitted files are not included. It defaults to the configured key-only administrator; `AVTO_SERVER` and `AVTO_SSH_KEY` can override the destination and key for an authorized environment.

The committed deployment process:

1. Uploads a new release through the administrator account, using `sudo` for privileged operations.
2. Runs `core/build.sh` under the application service account: dependencies, static collection, migrations and bundled-content imports.
3. Switches the `current` symlink and restarts the application service.
4. Retains the three newest release directories.

A restart can briefly interrupt requests. Dependency installation uses the shared virtual environment, and migrations happen before the release switch: a failed build can still have changed dependencies or the database. Review those risks before an upgrade or migration.

### Before deployment

- Confirm which commit will be deployed and inspect pending migrations.
- Run appropriate application tests and browser checks.
- Verify a recent backup and identify the previous release.
- Review dependency and schema compatibility with the previous release.
- For new accounts, create credentials through `createsuperuser`; never put initial passwords into commands committed to Git.

### After deployment

- Confirm the intended release is active and the app, proxy and database services are healthy.
- Check public pages and static assets.
- With a dedicated test account, check sign-in, a practice answer, results and the changed workflow.
- Review service logs without exposing personal data or environment values.

Run `python manage.py check --deploy` with the real production environment. Evaluate warnings in context; do not enable HSTS preload or all-subdomain coverage without checking those domains.

## Backups

The current VPS has a daily application-backup cron job. Backup scheduling is separate from `deploy/deploy.sh`; a new server must configure and verify it explicitly.

The application’s full-backup format contains database records and uploaded files. The owner can download a backup through the admin panel after confirming their password. It can also be created with:

```bash
python manage.py make_backup /private/backup/location/backup.zip
```

Use a private destination writable by the appropriate account. Backups contain personal records and password hashes; never place them in public media, Git, issues or screenshots.

Archive integrity is useful but does not prove recoverability. Keep an off-server copy, monitor backup failures, and test a restore into an isolated database and upload directory.

### Restore testing

Configure the process to use a new, empty test database and separate upload directories, run migrations, then run:

```bash
python manage.py restore_backup /private/backup/location/backup.zip
```

**Restoration replaces the configured database’s data.** Confirm the destination is isolated before running it. Never test restoration against live production.

### Optional GitHub backup workflow

`.github/workflows/backup.yml` provides an additional database-only backup workflow when its required repository secrets are configured. Its presence does not establish that backups are running successfully or that it targets the current production database.

Required secrets are `DATABASE_URL` and `BACKUP_PASSPHRASE`. Review its PostgreSQL image version for compatibility with the target database, verify successful runs and artifact retention, and keep the recovery passphrase separately. A database-only copy is not a substitute for retaining filesystem uploads.

To recover its encrypted dump, download the artifact privately, decrypt with `gpg --decrypt` into a private file, and restore with `pg_restore` to a **new** database. Retain the original database until the replacement is validated. The full-backup command above uses a different format; do not interchange the two restore procedures.

## Recovery and rollback

For a code-only rollback, identify an intact previous release, verify dependency/schema compatibility, switch `current`, and restart the application. The deploy script does not automatically reverse database migrations or restore previous shared dependencies.

If dependencies or schema changed incompatibly, use the reviewed recovery plan and validated backups. Do not assume that changing a symlink alone will restore service.
